"""Integration: property tools against the mock provider."""
import pytest

from tests.helpers import call_json, call_text


async def test_search_properties(server):
    data = await call_json(server, "search_properties", location="Smyrna, GA",
                           response_format="json")
    assert data["total"] == 3
    p = data["properties"][0]
    for key in ("id", "address", "price", "price_per_sqft", "beds", "baths"):
        assert key in p


async def test_filter_properties_beds(server):
    data = await call_json(server, "filter_properties", beds_min=4, response_format="json")
    assert all((p["beds"] or 0) >= 4 for p in data["properties"])


async def test_filter_properties_price_sorted(server):
    data = await call_json(server, "filter_properties", sort="price_asc",
                           max_price=450000, response_format="json")
    prices = [p["price"] for p in data["properties"]]
    assert prices == sorted(prices)


async def test_get_property_found_and_missing(server):
    data = await call_json(server, "get_property", property_id="GA1001",
                           response_format="json")
    assert data["id"] == "GA1001"
    err = await call_text(server, "get_property", property_id="ZZZ", response_format="json")
    assert "Error" in err or "not" in err.lower()


async def test_properties_by_area(server):
    data = await call_json(server, "properties_by_area", area="Mableton",
                           response_format="json")
    assert data["total"] == 2


async def test_find_comparables(server):
    data = await call_json(server, "find_comparables", property_id="GA1001",
                           limit=5, response_format="json")
    comps = data["comparables"]
    assert 1 <= len(comps) <= 5
    sims = [c["similarity"] for c in comps]
    assert sims == sorted(sims, reverse=True)
    assert all(c["id"] != "GA1001" for c in comps)


async def test_find_similar_properties(server):
    data = await call_json(server, "find_similar_properties", property_id="GA1001",
                           response_format="json")
    assert "properties" in data
    assert all(p["id"] != "GA1001" for p in data["properties"])


async def test_get_price_history(server):
    data = await call_json(server, "get_price_history", property_id="GA1001",
                           response_format="json")
    assert data["property_id"] == "GA1001"
    assert len(data["history"]) >= 1
    assert data["history"][0]["event"] == "listed"
