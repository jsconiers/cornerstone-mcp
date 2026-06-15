"""Integration: market intelligence tools (matches the real tool API)."""
import pytest

from tests.helpers import call_json


async def test_market_overview_single_area(server):
    d = await call_json(server, "market_overview", area="30080", response_format="json")
    assert "30080" in d["area"]
    assert "median_sale_price" in d


async def test_market_overview_all_areas(server):
    d = await call_json(server, "market_overview", response_format="json")
    assert d["count"] >= 1 and isinstance(d["markets"], list)


async def test_area_market_stats(server):
    d = await call_json(server, "area_market_stats", area="30080", response_format="json")
    assert "median_sale_price" in d and "median_dom" in d


async def test_price_trends(server):
    d = await call_json(server, "price_trends", area="30080")
    assert d["median_price"] > 0
    assert d["direction"] in {"appreciating", "cooling", "flat"}


async def test_investment_analysis(server):
    d = await call_json(server, "investment_analysis",
                        address="1423 Spring Rd SE, Smyrna, GA 30080",
                        down_payment_pct=20, interest_rate=7)
    m = d["metrics"]
    assert isinstance(m["cap_rate_pct"], (int, float))
    assert isinstance(m["cash_on_cash_pct"], (int, float))
    assert m["monthly_debt_service"] > 0
    assert d["inputs"]["down_payment_pct"] == 20
    assert "verdict" in d


async def test_compare_areas(server):
    d = await call_json(server, "compare_areas", areas="30080, 30126, 30339",
                        response_format="json")
    assert d["count"] == 3
    assert len(d["markets"]) == 3


async def test_days_on_market_report(server):
    d = await call_json(server, "days_on_market_report", area="30080")
    assert d["market_condition"] in {"seller's market", "buyer's market", "balanced market"}
    assert "median_dom" in d
