"""SQLite storage for loads. Plain sqlite3 so every query is visible."""
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS loads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shipper TEXT NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    equipment TEXT NOT NULL CHECK (equipment IN ('dry_van', 'reefer', 'flatbed')),
    weight_lbs INTEGER NOT NULL CHECK (weight_lbs > 0 AND weight_lbs <= 48000),
    pickup_date TEXT NOT NULL,
    offered_rate REAL NOT NULL CHECK (offered_rate > 0),
    miles REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'posted'
        CHECK (status IN ('posted', 'booked', 'in_transit', 'delivered', 'cancelled')),
    carrier TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_loads_search ON loads (status, origin, equipment, pickup_date);
"""


class Database:
    def __init__(self, path: str):
        self.path = path
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
