"""Integration: radius search, multi-listing maps, drive time."""
import pytest

from tests.helpers import call_json


async def test_search_by_radius_respects_distance(server):
    d = await call_json(server, "search_by_radius", center="Smyrna, GA",
                        radius_miles=12, response_format="json")
    assert d["center"]["query"] == "Smyrna, GA"
    assert d["count"] >= 1
    assert all(p["distance_mi"] <= 12 for p in d["properties"])
    # nearest-first
    dists = [p["distance_mi"] for p in d["properties"]]
    assert dists == sorted(dists)


async def test_search_by_radius_small_radius_filters(server):
    wide = await call_json(server, "search_by_radius", center="Smyrna, GA",
                           radius_miles=12, response_format="json")
    narrow = await call_json(server, "search_by_radius", center="Smyrna, GA",
                             radius_miles=2, response_format="json")
    assert narrow["count"] <= wide["count"]


async def test_map_for_listings_geojson_and_pins(server):
    d = await call_json(server, "map_for_listings", location="Smyrna, GA")
    assert d["count"] >= 1
    assert d["geojson"]["type"] == "FeatureCollection"
    assert len(d["geojson"]["features"]) == d["count"]
    assert len(d["pins"]) == d["count"]
    assert d["static_map"] is None  # no GOOGLE_MAPS_API_KEY in mock mode
    for k in ("min_lat", "min_lng", "max_lat", "max_lng"):
        assert k in d["bbox"]


async def test_drive_time_proxy(server):
    d = await call_json(server, "drive_time", origin="Smyrna, GA",
                        destination="Cumberland, GA")
    assert d["method"] == "straight_line_proxy"
    assert isinstance(d["duration_min"], (int, float)) and d["duration_min"] > 0
    assert d["directions_url"].startswith("https://www.google.com/maps")
