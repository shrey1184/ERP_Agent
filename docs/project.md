# Email agent: project notes for future building

State as of 22 Dec 2026. Read this with `README.md` (setup and Zoho steps).

## 1. What the agent does

It reads client email, checks the data against templates held in the backend, emails back what is wrong, and stages or uploads what is clean.

| Flow | Input | Template | Ends at |
|---|---|---|---|
| Branch onboarding | `field: value` email lines, or CSV/XLSX/JSON (one branch per email) | `branch_template.json` | Uploaded ("In ERP") |
| Employee batch | Three `.xlsx` files: core records, branches, designations | `erp_template1.xlsx` | Staged |

Stack: FastAPI, SQLAlchemy, SQLite, LangGraph (branch flow only), React with Vite, Zoho IMAP/SMTP.

Current setup: `EMAIL_MODE=live`, `ERP_MODE=mock`, project at `~/emailagent`.

## 2. Where things live

| File | Job |
|---|---|
| `backend/app/orchestrator.py` | Routes each email to a case and a flow; merge sweep |
| `backend/app/graph.py`, `tools.py`, `validator.py` | Branch flow and its checks |
| `backend/app/parser.py` | Reads fields from email text and attachments |
| `backend/app/headers.py` | Matches client column names to template names |
| `backend/app/matching.py` | Detects and merges duplicate branch cases |
| `backend/app/batch.py` | Employee batch workflow |
| `backend/app/masterdata.py` | Three-file reading, validation, assembly |
| `backend/app/view.py` | Builds the tables the dashboard draws |
| `backend/app/email_io.py`, `erp.py` | Mail transport; ERP client |
| `backend/app/routers/api.py` | HTTP API |
| `backend/app/models.py`, `db.py`, `config.py`, `auth.py` | Storage, settings, login |
| `frontend/src/components.jsx` | `DataTables` draws whatever the backend sends |
| `frontend/src/pages/` | Inbox, Data, TemplatePage and others |

## 3. How routing works

An incoming email is handled in this order:

1. Skip if its Message-ID was already processed, or the sender is not allowed.
2. Find an existing case by `REF-XXXXXXXX`, then by `In-Reply-To`.
3. If it has any of the three employee files, or replies to a batch, use the batch flow. A file without a REF joins the sender's one open batch.
4. Otherwise use the branch flow. With no REF, it joins an open case from the same sender about the same branch.

"Open" means *Waiting on client* or *Failed*.

Statuses: `RECEIVED`, `AWAITING_CLIENT`, `STAGED`, `UPLOADED`, `ESCALATED` (Needs a person), `FAILED`, `MERGED`.

## 4. Rules to keep

**Duplicate branch cases** merge when the sender is the same, Branch ID or branch name matches, and Branch ID, city, state and PIN do not conflict. Newer values win. The sweep runs at startup and after each inbox check. A merged case can then upload and email the client on its own.

**Column names** match in this order: exact name or alias, unambiguous abbreviation (`br_name`), unambiguous small typo. If two fields fit, nothing is guessed.

**Employee batch:**
- Any error holds the whole batch.
- A resent file replaces the earlier one of the same kind.
- `MAX_CLARIFICATION_ROUNDS` (default 3) limits error reports. After that, the next failed check escalates. Missing-file requests do not count.
- Replies to an escalated batch are ignored until someone clicks **Try again**, which rechecks the stored files and, if they still fail, emails a new report and reopens it.

**Never invent missing data.** It has to come from the client or the owner of the master data.

## 5. Templates

### `branch_template.json`
One object per field: `name`, `label`, `type`, `required`, `pattern`, `enum`, `min_len`, `transform`, `aliases`, `hint`, `example`.

### `erp_template1.xlsx`
| Sheet | Controls |
|---|---|
| `Field Rules` | Required, type, pattern, reference list, uniqueness, `Aliases` |
| `Cross-File Rules` | Rule IDs and fix messages |
| `Ref_*` | Allowed values |
| `ERP Template` | Output columns (row 1) |

Restart the backend after editing a template.

**Still written in code (`masterdata.py`):** the logic of `R-X01` to `R-X06`, the output column mapping (`COLUMNS`), the three file types, and the columns that identify them.

## 6. API

| Method and path | Use |
|---|---|
| `GET /api/health`, `/session`; `POST /api/login` | Status and sign-in |
| `GET /api/template`, `/batch-template` | Both templates |
| `GET /api/submissions`, `/submissions/{id}` | Cases; the single-case call includes `view` |
| `POST /api/submissions/{id}/rerun` | Try again |
| `POST /api/inbound` | Webhook or test email |
| `POST /api/poll`; `GET /api/mailbox`; `POST /api/mailbox/test` | Mailbox |
| `POST /api/validate`, `/validate/file` | Branch dry run |
| `POST /api/import/file` | Branch import, one case per row |
| `POST /api/batch` | Employee files; emails the client |
| `GET /api/batch/{id}/erp-file` | Download the staged result |
| `GET /api/events`, `/outbox` | Activity; test-mode emails |

## 7. History of this build

1. Second email about a branch created a second case → duplicate matching and `MERGED`.
2. Only the first Excel row was read → three-file employee flow with an error sheet.
3. Read-only files in a delivered zip caused "Permission denied" → `chmod -R u+w app`.
4. Client column names differed from template names → `headers.py` and `Aliases`.
5. Dashboard showed branch fields for every case → backend-built `view`, generic tables.
6. An old `api.py` hid titles and the "To fix" list → updated file and restart.

Last confirmed: batch `REF-14851E3E` showed 12 errors on the dashboard, matching an independent run of the same three files.

## 8. Known limits

**Data and ERP**
- No real ERP connection. Employee staging raises an error with `ERP_MODE=live`.
- The mock ERP forgets everything on restart.
- The same employees can be staged again by a later batch.
- A branch spreadsheet that has `branch_id` and `dept_id` columns is treated as part of an employee batch.

**Workflow**
- No automatic reminders and no partial staging.
- No dashboard page for uploading the three files.
- No check for auto-replies (`Auto-Submitted` header).
- A message is marked processed before it is handled, so a crash midway can lose it.

**Scale and safety**
- Rows are processed inside the request; there is no background queue.
- `GET /api/submissions` returns every batch's full data, and the dashboard calls it every 4 seconds. This will get slow as batches build up.
- SQLite. Move to Postgres with migrations for production.
- Login is off unless `DASHBOARD_PASSWORD` is set.
- Email attachments have no size limit; API uploads are limited to 2 MB.

## 9. Suggested next steps

1. Connect the ERP's real branch and employee APIs.
2. Add human approval before upload.
3. Send only summary fields in the case list.
4. Add reminders and, if wanted, partial staging.
5. Add the three-file upload page.
6. Set up login, HTTPS and Postgres before putting it on a server.

## 10. Working on it safely

- Test with `EMAIL_MODE=mock`, `ERP_MODE=mock` and a separate `DATABASE_URL`. Tests that reset tables would otherwise wipe real data.
- Back up `backend/data.db` and both templates before replacing files.
- The tests written for the batch, matching and column features during this build were not included in the delivered zips. Add tests before changing those parts.

## 11. Prompt for a future AI session

> Read `PROJECT_NOTES.md` and `README.md` first. I am attaching the current source files; trust them over the notes if they differ. Keep field rules in the templates, never guess missing data, test in mock mode, and tell me which files changed.