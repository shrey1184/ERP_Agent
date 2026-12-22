import base64
import hmac
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import batch, masterdata, view
from ..auth import auth_required, current_user, make_token, require_login
from ..config import settings
from ..db import get_db
from ..email_io import OUTBOX, InboundEmail, test_connections
from ..models import Event, Submission
from ..orchestrator import LAST_POLL, handle_inbound, import_rows, poll_once, run_safe
from ..parser import alias_map, parse_text, rows_from_file
from ..template import get_template
from ..validator import validate

MAX_FILE_BYTES = 2_000_000
MAX_ROWS = 200

public = APIRouter(prefix="/api")                                   # no login needed
router = APIRouter(prefix="/api", dependencies=[Depends(require_login)])  # everything else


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
        "title": view.title(s), "kind": "batch" if batch.is_batch(s) else "branch",
        "created_at": iso(s.created_at), "updated_at": iso(s.updated_at),
    }
    if events:
        d["view"] = view.build(s)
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


@public.get("/health")
def health():
    return {"ok": True, "email_mode": settings.email_mode, "erp_mode": settings.erp_mode}


@router.get("/template")
def template():
    return get_template()


@router.get("/batch-template")
def batch_template():
    spec = masterdata.spec()
    return {"columns": spec["columns"], "fields": spec["fields"],
            "lists": {name.removeprefix("Ref_"): rows for name, rows in spec["refs"].items()}}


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
    run_safe(db, s)
    return sub_out(s, events=True)


@public.post("/inbound", dependencies=[Depends(require_key)])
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
    try:
        return {"fetched": poll_once()}
    except RuntimeError as e:        # e.g. no allow-list configured
        raise HTTPException(400, str(e))
    except Exception as e:           # login/connection problems
        raise HTTPException(502, f"Could not read the mailbox: {e}")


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


@router.post("/batch")
def import_batch(client_email: str = Form(...), files: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    """Upload the core, branches and designations files together. Errors are emailed to the client."""
    email = client_email.strip().lower()
    if "@" not in email:
        raise HTTPException(422, "Enter the client's email address")
    payloads = []
    for f in files:
        payload = f.file.read(MAX_FILE_BYTES + 1)
        if len(payload) > MAX_FILE_BYTES:
            raise HTTPException(413, "File is too large (limit 2 MB)")
        payloads.append((f.filename or "", payload))
    try:
        found = batch.read_attachments(payloads)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if len(found) != len(payloads):
        raise HTTPException(422, "Send .xlsx files: one each of core records, branches and designations")
    sub = batch.receive(db, batch.open_batch(db, email), email, "Import: employee batch", found)
    run_safe(db, sub)
    return sub_out(sub, events=True)


@router.get("/batch/{sid}/erp-file")
def batch_erp_file(sid: int, db: Session = Depends(get_db)):
    s = db.get(Submission, sid)
    if not s or not batch.is_batch(s) or not s.staged:
        raise HTTPException(404, "No staged batch with that id")
    header = masterdata.spec()["columns"]
    content = masterdata.to_xlsx(header, [[r[c] for c in header] for r in s.data["records"]])
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="erp-{s.ref}.xlsx"'})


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


class LoginIn(BaseModel):
    username: str = ""
    password: str


@public.post("/login")
def login(body: LoginIn):
    if not auth_required():
        return {"token": "", "user": settings.dashboard_user}
    good_pw = hmac.compare_digest(body.password.encode(), settings.dashboard_password.encode())
    good_user = body.username.strip().lower() == settings.dashboard_user.lower()
    if not (good_pw and good_user):
        time.sleep(1)   # slows down password guessing
        raise HTTPException(401, "Wrong username or password")
    return {"token": make_token(settings.dashboard_user), "user": settings.dashboard_user}


@public.get("/session")
def session(authorization: str | None = Header(default=None)):
    user = current_user(authorization)
    return {"auth_required": auth_required(), "authenticated": bool(user), "user": user}


@router.get("/mailbox")
def mailbox():
    """Which mailbox settings are in place. Never returns passwords."""
    s = settings
    checks = [
        ("EMAIL_MODE", s.email_mode == "live", "live" if s.email_mode == "live" else "Currently mock (test mode)"),
        ("IMAP_HOST", bool(s.imap_host), ""),
        ("IMAP_USER", bool(s.imap_user), ""),
        ("IMAP_PASSWORD", bool(s.imap_password), ""),
        ("SMTP_HOST", bool(s.smtp_host), ""),
        ("SMTP_USER", bool(s.smtp_user), ""),
        ("SMTP_PASSWORD", bool(s.smtp_password), ""),
        ("FROM_ADDRESS", bool(s.from_address) and s.from_address.lower() == s.smtp_user.lower(), "Must be the same address as SMTP_USER"),
        ("ALLOWED_SENDERS or ALLOWED_SENDER_DOMAINS", bool(s.allowed_sender_list or s.allowed_domains), "Required: only mail from these is ever read"),
    ]
    return {
        "email_mode": s.email_mode, "erp_mode": s.erp_mode,
        "imap_host": s.imap_host, "imap_user": s.imap_user, "smtp_host": s.smtp_host, "from_address": s.from_address,
        "allowed_senders": s.allowed_sender_list, "allowed_domains": s.allowed_domains,
        "poll_enabled": s.poll_enabled, "poll_interval_seconds": s.poll_interval_seconds,
        "checks": [{"key": k, "ok": ok, "note": note} for k, ok, note in checks],
        "last_poll": LAST_POLL,
    }


@router.post("/mailbox/test")
def mailbox_test():
    return {"results": test_connections()}
