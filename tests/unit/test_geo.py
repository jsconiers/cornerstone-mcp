"""Unit tests for the pure geo functions (no network)."""
import math

from geo import (haversine_miles, bounding_box, point_in_radius,
                 straight_line_drive_minutes, google_maps_search_url,
                 google_maps_directions_url, osm_marker_url, static_map_url,
                 Geocoder, filter_listings_by_radius)
from providers.mock import MockProvider


def test_haversine_zero():
    assert haversine_miles(33.88, -84.51, 33.88, -84.51) == 0.0


def test_haversine_one_degree_lng_at_equator():
    d = haversine_miles(0, 0, 0, 1)
    assert 68.0 < d < 70.0  # ~69 miles per degree


def test_haversine_known_pair():
    # Smyrna -> Cumberland is a few miles
    d = haversine_miles(33.8840, -84.5144, 33.8782, -84.4683)
    assert 2.0 < d < 4.0


def test_bounding_box_contains_center():
    lat, lng = 33.88, -84.51
    min_lat, min_lng, max_lat, max_lng = bounding_box(lat, lng, 5)
    assert min_lat < lat < max_lat
    assert min_lng < lng < max_lng
    assert math.isclose(max_lat - lat, 5 / 69.0, rel_tol=0.05)


def test_point_in_radius():
    assert point_in_radius(33.881, -84.511, 33.88, -84.51, 5) is True
    assert point_in_radius(34.5, -84.51, 33.88, -84.51, 5) is False


def test_drive_minutes():
    assert straight_line_drive_minutes(30, 30) == 60.0
    assert straight_line_drive_minutes(15, 30) == 30.0
    assert straight_line_drive_minutes(10, 0) == 20.0  # guards bad mph -> 30


def test_map_url_builders():
    assert "query=" in google_maps_search_url("Smyrna, GA")
    d = google_maps_directions_url("A", "B", "driving")
    assert "origin=A" in d and "destination=B" in d and "travelmode=driving" in d
    assert "mlat=33.88" in osm_marker_url(33.88, -84.51)
    assert static_map_url(33.88, -84.51, api_key=None) is None
    assert "key=XYZ" in static_map_url(33.88, -84.51, api_key="XYZ")


async def test_mock_geocoder_resolves_known_place():
    g = Geocoder("mock")
    pt = await g.geocode("Cumberland, GA")
    assert pt is not None and round(pt.lat) == 34 and pt.display_name


async def test_mock_geocoder_unknown_returns_none():
    g = Geocoder("mock")
    assert await g.geocode("Atlantis, Pangaea") is None


async def test_filter_listings_by_radius():
    prov = MockProvider()
    items, _ = await prov.search_listings(_all_sale())
    g = Geocoder("mock")
    anchor = await g.geocode("Cumberland, GA")
    kept, dropped = filter_listings_by_radius(items, anchor, 6)
    assert all(dist <= 6 for _, dist in kept)
    assert len(kept) + dropped == len(items)


def _all_sale():
    from providers.base import SearchCriteria
    return SearchCriteria(status="for_sale", limit=100)
