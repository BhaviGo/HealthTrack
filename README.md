# HealthTrack

A demonstration symptom tracker: patients log symptoms with a 1–10 severity, review a chronological history and see a 30-day trend chart. **Fictional data only. Not medical advice, not HIPAA-compliant, not production-ready.**

## Problem statement
Patients forget details between appointments. HealthTrack gives them a simple, timestamped record and a trend view they can discuss with a provider.

## Features
- Strict-validated REST API (create, history, 30-day trends) on FastAPI + SQLite
- Responsive vanilla-JS dashboard: summary cards, form with live counter, Chart.js line chart with gaps for missing days, history table
- Separate handling of submit vs refresh failures, duplicate-click protection, retry control
- CSV export of a patient's history (formula-injection safe)
- Seed script with synthetic data, Pytest tests, Ruff, GitHub Actions workflow

## Stack
Python 3.12, FastAPI, Uvicorn, Pydantic v2, `sqlite3`; HTML/CSS/vanilla JS, Chart.js 4.4.7 (bundled, MIT licence in `app/static/vendor/`); Pytest + TestClient + HTTPX; Ruff.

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
`app/` (main, config, database, schemas, routes/, services/, repositories/, static/) · `sql/` · `scripts/seed_data.py` · `tests/` · `docs/` · `.github/workflows/ci.yml`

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

## Security and privacy
Parameterized SQL, strict validation, DB constraints, `textContent` rendering, 4 KB body cap (Content-Length based; chunked bodies are not capped here), generic 500s, no descriptions in logs or error bodies, DB outside the static dir and git-ignored, same-origin only. **Filtering by patient ID is not authorization**: anyone who knows an ID can read that history. A real system needs authentication, object-level authorization, encryption, auditing and healthcare-privacy compliance. Local demo only.

## Known limitations
No authentication; no pagination; body cap relies on Content-Length; CSV has no UTF-8 BOM, so Excel may mis-display non-ASCII characters unless imported as UTF-8; no automated browser tests; UTC-only display; `/docs` needs internet for its assets.

## Future improvements
Auth and per-patient authorization, pagination, Playwright tests, Alembic + PostgreSQL, local-time display toggle.

## AI usage disclosure
- **Claude** was used for initial project planning and implementation assistance. The backend modules, schema, frontend, tests, seed script, CI config and documentation in this repository were generated with Claude's assistance.
- **ChatGPT** was used for architecture review, improved planning and preparation of the implementation requirements.
- Developer section (to be completed by the developer after review; nothing here is asserted on their behalf):
  - Code I reviewed and understood: `[TODO]`
  - Changes I made myself: `[TODO]`
  - Tests I ran locally and results: `[TODO]`
  - Parts I verified in a real browser: `[TODO]`

## Demo video
`[TODO: add link]`
