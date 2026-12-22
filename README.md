# Branch onboarding and master data email agent: build guide

## 1. What it does

The agent runs two flows:

- **Branch onboarding:** one branch per case, checked against `branch_template.json`.
- **Employee batch:** three Excel files per case, checked against `erp_template1.xlsx` (section 3).

Branch onboarding:

```
client email ─▶ parse ─▶ validate vs ERP template ─┬─ issues ─▶ request_from_client (email) ─▶ wait
                              ▲                    │                                            │
                              │                    │                          client replies ◀──┘
                              │                    └─ clean ─▶ import_branch ─▶ re-validate ─▶ upload_to_erp
                              └──────────────── (the reply re-enters here) ────────────────────────┘
```

| Piece | File | Job |
|---|---|---|
| Template | `backend/app/templates/branch_template.json` | Single source of truth for fields, formats, enums |
| Employee template | `backend/app/templates/erp_template1.xlsx` | Field rules, reference lists and output columns for the employee batch |
| Batch checks | `app/masterdata.py` | Reads the three files, validates, builds the ERP layout |
| Batch workflow | `app/batch.py` | Collects files, emails the error sheet, stages |
| Duplicate matching | `app/matching.py` | Joins open branch cases that describe the same branch |
| Parser | `app/parser.py` | `field: value` lines, CSV/XLSX/JSON attachments, optional LLM fallback |
| Validator | `app/validator.py` | Applies the template, normalises (phone, date, case), returns issues |
| Tools | `app/tools.py` | `request_from_client`, `import_branch`, `upload_to_erp`, `escalate` |
| Workflow | `app/graph.py` | LangGraph state machine that decides which tool runs next |
| Orchestrator | `app/orchestrator.py` | Matches an email to its case, merges data, sends it to the right flow |
| Email | `app/email_io.py` | IMAP fetch + SMTP send (mock mode for development) |
| ERP | `app/erp.py` | Mock ERP now; HTTP client for your real ERP later |
| API | `app/routers/api.py` | Dashboard + webhook endpoints |

Design decisions worth knowing:

- **The database is the source of truth, not the graph.** A reply arrives days later, so the case is loaded from the DB and re-enters the graph at `validate`. No long-running process is held open.
- **Planning is rule-based on purpose.** "Missing field → ask the client" is deterministic, so it should not depend on an LLM. The LLM is used only to *extract* fields from messy free text, and everything it returns still goes through the validator.
- **Every case carries a reference** (`[REF-XXXXXXXX]` in the subject). Replies are matched on it first, then on `In-Reply-To`, then by branch or open batch (see below).
- **Idempotent**: each Message-ID is processed once, so a poller restart cannot double-process.
- **Bounded**: after `MAX_CLARIFICATION_ROUNDS` the case becomes `ESCALATED` for a human instead of emailing forever.

### Duplicate branch emails

A new email without a REF joins an existing branch case when all of these hold:

- Same sender.
- Branch ID or branch name matches.
- Branch ID, city, state and PIN code do not contradict each other.
- Exactly one open case fits (*Waiting on client* or *Failed*). Otherwise a new case is created.

Newer values win for other fields. Open duplicates that already exist are merged when the API starts and after each inbox check. The absorbed case is marked `MERGED`, and replies quoting its REF go to the surviving case.

A merged case continues through the normal flow, so it can upload and email the client without further action. This also applies to imported rows that match by these rules.

## 2. Step-by-step setup

### Step 1: Replace `backend/requirements.txt`
The one in this zip is trimmed. Your current file has leftovers from another project (tree-sitter, sqlglot, tiktoken) and duplicate pins. It also adds `sqlalchemy`, which the build needs. SMTP and IMAP use the standard library, so `aiosmtplib` and `fastapi-mail` are not needed.

### Step 2: Copy the backend
Copy `backend/app/` and `backend/tests/` next to your `.venv`:
```
EMAILAGENT/
  .env                ← root, as you have it (config reads this path)
  backend/
    app/  tests/  requirements.txt  .venv/
  frontend/
```

### Step 3: Install
```bash
cd backend
.venv\Scripts\activate          # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
```
Your venv is Python 3.14. If `langgraph`/`pydantic` fail to install there, recreate the venv with Python 3.12 or 3.13.

### Step 4: Create `.env`
Copy `.env.example` into your existing root `.env`. Leave `EMAIL_MODE=mock` and `ERP_MODE=mock` for now.

### Step 5: Run the tests
```bash
python -m pytest -q
```
Six tests cover: complete email, missing branch_id → ask → reply → upload, ERP rejection, escalation, duplicate email, CSV attachment.

### Step 6: Start the API
```bash
uvicorn app.main:app --reload --port 8000
```
Docs at http://localhost:8000/docs.

### Step 7: Frontend
Copy everything in `frontend/src/` (including the new `pages/` folder) and `frontend/vite.config.js` over your Vite project. Delete your old `App.css`/`index.css` content, since they are replaced.
```bash
cd frontend && npm run dev
```
Open http://localhost:5173. The UI is white with a black sidebar and dark green accents.

The sidebar follows the same structure as your team's ERP console: labelled sections, expandable groups, white pill on the current page. The structure lives in one file, `frontend/src/nav.js`.

| Section | Item | What it is for |
|---|---|---|
| Work queue | Inbox | Every request; click one to see its data check, progress strip and audit trail |
| | Waiting on clients | Requests where the agent asked the client for details (badge shows the count) |
| | Exception desk | Requests that escalated or failed and need a person (badge shows the count) |
| Modules | Import → Upload spreadsheet | CSV/XLSX/JSON, one request per row, plus a sample file |
| | Import → Test client email | Simulates a client email (test mode only) |
| | Validate → Paste text / Upload file | Dry-run check against the template. Saves nothing, emails no one |
| | Branch data → All / In ERP / Waiting / Needs a person | Every record as a table, with CSV export |
| Pipeline | Dashboard | Counts, what needs attention, recent activity |
| | ERP template | The rules every request is checked against |
| | Email ingestion → Mailbox | Connection status, which `.env` settings are filled in, a **Test connection** button and **Check inbox now** |
| | Email ingestion → Sent emails | What the agent wrote to clients (test mode) |

The sidebar colour is one CSS variable (`--sidebar` in `App.css`). Set it to `#0f1b3d` for the navy of the reference screenshot.

**Login (optional).** Set `DASHBOARD_PASSWORD` in `.env` and the app shows a sign-in screen, and the **Sign out** button at the bottom of the sidebar works. With it empty there is no login, which is fine on your laptop only. The webhook `POST /api/inbound` is not affected; it uses `INBOUND_API_KEY`.

Try it in test mode: Import → Test client email → Send. Go to Email ingestion → Sent emails → "Reply as the client" → Send. The case reaches *In ERP*.

New API endpoints behind these pages: `POST /api/validate`, `POST /api/validate/file`, `POST /api/import/file`, `GET /api/events`, `GET /api/mailbox`, `POST /api/mailbox/test`, `POST /api/login`, `GET /api/session`. Files are limited to 2 MB and 200 rows.

The dashboard has no page for employee batches yet and does not show their rows or errors properly. Use email, or `/docs` for the API.

## 3. Employee batch (three files)

### Files

| File | Required columns |
|---|---|
| Core records | `emp_id`, `first_name`, `last_name`, `email`, `phone`, `university_code`, `dept_id`, `dept_name`, `branch_id`, `joining_date` |
| Branches | `branch_id`, `branch_name`, `dept_id`, `university_code` |
| Designations | `emp_id`, `salutation`, `designation_code`, `designation_name`, `dept_id` |

Files must be `.xlsx`, with headers in row 1 of the active sheet. They are recognised by their columns, not their names. Each file can have up to 5000 rows.

### Flow

```
files arrive ─▶ all three? ─ no ──▶ ask for the missing files
                    │ yes
                    ▼
                validate ─ errors ─▶ email an error sheet ─▶ client resends the changed files
                    │ clean
                    ▼
                stage (stops here)
```

- **Nothing is staged while any error remains.**
- Files can arrive in separate emails. A resent file replaces the earlier one of the same kind.
- After `MAX_CLARIFICATION_ROUNDS` error reports, the next failed check escalates the case. Requests for missing files do not count.
- Staged batches are not uploaded to the ERP.
- Employee batches are never merged by the duplicate matching.

### Using it

- **By email:** attach the files and send from an allowed address.
- **By API:** `POST /api/batch` with `client_email` and `files` (2 MB per file). It emails the client, like the email route.
- **Download the result:** `GET /api/batch/{id}/erp-file`, once staged.

### Changing the rules

Edit field patterns, required flags and reference lists in `erp_template1.xlsx`, then restart the API. The cross-file checks (`R-X01` to `R-X06`) are written in `app/masterdata.py`. A new output column also needs an entry in `COLUMNS` in that file.

## 4. Adapting to your real ERP template (branches)

1. **Edit `branch_template.json`.** One object per field: `name`, `label`, `type` (`string|email|date`), `required`, `pattern`, `enum`, `min_len`, `transform` (`upper|phone_in`), `aliases`, `hint`. The parser, validator, client email and dashboard table all read it, so nothing else changes.
2. **New check types** go in `validator.py`, which is about 60 lines.
3. **`aliases`** control which labels clients can use in an email or spreadsheet header (e.g. "Branch Code" → `branch_id`).

## 5. Connecting the real ERP

In `app/erp.py` set `ERP_MODE=live` and adapt the two calls:

- `stage_branch(data)` is your `import_branch`. The code assumes `POST {ERP_BASE_URL}/branches/staging`, with a `422` carrying `{"errors":[{"field","message"}]}` for rejections. **Change this to your ERP's real contract.**
- `commit_branch(branch_id)` is the final upload.

ERP rejections come back as `ERP_REJECTED` issues and go to the client by email like any other validation issue, which is how the duplicate-ID case is handled.

Employee batches use `stage_batch()`, which works in mock mode only. With `ERP_MODE=live` a clean batch shows **Failed** until it is connected to your ERP's employee API.

## 6. Going live with Zoho Mail

### What you need
| Item | Why |
|---|---|
| A **dedicated mailbox** (e.g. `branches@yourcompany.com`) | The agent writes to clients from it. Don't use your personal inbox |
| **IMAP access enabled** on that mailbox | How the agent reads mail |
| A Zoho **app password** | Zoho requires it for external apps when two-factor is on, and it's safer than your real password in any case |
| The right **region host** (`.in`, `.com`, `.eu`) | Zoho has separate servers per data centre |
| **Personal vs paid** host (`imap` vs `imappro`) | `you@zoho.com` accounts use `imap.zoho.*`; custom-domain (paid) accounts use `imappro.zoho.*` |
| An **allow-list** of client senders | The agent refuses to poll a real mailbox without one |

A free Zoho plan may not allow IMAP at all: Zoho's docs say the free plan is limited to selected data centres, and a support article says IMAP is paid-only. If you can't find or enable the IMAP switch in step 2, that is the reason, and you need a paid plan.

### Step 1: Find your region and account type
Look at the address bar when you're in Zoho Mail. `mail.zoho.in` → India, so hosts end in `.in`. `mail.zoho.com` → `.com`. Then check your email address: `@zoho.com` / `@zohomail.in` is personal, anything else is a paid domain account.

### Step 2: Enable IMAP
Zoho Mail → gear icon **Settings** → **Mail Accounts** → **IMAP Access** → tick **Enable IMAP Access** → Save.

### Step 3: Create an app password
1. Open your Zoho **Account → Security** page (`accounts.zoho.in` or `accounts.zoho.com`, matching your region).
2. Find **App Passwords** (Application-Specific Passwords) → **Generate New Password**.
3. Name it `branch-agent`, generate, and copy it now. Zoho shows it once.

If two-factor is off you can use the account password, but an app password is still the better choice because you can revoke it without changing your login.

### Step 4: Fill in `.env`
Copy `.env.example` to `EMAILAGENT/.env` and set at minimum:
```
EMAIL_MODE=live
IMAP_HOST=imappro.zoho.in        # imap.zoho.in if personal; .com if your region is .com
IMAP_USER=branches@yourcompany.com
IMAP_PASSWORD=<app password>
SMTP_HOST=smtppro.zoho.in        # smtp.zoho.in if personal
SMTP_USER=branches@yourcompany.com
SMTP_PASSWORD=<app password>
FROM_ADDRESS=branches@yourcompany.com
ALLOWED_SENDERS=your.test.account@gmail.com
```
Keep `ERP_MODE=mock` for now. Make sure `.env` is listed in `.gitignore`.

### Step 5: Verify the connection
```bash
cd backend
python check_email.py
```
It tests the IMAP login, the SMTP login and the allow-list without sending anything. Add `--send-to you@gmail.com` to send one test email. Every failure prints what to check.

### Step 6: Do a real round trip
1. Restart uvicorn. The sidebar now shows **Email: live** and a **Check inbox now** button.
2. From the account in `ALLOWED_SENDERS` (use a **different** account, such as Gmail), email the Zoho mailbox a message with some fields but no `branch_id`:
   ```
   branch_name: Bhopal MP Nagar
   branch_type: SUB
   address_line1: 12 Zone 1, MP Nagar
   city: Bhopal
   state: Madhya Pradesh
   pincode: 462011
   contact_email: bhopal@acme.com
   contact_phone: 9876543210
   opening_date: 2027-01-15
   ```
3. Click **Check inbox now**. The case appears in **Inbox** as *Waiting on client*, and the sender receives an email asking for the Branch ID with a `[REF-...]` subject.
4. Reply to that email with `branch_id: BR0042`. Click **Check inbox now** again. The case moves to *In ERP* (the ERP is still the mock).

### Step 7: Turn on automatic checking
When that works, set `POLL_ENABLED=true` and restart. Then switch `ERP_MODE=live` once the ERP client in `app/erp.py` is adapted (section 5).

### How the agent protects the mailbox
- It searches only for **unread mail from your allow-list**. Other mail is never read, answered or marked read.
- It marks a message read only **after** it has been processed.
- It never answers its own address, so test from a second account, not from the Zoho mailbox itself.
- If sending fails (wrong password, Zoho down), the case shows **Failed** with the reason, and **Try again** is available in the Inbox.

### Troubleshooting
| Symptom | Likely cause |
|---|---|
| `Login refused` on IMAP | IMAP not enabled; username isn't the **full** address; using the real password while two-factor is on; wrong region |
| `Host not found` | Wrong region suffix, or `imap` vs `imappro` |
| SMTP login OK but send is rejected | `FROM_ADDRESS` is not the same as `SMTP_USER` |
| Check inbox says "Set ALLOWED_SENDERS…" | Allow-list is empty; this is intentional |
| Nothing arrives | The test mail was already read (the agent only takes unread mail), or the sender isn't in the allow-list |
| Mail lands in Spam on the client side | Set up SPF/DKIM for your domain in Zoho's domain settings |

## 7. Optional: LLM extraction

Many clients write prose, not `field: value` lines. Set `LLM_PROVIDER=groq` (or `gemini`) plus the key. When fewer than 2 fields are found by the deterministic parser, the email body goes to the model, which returns JSON for the template keys only. Output still goes through the validator. This path is not covered by the automated tests, so try it on real sample emails before relying on it.

## 8. Before production

- Move SQLite → Postgres (`DATABASE_URL=postgresql+psycopg://...`) and add Alembic migrations.
- Run the poller as a separate worker so API restarts don't interrupt it.
- Set `DASHBOARD_PASSWORD` and `SECRET_KEY`, and serve the dashboard over HTTPS.
- Consider a human-approval step before `upload_to_erp` for the first weeks.
- Multiple branches per *email*: a branch attachment creates one case from its first row. This does not apply to the three employee files, where every row is read. Bulk files go through the Import page, which creates one case per row.
- Watch for auto-replies ("out of office") and mail loops: add a check on `Auto-Submitted` headers in `email_io._to_inbound`.