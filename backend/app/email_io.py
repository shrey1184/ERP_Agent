"""Email transport. `mock` mode keeps an in-memory outbox so you can develop without a mailbox."""
import email
import email.header
import imaplib
import smtplib
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr

from .config import settings


@dataclass
class InboundEmail:
    message_id: str
    sender: str
    subject: str
    body: str
    in_reply_to: str | None = None
    attachments: list[tuple[str, bytes]] = field(default_factory=list)


OUTBOX: list[dict] = []  # mock mode only


def send_email(to: str, subject: str, body: str, in_reply_to: str | None = None) -> str:
    msg_id = make_msgid(domain="branch-agent.local")
    if settings.email_mode == "mock":
        OUTBOX.append({"message_id": msg_id, "to": to, "subject": subject, "body": body})
        return msg_id

    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"], msg["Message-ID"] = settings.from_address, to, subject, msg_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as s:
        s.starttls()
        s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(msg)
    return msg_id


def _decode(value: str) -> str:
    return str(email.header.make_header(email.header.decode_header(value or "")))


def _to_inbound(msg) -> InboundEmail:
    body, atts = "", []
    for part in msg.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename:
            atts.append((_decode(filename), payload))
        elif part.get_content_type() == "text/plain" and not body:
            body = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    return InboundEmail(
        message_id=(msg.get("Message-ID") or f"<{uuid.uuid4()}@generated>").strip(),
        sender=parseaddr(msg.get("From", ""))[1].lower(),
        subject=_decode(msg.get("Subject", "")),
        body=body,
        in_reply_to=(msg.get("In-Reply-To") or "").strip() or None,
        attachments=atts,
    )


def fetch_unseen() -> list[InboundEmail]:
    if settings.email_mode == "mock":
        return []
    out = []
    with imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port) as imap:
        imap.login(settings.imap_user, settings.imap_password)
        imap.select("INBOX")
        _, ids = imap.search(None, "UNSEEN")
        for num in ids[0].split():
            _, data = imap.fetch(num, "(RFC822)")  # fetching marks the mail as seen
            out.append(_to_inbound(email.message_from_bytes(data[0][1])))
    return out
