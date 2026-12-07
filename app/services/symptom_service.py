"""Business logic: timestamps, history and the 30-day trend calculation."""

import csv
import io
import sqlite3
from datetime import UTC, datetime, timedelta

from openpyxl import Workbook

from app.repositories import symptom_repository as repo
from app.schemas import SymptomCreate

PERIOD_DAYS = 30
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"  # fixed width, microsecond precision, UTC


def format_timestamp(moment: datetime) -> str:
    """Format an aware datetime as the fixed-width UTC string stored in the database."""
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def create_symptom(
    conn: sqlite3.Connection, patient_id: str, payload: SymptomCreate, now: datetime
) -> dict:
    """Store a symptom with a server-generated timestamp."""
    return repo.insert_symptom(
        conn, patient_id, payload.description, payload.severity, format_timestamp(now)
    )


def get_history(
    conn: sqlite3.Connection, patient_id: str, limit: int | None = None, offset: int = 0
) -> list[dict]:
    """Return the patient's history in ascending order (all rows unless limit is given)."""
    return repo.list_symptoms(conn, patient_id, limit, offset)


def count_history(conn: sqlite3.Connection, patient_id: str) -> int:
    """Return the patient's total number of logs."""
    return repo.count_symptoms(conn, patient_id)


def get_trends(conn: sqlite3.Connection, patient_id: str, now: datetime) -> dict:
    """Build the 30-day trend: SQL aggregates, then the service fills missing dates with null."""
    today = now.astimezone(UTC).date()
    first_day = today - timedelta(days=PERIOD_DAYS - 1)
    start_iso = format_timestamp(datetime.combine(first_day, datetime.min.time(), tzinfo=UTC))
    end_iso = format_timestamp(  # exclusive: midnight after today
        datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    )

    by_day = {r["day"]: r for r in repo.daily_aggregates(conn, patient_id, start_iso, end_iso)}
    daily = []
    for offset in range(PERIOD_DAYS):
        key = (first_day + timedelta(days=offset)).isoformat()
        row = by_day.get(key)
        daily.append(
            {
                "date": key,
                "average_severity": round(row["avg_severity"], 2) if row else None,
                "log_count": row["log_count"] if row else 0,
            }
        )

    totals = repo.period_summary(conn, patient_id, start_iso, end_iso)
    average = totals["avg_severity"]
    return {
        "patient_id": patient_id,
        "period_days": PERIOD_DAYS,
        "timezone": "UTC",
        "summary": {
            "total_logs": totals["total"],
            "average_severity": round(average, 2) if average is not None else None,
            "highest_severity": totals["max_severity"],
        },
        "daily_trends": daily,
    }


CSV_COLUMNS = ["patient_id", "description", "severity", "timestamp_utc"]
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize_formula(value: str) -> str:
    """Prefix a quote to text a spreadsheet could execute as a formula (CSV injection)."""
    return "'" + value if value.startswith(_FORMULA_PREFIXES) else value


def build_csv(rows: list[dict]) -> str:
    """Render history rows as CSV. csv.writer handles commas, quotes and newlines."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        writer.writerow(
            [
                neutralize_formula(row["patient_id"]),
                neutralize_formula(row["description"]),
                row["severity"],
                row["created_at"],
            ]
        )
    return buffer.getvalue()


def build_xlsx(rows: list[dict]) -> bytes:
    """Render history rows as an .xlsx workbook (formula-injection neutralized)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Symptoms"
    ws.append(CSV_COLUMNS)
    for row in rows:
        ws.append(
            [
                neutralize_formula(row["patient_id"]),
                neutralize_formula(row["description"]),
                row["severity"],
                row["created_at"],
            ]
        )
    ws.column_dimensions["B"].width = 60
    ws.column_dimensions["D"].width = 30
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
