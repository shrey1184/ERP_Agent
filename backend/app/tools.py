"""The agent's tools. Each one does a single job, logs an Event, and updates the Submission."""
from sqlalchemy.orm import Session

from . import erp
from .email_io import send_email
from .models import Event, Status, Submission


def log(db: Session, sub: Submission, kind: str, detail: str = "") -> None:
    db.add(Event(submission_id=sub.id, kind=kind, detail=detail))
    db.commit()


def request_from_client(db: Session, sub: Submission, issues: list[dict]) -> None:
    lines = [f" - {i['message']}" + (f" ({i['hint']})" if i.get("hint") else "") for i in issues]
    fields = list(dict.fromkeys(i["field"] for i in issues))
    body = (
        "Hello,\n\n"
        f"We received your branch request (reference REF-{sub.ref}) but need a few corrections "
        "before we can add it:\n\n" + "\n".join(lines) + "\n\n"
        "Please reply to this email with the details, one per line, like this:\n\n"
        + "\n".join(f"{f}: " for f in fields)
        + "\n\nThank you."
    )
    msg_id = send_email(
        sub.client_email, f"[REF-{sub.ref}] Details needed for your branch request", body,
        in_reply_to=sub.last_inbound_id,
    )
    sub.outbound_ids = [*sub.outbound_ids, msg_id]
    sub.rounds += 1
    sub.status = Status.AWAITING_CLIENT
    db.commit()
    log(db, sub, "request_from_client", f"Asked client for: {', '.join(fields)} (round {sub.rounds})")


def import_branch(db: Session, sub: Submission) -> list[dict]:
    """Stage branch_id + related data in the ERP. Returns ERP-side issues (empty on success)."""
    res = erp.stage_branch(sub.data)
    if not res.ok:
        sub.staged = False
        db.commit()
        log(db, sub, "import_branch", "Rejected: " + "; ".join(i["message"] for i in res.issues))
        return res.issues
    sub.data = {**sub.data, **res.record}   # ERP may normalise values
    sub.staged = True
    sub.status = Status.STAGED
    db.commit()
    log(db, sub, "import_branch", f"Staged {sub.data['branch_id']}")
    return []


def upload_to_erp(db: Session, sub: Submission) -> None:
    sub.erp_ref = erp.commit_branch(sub.data["branch_id"])
    sub.status = Status.UPLOADED
    db.commit()
    log(db, sub, "upload_to_erp", f"Committed as {sub.erp_ref}")
    send_email(
        sub.client_email, f"[REF-{sub.ref}] Your branch has been added",
        f"Hello,\n\nBranch {sub.data['branch_id']} ({sub.data.get('branch_name', '')}) is now live in our system.\n",
        in_reply_to=sub.last_inbound_id,
    )


def escalate(db: Session, sub: Submission, issues: list[dict]) -> None:
    sub.status = Status.ESCALATED
    db.commit()
    log(db, sub, "escalate", f"Still {len(issues)} issue(s) after {sub.rounds} rounds, needs a human")
