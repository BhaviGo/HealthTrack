"""CSV export: content, escaping, formula-injection mitigation, isolation."""

import csv
import io

import pytest

from app.services.symptom_service import neutralize_formula

URL = "/api/patients/{}/symptoms/export"


def parse(response):
    return list(csv.reader(io.StringIO(response.text)))


def test_export_headers_and_rows(client, insert_raw):
    insert_raw("PAT001", 4, "2026-12-01T10:00:00.000000Z", "headache")
    insert_raw("PAT001", 7, "2026-12-02T10:00:00.000000Z", "fatigue")
    response = client.get(URL.format("PAT001"))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "healthtrack_PAT001.csv" in response.headers["content-disposition"]
    assert parse(response) == [
        ["patient_id", "description", "severity", "timestamp_utc"],
        ["PAT001", "headache", "4", "2026-12-01T10:00:00.000000Z"],
        ["PAT001", "fatigue", "7", "2026-12-02T10:00:00.000000Z"],
    ]


def test_export_empty_patient_has_only_header(client):
    assert parse(client.get(URL.format("NOBODY"))) == [
        ["patient_id", "description", "severity", "timestamp_utc"]
    ]


def test_export_excludes_other_patients(client, insert_raw):
    insert_raw("PAT002", 5, "2026-12-01T10:00:00.000000Z", "theirs")
    assert len(parse(client.get(URL.format("PAT001")))) == 1


def test_export_escapes_commas_quotes_newlines(client, insert_raw):
    tricky = 'a, "b"\nsecond line'
    insert_raw("PAT001", 3, "2026-12-01T10:00:00.000000Z", tricky)
    assert parse(client.get(URL.format("PAT001")))[1][1] == tricky


@pytest.mark.parametrize("text", ["=1+1", "+cmd", "-2+3", "@SUM(A1)", "\tx", "\rx"])
def test_formula_prefixes_neutralized(client, insert_raw, text):
    insert_raw("PAT001", 3, "2026-12-01T10:00:00.000000Z", text)
    cell = parse(client.get(URL.format("PAT001")))[1][1]
    assert cell == "'" + text


def test_safe_text_unchanged():
    assert neutralize_formula("headache = bad") == "headache = bad"


def test_export_invalid_patient_rejected(client):
    assert client.get("/api/patients/bad.id/symptoms/export").status_code == 422
