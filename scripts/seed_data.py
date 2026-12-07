"""Seed fictional demo data for PAT001 and PAT002 (relative to today, UTC).

Run: python -m scripts.seed_data
Safe to repeat: if either demo patient already has logs the script does nothing, and it
never deletes or modifies existing rows.
"""

import random
from datetime import UTC, datetime, timedelta

from app.config import get_db_path
from app.database import get_connection, init_db
from app.repositories import symptom_repository as repo
from app.services.symptom_service import PERIOD_DAYS, format_timestamp

SYMPTOMS = [
    ("Headache behind the eyes", 3, 6),
    ("Persistent fatigue", 3, 7),
    ("Sore throat when swallowing", 2, 5),
    ("Mild nausea after meals", 2, 6),
    ("Muscle discomfort in lower back", 3, 8),
    ("Trouble falling asleep", 2, 5),
]
PATIENTS = {"PAT001": 0.6, "PAT002": 0.35}  # probability that a day has entries


def build_records(now: datetime, rng: random.Random) -> list[tuple[str, str, int, str]]:
    """Generate (patient, description, severity, timestamp) tuples with unique timestamps."""
    records, used = [], set()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for patient, probability in PATIENTS.items():
        for offset in range(PERIOD_DAYS):
            if rng.random() > probability:
                continue  # leaves some days with no data
            day = midnight - timedelta(days=offset)
            limit = int((now - midnight).total_seconds()) if offset == 0 else 86_400
            if limit < 60:
                continue
            for _ in range(rng.choice([1, 1, 2, 3])):
                moment = day + timedelta(
                    seconds=rng.randrange(limit), microseconds=rng.randrange(10**6)
                )
                stamp = format_timestamp(moment)
                if stamp in used:
                    continue
                used.add(stamp)
                text, low, high = rng.choice(SYMPTOMS)
                records.append((patient, f"[Synthetic] {text}", rng.randint(low, high), stamp))
    return sorted(records, key=lambda r: r[3])


def main() -> None:
    """Insert demo data unless the demo patients already have records."""
    db_path = get_db_path()
    init_db(db_path)
    with get_connection(db_path) as conn:
        for patient in PATIENTS:
            if repo.list_symptoms(conn, patient):
                print(f"{patient} already has data; nothing seeded.")
                return
        records = build_records(datetime.now(UTC), random.Random(42))
        for patient, description, severity, stamp in records:
            repo.insert_symptom(conn, patient, description, severity, stamp)
    print(f"Seeded {len(records)} synthetic records into {db_path.name}.")


if __name__ == "__main__":
    main()
