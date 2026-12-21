"""Distance and rate estimates.

The numbers here are simple, adjustable assumptions for estimating, not live market data.
"""
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

from .cities import CITIES

EARTH_RADIUS_MILES = 3958.8
# Trucks can't drive in a straight line; road miles run roughly 15-25% longer.
ROAD_CIRCUITY = 1.2

# Base line-haul rate per mile before fuel, by trailer type (assumptions, editable)
BASE_RATE_PER_MILE = {"dry_van": 1.80, "reefer": 2.15, "flatbed": 2.25}
# Fuel surcharge: extra cost per mile for every dollar diesel is above this price
FUEL_BASELINE_PRICE = 1.25
MILES_PER_GALLON = 6.5
MINIMUM_CHARGE = 350.0
# Short hauls cost more per mile (loading time is spread over fewer miles)
SHORT_HAUL_MILES = 250
SHORT_HAUL_MULTIPLIER = 1.35


def haversine_miles(a, b):
    """Great-circle distance between two (lat, lon) points in miles."""
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def road_miles(origin: str, destination: str) -> float:
    if origin not in CITIES or destination not in CITIES:
        raise KeyError("Unknown city")
    return round(haversine_miles(CITIES[origin], CITIES[destination]) * ROAD_CIRCUITY, 1)


@dataclass
class RateEstimate:
    miles: float
    linehaul: float
    fuel_surcharge: float
    total: float
    per_mile: float


def estimate_rate(origin: str, destination: str, equipment: str, diesel_price: float) -> RateEstimate:
    if equipment not in BASE_RATE_PER_MILE:
        raise ValueError(f"Unknown equipment type: {equipment}")
    if diesel_price <= 0:
        raise ValueError("Diesel price must be positive")
    miles = road_miles(origin, destination)
    base = BASE_RATE_PER_MILE[equipment]
    if miles < SHORT_HAUL_MILES:
        base *= SHORT_HAUL_MULTIPLIER
    linehaul = miles * base
    fuel_per_mile = max(0.0, diesel_price - FUEL_BASELINE_PRICE) / MILES_PER_GALLON
    fuel = miles * fuel_per_mile
    total = max(MINIMUM_CHARGE, linehaul + fuel)
    return RateEstimate(
        miles=miles,
        linehaul=round(linehaul, 2),
        fuel_surcharge=round(fuel, 2),
        total=round(total, 2),
        per_mile=round(total / miles, 2) if miles else 0.0,
    )


def rate_verdict(offered: float, estimate: RateEstimate) -> str:
    """Compare an offered rate with the estimate, the way a carrier sales rep would."""
    ratio = offered / estimate.total
    if ratio < 0.85:
        return "below_market"
    if ratio > 1.15:
        return "above_market"
    return "fair"
