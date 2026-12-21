import pytest

from truckgo.rates import estimate_rate, haversine_miles, rate_verdict, road_miles


def test_haversine_known_distance():
    # New York to Los Angeles is about 2,450 miles in a straight line
    d = haversine_miles((40.713, -74.006), (34.052, -118.244))
    assert 2400 < d < 2500


def test_road_miles_are_longer_than_straight_line():
    assert road_miles("Chicago, IL", "Dallas, TX") > 800


def test_reefer_costs_more_than_dry_van():
    van = estimate_rate("Chicago, IL", "Atlanta, GA", "dry_van", 3.75)
    reefer = estimate_rate("Chicago, IL", "Atlanta, GA", "reefer", 3.75)
    assert reefer.total > van.total


def test_higher_diesel_raises_fuel_surcharge():
    cheap = estimate_rate("Houston, TX", "Denver, CO", "dry_van", 3.00)
    pricey = estimate_rate("Houston, TX", "Denver, CO", "dry_van", 4.50)
    assert pricey.fuel_surcharge > cheap.fuel_surcharge


def test_short_haul_has_higher_rate_per_mile():
    short = estimate_rate("Philadelphia, PA", "New York, NY", "dry_van", 3.75)
    long = estimate_rate("Philadelphia, PA", "Chicago, IL", "dry_van", 3.75)
    assert short.per_mile > long.per_mile


def test_minimum_charge_applies():
    est = estimate_rate("Newark, NJ", "New York, NY", "dry_van", 3.75)
    assert est.total == 350.0


def test_verdict():
    est = estimate_rate("Chicago, IL", "Atlanta, GA", "dry_van", 3.75)
    assert rate_verdict(est.total * 0.7, est) == "below_market"
    assert rate_verdict(est.total, est) == "fair"
    assert rate_verdict(est.total * 1.3, est) == "above_market"


def test_unknown_equipment():
    with pytest.raises(ValueError):
        estimate_rate("Chicago, IL", "Atlanta, GA", "spaceship", 3.75)
