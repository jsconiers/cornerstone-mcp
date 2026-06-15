"""Integration: place/data tools (POIs, schools, risk, shed, rates, tax/ownership)."""
import pytest

from tests.helpers import call_json, call_text


async def test_nearby_places_by_id(server):
    d = await call_json(server, "nearby_places", property_id="GA1001")
    assert len(d["places"]) >= 5
    assert all("google_maps" in p and "category" in p for p in d["places"])


async def test_nearby_places_custom_categories(server):
    d = await call_json(server, "nearby_places", address="Smyrna, GA",
                        categories="grocery, gym")
    cats = {p["category"] for p in d["places"]}
    assert cats == {"grocery", "gym"}


async def test_nearby_places_requires_target(server):
    out = await call_text(server, "nearby_places")
    assert "Error" in out


async def test_school_search_links(server):
    d = await call_json(server, "school_search_links", property_id="GA1001")
    assert "greatschools" in d["links"]


async def test_environmental_risk_links(server):
    d = await call_json(server, "environmental_risk_links", property_id="GA1001")
    assert "fema_flood_map" in d["links"]


async def test_commute_shed(server):
    d = await call_json(server, "commute_shed", commute_to="Cumberland, GA",
                        max_minutes=30, response_format="json")
    assert d["implied_radius_mi"] > 0
    assert all(p["approx_commute_min"] <= 30 for p in d["properties"])


async def test_current_mortgage_rates(server):
    d = await call_json(server, "current_mortgage_rates")
    assert d["rates"]["30yr_fixed_pct"] > 0


async def test_property_tax_history(server):
    d = await call_json(server, "property_tax_history", property_id="GA1001")
    assert len(d["history"]) >= 1
    assert "assessed_value" in d["history"][0]


async def test_ownership_history(server):
    d = await call_json(server, "ownership_history", property_id="GA1001")
    assert d["last_sale_price"] > 0
    assert "prior_sales" in d
