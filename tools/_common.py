"""Shared helpers and types for tool modules."""
from __future__ import annotations

from typing import List, Optional

from providers.base import SearchCriteria
from utils import ResponseFormat

# Property type and sort vocabularies (kept as plain strings for Literal reuse).
PROPERTY_TYPES = ("single_family", "condo", "townhouse", "multi_family", "land")
SORTS = ("relevance", "price_asc", "price_desc", "newest")


def to_response_format(value: str) -> ResponseFormat:
    return ResponseFormat.JSON if str(value).lower() == "json" else ResponseFormat.MARKDOWN


def build_criteria(*, location=None, min_price=None, max_price=None, beds_min=None,
                   baths_min=None, property_type=None, min_sqft=None, max_sqft=None,
                   status="for_sale", keywords=None, sort="relevance",
                   lat=None, lng=None, radius_miles=None,
                   limit=25, offset=0) -> SearchCriteria:
    ptypes: List[str] = [property_type] if property_type else []
    return SearchCriteria(
        location=location, min_price=min_price, max_price=max_price, beds_min=beds_min,
        baths_min=baths_min, property_types=ptypes, min_sqft=min_sqft, max_sqft=max_sqft,
        status=status, keywords=keywords, sort=sort,
        lat=lat, lng=lng, radius_miles=radius_miles, limit=limit, offset=offset,
    )


async def record_call(ctx, method: str, *args, **kwargs):
    """Hybrid record routing: try the data/enrichment provider first, fall back
    to the listings provider — robustly.

    Used by record tools (valuation, tax history, ownership, price history,
    details). In hybrid mode the data provider is ATTOM and the listings
    provider is RentCast. Logic:

      1. Call the data provider. If it returns a non-empty result, use it.
      2. If it returns empty (None/[]/{}), raises NotSupportedError, or errors,
         try the listings provider (when distinct) and use any non-empty result.
      3. Any error from the fallback provider is swallowed (it's a best-effort
         second source). Only a hard error from the *primary* provider — with no
         usable fallback — is re-raised, so genuine failures still surface.

    This makes "ATTOM has no record for this address" degrade to an empty,
    user-friendly result instead of leaking a downstream 404.
    """
    from utils import NotSupportedError

    dp = ctx.data_provider
    lp = ctx.provider

    def _empty(r):
        return r is None or r == [] or r == {}

    result = None
    primary_exc = None
    try:
        result = await getattr(dp, method)(*args, **kwargs)
        if not _empty(result):
            return result
    except NotSupportedError:
        result = None
    except Exception as e:  # noqa: BLE001 - provider/network failure; try fallback
        primary_exc = e
        result = None

    if lp is not dp:
        try:
            alt = await getattr(lp, method)(*args, **kwargs)
            if not _empty(alt):
                return alt
        except Exception:  # noqa: BLE001 - best-effort secondary source
            pass

    if primary_exc is not None and _empty(result):
        raise primary_exc
    return result
