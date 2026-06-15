"""Apify provider — adapter for actors that aggregate Zillow/Redfin/Realtor.com.

Apify hosts community "actors" (scrapers) that return listing datasets across
Zillow, Redfin, and Realtor.com behind one run. This adapter calls an actor
synchronously and maps its dataset items into Listings. You supply the actor id
and token; the input shape and output fields vary per actor, so FIELD_MAP and
the run input are env-configurable.

Legal/operational note: scraper actors depend on the upstream sites' markup and
ToS. They can break or rate-limit; budget for maintenance and respect each
site's terms. This is the "merged Zillow+Redfin+Realtor.com" path, but it is
the least stable of the three real providers.
"""
from __future__ import annotations

import json
import os
from typing import List, Optional, Tuple

import httpx

from models import Listing
from providers.base import RealEstateProvider, SearchCriteria

FIELD_MAP = {
    "id": "id", "line": "address", "city": "city", "state": "state", "zip": "zipCode",
    "list_price": "price", "beds": "bedrooms", "baths": "bathrooms", "sqft": "area",
    "lat": "latitude", "lng": "longitude", "property_type": "homeType",
    "url": "url", "photo": "photo", "source": "source",
}
_PTYPE_REV = {"single_family": "single_family", "singlefamily": "single_family",
              "condo": "condo", "townhouse": "townhouse", "townhome": "townhouse",
              "multifamily": "multi_family"}


class ApifyProvider(RealEstateProvider):
    name = "apify"
    source_label = "Apify aggregator (Zillow/Redfin/Realtor.com)"
    capabilities = {"search"}

    def __init__(self, token: str, actor: str, timeout: float = 120.0):
        if not (token and actor):
            raise ValueError("ApifyProvider requires both token and actor id.")
        self.token = token
        self.actor = actor
        self.timeout = timeout

    def _build_input(self, c: SearchCriteria) -> dict:
        # Generic input; override by setting APIFY_INPUT_TEMPLATE (JSON with
        # {location},{min_price},{max_price} placeholders) for your actor.
        tmpl = os.environ.get("APIFY_INPUT_TEMPLATE")
        if tmpl:
            filled = tmpl.format(location=c.location or "", min_price=c.min_price or 0,
                                 max_price=c.max_price or 0, beds=int(c.beds_min or 0))
            return json.loads(filled)
        return {
            "location": c.location, "minPrice": c.min_price, "maxPrice": c.max_price,
            "minBedrooms": int(c.beds_min) if c.beds_min else None,
            "maxItems": c.limit, "listingType": "sale" if c.status == "for_sale" else "rent",
        }

    def _map(self, row: dict, status: str) -> Listing:
        g = lambda key: row.get(FIELD_MAP.get(key, key))
        raw_type = str(g("property_type") or "").lower().replace("_", "")
        return Listing(
            id=str(g("id") or g("url") or ""), source=str(g("source") or "apify"),
            status=status, line=str(g("line") or ""), city=str(g("city") or ""),
            state=str(g("state") or ""), zip=str(g("zip") or ""),
            property_type=_PTYPE_REV.get(raw_type, "single_family"),
            list_price=g("list_price") if status == "for_sale" else None,
            rent=g("list_price") if status == "for_rent" else None,
            beds=g("beds"), baths=g("baths"), sqft=g("sqft"),
            lat=g("lat"), lng=g("lng"), url=g("url"), photo=g("photo"),
        )

    async def search_listings(self, c: SearchCriteria) -> Tuple[List[Listing], int]:
        url = f"https://api.apify.com/v2/acts/{self.actor}/run-sync-get-dataset-items"
        params = {"token": self.token}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(url, params=params, json=self._build_input(c))
            r.raise_for_status()
            rows = r.json()
        items = [self._map(row, c.status) for row in rows][c.offset: c.offset + c.limit]
        return items, len(rows)

    async def search_rentals(self, c: SearchCriteria) -> Tuple[List[Listing], int]:
        c.status = "for_rent"
        return await self.search_listings(c)
