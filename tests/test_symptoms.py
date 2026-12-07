"""Submission, persistence, ordering and patient isolation."""

import re

from fastapi.testclient import TestClient

from app.main import create_app

URL = "/api/patients/{}/symptoms"


def post(client, patient="PAT001", description="Mild headache", severity=4):
    return client.post(URL.format(patient), json={"description": description, "severity": severity})


def test_valid_submission_returns_201_with_record(client):
    response = post(client)
    body = response.json()
    assert response.status_code == 201
    assert body["message"] == "Symptom logged successfully"
    assert body["data"]["id"] == 1
    assert body["data"]["patient_id"] == "PAT001"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z", body["data"]["created_at"])


def test_boundary_severities_accepted(client):
    assert post(client, severity=1).status_code == 201
    assert post(client, severity=10).status_code == 201


def test_description_is_trimmed(client):
    assert (
        post(client, description="  sore throat  ").json()["data"]["description"] == "sore throat"
    )


def test_five_records_distinct_timestamps_and_ascending_order(client, clock):
    for i in range(5):
        post(client, description=f"entry {i}", severity=i + 1)
        clock.tick()
    rows = client.get(URL.format("PAT001")).json()
    assert [r["description"] for r in rows] == [f"entry {i}" for i in range(5)]
    stamps = [r["created_at"] for r in rows]
    assert len(set(stamps)) == 5
    assert stamps == sorted(stamps)


def test_identical_timestamps_ordered_by_id(client):
    for text in ("first", "second", "third"):  # clock never ticks -> identical timestamps
        post(client, description=text)
    rows = client.get(URL.format("PAT001")).json()
    assert len({r["created_at"] for r in rows}) == 1
    assert [r["id"] for r in rows] == sorted(r["id"] for r in rows)
    assert [r["description"] for r in rows] == ["first", "second", "third"]


def test_patient_filtering(client):
    post(client, "PAT001", "mine")
    post(client, "PAT002", "theirs")
    assert [r["description"] for r in client.get(URL.format("PAT001")).json()] == ["mine"]
    assert [r["description"] for r in client.get(URL.format("PAT002")).json()] == ["theirs"]


def test_empty_history_returns_empty_list(client):
    response = client.get(URL.format("NOBODY"))
    assert response.status_code == 200
    assert response.json() == []


def test_data_persists_after_reopening_database(app, db_path, clock):
    with TestClient(app) as first:
        post(first, description="persisted")
    with TestClient(create_app(db_path=db_path, clock=clock)) as second:  # "restart"
        rows = second.get(URL.format("PAT001")).json()
    assert [r["description"] for r in rows] == ["persisted"]


def test_health_endpoint(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_index_served(client):
    assert "HealthTrack" in client.get("/").text
