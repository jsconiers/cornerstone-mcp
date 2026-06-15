"""Integration: buyer finance calculators."""
import pytest

from tests.helpers import call_json, call_text


async def test_mortgage_payment_pi_matches_known(server):
    d = await call_json(server, "mortgage_payment", price=400000, down_payment_pct=20,
                        interest_rate=7, loan_term_years=30)
    pi = d["monthly"]["principal_interest"]
    assert 2125 <= pi <= 2133            # 320k @ 7% / 30y ~= $2,129
    assert d["monthly"]["total_payment"] > pi
    assert d["loan_amount"] == 320000


async def test_mortgage_pmi_applied_under_20pct(server):
    d = await call_json(server, "mortgage_payment", price=400000, down_payment_pct=10)
    assert d["monthly"]["pmi"] > 0
    d20 = await call_json(server, "mortgage_payment", price=400000, down_payment_pct=20)
    assert d20["monthly"]["pmi"] == 0


async def test_affordability_estimate_and_monotonic(server):
    low = await call_json(server, "affordability_estimate", annual_income=120000,
                          monthly_debts=500, down_payment=50000)
    assert low["max_home_price"] > 0
    assert low["max_monthly_housing_payment"] == 3100
    high = await call_json(server, "affordability_estimate", annual_income=200000,
                           monthly_debts=500, down_payment=50000)
    assert high["max_home_price"] > low["max_home_price"]


async def test_closing_costs_within_band(server):
    d = await call_json(server, "closing_costs_estimate", price=400000)
    assert d["range_low"] == 8000 and d["range_high"] == 20000
    assert d["range_low"] <= d["estimate"] <= d["range_high"]
    assert "origination_fee" in d["itemized"]


async def test_rent_vs_buy_shape(server):
    d = await call_json(server, "rent_vs_buy", price=400000, monthly_rent=2400,
                        horizon_years=7)
    assert d["cheaper_over_horizon"] in {"buying", "renting"}
    assert d["breakeven_year"] is None or isinstance(d["breakeven_year"], int)
    assert len(d["recommendation"]) > 10


async def test_monthly_cost_of_ownership(server):
    d = await call_json(server, "monthly_cost_of_ownership", property_id="GA1001")
    assert d["monthly"]["total_payment"] > 0
    assert "principal_interest" in d["monthly"]
    err = await call_text(server, "monthly_cost_of_ownership", property_id="NOPE")
    assert "Error" in err
