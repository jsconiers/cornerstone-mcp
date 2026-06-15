"""Integration: geospatial / mapping / commute tools."""
import pytest

from tests.helpers import call_json


async def test_geocode_address(server):
    d = await call_json(server, "geocode_address", address="Cumberland, GA")
    assert d["geocoder"] == "mock"
    assert round(d["lat"]) == 34 and isinstance(d["lng"], float)


async def test_filter_by_commute_respects_budget(server):
    d = await call_json(server, "filter_by_commute", location="Smyrna, GA",
                        commute_to="Cumberland, GA", max_minutes=30, response_format="json")
    assert d["anchor"]["query"] == "Cumberland, GA"
    assert all(p["approx_commute_min"] <= 30 for p in d["properties"])


async def test_map_links_for_property(server):
    d = await call_json(server, "map_links_for_property", property_id="GA1001")
    assert d["google_maps"].startswith("https://www.google.com/maps")
    assert d["openstreetmap"] is not None
    assert d["static_map"] is None  # no API key configured


async def test_directions_to_property(server):
    d = await call_json(server, "directions_to_property", property_id="GA1001",
                        origin="Cumberland, GA", mode="driving")
    assert "directions_url" in d and d["mode"] == "driving"
    assert d["straight_line_mi"] is not None


async def test_area_boundary_box(server):
    d = await call_json(server, "area_boundary_box", center="Smyrna, GA", radius_miles=5)
    b = d["bbox"]
    assert b["min_lat"] < d["lat"] < b["max_lat"]
    assert b["min_lng"] < d["lng"] < b["max_lng"]
