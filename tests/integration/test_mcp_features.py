"""Integration: MCP protocol-feature tools (sampling, elicitation, progress, structured)."""
import pytest

from tests.helpers import call_json


async def test_generate_listing_description_fallback(server):
    # No sampling-capable client in-process -> deterministic template path.
    d = await call_json(server, "generate_listing_description", property_id="GA1001")
    assert d["method"] == "fallback_template"
    assert len(d["description"]) > 20


async def test_guided_buyer_intake_needs_input(server):
    # No elicitation-capable client -> structured request for fields.
    d = await call_json(server, "guided_buyer_intake")
    assert d["status"] == "needs_input"
    assert "location" in d["required"]


async def test_guided_buyer_intake_with_args(server):
    d = await call_json(server, "guided_buyer_intake", location="Smyrna, GA",
                        max_price=450000)
    assert d["status"] == "ok"
    assert d["total"] >= 1
    assert "properties" in d


async def test_bulk_area_analysis_progress(server):
    d = await call_json(server, "bulk_area_analysis", area="Smyrna")
    assert d["analyzed"] > 0
    assert d["avg_price"] is not None


async def test_market_snapshot_structured(server):
    d = await call_json(server, "market_snapshot", area="30080")
    assert d["market_balance"] in {"seller's market", "buyer's market",
                                    "balanced market", "unknown"}
    assert d["median_sale_price"] == 418000
