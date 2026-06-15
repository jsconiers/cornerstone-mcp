"""Integration: all 5 static resources and all 5 dynamic templates."""
import pytest

from tests.helpers import read_resource_json, call_json


async def test_static_providers(server):
    d = await read_resource_json(server, "realestate://providers")
    assert d["active_provider"] == "mock"
    assert "search" in d["capabilities"]


async def test_static_saved_searches_empty(server):
    d = await read_resource_json(server, "realestate://saved-searches")
    assert d["count"] == 0


async def test_static_areas(server):
    d = await read_resource_json(server, "realestate://areas")
    assert d["count"] >= 4


async def test_static_market_overview(server):
    d = await read_resource_json(server, "realestate://market/overview")
    assert d["count"] >= 1 and isinstance(d["markets"], list)


async def test_static_config_has_no_secrets(server):
    d = await read_resource_json(server, "realestate://config")
    assert d["provider"] == "mock"
    assert "google_maps_api_key" not in d  # only a boolean flag is exposed
    assert d["google_maps_configured"] is False


async def test_template_property(server):
    d = await read_resource_json(server, "realestate://property/GA1001")
    assert d["id"] == "GA1001"


async def test_template_valuation(server):
    d = await read_resource_json(server, "realestate://valuation/1423 Spring Rd SE")
    assert d["kind"] == "sale" and d["value"] > 0


async def test_template_market(server):
    d = await read_resource_json(server, "realestate://market/30080")
    assert "30080" in d["area"]


async def test_template_area_report(server):
    d = await read_resource_json(server, "realestate://area/Smyrna/report")
    assert d["name"] == "Smyrna"


async def test_template_saved_search_results(server):
    created = await call_json(server, "create_saved_search", name="t",
                              location="Smyrna, GA", status="for_sale")
    sid = created["id"]
    d = await read_resource_json(server, f"realestate://saved-search/{sid}/results")
    assert d["saved_search"] == "t"
    assert "properties" in d
