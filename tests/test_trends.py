"""Analytics tests with hand-calculated expectations. 'Now' is 2026-12-05T13:00Z.

Window: 2026-11-06 (inclusive) to 2026-12-06T00:00Z (exclusive) = 30 UTC days.
"""

URL = "/api/patients/PAT001/symptoms/trends"


def seed(insert_raw):
    insert_raw("PAT001", 10, "2026-11-05T23:59:59.999999Z")  # before window -> excluded
    insert_raw("PAT001", 1, "2026-11-06T00:00:00.000000Z")  # exact start -> included
    insert_raw("PAT001", 4, "2026-11-20T10:00:00.000000Z")
    insert_raw("PAT001", 7, "2026-11-20T15:00:00.000000Z")
    insert_raw("PAT001", 9, "2026-12-05T00:00:00.000000Z")  # midnight belongs to the new day
    insert_raw("PAT001", 2, "2026-12-06T00:00:00.000000Z")  # exact end -> excluded
    insert_raw("PAT002", 10, "2026-11-20T11:00:00.000000Z")  # other patient -> excluded


def by_date(body):
    return {d["date"]: d for d in body["daily_trends"]}


def test_exactly_30_consecutive_dates(client, insert_raw):
    days = client.get(URL).json()["daily_trends"]
    assert len(days) == 30
    assert days[0]["date"] == "2026-11-06" and days[-1]["date"] == "2026-12-05"
    assert len({d["date"] for d in days}) == 30


def test_daily_averages_counts_and_gaps(client, insert_raw):
    seed(insert_raw)
    days = by_date(client.get(URL).json())
    assert days["2026-11-06"] == {"date": "2026-11-06", "average_severity": 1.0, "log_count": 1}
    assert days["2026-11-20"]["average_severity"] == 5.5  # (4 + 7) / 2
    assert days["2026-11-20"]["log_count"] == 2
    assert days["2026-12-05"]["average_severity"] == 9.0
    assert days["2026-11-21"] == {"date": "2026-11-21", "average_severity": None, "log_count": 0}


def test_summary_uses_individual_records_in_window(client, insert_raw):
    seed(insert_raw)
    summary = client.get(URL).json()["summary"]
    # records 1,4,7,9 -> 21/4 = 5.25 (the mean of daily means would be 5.17)
    assert summary == {"total_logs": 4, "average_severity": 5.25, "highest_severity": 9}


def test_boundaries_excluded(client, insert_raw):
    seed(insert_raw)
    body = client.get(URL).json()
    assert "2026-11-05" not in by_date(body) and "2026-12-06" not in by_date(body)
    assert body["summary"]["highest_severity"] == 9  # the excluded 10s never appear


def test_other_patients_excluded(client, insert_raw):
    insert_raw("PAT002", 8, "2026-11-20T11:00:00.000000Z")
    body = client.get(URL).json()
    assert body["summary"]["total_logs"] == 0
    assert all(d["log_count"] == 0 for d in body["daily_trends"])


def test_empty_dataset(client):
    body = client.get(URL).json()
    assert body["summary"] == {"total_logs": 0, "average_severity": None, "highest_severity": None}
    assert body["timezone"] == "UTC" and body["period_days"] == 30
    assert all(d["average_severity"] is None for d in body["daily_trends"])


def test_new_submission_appears_in_todays_bucket(client):
    client.post(URL.replace("/trends", ""), json={"description": "x", "severity": 6})
    today = client.get(URL).json()["daily_trends"][-1]
    assert today == {"date": "2026-12-05", "average_severity": 6.0, "log_count": 1}
