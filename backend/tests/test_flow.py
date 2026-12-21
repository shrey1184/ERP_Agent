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
