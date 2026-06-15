"""Integration: landlord / rental-ownership tools."""
import pytest

from tests.helpers import call_json


async def test_rent_roll(server):
    d = await call_json(server, "rent_roll", property_ids="GR2001, GR2002")
    assert d["unit_count"] == 2
    assert d["totals"]["gross_monthly"] == 4600  # 2150 + 2450
    assert d["totals"]["effective_monthly"] < d["totals"]["gross_monthly"]


async def test_rental_cash_flow_sane(server):
    d = await call_json(server, "rental_cash_flow", property_id="GR2002")
    assert d["price"] > d["monthly_rent"]          # not conflating rent with price
    assert 0 < d["dscr"] < 5
    assert "noi" in d["operating_statement"]


async def test_operating_expense_breakdown(server):
    d = await call_json(server, "operating_expense_breakdown", monthly_rent=2400)
    assert d["total_annual_expenses"] > 0
    assert d["expense_ratio_pct"] > 0
    assert "management" in d["annual_expenses"]


async def test_rent_increase_analysis_proposed(server):
    d = await call_json(server, "rent_increase_analysis", current_rent=2000,
                        proposed_rent=2200)
    assert d["increase_pct"] == 10.0
    assert d["annual_delta"] == 2400


async def test_vacancy_cost(server):
    d = await call_json(server, "vacancy_cost", monthly_rent=2400, days_vacant=30,
                        turn_cost=1500, leasing_fee_pct=50)
    assert d["lost_rent"] == 2400
    assert d["total_cost"] == 2400 + 1500 + 1200


async def test_landlord_total_return(server):
    d = await call_json(server, "landlord_total_return", property_id="GR2002",
                        hold_years=1)
    assert "components" in d
    assert d["annualized_return_pct"] is not None
