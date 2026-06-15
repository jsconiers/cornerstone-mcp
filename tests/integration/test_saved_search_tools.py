"""Integration: saved-search lifecycle (create -> list -> run -> delete)."""
import pytest

from tests.helpers import call_json


async def test_saved_search_full_lifecycle(server):
    created = await call_json(server, "create_saved_search",
                              name="Smyrna under 450k", location="Smyrna, GA",
                              max_price=450000, status="for_sale")
    sid = created["id"]
    assert created["name"] == "Smyrna under 450k"
    assert created["criteria"]["location"] == "Smyrna, GA"

    listed = await call_json(server, "list_saved_searches")
    assert listed["count"] == 1
    assert listed["saved_searches"][0]["id"] == sid

    run = await call_json(server, "run_saved_search", search_id=sid, response_format="json")
    assert "properties" in run
    assert all(p["city"] == "Smyrna" for p in run["properties"])

    deleted = await call_json(server, "delete_saved_search", search_id=sid)
    assert deleted["deleted"] is True

    empty = await call_json(server, "list_saved_searches")
    assert empty["count"] == 0


async def test_run_unknown_saved_search(server):
    from tests.helpers import call_text
    out = await call_text(server, "run_saved_search", search_id="nope", response_format="json")
    assert "Error" in out
