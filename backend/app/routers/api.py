import base64
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..email_io import OUTBOX, InboundEmail
from ..graph import run_graph
from ..models import Event, Submission
from ..orchestrator import handle_inbound, import_rows, poll_once
from ..parser import alias_map, parse_text, rows_from_file
from ..template import get_template
from ..validator import validate

MAX_FILE_BYTES = 2_000_000
MAX_ROWS = 200

router = APIRouter(prefix="/api")


def iso(dt: datetime) -> str:
    """Always UTC with a Z suffix so the browser parses it correctly."""
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat() + "Z"


def sub_out(s: Submission, events: bool = False) -> dict:
    d = {
        "id": s.id, "ref": s.ref, "client_email": s.client_email, "subject": s.subject,
        "status": s.status, "data": s.data, "issues": s.issues, "rounds": s.rounds,
        "staged": s.staged, "erp_ref": s.erp_ref,
        "created_at": iso(s.created_at), "updated_at": iso(s.updated_at),
    }
    if events:
        d["events"] = [{"id": e.id, "kind": e.kind, "detail": e.detail, "ts": iso(e.ts)} for e in s.events]
    return d


def require_key(x_api_key: str | None = Header(default=None)):
    if settings.inbound_api_key and x_api_key != settings.inbound_api_key:
        raise HTTPException(401, "Invalid API key")


class AttachmentIn(BaseModel):
    filename: str
    content_b64: str


class InboundIn(BaseModel):
    sender: str
    subject: str = ""
    body: str = ""
    message_id: str | None = None
    in_reply_to: str | None = None
    attachments: list[AttachmentIn] = []


@router.get("/health")
def health():
    return {"ok": True, "email_mode": settings.email_mode, "erp_mode": settings.erp_mode}


@router.get("/template")
def template():
    return get_template()


@router.get("/submissions")
def list_submissions(db: Session = Depends(get_db)):
    return [sub_out(s) for s in db.scalars(select(Submission).order_by(Submission.id.desc()))]


@router.get("/submissions/{sid}")
def get_submission(sid: int, db: Session = Depends(get_db)):
    s = db.get(Submission, sid)
    if not s:
        raise HTTPException(404, "Submission not found")
    return sub_out(s, events=True)


@router.post("/submissions/{sid}/rerun")
def rerun(sid: int, db: Session = Depends(get_db)):
    s = db.get(Submission, sid)
    if not s:
        raise HTTPException(404, "Submission not found")
    s.rounds = 0 if s.status == "ESCALATED" else s.rounds   # human decided to give it another go
    run_graph(db, s)
    return sub_out(s, events=True)


@router.post("/inbound", dependencies=[Depends(require_key)])
def inbound(body: InboundIn, db: Session = Depends(get_db)):
    mail = InboundEmail(
        message_id=body.message_id or "", sender=body.sender.lower(), subject=body.subject,
        body=body.body, in_reply_to=body.in_reply_to,
        attachments=[(a.filename, base64.b64decode(a.content_b64)) for a in body.attachments],
    )
    sub = handle_inbound(db, mail)
    return {"processed": sub is not None, "submission": sub_out(sub, events=True) if sub else None}


@router.post("/poll")
def poll():
    return {"fetched": poll_once()}


@router.get("/outbox")
def outbox():
    return OUTBOX


class ValidateIn(BaseModel):
    text: str = ""
    data: dict | None = None


def _validated_rows(rows: list[dict]) -> dict:
    t = get_template()
    out = []
    for i, r in enumerate(rows, 1):
        clean, issues = validate(r, t)
        out.append({"index": i, "data": clean, "issues": issues, "valid": not issues})
    return {"rows": out}


def _read_rows(file: UploadFile) -> list[dict]:
    payload = file.file.read(MAX_FILE_BYTES + 1)
    if len(payload) > MAX_FILE_BYTES:
        raise HTTPException(413, "File is too large (limit 2 MB)")
    rows = rows_from_file(file.filename or "", payload, alias_map(get_template()))
    if not rows:
        raise HTTPException(422, "No rows found. Use a .csv, .xlsx or .json file whose header row uses the template's column names.")
    if len(rows) > MAX_ROWS:
        raise HTTPException(422, f"Too many rows ({len(rows)}). The limit is {MAX_ROWS} per file.")
    return rows


@router.post("/validate")
def validate_dry_run(body: ValidateIn):
    """Check data against the template without creating a case or emailing anyone."""
    t = get_template()
    data = body.data if body.data is not None else parse_text(body.text, t)
    return _validated_rows([data])


@router.post("/validate/file")
def validate_file(file: UploadFile = File(...)):
    return _validated_rows(_read_rows(file))


@router.post("/import/file")
def import_file(client_email: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db)):
    """One case per row. Incomplete rows trigger the normal 'ask the client' email."""
    email = client_email.strip().lower()
    if "@" not in email:
        raise HTTPException(422, "Enter the client's email address")
    subs = import_rows(db, email, _read_rows(file), subject=f"Import: {file.filename}")
    return {"created": [sub_out(s) for s in subs]}


@router.get("/events")
def recent_events(limit: int = 40, db: Session = Depends(get_db)):
    q = (
        select(Event, Submission.ref, Submission.data)
        .join(Submission, Submission.id == Event.submission_id)
        .order_by(Event.id.desc())
        .limit(min(limit, 200))
    )
    return [
        {"id": e.id, "submission_id": e.submission_id, "ref": ref, "branch": (data or {}).get("branch_name"),
         "kind": e.kind, "detail": e.detail, "ts": iso(e.ts)}
        for e, ref, data in db.execute(q).all()
    ]
