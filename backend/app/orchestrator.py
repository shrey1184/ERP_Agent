"""Inbound email / import -> find or create the case -> merge data -> run the graph."""
import re
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .email_io import InboundEmail, poll_mailbox
from .graph import run_graph
from .matching import find_same_branch, resolve_merged
from .models import ProcessedMessage, Status, Submission
from .parser import extract_fields
from .template import get_template
from .tools import log

REF_RE = re.compile(r"REF-([A-Z0-9]{8})")


def _sender_allowed(sender: str) -> bool:
    sender = sender.lower()
    own = {settings.imap_user.lower(), settings.from_address.lower()} - {""}
    if sender in own:
        return False                      # never answer ourselves (mail loops)
    addresses, domains = settings.allowed_sender_list, settings.allowed_domains
    if not addresses and not domains:
        return settings.email_mode == "mock"   # live mode needs an allow-list
    return sender in addresses or sender.split("@")[-1] in domains


def run_safe(db: Session, sub: Submission) -> None:
    """Run the workflow; if a tool blows up (SMTP login, ERP down...) the case shows as FAILED instead of vanishing."""
    try:
        run_graph(db, sub)
    except Exception as e:
        db.rollback()
        sub.status = Status.FAILED
        db.commit()
        log(db, sub, "error", f"{type(e).__name__}: {e}")


def _find_submission(db: Session, mail: InboundEmail, fields: dict) -> Submission | None:
    m = REF_RE.search(mail.subject) or REF_RE.search(mail.body)
    if m:
        sub = db.scalar(select(Submission).where(Submission.ref == m.group(1)))
        if sub:
            return resolve_merged(db, sub)
    if mail.in_reply_to:  # fallback: match on the Message-ID we sent
        for sub in db.scalars(select(Submission).where(Submission.status == Status.AWAITING_CLIENT)):
            if mail.in_reply_to in sub.outbound_ids:
                return sub
    # fallback: a fresh email (no REF) about a branch this sender already has open
    return find_same_branch(db, mail.sender, fields)


def create_case(db: Session, client_email: str, subject: str, fields: dict,
                source: str, last_inbound_id: str | None = None) -> Submission:
    sub = Submission(ref=secrets.token_hex(4).upper(), client_email=client_email, subject=subject,
                     data=fields, last_inbound_id=last_inbound_id)
    db.add(sub)
    db.commit()
    log(db, sub, "received", f"{source} from {client_email}, {len(fields)} field(s) extracted")
    run_safe(db, sub)
    return sub


def import_rows(db: Session, client_email: str, rows: list[dict], subject: str) -> list[Submission]:
    return [create_case(db, client_email, subject, r, "Imported row") for r in rows]


def handle_inbound(db: Session, mail: InboundEmail) -> Submission | None:
    if not mail.message_id:
        mail.message_id = f"<{uuid.uuid4()}@generated>"
    if db.get(ProcessedMessage, mail.message_id):
        return None
    db.add(ProcessedMessage(message_id=mail.message_id))
    db.commit()
    if not _sender_allowed(mail.sender):
        return None

    fields = extract_fields(mail, get_template())
    sub = _find_submission(db, mail, fields)

    if sub is None:
        return create_case(db, mail.sender, mail.subject, fields, "New email", mail.message_id)

    sub.last_inbound_id = mail.message_id
    if sub.status in (Status.UPLOADED, Status.ESCALATED):
        db.commit()
        log(db, sub, "ignored", f"Reply ignored, case is {sub.status}")
        return sub
    merged = {**sub.data, **fields}
    if merged != sub.data:
        sub.staged = False   # data changed, so it must be staged again
    sub.data = merged
    db.commit()
    log(db, sub, "reply_received", f"{len(fields)} field(s) extracted from reply")
    run_safe(db, sub)
    return sub


LAST_POLL: dict = {"at": None, "fetched": None, "error": None}   # shown on the Mailbox page


def _stamp() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z"


def poll_once() -> int:
    try:
        with SessionLocal() as db:
            n = poll_mailbox(lambda m: handle_inbound(db, m))
        LAST_POLL.update(at=_stamp(), fetched=n, error=None)
        return n
    except Exception as e:
        LAST_POLL.update(at=_stamp(), fetched=0, error=str(e))
        raise
