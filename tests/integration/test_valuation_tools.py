"""Integration: valuation tools."""
import pytest

from tests.helpers import call_json


async def test_estimate_property_value(server):
    d = await call_json(server, "estimate_property_value",
                        address="1423 Spring Rd SE, Smyrna, GA 30080", response_format="json")
    assert d["kind"] == "sale" and d["low"] < d["value"] < d["high"]


async def test_estimate_rent_value(server):
    d = await call_json(server, "estimate_rent_value",
                        address="880 Church St, Smyrna, GA", response_format="json")
    assert d["kind"] == "rent" and d["low"] < d["value"] < d["high"]


async def test_get_value_range(server):
    d = await call_json(server, "get_value_range",
                        address="1423 Spring Rd SE, Smyrna, GA 30080")
    assert d["low"] <= d["expected"] <= d["high"]
    assert d["spread_pct"] is not None


async def test_compare_to_market(server):
    d = await call_json(server, "compare_to_market",
                        address="1423 Spring Rd SE, Smyrna, GA 30080", area="30080",
                        response_format="json")
    assert "estimated_value" in d and "median_sale_price" in d and "delta_pct" in d
