"""Integration: saved-search diffing."""
import pytest

from tests.helpers import call_json, call_text


async def test_saved_search_diff_first_then_none(server):
    sid = (await call_json(server, "create_saved_search", name="watch",
                           location="Smyrna, GA", status="for_sale"))["id"]
    first = await call_json(server, "saved_search_diff", search_id=sid)
    assert first["first_run"] is True
    assert first["new_count"] == first["total"]
    assert first["snapshot_updated"] is True

    second = await call_json(server, "saved_search_diff", search_id=sid)
    assert second["first_run"] is False
    assert second["new_count"] == 0
    assert second["removed_count"] == 0


async def test_saved_search_diff_unknown(server):
    out = await call_text(server, "saved_search_diff", search_id="nope")
    assert "Error" in out
