"""RapidAPI provider — adapter for unofficial Zillow / Realtor.com wrappers.

Many RapidAPI publishers expose realtor.com- or Zillow-backed listing data.
They are inexpensive and have free tiers, but they are *unofficial* (data
accessed via undocumented backends) and their JSON schemas differ by publisher,
so this adapter is deliberately mapping-driven: you set the host, key, search
path, and a field map via environment variables to match whichever product you
subscribe to. Defaults below follow a common Zillow-style ("zillow-com1")
response; adjust FIELD_MAP / SEARCH_PATH for your chosen product.

Legal note: these wrappers operate in a ToS gray area and can break without
warning when the upstream site changes. Prefer RentCast for stability.
"""
from __future__ import annotations

import os
from typing import List, Optional, Tuple

import httpx

from models import Listing, Valuation
from providers.base import RealEstateProvider, SearchCriteria
from utils import now_iso

# Configurable via env so one adapter fits multiple RapidAPI products.
SEARCH_PATH = os.environ.get("RAPIDAPI_SEARCH_PATH", "/propertyExtendedSearch")
DETAIL_PATH = os.environ.get("RAPIDAPI_DETAIL_PATH", "/property")

# Maps our model fields <- provider response keys (dot paths not needed for the
# common flat Zillow shape). Override with RAPIDAPI_FIELD_MAP (JSON) if needed.
FIELD_MAP = {
    "id": "zpid", "line": "address", "city": "city", "state": "state", "zip": "zipcode",
    "list_price": "price", "beds": "bedrooms", "baths": "bathrooms",
    "sqft": "livingArea", "lat": "latitude", "lng": "longitude",
    "property_type": "propertyType", "days_on_market": "daysOnZillow", "photo": "imgSrc",
}
_PTYPE_REV = {"single_family": "single_family", "singlefamily": "single_family",
              "condo": "condo", "townhouse": "townhouse", "multifamily": "multi_family"}


class RapidApiProvider(RealEstateProvider):
    name = "rapidapi"
    source_label = "RapidAPI (Zillow/Realtor wrapper)"
    capabilities = {"search", "details"}

    def __init__(self, api_key: str, host: str, timeout: float = 30.0):
        if not (api_key and host):
            raise ValueError("RapidApiProvider requires both api_key and host.")
        self.api_key = api_key
        self.host = host
        self.timeout = timeout

    async def _get(self, path: str, params: dict) -> dict | list:
        headers = {"X-RapidAPI-Key": self.api_key, "X-RapidAPI-Host": self.host}
        url = f"https://{self.host}{path}"
        clean = {k: v for k, v in params.items() if v is not None}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.get(url, params=clean, headers=headers)
            r.raise_for_status()
            return r.json()

    def _map(self, row: dict, status: str) -> Listing:
        g = lambda key: row.get(FIELD_MAP.get(key, key))
        raw_type = str(g("property_type") or "").lower().replace("_", "")
        return Listing(
            id=str(g("id") or ""), source="rapidapi", status=status,
            line=str(g("line") or ""), city=str(g("city") or ""),
            state=str(g("state") or ""), zip=str(g("zip") or ""),
            property_type=_PTYPE_REV.get(raw_type, "single_family"),
            list_price=g("list_price") if status == "for_sale" else None,
            rent=g("list_price") if status == "for_rent" else None,
            beds=g("beds"), baths=g("baths"), sqft=g("sqft"),
            lat=g("lat"), lng=g("lng"), days_on_market=g("days_on_market"),
            photo=g("photo"),
        )

    async def search_listings(self, c: SearchCriteria) -> Tuple[List[Listing], int]:
        params = {
            "location": c.location, "status_type": "ForSale",
            "minPrice": c.min_price, "maxPrice": c.max_price,
            "bedsMin": int(c.beds_min) if c.beds_min else None,
            "bathsMin": c.baths_min, "page": (c.offset // max(1, c.limit)) + 1,
        }
        data = await self._get(SEARCH_PATH, params)
        rows = data.get("props", data.get("results", [])) if isinstance(data, dict) else data
        items = [self._map(r, "for_sale") for r in rows][: c.limit]
        total = data.get("totalResultCount", len(items)) if isinstance(data, dict) else len(items)
        return items, total

    async def get_listing(self, listing_id: str) -> Optional[Listing]:
        data = await self._get(DETAIL_PATH, {"zpid": listing_id})
        if not data:
            return None
        row = data[0] if isinstance(data, list) else data
        return self._map(row, "for_sale")

    async def estimate_value(self, address: str) -> Optional[Valuation]:
        # Some Zillow-style products return a zestimate on detail; not all do.
        data = await self._get(SEARCH_PATH, {"location": address, "status_type": "ForSale"})
        rows = data.get("props", []) if isinstance(data, dict) else (data or [])
        if not rows:
            return None
        z = rows[0].get("zestimate") or rows[0].get("price")
        if not z:
            return None
        return Valuation(address=address, kind="sale", value=int(z),
                         low=int(z * 0.95), high=int(z * 1.05),
                         confidence=0.6, as_of=now_iso(), source="rapidapi")
