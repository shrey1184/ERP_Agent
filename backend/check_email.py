"""Check your mailbox settings before starting the agent.

    python check_email.py                       # test IMAP + SMTP logins, send nothing
    python check_email.py --send-to you@x.com   # also send one test email
"""
import argparse
import sys

from app.config import ROOT_DIR, settings
from app.email_io import send_email, test_connections


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--send-to")
    args = ap.parse_args()

    print(f"Reading settings from {ROOT_DIR / '.env'}  (EMAIL_MODE={settings.email_mode})\n")
    results = test_connections()
    for r in results:
        print(("  OK   " if r["ok"] else "  FAIL ") + f"{r['name']}: {r['detail']}")
    bad = any(not r["ok"] for r in results)

    if args.send_to and not bad:
        send_email(args.send_to, "Branch agent test", "If you can read this, outgoing email works.")
        print(f"\nSent a test email to {args.send_to}")
    print("\nAll good." if not bad else "\nFix the items marked FAIL, then run this again.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
