"""Unit: the pure completion-suggestion helper used by the MCP completion handler."""
import pytest

from tools.mcp_features import suggest_completions

AREAS = ["Smyrna", "Mableton"]
IDS = ["GA1001", "GA1002", "GR2001"]


def test_area_arg_suggests_areas():
    out = suggest_completions("area", "", AREAS, IDS)
    assert "Smyrna" in out and "Mableton" in out


def test_location_arg_prefix_filter():
    out = suggest_completions("location", "Sm", AREAS, IDS)
    assert out and all(v.lower().startswith("sm") for v in out)


def test_property_id_arg_filters_ids():
    out = suggest_completions("property_id", "GA", AREAS, IDS)
    assert set(out) == {"GA1001", "GA1002"}


def test_zip_arg_suggests_zips():
    out = suggest_completions("zip_code", "300", AREAS, IDS)
    assert out and all(v.startswith("300") for v in out)


def test_unrelated_arg_returns_empty():
    assert suggest_completions("color", "", AREAS, IDS) == []
