# Architecture and walkthrough notes

## File responsibilities
- `app/main.py`: `create_app(db_path, clock)` factory; lifespan runs `init_db`; body-size middleware; 422/500 handlers; `/health`, `/`, static mount.
- `app/config.py`: paths, body limit, `HEALTHTRACK_DB_PATH`.
- `app/database.py`: `get_connection` (commit/rollback/close) and idempotent `init_db` from `sql/schema.sql`.
- `app/schemas.py`: request/response models, strict severity, trimmed description, patient-ID pattern.
- `app/routes/symptoms.py`: three endpoints, no business logic.
- `app/services/symptom_service.py`: timestamp formatting, history, 30-day trend calculation.
- `app/repositories/symptom_repository.py`: parameterized SQL returning dicts.
- `app/static/`: dashboard (`index.html`, `styles.css`, `app.js`) and bundled Chart.js in `vendor/`.
- `scripts/seed_data.py`: synthetic data. `tests/`: Pytest suite.

## Submission flow
Form submit, `app.js` checks locally, `fetch` POST, FastAPI route, Pydantic validates body and patient ID (422 envelope on failure), route opens a connection and calls `symptom_service.create_symptom` with the app clock, service formats the UTC timestamp, repository INSERTs with bound parameters and re-SELECTs the row, commit, 201 `{message, data}`. Then `app.js` clears the form, shows success and runs `refresh()` (history and trends in parallel).

## Validation, connections, repository
Validation is declarative in `schemas.py`; the DB repeats the key rules as CHECK constraints. Each request gets its own connection via `get_connection`. The repository exposes `insert_symptom`, `list_symptoms`, `daily_aggregates`, `period_summary`.

## Analytics
The service computes today (UTC), `first_day = today - 29`, the start/end strings, asks SQL for per-day AVG/COUNT and window totals, then builds exactly 30 entries. Averages are rounded to 2 decimals.

## Frontend behaviour
`api()` normalises failures into `network | validation | server | invalid`. History and trends load with `Promise.allSettled` so one failure doesn't hide the other; Retry re-runs `refresh()`. On POST failure the form keeps its values. The Chart.js instance is created once and updated afterwards; null values with `spanGaps:false` draw gaps; tooltips read the count from the stored trend payload.

## Testing approach
Fixtures create a temp DB and a `FakeClock`; tests use the real HTTP layer through `TestClient` and insert exact timestamps through the repository for boundary cases.

## CSV export
`GET .../export` reuses `get_history`; `build_csv` (service) writes rows with `csv.writer` and `neutralize_formula` prefixes `'` to text starting with `= + - @ tab CR`. The route returns it with `Content-Disposition: attachment`. The page's Download link just points at that URL.

## Trade-offs
Simplicity over scale (SQLite, no pagination, no auth); strictness over leniency (no type coercion); synchronous routes run in FastAPI's threadpool, fine for sqlite3.

## Technical interview questions
**Q1. Why FastAPI?**  
Typed validation, automatic OpenAPI docs and static serving with minimal code; no need for Django's ORM or admin.

**Q2. Why SQLite, and how would you move to PostgreSQL?**  
Zero setup and durable for a local demo. For PostgreSQL swap the connection factory, `?` to `%s`, AUTOINCREMENT to identity columns, TEXT timestamps to timestamptz. Only database.py and the repository change.

**Q3. Why split service and repository?**  
The repository holds SQL only; the service holds rules (timestamps, 30-day padding). Trends are testable with a fake clock and no HTTP.

**Q4. How is severity validated?**  
Pydantic `StrictInt` with ge=1, le=10 rejects strings, floats and booleans. The DB repeats it: `typeof(severity)='integer'` and a range CHECK.

**Q5. Why extra='forbid'?**  
Unknown fields, such as a client-supplied `created_at`, get a 422 instead of being silently ignored.

**Q6. Why server-generated timestamps?**  
Clients can't forge or skew them; one clock and one timezone (UTC).

**Q7. Why a fixed-width ISO string?**  
Text order equals chronological order, `substr(created_at,1,10)` is the UTC date, and range filters are plain string comparisons that can use the index.

**Q8. What does the composite index do?**  
`(patient_id, created_at, id)` lets the history query filter and sort from the index and supports the date-range aggregation.

**Q9. How do you prevent SQL injection?**  
Every user value is a bound `?` parameter. A test stores `x'); DROP TABLE...` as ordinary data.

**Q10. How are connections managed?**  
`get_connection`: one connection per request, commit on success, rollback on exception, close in `finally`. No shared global connection.

**Q11. How are trends computed?**  
SQL `GROUP BY substr(created_at,1,10)` gives AVG/COUNT inside `[start,end)`; the service iterates 30 dates and fills gaps with null and 0.

**Q12. Why compute the overall average from records?**  
Averaging daily averages over-weights quiet days. A test shows 5.25 (records) versus 5.17 (mean of daily means).

**Q13. Why null, not zero, for empty days?**  
0 is outside the 1-10 scale and implies a reading; null means no observation and produces a chart gap.

**Q14. What are the window boundaries?**  
Start inclusive at 00:00Z of today minus 29 days; end exclusive at 00:00Z tomorrow. Tests cover 23:59:59.999999 before, midnight start and midnight end.

**Q15. How does the frontend prevent double submits?**  
A `state.submitting` flag returns early and the button is disabled during the request.

**Q16. Why separate submit and refresh errors?**  
If the POST succeeded but the follow-up GET failed, reporting failure would invite a duplicate. They are separate steps with distinct messages.

**Q17. Why no automatic POST retry?**  
A timed-out POST may have succeeded; retrying could duplicate data. The user retries explicitly.

**Q18. How is XSS prevented?**  
User text is written with `textContent`; no `innerHTML` with user data.

**Q19. What do 422 responses contain?**  
`{message, errors:[{field,message}]}`; submitted values are never echoed.

**Q20. How are 500s handled?**  
A catch-all handler logs only the exception type and path and returns a generic message.

**Q21. How do tests isolate state?**  
A `tmp_path` database and a `FakeClock` per test via `create_app(db_path, clock)`; no sleeps.

**Q22. Why an application factory?**  
Tests inject a database path and clock; `app = create_app()` serves normal runs.

**Q23. Is filtering by patient ID secure?**  
No. It is not authorization. Production needs authentication and object-level checks.

**Q24. What are the known weaknesses?**  
No auth, no pagination, Content-Length-only body cap, no browser automation tests.

**Q25. How would you add CSV export?**  
A streaming endpoint using `csv.writer`, prefixing cells that start with `=`, `+`, `-` or `@` with a quote to block formula injection.

## 7-8 minute demo outline
1. 0:00-0:45 Problem, scope, demo-data disclaimer.
2. 0:45-2:30 Live demo: add a symptom, watch table, cards and chart update, hover tooltip, gaps.
3. 2:30-3:30 Errors: invalid input, stop server for a network error with form preserved, double-click.
4. 3:30-5:00 Core code walkthrough (about 1.5 min): `schemas.py` strict validation, `get_trends`, `daily_aggregates` SQL.
5. 5:00-6:15 Run `python -m pytest -v`; show the boundary test and the 5.25 vs 5.17 test.
6. 6:15-7:15 Security limits (patient-ID filtering is not authorization) and the PostgreSQL path.
7. 7:15-8:00 AI usage disclosure and future work.

## Suggested commit plan
chore: initialize HealthTrack project; feat: implement SQLite schema and database configuration; feat: add strict symptom validation models; feat: implement symptom submission endpoint; feat: implement chronological symptom retrieval; test: cover database persistence and API validation; feat: build responsive patient dashboard; feat: add frontend loading and error handling; feat: implement 30-day severity analytics; test: verify analytics and date boundaries; feat: add synthetic demonstration data; ci: configure automated quality checks; docs: add setup guide and AI usage disclosure. Commit genuinely as you review; no history is pre-made.
