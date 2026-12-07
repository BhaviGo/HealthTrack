"""Validation, security and error-handling tests."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.database import get_connection

URL = "/api/patients/PAT001/symptoms"
GOOD = {"description": "headache", "severity": 4}


def count_rows(app) -> int:
    with get_connection(app.state.db_path) as conn:
        return conn.execute("SELECT COUNT(*) FROM symptom_logs").fetchone()[0]


BAD_PAYLOADS = [
    {"description": "x", "severity": 0},
    {"description": "x", "severity": 11},
    {"description": "x", "severity": 4.5},
    {"description": "x", "severity": 4.0},
    {"description": "x", "severity": True},
    {"description": "x", "severity": "5"},
    {"description": "x", "severity": "high"},
    {"description": "x", "severity": None},
    {"description": "", "severity": 4},
    {"description": "   \t ", "severity": 4},
    {"description": "a" * 501, "severity": 4},
    {"description": None, "severity": 4},
    {"description": 123, "severity": 4},
    {"severity": 4},
    {"description": "x"},
    {},
    {**GOOD, "extra": "nope"},
    [],
    "text",
]


@pytest.mark.parametrize("payload", BAD_PAYLOADS)
def test_invalid_payload_rejected_without_insert(client, app, payload):
    response = client.post(URL, json=payload)
    assert response.status_code == 422
    assert response.json()["message"] == "Validation failed"
    assert count_rows(app) == 0


def test_description_length_boundary(client):
    assert client.post(URL, json={"description": "a" * 500, "severity": 3}).status_code == 201
    assert (
        client.post(URL, json={"description": " " + "a" * 500 + " ", "severity": 3}).status_code
        == 201
    )


@pytest.mark.parametrize("patient", ["bad.id", "has space", "x" * 33, "a;b", "%3Cscript%3E"])
def test_invalid_patient_id_rejected(client, patient):
    assert client.post(f"/api/patients/{patient}/symptoms", json=GOOD).status_code == 422
    assert client.get(f"/api/patients/{patient}/symptoms").status_code == 422


def test_malformed_json_handled(client, app):
    response = client.post(URL, content="{not json", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert count_rows(app) == 0


def test_oversized_body_rejected(client):
    response = client.post(URL, json={"description": "a" * 6000, "severity": 3})
    assert response.status_code == 413


def test_errors_do_not_echo_submitted_values(client):
    secret = "SECRET-SYMPTOM-TEXT"
    response = client.post(URL, json={"description": secret, "severity": "high"})
    assert secret not in response.text and "high" not in response.text.replace("string", "")


def test_unexpected_error_returns_generic_500(app, monkeypatch):
    from app.services import symptom_service

    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail /var/db/path")

    monkeypatch.setattr(symptom_service, "create_symptom", boom)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.post(URL, json=GOOD)
    assert response.status_code == 500
    assert response.json()["message"] == "Internal server error."
    assert "secret" not in response.text


@pytest.mark.parametrize("severity", [0, 11, 5.5, "abc"])
def test_database_rejects_invalid_severity(app, client, severity):
    with pytest.raises(sqlite3.IntegrityError), get_connection(app.state.db_path) as conn:
        conn.execute(
            "INSERT INTO symptom_logs (patient_id, description, severity, created_at) "
            "VALUES ('PAT001', 'x', ?, '2026-01-01T00:00:00.000000Z')",
            (severity,),
        )


def test_database_rejects_blank_description(app, client):
    with pytest.raises(sqlite3.IntegrityError), get_connection(app.state.db_path) as conn:
        conn.execute(
            "INSERT INTO symptom_logs (patient_id, description, severity, created_at) "
            "VALUES ('PAT001', '   ', 3, '2026-01-01T00:00:00.000000Z')"
        )


def test_sql_injection_text_is_stored_as_data(client, app):
    payload = "x'); DROP TABLE symptom_logs;--"
    assert client.post(URL, json={"description": payload, "severity": 3}).status_code == 201
    rows = client.get(URL).json()
    assert rows[0]["description"] == payload
    assert count_rows(app) == 1


def test_html_like_text_is_returned_as_plain_text(client):
    html = "<img src=x onerror=alert(1)>"
    client.post(URL, json={"description": html, "severity": 3})
    assert client.get(URL).json()[0]["description"] == html
    assert client.get(URL).headers["content-type"].startswith("application/json")
