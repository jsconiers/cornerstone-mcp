"""Unit tests for utility helpers: formatting, pagination, cache, errors."""
import json
import time

import httpx
import pytest

from utils import (ResponseFormat, money, num, paginate, TTLCache,
                   handle_provider_error, format_collection, NotSupportedError)


def test_money_and_num():
    assert money(None) == "N/A"
    assert money(400000) == "$400,000"
    assert num(None) == "N/A"
    assert num(2000.0) == "2,000"   # integer-valued float
    assert num(1234) == "1,234"


def test_paginate_metadata():
    items = list(range(10))
    page, meta = paginate(items, limit=3, offset=0)
    assert page == [0, 1, 2]
    assert meta["total"] == 10 and meta["count"] == 3
    assert meta["has_more"] is True and meta["next_offset"] == 3


def test_paginate_last_page_has_no_more():
    page, meta = paginate(list(range(5)), limit=10, offset=0)
    assert meta["has_more"] is False and meta["next_offset"] is None


def test_format_collection_json_and_markdown():
    items = [{"address": "1 Main St", "price": 400000, "beds": 4, "baths": 3,
              "sqft": 2000, "property_type": "single_family"}]
    meta = {"total": 1, "count": 1, "offset": 0, "limit": 25, "has_more": False}
    js = format_collection(items, meta, ResponseFormat.JSON, "T")
    parsed = json.loads(js)
    assert parsed["properties"][0]["address"] == "1 Main St"
    md = format_collection(items, meta, ResponseFormat.MARKDOWN, "Title Here")
    assert "Title Here" in md and "1 Main St" in md


def test_ttl_cache_set_get_clear_len():
    c = TTLCache(ttl_seconds=300)
    assert c.get("k") is None
    c.set("k", 123)
    assert c.get("k") == 123
    assert len(c) == 1
    assert c.clear() == 1
    assert len(c) == 0


def test_ttl_cache_expiry():
    c = TTLCache(ttl_seconds=300)
    # Force an old timestamp so the entry is considered expired.
    c._store["k"] = (time.time() - 10_000, "stale")
    assert c.get("k") is None


def test_handle_provider_error_not_supported():
    assert handle_provider_error(NotSupportedError("nope")).startswith("Error:")
    assert "nope" in handle_provider_error(NotSupportedError("nope"))


@pytest.mark.parametrize("code,needle", [(401, "401"), (403, "403"),
                                         (404, "404"), (429, "429")])
def test_handle_provider_error_http_status(code, needle):
    req = httpx.Request("GET", "https://example.com")
    resp = httpx.Response(code, request=req)
    err = httpx.HTTPStatusError("x", request=req, response=resp)
    assert needle in handle_provider_error(err)


def test_handle_provider_error_timeout_and_generic():
    assert "timed out" in handle_provider_error(httpx.TimeoutException("t"))
    assert "Unexpected" in handle_provider_error(ValueError("boom"))
