"""Fill the database with sample loads so the board isn't empty on first run."""
from fastapi.testclient import TestClient

from truckgo.app import create_app

SAMPLES = [
    ("Garden State Produce", "Newark, NJ", "Chicago, IL", "reefer", 38000, "2027-01-11", 2650),
    ("Lone Star Steel", "Houston, TX", "Atlanta, GA", "flatbed", 44000, "2027-01-12", 2200),
    ("Midwest Paper Co.", "Indianapolis, IN", "Philadelphia, PA", "dry_van", 32000, "2027-01-12", 1150),
    ("Sunshine Citrus", "Orlando, FL", "Baltimore, MD", "reefer", 41000, "2027-01-13", 2900),
    ("Rocky Mountain Supply", "Denver, CO", "Dallas, TX", "dry_van", 28000, "2027-01-14", 2450),
    ("Great Lakes Auto Parts", "Detroit, MI", "Memphis, TN", "dry_van", 36000, "2027-01-15", 1500),
]

if __name__ == "__main__":
    client = TestClient(create_app())
    for shipper, origin, dest, equipment, weight, pickup, rate in SAMPLES:
        client.post("/api/loads", json={
            "shipper": shipper, "origin": origin, "destination": dest, "equipment": equipment,
            "weight_lbs": weight, "pickup_date": pickup, "offered_rate": rate,
        })
    print(f"Added {len(SAMPLES)} sample loads")
