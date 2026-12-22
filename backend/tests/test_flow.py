import base64
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["EMAIL_MODE"] = "mock"
os.environ["ERP_MODE"] = "mock"

import pytest
from fastapi.testclient import TestClient

from app import erp
from app.db import Base, engine
from app.email_io import OUTBOX
from app.main import app

GOOD = """branch_id: BR0042
branch_name: Bhopal MP Nagar
branch_type: sub
address_line1: 12 Zone 1, MP Nagar
city: Bhopal
state: Madhya Pradesh
pincode: 462011
contact_email: bhopal@acme.com
contact_phone: +91 98765 43210
opening_date: 15-01-2027
"""


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    OUTBOX.clear()
    erp.reset_mock()
    with TestClient(app) as c:
        yield c


def send(c, body, subject="New branch", sender="ops@acme.com", **kw):
    r = c.post("/api/inbound", json={"sender": sender, "subject": subject, "body": body, **kw})
    assert r.status_code == 200
    return r.json()["submission"]


def kinds(sub):
    return [e["kind"] for e in sub["events"]]


def test_complete_email_goes_straight_to_erp(client):
    sub = send(client, GOOD)
    assert sub["status"] == "UPLOADED" and sub["erp_ref"] == "ERP-BR0042"
    assert sub["data"]["contact_phone"] == "9876543210"      # normalised
    assert sub["data"]["opening_date"] == "2027-01-15"
    assert sub["data"]["branch_type"] == "SUB"
    assert kinds(sub).count("validate") == 2                  # validate -> import -> revalidate


def test_missing_branch_id_asks_client_then_completes(client):
    sub = send(client, GOOD.replace("branch_id: BR0042\n", ""))
    assert sub["status"] == "AWAITING_CLIENT" and sub["rounds"] == 1
    mail = OUTBOX[-1]
    assert f"REF-{sub['ref']}" in mail["subject"] and "Branch ID is missing" in mail["body"]

    sub = send(client, "Sure!\nbranch_id: br0042\n\n> branch_id: \n", subject=f"Re: {mail['subject']}")
    assert sub["status"] == "UPLOADED"
    assert "reply_received" in kinds(sub) and "import_branch" in kinds(sub)
    assert OUTBOX[-1]["subject"].endswith("Your branch has been added")


def test_erp_rejection_is_sent_back_to_client(client):
    sub = send(client, GOOD.replace("BR0042", "BR0001"))   # BR0001 already exists in mock ERP
    assert sub["status"] == "AWAITING_CLIENT"
    assert sub["issues"][0]["code"] == "ERP_REJECTED"
    assert "already exists" in OUTBOX[-1]["body"]


def test_escalates_after_max_rounds(client):
    sub = send(client, GOOD.replace("pincode: 462011\n", ""))
    for _ in range(4):
        sub = send(client, "no idea", subject=f"Re: [REF-{sub['ref']}] x")
    assert sub["status"] == "ESCALATED"


def test_duplicate_message_is_processed_once(client):
    a = client.post("/api/inbound", json={"sender": "a@b.com", "body": GOOD, "message_id": "<m1>"}).json()
    b = client.post("/api/inbound", json={"sender": "a@b.com", "body": GOOD, "message_id": "<m1>"}).json()
    assert a["processed"] and not b["processed"]
    assert len(client.get("/api/submissions").json()) == 1


def test_csv_attachment(client):
    csv_text = "Branch Code,Name of Branch,Type,Address,City,State,PIN,Email,Phone,Open Date\n"
    csv_text += "BR0077,Indore Vijay Nagar,REGIONAL,5 Vijay Nagar,Indore,MP,452010,i@acme.com,9811122233,2027-02-01\n"
    sub = send(client, "Please see attached", attachments=[
        {"filename": "branch.csv", "content_b64": base64.b64encode(csv_text.encode()).decode()}])
    assert sub["status"] == "UPLOADED" and sub["data"]["branch_id"] == "BR0077"


def test_validate_dry_run_creates_nothing(client):
    r = client.post("/api/validate", json={"text": "branch_id: bad\ncity: Bhopal"}).json()["rows"][0]
    assert not r["valid"]
    codes = {i["field"]: i["code"] for i in r["issues"]}
    assert codes["branch_id"] == "INVALID_FORMAT" and codes["pincode"] == "MISSING_REQUIRED"
    assert client.get("/api/submissions").json() == [] and OUTBOX == []


def test_import_file_one_case_per_row(client):
    head = "branch_id,branch_name,branch_type,address_line1,city,state,pincode,contact_email,contact_phone,opening_date\n"
    good = "BR0101,Indore A,SUB,1 Road,Indore,MP,452001,a@acme.com,9811122233,2027-02-01\n"
    bad = "BR0102,Indore B,SUB,2 Road,Indore,MP,452002,b@acme.com,,2027-02-01\n"   # phone missing
    r = client.post("/api/import/file", data={"client_email": "ops@acme.com"},
                    files={"file": ("b.csv", (head + good + bad).encode(), "text/csv")})
    assert r.status_code == 200
    assert [s["status"] for s in r.json()["created"]] == ["UPLOADED", "AWAITING_CLIENT"]
    assert len(client.get("/api/events").json()) > 0


def test_import_rejects_unreadable_file(client):
    r = client.post("/api/import/file", data={"client_email": "ops@acme.com"},
                    files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 422


# ---------------- live-mailbox safety (fake IMAP, no network) ----------------
from email.message import EmailMessage

from app import tools
from app.config import settings
from app.orchestrator import poll_once


class FakeIMAP:
    searches: list = []
    stored: list = []
    inbox = {b"1": ("client@acme.com", GOOD)}

    def __init__(self, host, port, **kw): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def login(self, u, p): return "OK", []
    def select(self, box): return "OK", [b"1"]

    def search(self, charset, *crit):
        FakeIMAP.searches.append(crit)
        want = crit[-1].strip('"')
        ids = [n for n, (frm, _) in self.inbox.items() if want == frm or frm.endswith(want)]
        return "OK", [b" ".join(ids)]

    def fetch(self, num, spec):
        assert "PEEK" in spec, "must not mark mail read before it is processed"
        frm, body = self.inbox[num]
        m = EmailMessage(); m["From"] = frm; m["Subject"] = "New branch"; m["Message-ID"] = f"<live-{num.decode()}@x>"
        m.set_content(body)
        return "OK", [(b"1 (BODY[] {1})", m.as_bytes()), b")"]

    def store(self, num, op, flag): FakeIMAP.stored.append((num, op, flag)); return "OK", []


@pytest.fixture()
def live(client, monkeypatch):
    FakeIMAP.searches, FakeIMAP.stored = [], []
    monkeypatch.setattr("app.email_io.imaplib.IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(tools, "send_email", lambda *a, **k: "<sent@x>")
    for k, v in dict(email_mode="live", imap_host="h", imap_user="agent@zoho.in", from_address="agent@zoho.in").items():
        monkeypatch.setattr(settings, k, v)
    return client


def test_live_poll_refuses_without_allow_list(live, monkeypatch):
    monkeypatch.setattr(settings, "allowed_senders", "")
    monkeypatch.setattr(settings, "allowed_sender_domains", "")
    with pytest.raises(RuntimeError, match="ALLOWED_SENDERS"):
        poll_once()
    assert FakeIMAP.searches == []          # never even looked at the mailbox


def test_live_poll_only_touches_allowed_senders(live, monkeypatch):
    monkeypatch.setattr(settings, "allowed_senders", "client@acme.com")
    assert poll_once() == 1
    assert all(c[-2] == "FROM" for c in FakeIMAP.searches) and FakeIMAP.searches[0][-1] == '"client@acme.com"'
    assert FakeIMAP.stored == [(b"1", "+FLAGS", "\\Seen")]        # marked read only after handling
    assert live.get("/api/submissions").json()[0]["status"] == "UPLOADED"


def test_agent_ignores_its_own_address(live, monkeypatch):
    monkeypatch.setattr(settings, "allowed_sender_domains", "zoho.in")
    r = live.post("/api/inbound", json={"sender": "agent@zoho.in", "body": GOOD, "message_id": "<self>"}).json()
    assert r["processed"] is False


def test_tool_failure_shows_as_failed_case(client, monkeypatch):
    def boom(*a, **k): raise ConnectionError("SMTP down")
    monkeypatch.setattr(tools, "send_email", boom)
    sub = send(client, GOOD.replace("city: Bhopal\n", ""))
    assert sub["status"] == "FAILED" and "error" in kinds(sub)


# ---------------- dashboard login + mailbox page ----------------
def test_login_protects_dashboard_but_not_webhook(client, monkeypatch):
    monkeypatch.setattr(settings, "dashboard_password", "s3cret")
    assert client.get("/api/submissions").status_code == 401
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/session").json() == {"auth_required": True, "authenticated": False, "user": None}
    assert client.post("/api/login", json={"username": "admin", "password": "nope"}).status_code == 401
    tok = client.post("/api/login", json={"username": "admin", "password": "s3cret"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/submissions", headers=h).status_code == 200
    assert client.get("/api/session", headers=h).json()["authenticated"] is True
    assert client.get("/api/submissions", headers={"Authorization": "Bearer " + tok[:-2] + "xx"}).status_code == 401
    assert client.post("/api/inbound", json={"sender": "a@b.com", "body": GOOD}).status_code == 200  # webhook uses X-Api-Key


def test_mailbox_status_never_leaks_secrets(client, monkeypatch):
    monkeypatch.setattr(settings, "imap_password", "topsecret")
    monkeypatch.setattr(settings, "smtp_password", "topsecret2")
    r = client.get("/api/mailbox")
    assert "topsecret" not in r.text
    checks = {c["key"]: c["ok"] for c in r.json()["checks"]}
    assert checks["IMAP_PASSWORD"] is True and checks["EMAIL_MODE"] is False
    res = client.post("/api/mailbox/test").json()["results"]
    assert res[0]["ok"] is False and "mock" in res[0]["detail"]


def test_last_poll_is_recorded(live, monkeypatch):
    monkeypatch.setattr(settings, "allowed_senders", "")
    monkeypatch.setattr(settings, "allowed_sender_domains", "")
    with pytest.raises(RuntimeError):
        poll_once()
    assert live.get("/api/mailbox").json()["last_poll"]["error"].startswith("Set ALLOWED_SENDERS")
