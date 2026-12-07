# HealthTrack

A demonstration symptom tracker: patients log symptoms with a 1–10 severity, review a chronological history and see a 30-day trend chart. **Fictional data only. Not medical advice, not HIPAA-compliant, not production-ready.**

## Problem statement
Patients forget details between appointments. HealthTrack gives them a simple, timestamped record and a trend view they can discuss with a provider.

## Features
- Strict-validated REST API (create, history, 30-day trends) on FastAPI + SQLite
- Responsive vanilla-JS dashboard: summary cards, form with live counter, Chart.js line chart with gaps for missing days, history table
- Separate handling of submit vs refresh failures, duplicate-click protection, retry control
- Export of a patient's history as CSV and Excel (.xlsx), both formula-injection safe
- Paginated history table (10 rows per page, newest page shown first)
- UTC / local-time toggle for the history table (chart stays in UTC)
- Seed script with synthetic data, Pytest tests, Playwright browser tests, Ruff, GitHub Actions workflow

## Stack
Python 3.12, FastAPI, Uvicorn, Pydantic v2, `sqlite3`, openpyxl (Excel export); HTML/CSS/vanilla JS, Chart.js 4.4.7 (bundled, MIT licence in `app/static/vendor/`); Pytest + TestClient + HTTPX; Playwright (browser tests);Ruff.

## Architecture
```mermaid
flowchart LR
  UI[Browser: HTML/CSS/JS + Chart.js] --> R[FastAPI routes]
  R --> V[Pydantic validation]
  V --> S[Service layer]
  S --> P[Repository]
  P --> D[(SQLite)]
```
Walkthrough notes: [docs/architecture.md](docs/architecture.md).

## Database schema
[sql/schema.sql](sql/schema.sql): `symptom_logs(id, patient_id, description, severity, created_at)` with CHECK constraints (description 1–500 after trim, integer severity 1–10) and index `idx_patient_timestamp(patient_id, created_at, id)`.

## Folder structure
`app/` (main, config, database, schemas, routes/, services/, repositories/, static/) · `sql/` · `scripts/seed_data.py` · `tests/` · `e2e/` (Playwright) · `docs/` · `.github/workflows/ci.yml`

## Setup (Windows / VS Code, PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.seed_data      # optional demo data (PAT001, PAT002)
uvicorn app.main:app
```
App: `http://127.0.0.1:8000` · Swagger: `http://127.0.0.1:8000/docs` (Swagger's own UI assets load from a CDN, so that page needs internet; the app itself does not). In VS Code pick the `.venv` interpreter (Ctrl+Shift+P → Python: Select Interpreter).

Configuration: `HEALTHTRACK_DB_PATH` (default `data/healthtrack.db`). `.env.example` documents it; the app reads real environment variables and does not auto-load `.env`.

Seeding is idempotent: if PAT001 or PAT002 already has logs the script does nothing, and it never deletes or edits rows. Seeded descriptions start with `[Synthetic]`; timestamps are relative to today (UTC).

## API
| Method | Path | Result |
|---|---|---|
| POST | `/api/patients/{id}/symptoms` | 201 `{message, data}`; 422 invalid; 413 body > 4 KB |
| GET | `/api/patients/{id}/symptoms` | 200 array, `ORDER BY created_at ASC, id ASC` |
| GET | `/api/patients/{id}/symptoms/trends` | 200, exactly 30 UTC days, `null` for empty days |
| GET | `/api/patients/{id}/symptoms/export` | 200 CSV attachment (patient_id, description, severity, timestamp_utc) |
| GET | `/api/patients/{id}/symptoms/export.xlsx` | 200 Excel attachment, same columns as the CSV |
| GET | `/health` | `{"status":"ok"}` |

```bash
curl -X POST http://127.0.0.1:8000/api/patients/PAT001/symptoms -H "Content-Type: application/json" -d '{"description":"Mild headache","severity":4}'
# 201 {"message":"Symptom logged successfully","data":{"id":1,"patient_id":"PAT001","description":"Mild headache","severity":4,"created_at":"2026-12-05T13:42:00.123456Z"}}
# 422 {"message":"Validation failed","errors":[{"field":"severity","message":"Input should be a valid integer"}]}
```
Patient IDs match `^[A-Za-z0-9_-]{1,32}$`. Trend window: `[00:00Z of today−29, 00:00Z tomorrow)`.

## Tests
```powershell
python -m pytest -v
ruff check .
ruff format --check .
```

Browser tests (Playwright) live in `e2e/`. They start their own server with a temporary database and are **not** run in CI:
```powershell
pip install -r requirements-e2e.txt
python -m playwright install chromium
python -m pytest e2e -v
```
Manual frontend checklist: [docs/testing.md](docs/testing.md).

## Key decisions (why)
- **FastAPI**: typed validation, OpenAPI docs and static serving with little code; no ORM or heavy framework needed.
- **SQLite**: zero setup, durable, right-sized for an assessment. For PostgreSQL: swap the connection factory, `?`→`%s`, `AUTOINCREMENT`→identity columns, TEXT timestamps→`timestamptz`; only the repository/database modules change.
- **Modular monolith, service/repository split**: thin routes, testable analytics, SQL in one place.
- **Strict Pydantic**: `StrictInt` rejects `"5"`, `5.0`, `true`; `extra="forbid"` keeps the contract tight.
- **Server-generated UTC timestamps**: clients can't forge them; fixed-width ISO strings sort and compare correctly as text.
- **Composite index** `(patient_id, created_at, id)` serves the history sort and date-range scans.
- **Parameterized SQL** everywhere, plus DB CHECK constraints as a second defence.
- **Aggregation**: `AVG/COUNT/GROUP BY` in SQL; 30-day gap filling in the service.
- **`null` for empty days**: 0 is outside the 1–10 scale and would imply a reading; Chart.js `spanGaps:false` draws a gap.
- **Isolated tests**: temp database and fake clock per test; no sleeps.
- **Connection per request**: no sharing across threads; always closed in `finally`.
- **Optional limit/offset paging**: the history endpoint still returns every row when no parameters are given, so the original contract holds. `X-Total-Count` lets the UI show "Page X of Y" without changing the array response. The UI opens on the last page so the newest entries are visible.
- **Local-time toggle only affects the table**: the server groups chart days by UTC date, so the chart and summary stay UTC and are labelled that way. Converting them would mean re-bucketing days by the viewer's timezone.

## Security and privacy
Parameterized SQL, strict validation, DB constraints, `textContent` rendering, 4 KB body cap (Content-Length based; chunked bodies are not capped here), generic 500s, no descriptions in logs or error bodies, DB outside the static dir and git-ignored, same-origin only. **Filtering by patient ID is not authorization**: anyone who knows an ID can read that history. A real system needs authentication, object-level authorization, encryption, auditing and healthcare-privacy compliance. Local demo only.

## Known limitations
No authentication; body cap relies on Content-Length; the CSV has no UTF-8 BOM, so Excel may mis-display non-ASCII characters when opening it (the .xlsx export avoids this); the chart and summary cards are UTC-only even when the table is switched to local time; the history total and page are fetched in two queries, so a row added between them could shift a page slightly; Playwright tests are not part of CI; `/docs` needs internet for its assets.

## Future improvements
Auth and per-patient authorization, Alembic + PostgreSQL.

## AI usage disclosure
- **Claude** was used for project planning and implementation assistance throughout. It generated the initial backend modules, SQL schema, frontend, tests, seed script, CI workflow and documentation. In later steps it also provided the CSV and Excel export, history pagination, the local-time toggle for the history table, the Playwright browser tests, the fix for a Ruff import-order failure, and troubleshooting help. Claude ran Ruff and the Pytest/Playwright suites in its own sandbox while generating these. Those runs are not a substitute for my own.
- **ChatGPT** was used for architecture review, improved planning and preparation of the implementation requirements. It did not write code that is in this repository.
- **What I did myself:**
  - I made the Excel export, the pagination changes and the time-toggle changes (repository, service, routes, `app.js`, `index.html`, `styles.css`). I added `openpyxl` to `requirements.txt`.
  - I debugged problems that came up. The first Excel download button saved an HTML page, so I replaced the link with a button and a click handler. The history table showed all 25 records instead of 10 per page, which showed the backend pagination edits were missing, so I added them. GitHub Actions failed on Ruff import ordering, which I fixed.
  - I ran Ruff, the Pytest suite and the Playwright tests locally. My first Playwright run failed because `pytest-playwright` was not installed, so I installed it. Before those fixes, CI had failed on the Ruff import-order check.
  - I ran the dashboard in a browser with the seeded demo data. I checked the history table and pagination, and used the browser developer tools while debugging the Excel button. I confirmed that gaps in the `#` column are the other demo patient's record IDs.



