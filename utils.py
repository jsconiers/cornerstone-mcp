"""Shared utilities: response formatting, caching, pagination, error handling."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import httpx


class ResponseFormat(str, Enum):
    """Output format for tool responses."""
    MARKDOWN = "markdown"
    JSON = "json"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def money(n: Optional[float]) -> str:
    if n is None:
        return "N/A"
    return f"${n:,.0f}"


def num(n: Optional[float]) -> str:
    if n is None:
        return "N/A"
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    return f"{n:,}"


def paginate(items: List[Any], limit: int, offset: int) -> Tuple[List[Any], Dict[str, Any]]:
    """Slice a list and return (page, pagination_metadata)."""
    total = len(items)
    page = items[offset: offset + limit]
    has_more = offset + len(page) < total
    meta = {
        "total": total,
        "count": len(page),
        "offset": offset,
        "limit": limit,
        "has_more": has_more,
        "next_offset": (offset + len(page)) if has_more else None,
    }
    return page, meta


class TTLCache:
    """Tiny in-memory TTL cache keyed by string."""

    def __init__(self, ttl_seconds: int = 300):
        self.ttl = ttl_seconds
        self._store: Dict[str, Tuple[float, Any]] = {}

    def get(self, key: str) -> Optional[Any]:
        item = self._store.get(key)
        if not item:
            return None
        ts, value = item
        if time.time() - ts > self.ttl:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        self._store[key] = (time.time(), value)

    def clear(self) -> int:
        n = len(self._store)
        self._store.clear()
        return n

    def __len__(self) -> int:
        return len(self._store)


def handle_provider_error(e: Exception) -> str:
    """Map exceptions to actionable, non-leaky error strings."""
    if isinstance(e, NotSupportedError):
        return f"Error: {e}"
    if isinstance(e, httpx.HTTPStatusError):
        sc = e.response.status_code
        if sc == 401:
            return ("Error: Authentication failed (401). Check the API key for the active "
                    "provider in your environment variables.")
        if sc == 403:
            return "Error: Access denied (403). Your plan may not include this endpoint."
        if sc == 404:
            return "Error: Not found (404). Verify the id/address is correct."
        if sc == 429:
            return ("Error: Rate limit exceeded (429). Slow down requests or upgrade the "
                    "provider plan. Results may be cached briefly.")
        return f"Error: Upstream API returned status {sc}."
    if isinstance(e, httpx.TimeoutException):
        return "Error: Upstream request timed out. Try again shortly."
    if isinstance(e, httpx.ConnectError):
        return "Error: Could not reach the data provider. Check connectivity/host config."
    return f"Error: Unexpected {type(e).__name__}."


# ---- Markdown formatters --------------------------------------------------

def listing_to_markdown(d: Dict[str, Any]) -> str:
    price = money(d.get("price"))
    lines = [f"### {d.get('address', 'Unknown address')}",
             f"- **Price**: {price}" + (f" ({money(d.get('price_per_sqft'))}/sqft)"
                                         if d.get("price_per_sqft") else ""),
             f"- **Type**: {d.get('property_type', 'n/a')} | "
             f"**Beds**: {d.get('beds', 'n/a')} | **Baths**: {d.get('baths', 'n/a')} | "
             f"**Sqft**: {num(d.get('sqft'))}"]
    extra = []
    if d.get("year_built"):
        extra.append(f"Built {d['year_built']}")
    if d.get("days_on_market") is not None:
        extra.append(f"{d['days_on_market']} DOM")
    if d.get("hoa_fee"):
        extra.append(f"HOA {money(d['hoa_fee'])}/mo")
    if extra:
        lines.append("- " + " | ".join(extra))
    if d.get("similarity") is not None:
        sim = f"{d['similarity'] * 100:.0f}% match"
        if d.get("distance_mi") is not None:
            sim += f", {d['distance_mi']} mi away"
        lines.append(f"- **Comp**: {sim}")
    meta = []
    if d.get("source"):
        meta.append(f"src={d['source']}")
    if d.get("id"):
        meta.append(f"id={d['id']}")
    if d.get("url"):
        lines.append(f"- [View listing]({d['url']})")
    if meta:
        lines.append(f"- _{' · '.join(meta)}_")
    return "\n".join(lines)


def listings_to_markdown(items: List[Dict[str, Any]], meta: Dict[str, Any], title: str) -> str:
    head = [f"# {title}",
            f"Showing {meta['count']} of {meta['total']} (offset {meta['offset']})."]
    if meta.get("has_more"):
        head.append(f"More available — next_offset={meta['next_offset']}.")
    head.append("")
    body = [listing_to_markdown(d) for d in items] or ["_No matching properties._"]
    return "\n".join(head) + "\n\n".join(body)


def format_collection(items: List[Dict[str, Any]], meta: Dict[str, Any],
                      fmt: ResponseFormat, title: str, key: str = "properties") -> str:
    if fmt == ResponseFormat.JSON:
        return json.dumps({**meta, key: items}, indent=2)
    return listings_to_markdown(items, meta, title)


class NotSupportedError(Exception):
    """Raised when a capability is not implemented by the active provider."""
