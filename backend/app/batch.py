"""Workflow for a three-file batch: collect -> validate -> report errors, or stage."""
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import erp, masterdata
from .config import settings
from .email_io import send_email
from .models import Status, Submission
from .tools import log

OPEN = (Status.AWAITING_CLIENT, Status.FAILED)


def is_batch(sub: Submission) -> bool:
    return (sub.data or {}).get("kind") == "batch"


def read_attachments(attachments: list[tuple[str, bytes]]) -> dict:
    return dict(found for found in (masterdata.read_file(n, p) for n, p in attachments) if found)


def open_batch(db: Session, client_email: str) -> Submission | None:
    """The sender's one unfinished batch. If there are several, don't guess."""
    q = select(Submission).where(Submission.client_email == client_email, Submission.status.in_(OPEN))
    found = [s for s in db.scalars(q) if is_batch(s)]
    return found[0] if len(found) == 1 else None


def receive(db: Session, sub: Submission | None, client_email: str, subject: str,
            files: dict, inbound_id: str | None = None) -> Submission:
    """Add files to a batch (a file of the same kind replaces the old one)."""
    if sub is None:
        sub = Submission(ref=secrets.token_hex(4).upper(), client_email=client_email, subject=subject,
                         data={"kind": "batch", "branch_name": "Employee batch", "files": {}})
        db.add(sub)
    sub.data = {**sub.data, "files": {**sub.data["files"], **files}}
    sub.last_inbound_id = inbound_id or sub.last_inbound_id
    sub.staged = False
    db.commit()
    log(db, sub, "received", "Files: " + (", ".join(f["name"] for f in files.values()) or "none"))
    for f in files.values():
        if f.get("renamed"):
            log(db, sub, "columns_matched", f"{f['name']}: " + ", ".join(f"{a} read as {b}" for a, b in f["renamed"].items()))
    return sub


def _send(db: Session, sub: Submission, subject: str, body: str, attachments=()) -> None:
    msg_id = send_email(sub.client_email, f"[REF-{sub.ref}] {subject}", body,
                        in_reply_to=sub.last_inbound_id, attachments=attachments)
    sub.outbound_ids = [*sub.outbound_ids, msg_id]
    db.commit()


def process(db: Session, sub: Submission) -> None:
    files = sub.data["files"]
    missing = [k for k in masterdata.KINDS if k not in files]
    if missing:
        sub.status, sub.issues = Status.AWAITING_CLIENT, [
            {"field": k, "code": "MISSING_FILE", "message": f"The {k} file is missing", "hint": ""} for k in missing
        ]
        _send(db, sub, "Files still needed",
              "Hello,\n\nWe still need these files (.xlsx): " + ", ".join(missing)
              + ".\nPlease reply to this email with them attached.\n\nThank you.")
        log(db, sub, "request_from_client", "Asked for files: " + ", ".join(missing))
        return

    issues = masterdata.validate_files(files)
    sub.issues = issues
    db.commit()
    log(db, sub, "validate", f"{len(issues)} issue(s)" if issues else "All files valid")

    if issues and sub.rounds >= settings.max_clarification_rounds:
        sub.status = Status.ESCALATED
        db.commit()
        log(db, sub, "escalate", f"Still {len(issues)} issue(s) after {sub.rounds} rounds, needs a human")
    elif issues:
        report = masterdata.to_xlsx(
            ["File", "Row", "Record", "Column", "Value", "Rule", "Problem", "How to fix"],
            [[i["file"], i["row"], i["record"], i["field"], i["value"], i["code"], i["problem"], i["hint"]]
             for i in issues],
        )
        _send(db, sub, f"{len(issues)} correction(s) needed",
              f"Hello,\n\nWe found {len(issues)} problem(s), listed in the attached sheet. Nothing has been staged.\n"
              "Please correct the files and reply to this email with them attached. "
              "You only need to resend the files you changed.\n\nThank you.",
              [(f"errors-{sub.ref}.xlsx", report)])
        sub.rounds += 1
        sub.status = Status.AWAITING_CLIENT
        db.commit()
        log(db, sub, "request_from_client", f"Sent error report (round {sub.rounds})")
    else:
        records = masterdata.assemble(files)
        sub.erp_ref = erp.stage_batch(sub.ref, records)
        sub.data = {**sub.data, "records": records}
        sub.staged, sub.status = True, Status.STAGED
        db.commit()
        log(db, sub, "import_batch", f"Staged {len(records)} employee(s)")
        _send(db, sub, "Your files are staged",
              f"Hello,\n\n{len(records)} employee record(s) passed all checks and are staged for upload.\n")
