"""Email transport. `mock` mode keeps an in-memory outbox so you can develop without a mailbox."""
import email
import email.header
import imaplib
import smtplib
import socket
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


def smtp_connect() -> smtplib.SMTP:
    """Port 465 = implicit SSL, anything else (587) = STARTTLS. Zoho supports both."""
    if settings.smtp_port == 465:
        s = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30)
    else:
        s = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
        s.starttls()
    s.login(settings.smtp_user, settings.smtp_password)
    return s


def send_email(to: str, subject: str, body: str, in_reply_to: str | None = None,
               attachments: list[tuple[str, bytes]] | tuple = ()) -> str:
    msg_id = make_msgid(domain="branch-agent.local")
    if settings.email_mode == "mock":
        OUTBOX.append({"message_id": msg_id, "to": to, "subject": subject, "body": body,
                       "attachments": [name for name, _ in attachments]})
        return msg_id

    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"], msg["Message-ID"] = settings.from_address, to, subject, msg_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)
    for name, payload in attachments:
        msg.add_attachment(payload, maintype="application",
                           subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=name)
    with smtp_connect() as s:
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


def poll_mailbox(handler) -> int:
    """Call handler(mail) for each unread email from an allowed sender, then mark that email read.

    Safety rules:
    - Only mail from ALLOWED_SENDERS / ALLOWED_SENDER_DOMAINS is searched, so other mail is never read or touched.
    - Mail is fetched with BODY.PEEK and only marked read after the handler succeeded.
    """
    if settings.email_mode == "mock":
        return 0
    targets = settings.allowed_sender_list + [f"@{d}" for d in settings.allowed_domains]
    if not targets:
        raise RuntimeError(
            "Set ALLOWED_SENDERS or ALLOWED_SENDER_DOMAINS in .env before polling a real mailbox. "
            "Without it the agent would answer every sender in the inbox."
        )
    handled = 0
    with imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port) as imap:
        imap.login(settings.imap_user, settings.imap_password)
        imap.select("INBOX")
        ids: set[bytes] = set()
        for t in targets:
            _, found = imap.search(None, "UNSEEN", "FROM", f'"{t}"')
            ids.update(found[0].split())
        for num in sorted(ids, key=int):
            _, data = imap.fetch(num, "(BODY.PEEK[])")
            handler(_to_inbound(email.message_from_bytes(data[0][1])))
            imap.store(num, "+FLAGS", "\\Seen")
            handled += 1
    return handled


def test_connections() -> list[dict]:
    """Log in to IMAP and SMTP without reading or sending anything. Used by the Mailbox page and check_email.py."""
    s, out = settings, []

    def add(name: str, ok: bool, detail: str) -> None:
        out.append({"name": name, "ok": ok, "detail": detail})

    if s.email_mode == "mock":
        add("Mode", False, "EMAIL_MODE is mock. Set EMAIL_MODE=live in .env and restart the backend.")
        return out
    needed = ["imap_host", "imap_user", "imap_password", "smtp_host", "smtp_user", "smtp_password", "from_address"]
    missing = [k.upper() for k in needed if not getattr(s, k)]
    if missing:
        add("Settings", False, "Missing in .env: " + ", ".join(missing))
        return out

    try:
        with imaplib.IMAP4_SSL(s.imap_host, s.imap_port, timeout=20) as imap:
            imap.login(s.imap_user, s.imap_password)
            _, data = imap.select("INBOX", readonly=True)
            add("IMAP (reading)", True, f"Logged in to {s.imap_host} as {s.imap_user}. INBOX has {data[0].decode()} messages.")
    except socket.gaierror:
        add("IMAP (reading)", False, f"Host {s.imap_host} not found. Check the region (.in/.com/.eu) and imap vs imappro.")
    except imaplib.IMAP4.error as e:
        add("IMAP (reading)", False, f"Login refused ({e}). Check that IMAP is enabled in Zoho, the username is the full address, and you used an app password.")
    except Exception as e:
        add("IMAP (reading)", False, f"{type(e).__name__}: {e}")

    try:
        with smtp_connect():
            add("SMTP (sending)", True, f"Logged in to {s.smtp_host} as {s.smtp_user}.")
    except smtplib.SMTPAuthenticationError as e:
        add("SMTP (sending)", False, f"Login refused ({e.smtp_code}). Use an app password and the full address as SMTP_USER.")
    except socket.gaierror:
        add("SMTP (sending)", False, f"Host {s.smtp_host} not found. Check the region and smtp vs smtppro.")
    except Exception as e:
        add("SMTP (sending)", False, f"{type(e).__name__}: {e}")

    if s.from_address.lower() != s.smtp_user.lower():
        add("From address", False, "FROM_ADDRESS should equal SMTP_USER. Zoho rejects other sender addresses.")
    if not (s.allowed_sender_list or s.allowed_domains):
        add("Allow-list", False, "Set ALLOWED_SENDERS or ALLOWED_SENDER_DOMAINS. Polling is blocked without one.")
    return out
