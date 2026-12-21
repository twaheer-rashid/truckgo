import pytest
from fastapi.testclient import TestClient

from truckgo.app import create_app

LOAD = {
    "shipper": "Acme Foods",
    "origin": "Chicago, IL",
    "destination": "Atlanta, GA",
    "equipment": "reefer",
    "weight_lbs": 40000,
    "pickup_date": "2027-01-15",
    "offered_rate": 2100,
}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "test.db")))


def test_post_and_get_load(client):
    res = client.post("/api/loads", json=LOAD)
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "posted"
    assert body["miles"] > 0
    assert body["verdict"] in {"below_market", "fair", "above_market"}
    assert client.get(f"/api/loads/{body['id']}").json()["shipper"] == "Acme Foods"


def test_rejects_overweight_and_unknown_city(client):
    assert client.post("/api/loads", json={**LOAD, "weight_lbs": 60000}).status_code == 422
    assert client.post("/api/loads", json={**LOAD, "origin": "Atlantis"}).status_code == 422
    assert client.post("/api/loads", json={**LOAD, "destination": "Chicago, IL"}).status_code == 400


def test_search_filters(client):
    client.post("/api/loads", json=LOAD)
    client.post("/api/loads", json={**LOAD, "equipment": "flatbed", "origin": "Dallas, TX"})
    assert len(client.get("/api/loads").json()) == 2
    assert len(client.get("/api/loads", params={"equipment": "flatbed"}).json()) == 1
    assert len(client.get("/api/loads", params={"origin": "Chicago, IL"}).json()) == 1


def test_sort_by_rate_per_mile(client):
    client.post("/api/loads", json={**LOAD, "offered_rate": 1000})
    client.post("/api/loads", json={**LOAD, "offered_rate": 3000})
    loads = client.get("/api/loads", params={"sort": "rate_per_mile"}).json()
    assert loads[0]["offered_rate"] == 3000


def test_booking_flow(client):
    load_id = client.post("/api/loads", json=LOAD).json()["id"]
    booked = client.patch(f"/api/loads/{load_id}/status", json={"status": "booked", "carrier": "Fast Freight LLC"})
    assert booked.json()["carrier"] == "Fast Freight LLC"
    # Booked loads drop off the public board
    assert client.get("/api/loads").json() == []
    assert client.patch(f"/api/loads/{load_id}/status", json={"status": "in_transit"}).status_code == 200
    assert client.patch(f"/api/loads/{load_id}/status", json={"status": "delivered"}).status_code == 200


def test_invalid_transitions(client):
    load_id = client.post("/api/loads", json=LOAD).json()["id"]
    assert client.patch(f"/api/loads/{load_id}/status", json={"status": "delivered"}).status_code == 409
    assert client.patch(f"/api/loads/{load_id}/status", json={"status": "booked"}).status_code == 400
    client.patch(f"/api/loads/{load_id}/status", json={"status": "booked", "carrier": "A"})
    # A second carrier can't book a load that's already booked
    again = client.patch(f"/api/loads/{load_id}/status", json={"status": "booked", "carrier": "B"})
    assert again.status_code == 409


def test_estimate_endpoint(client):
    res = client.get("/api/estimate", params={"origin": "Chicago, IL", "destination": "Dallas, TX", "equipment": "flatbed"})
    assert res.status_code == 200
    assert res.json()["total"] > 0


def test_stats(client):
    client.post("/api/loads", json=LOAD)
    client.post("/api/loads", json=LOAD)
    stats = client.get("/api/stats").json()
    assert stats["top_lanes"][0]["loads"] == 2
    assert stats["by_status"]["posted"] == 2
