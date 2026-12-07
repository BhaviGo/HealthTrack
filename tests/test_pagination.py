"""Optional limit/offset paging on the history endpoint (no params = all rows)."""

import pytest

URL = "/api/patients/PAT001/symptoms"


@pytest.fixture
def seven(insert_raw):
    for i in range(7):
        insert_raw("PAT001", 3, f"2026-12-01T10:00:0{i}.000000Z", f"entry {i}")
    insert_raw("PAT002", 5, "2026-12-01T10:00:00.000000Z", "other patient")


def test_no_params_returns_everything(client, seven):
    response = client.get(URL)
    assert len(response.json()) == 7
    assert response.headers["X-Total-Count"] == "7"


def test_first_page(client, seven):
    response = client.get(URL, params={"limit": 3, "offset": 0})
    assert [r["description"] for r in response.json()] == ["entry 0", "entry 1", "entry 2"]
    assert response.headers["X-Total-Count"] == "7"


def test_last_partial_page(client, seven):
    response = client.get(URL, params={"limit": 3, "offset": 6})
    assert [r["description"] for r in response.json()] == ["entry 6"]


def test_offset_past_end_is_empty_list(client, seven):
    response = client.get(URL, params={"limit": 3, "offset": 50})
    assert response.status_code == 200 and response.json() == []


def test_total_count_ignores_other_patients(client, seven):
    assert client.get("/api/patients/PAT002/symptoms").headers["X-Total-Count"] == "1"


def test_empty_patient_total_is_zero(client):
    assert client.get("/api/patients/NOBODY/symptoms").headers["X-Total-Count"] == "0"


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"limit": "x"}])
def test_invalid_paging_params_rejected(client, params):
    assert client.get(URL, params=params).status_code == 422
