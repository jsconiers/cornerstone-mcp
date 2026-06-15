"""Integration: comparison, new inventory, value ranking."""
import pytest

from tests.helpers import call_json


async def test_compare_listings_highlights(server):
    d = await call_json(server, "compare_listings",
                        property_ids="GA1001, GA1003, GA1006", response_format="json")
    assert d["count"] == 3
    h = d["highlights"]
    for k in ("cheapest", "best_price_per_sqft", "newest", "largest"):
        assert h[k] in {"GA1001", "GA1003", "GA1006"}
    assert d["missing"] == []


async def test_compare_listings_reports_missing(server):
    d = await call_json(server, "compare_listings",
                        property_ids="GA1001, ZZZ", response_format="json")
    assert "ZZZ" in d["missing"]
    assert d["count"] == 1


async def test_new_listings_dom_bound(server):
    d = await call_json(server, "new_listings", area="Smyrna",
                        max_days_on_market=14, response_format="json")
    assert all(p["days_on_market"] <= 14 for p in d["properties"])


async def test_rank_by_value_sorted_desc(server):
    d = await call_json(server, "rank_by_value", area="Smyrna")
    assert d["area_median_ppsf"] is not None
    discounts = [r["discount_vs_area_pct"] for r in d["ranked"]
                 if r["discount_vs_area_pct"] is not None]
    assert discounts == sorted(discounts, reverse=True)
