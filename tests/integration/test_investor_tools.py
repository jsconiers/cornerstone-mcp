"""Integration: investor tools (BRRRR, MAO, wholesale, DSCR, portfolio, flip)."""
import pytest

from tests.helpers import call_json


async def test_brrrr_capital_recovered(server):
    d = await call_json(server, "brrrr_analysis", purchase_price=200000,
                        rehab_budget=50000, after_repair_value=400000, monthly_rent=2200)
    assert d["capital_fully_recovered"] is True
    assert d["cash_left_in_deal"] == 0
    assert d["equity_after_refi"] > 0


async def test_brrrr_cash_left_in(server):
    d = await call_json(server, "brrrr_analysis", purchase_price=200000,
                        rehab_budget=50000, after_repair_value=320000, monthly_rent=2200)
    assert d["cash_left_in_deal"] > 0
    assert d["cash_on_cash_pct"] is not None


async def test_max_allowable_offer_70_rule(server):
    d = await call_json(server, "max_allowable_offer", after_repair_value=320000,
                        rehab_budget=50000, rule_pct=70)
    assert d["max_allowable_offer"] == 174000  # 320k*0.7 - 50k


async def test_wholesale_spread(server):
    d = await call_json(server, "wholesale_spread", contract_price=150000,
                        after_repair_value=320000, rehab_budget=50000,
                        end_buyer_rule_pct=70)
    assert d["end_buyer_mao"] == 174000
    assert d["available_spread"] == 24000


async def test_dscr_loan_sizing(server):
    d = await call_json(server, "dscr_loan_sizing", monthly_rent=2400,
                        target_dscr=1.25, expense_ratio=0.4)
    assert d["noi_annual"] == 17280       # 2400*12*0.6
    assert d["max_loan"] > 0


async def test_portfolio_analysis_equity(server):
    d = await call_json(server, "portfolio_analysis", property_ids="GA1001, GA1003",
                        down_payment_pct=25)
    assert d["property_count"] == 2
    assert d["totals"]["equity"] == 196000   # 784k value, 75% LTV loans
    assert d["totals"]["blended_cap_rate_pct"] is not None


async def test_flip_analysis_go(server):
    d = await call_json(server, "flip_analysis", purchase_price=200000,
                        rehab_budget=50000, after_repair_value=320000)
    assert d["verdict"] == "go"
    assert d["gross_profit"] > 0
