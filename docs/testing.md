# Testing

## Automated (`python -m pytest -v`)
- `test_symptoms.py`: 201 response, severity 1 and 10, trimming, five distinct-timestamp records in order, id tie-break, patient isolation, empty history, persistence across an app "restart", `/health`, `/`.
- `test_validation.py`: 19 invalid bodies (0, 11, 4.5, 4.0, true, "5", "high", null severity; empty, whitespace, 501-char, null, non-string description; missing fields; extra field; non-object bodies), 500-char boundary, invalid patient IDs, malformed JSON, 413 oversize, no value echo, generic 500, DB CHECK constraints, SQL-injection text stored as data, HTML-like text returned verbatim.
- `test_trends.py`: hand-calculated window with 11-05T23:59:59.999999Z excluded, 11-06T00:00Z included, 12-06T00:00Z excluded; same-day average 5.5; record-level overall average 5.25 (not 5.17, the mean of daily means); 30 consecutive dates; nulls for gaps; other patients excluded; empty data.

Browser-side rendering of HTML-like text is covered only by the manual checklist (backend tests prove it is returned as plain JSON text; `app.js` uses `textContent`).

## Manual frontend checklist (seed, then `uvicorn app.main:app`)
1. **Success**: enter text, choose severity, Save → "Symptom saved", row appended at the bottom, cards and chart update, textarea clears.
2. **Invalid input**: empty/whitespace → inline error and no request; 501+ chars → red counter and error.
3. **Network failure**: stop the server, submit → "Cannot reach the server"; text and severity preserved; button re-enabled.
4. **Server failure**: temporarily raise in `symptom_service.create_symptom` → generic error, no stack trace, form preserved.
5. **Empty history**: use a patient with no logs (fresh DB, or add an option) → empty-state message, chart overlay, cards show 0 and "–".
6. **Chart refresh**: after saving, today's point updates; days without data show gaps; tooltip shows UTC date, average, count.
7. **History refresh**: newest row last; switching PAT001/PAT002 shows different records.
8. **Refresh failure after a save**: stop the server right after the POST succeeds (or throttle) → message says saved but refresh failed; Retry works; no duplicate POST.
9. **Mobile**: dev tools at 375 px: one column, table scrolls inside its container, no page-level horizontal scroll.
10. **Duplicate clicks**: double-click Save → one row; button disabled with spinner while pending.
11. **HTML-like text**: submit `<img src=x onerror=alert(1)>` → shown literally, no alert.

Record your own results here after running them locally.

## CSV export (manual)
Click "Download CSV" under the history table: a file `healthtrack_<ID>.csv` downloads; open it in Excel/Sheets and confirm it matches the table. Submit `=1+1` as a symptom, re-download, and confirm the cell shows the text `'=1+1` instead of `2`.
