"""Application configuration, read from environment variables with safe defaults."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = BASE_DIR / "sql" / "schema.sql"
STATIC_DIR = BASE_DIR / "app" / "static"

# Request bodies larger than this are rejected (a symptom payload is well under 1 KB).
MAX_BODY_BYTES = 4096


def get_db_path() -> Path:
    """Return the SQLite file path (override with HEALTHTRACK_DB_PATH)."""
    return Path(os.environ.get("HEALTHTRACK_DB_PATH", BASE_DIR / "data" / "healthtrack.db"))
