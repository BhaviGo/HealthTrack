"""SQL access for symptom_logs. Every user-controlled value is a bound parameter."""

import sqlite3


def insert_symptom(
    conn: sqlite3.Connection, patient_id: str, description: str, severity: int, created_at: str
) -> dict:
    """Insert one log and return it as a dict."""
    cursor = conn.execute(
        "INSERT INTO symptom_logs (patient_id, description, severity, created_at) "
        "VALUES (?, ?, ?, ?)",
        (patient_id, description, severity, created_at),
    )
    row = conn.execute(
        "SELECT id, patient_id, description, severity, created_at FROM symptom_logs WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return dict(row)


def list_symptoms(
    conn: sqlite3.Connection, patient_id: str, limit: int | None = None, offset: int = 0
) -> list[dict]:
    """Return a patient's logs oldest-first (id breaks ties); optional LIMIT/OFFSET paging."""
    rows = conn.execute(
        "SELECT id, patient_id, description, severity, created_at FROM symptom_logs "
        "WHERE patient_id = ? ORDER BY created_at ASC, id ASC LIMIT ? OFFSET ?",
        (patient_id, -1 if limit is None else limit, offset),  # -1 means "no limit" in SQLite
    ).fetchall()
    return [dict(row) for row in rows]


def count_symptoms(conn: sqlite3.Connection, patient_id: str) -> int:
    """Return how many logs a patient has."""
    row = conn.execute(
        "SELECT COUNT(*) FROM symptom_logs WHERE patient_id = ?", (patient_id,)
    ).fetchone()
    return row[0]


def daily_aggregates(
    conn: sqlite3.Connection, patient_id: str, start_iso: str, end_iso: str
) -> list[dict]:
    """Per-UTC-date average and count for start <= created_at < end.

    Timestamps are fixed-width ISO strings, so substr(...,1,10) is the UTC date
    (no rounding) and string comparison equals chronological comparison.
    """
    rows = conn.execute(
        "SELECT substr(created_at, 1, 10) AS day, AVG(severity) AS avg_severity, "
        "COUNT(*) AS log_count FROM symptom_logs "
        "WHERE patient_id = ? AND created_at >= ? AND created_at < ? "
        "GROUP BY day ORDER BY day",
        (patient_id, start_iso, end_iso),
    ).fetchall()
    return [dict(row) for row in rows]


def period_summary(conn: sqlite3.Connection, patient_id: str, start_iso: str, end_iso: str) -> dict:
    """Total, record-level average and maximum severity for the window."""
    row = conn.execute(
        "SELECT COUNT(*) AS total, AVG(severity) AS avg_severity, MAX(severity) AS max_severity "
        "FROM symptom_logs WHERE patient_id = ? AND created_at >= ? AND created_at < ?",
        (patient_id, start_iso, end_iso),
    ).fetchone()
    return dict(row)
