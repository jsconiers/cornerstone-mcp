"""Integration: rental tools."""
import pytest

from tests.helpers import call_json, call_text


async def test_search_rentals(server):
    d = await call_json(server, "search_rentals", location="Smyrna, GA", response_format="json")
    assert d["total"] >= 1
    assert all(p["status"] == "for_rent" for p in d["properties"])


async def test_get_rental_found_and_missing(server):
    d = await call_json(server, "get_rental", property_id="GR2002", response_format="json")
    assert d["id"] == "GR2002" and d["status"] == "for_rent"
    err = await call_text(server, "get_rental", property_id="NOPE", response_format="json")
    assert "Error" in err


async def test_rental_market_stats(server):
    d = await call_json(server, "rental_market_stats", area="30080", beds=3)
    assert d["estimated_rent"] > 0 and d["low"] <= d["estimated_rent"] <= d["high"]
