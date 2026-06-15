"""Integration: developer tools (residual land, pro forma, units, subdivision)."""
import pytest

from tests.helpers import call_json, call_text


async def test_land_residual_value(server):
    d = await call_json(server, "land_residual_value",
                        gross_development_value=1000000, construction_cost=600000,
                        soft_cost_pct=20, developer_profit_pct=20, selling_cost_pct=5)
    assert d["residual_land_value"] == 30000


async def test_construction_pro_forma(server):
    d = await call_json(server, "construction_pro_forma", land_cost=200000,
                        building_sqft=5000, hard_cost_per_sqft=150,
                        gross_development_value=1300000)
    assert d["verdict"] in {"feasible", "infeasible"}
    assert "margin_on_gdv_pct" in d


async def test_buildable_units_density(server):
    d = await call_json(server, "buildable_units", lot_sqft=43560,
                        units_per_acre=6, coverage_loss_pct=20)
    assert d["max_units"] == 4   # 0.8 acre usable * 6 = 4.8 -> 4


async def test_buildable_units_requires_inputs(server):
    out = await call_text(server, "buildable_units", lot_sqft=43560)
    assert "Error" in out


async def test_subdivision_analysis(server):
    d = await call_json(server, "subdivision_analysis", land_cost=300000,
                        num_lots=10, price_per_lot=80000, development_cost_per_lot=25000)
    assert d["verdict"] == "feasible"
    assert d["profit_per_lot"] > 0
