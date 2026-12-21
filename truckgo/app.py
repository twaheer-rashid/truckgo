"""TruckGo: a freight load board with a rate estimator."""
import os
from datetime import date
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .cities import CITIES
from .db import Database
from .rates import estimate_rate, rate_verdict, road_miles

Equipment = Literal["dry_van", "reefer", "flatbed"]
STATIC = Path(__file__).parent / "static"

# Allowed status changes. A load can't jump from posted straight to delivered.
TRANSITIONS = {
    "posted": {"booked", "cancelled"},
    "booked": {"in_transit", "posted", "cancelled"},
    "in_transit": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


class LoadIn(BaseModel):
    shipper: str = Field(min_length=1, max_length=100)
    origin: str
    destination: str
    equipment: Equipment
    weight_lbs: int = Field(gt=0, le=48000)
    pickup_date: date
    offered_rate: float = Field(gt=0)

    @field_validator("origin", "destination")
    @classmethod
    def known_city(cls, v):
        if v not in CITIES:
            raise ValueError("Pick a city from /api/cities")
        return v


class StatusChange(BaseModel):
    status: Literal["posted", "booked", "in_transit", "delivered", "cancelled"]
    carrier: Optional[str] = None


def create_app(db_path: str = None) -> FastAPI:
    app = FastAPI(title="TruckGo", description="Freight load board and rate estimator")
    db = Database(db_path or os.environ.get("TRUCKGO_DB", "truckgo.db"))
    diesel_default = float(os.environ.get("DIESEL_PRICE", "3.75"))

    def with_estimate(row):
        load = dict(row)
        est = estimate_rate(load["origin"], load["destination"], load["equipment"], diesel_default)
        load["rate_per_mile"] = round(load["offered_rate"] / load["miles"], 2) if load["miles"] else None
        load["estimated_rate"] = est.total
        load["verdict"] = rate_verdict(load["offered_rate"], est)
        return load

    @app.get("/api/cities")
    def cities():
        return sorted(CITIES)

    @app.get("/api/estimate")
    def estimate(
        origin: str,
        destination: str,
        equipment: Equipment = "dry_van",
        diesel_price: float = Query(default=None, gt=0),
    ):
        if origin not in CITIES or destination not in CITIES:
            raise HTTPException(400, "Unknown city")
        if origin == destination:
            raise HTTPException(400, "Origin and destination must be different")
        est = estimate_rate(origin, destination, equipment, diesel_price or diesel_default)
        return est.__dict__

    @app.post("/api/loads", status_code=201)
    def post_load(load: LoadIn):
        if load.origin == load.destination:
            raise HTTPException(400, "Origin and destination must be different")
        miles = road_miles(load.origin, load.destination)
        with db.connect() as conn:
            cur = conn.execute(
                """INSERT INTO loads (shipper, origin, destination, equipment, weight_lbs,
                   pickup_date, offered_rate, miles) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (load.shipper, load.origin, load.destination, load.equipment, load.weight_lbs,
                 load.pickup_date.isoformat(), load.offered_rate, miles),
            )
            row = conn.execute("SELECT * FROM loads WHERE id = ?", (cur.lastrowid,)).fetchone()
        return with_estimate(row)

    @app.get("/api/loads")
    def search_loads(
        origin: Optional[str] = None,
        destination: Optional[str] = None,
        equipment: Optional[Equipment] = None,
        status: str = "posted",
        pickup_from: Optional[date] = None,
        min_rate_per_mile: Optional[float] = None,
        sort: Literal["pickup", "rate_per_mile", "rate"] = "pickup",
    ):
        # Build the WHERE clause from whichever filters were given; values are always bound
        # as parameters, never pasted into the SQL string.
        clauses, params = ["status = ?"], [status]
        for column, value in (("origin", origin), ("destination", destination), ("equipment", equipment)):
            if value:
                clauses.append(f"{column} = ?")
                params.append(value)
        if pickup_from:
            clauses.append("pickup_date >= ?")
            params.append(pickup_from.isoformat())
        if min_rate_per_mile:
            clauses.append("offered_rate / miles >= ?")
            params.append(min_rate_per_mile)
        order = {
            "pickup": "pickup_date ASC",
            "rate_per_mile": "offered_rate / miles DESC",
            "rate": "offered_rate DESC",
        }[sort]
        sql = f"SELECT * FROM loads WHERE {' AND '.join(clauses)} ORDER BY {order} LIMIT 200"
        with db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [with_estimate(r) for r in rows]

    @app.get("/api/loads/{load_id}")
    def get_load(load_id: int):
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM loads WHERE id = ?", (load_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Load not found")
        return with_estimate(row)

    @app.patch("/api/loads/{load_id}/status")
    def change_status(load_id: int, change: StatusChange):
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM loads WHERE id = ?", (load_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Load not found")
            current = row["status"]
            if change.status not in TRANSITIONS[current]:
                raise HTTPException(409, f"Can't move a load from {current} to {change.status}")
            if change.status == "booked" and not change.carrier:
                raise HTTPException(400, "A carrier name is required to book a load")
            carrier = change.carrier if change.status == "booked" else (None if change.status == "posted" else row["carrier"])
            # Only update if the status is still what we read, so two carriers can't book the same load
            cur = conn.execute(
                "UPDATE loads SET status = ?, carrier = ? WHERE id = ? AND status = ?",
                (change.status, carrier, load_id, current),
            )
            if cur.rowcount == 0:
                raise HTTPException(409, "Load was just updated by someone else; refresh and try again")
            row = conn.execute("SELECT * FROM loads WHERE id = ?", (load_id,)).fetchone()
        return with_estimate(row)

    @app.get("/api/stats")
    def stats():
        with db.connect() as conn:
            lanes = conn.execute(
                """SELECT origin, destination, COUNT(*) AS loads,
                          ROUND(AVG(offered_rate / miles), 2) AS avg_rate_per_mile
                   FROM loads WHERE status != 'cancelled'
                   GROUP BY origin, destination ORDER BY loads DESC LIMIT 10"""
            ).fetchall()
            by_status = conn.execute("SELECT status, COUNT(*) AS n FROM loads GROUP BY status").fetchall()
        return {"top_lanes": [dict(r) for r in lanes], "by_status": {r["status"]: r["n"] for r in by_status}}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    return app


app = create_app()
