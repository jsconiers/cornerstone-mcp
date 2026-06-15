"""Integration: agent/broker tools."""
import pytest

from tests.helpers import call_json, call_text


async def test_commission_calculator(server):
    d = await call_json(server, "commission_calculator", sale_price=450000,
                        total_commission_pct=6, listing_side_pct=50, agent_split_pct=70)
    assert d["total_commission"] == 27000
    assert d["agent_net"] == 9450   # 13500 * 0.7


async def test_seller_net_sheet(server):
    d = await call_json(server, "seller_net_sheet", sale_price=450000,
                        loan_payoff=200000, commission_pct=6)
    assert d["estimated_net_proceeds"] == 218050
    assert d["deductions"]["commission"] == 27000


async def test_buyer_cash_to_close(server):
    d = await call_json(server, "buyer_cash_to_close", price=400000,
                        down_payment_pct=20, closing_cost_pct=3)
    assert d["down_payment"] == 80000
    assert d["cash_to_close"] == 92000


async def test_listing_price_recommendation(server):
    d = await call_json(server, "listing_price_recommendation",
                        address="1423 Spring Rd SE, Smyrna, GA 30080", area="30080")
    assert d["suggested_list_price"] > 0
    assert d["avm_value"] > 0


async def test_days_to_sell_estimate_above_market(server):
    d = await call_json(server, "days_to_sell_estimate", area="30080", list_price=500000)
    assert d["estimated_days_to_sell"] > 0
    assert d["positioning"] == "above market"


async def test_cma_report(server):
    d = await call_json(server, "cma_report", property_id="GA1001",
                        comps=5, response_format="json")
    assert d["suggested_price"] is not None
    assert len(d["comparables"]) >= 1
    md = await call_text(server, "cma_report", property_id="GA1001")
    assert "CMA" in md
