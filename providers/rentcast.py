"""RentCast provider — a licensed property-data API (https://app.rentcast.io).

This is the recommended "real" adapter: documented REST, an X-Api-Key header,
a free tier, and listings + AVM valuations + market stats with genuine US
coverage. Endpoint paths and field names below reflect RentCast's v1 API as of
this build; verify against current docs (https://developers.rentcast.io) and
adjust the small mapping helpers if the schema has shifted.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Tuple

import httpx

from models import Listing, Valuation, MarketStats, Comp, PriceHistoryEvent
from providers.base import RealEstateProvider, SearchCriteria
from utils import now_iso

BASE = "https://api.rentcast.io/v1"

_PTYPE_MAP = {
    "single_family": "Single Family", "condo": "Condo", "townhouse": "Townhouse",
    "multi_family": "Multi-Family", "land": "Land",
}
_PTYPE_REV = {v.lower(): k for k, v in _PTYPE_MAP.items()}


class RentCastProvider(RealEstateProvider):
    name = "rentcast"
    source_label = "RentCast"
    capabilities = {"search", "details", "valuation", "rentals", "market", "comps",
                    "tax", "ownership", "price_history"}

    def __init__(self, api_key: str, timeout: float = 30.0):
        if not api_key:
            raise ValueError("RentCastProvider requires an API key.")
        self.api_key = api_key
        self.timeout = timeout

    async def _get(self, path: str, params: dict) -> dict | list:
        headers = {"X-Api-Key": self.api_key, "Accept": "application/json"}
        clean = {k: v for k, v in params.items() if v is not None}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.get(f"{BASE}{path}", params=clean, headers=headers)
            r.raise_for_status()
            return r.json()

    @staticmethod
    def _map_listing(row: dict, status: str) -> Listing:
        return Listing(
            id=str(row.get("id") or row.get("listingId") or row.get("formattedAddress", "")),
            source="rentcast", status=status,
            line=row.get("addressLine1") or row.get("formattedAddress", ""),
            city=row.get("city", ""), state=row.get("state", ""),
            zip=str(row.get("zipCode", "")),
            property_type=_PTYPE_REV.get(str(row.get("propertyType", "")).lower(), "single_family"),
            list_price=row.get("price") if status == "for_sale" else None,
            rent=row.get("price") if status == "for_rent" else None,
            beds=row.get("bedrooms"), baths=row.get("bathrooms"),
            sqft=row.get("squareFootage"), lot_sqft=row.get("lotSize"),
            year_built=row.get("yearBuilt"),
            lat=row.get("latitude"), lng=row.get("longitude"),
            days_on_market=row.get("daysOnMarket"),
            hoa_fee=(row.get("hoa") or {}).get("fee") if isinstance(row.get("hoa"), dict) else None,
            description=row.get("description"),
        )

    @staticmethod
    def _loc_params(location: Optional[str]) -> dict:
        """Map a free-form location to RentCast query params.

        '30080' -> {zipCode}; 'Smyrna, GA' -> {city, state}; 'Smyrna' -> {city}.
        RentCast's 'city' param wants a bare city name plus a 2-letter 'state',
        so a "City, ST" string is split rather than sent whole (which returns 0).
        """
        if not location:
            return {}
        loc = location.strip()
        if loc.replace("-", "").isdigit():
            return {"zipCode": loc.split("-")[0][:5]}
        if "," in loc:
            city, _, rest = loc.partition(",")
            st = (rest.strip().split() or [""])[0]
            params: dict = {"city": city.strip() or None}
            if len(st) == 2 and st.isalpha():
                params["state"] = st.upper()
            return params
        return {"city": loc}

    async def _search(self, c: SearchCriteria, path: str, status: str) -> Tuple[List[Listing], int]:
        geo = ({"latitude": c.lat, "longitude": c.lng, "radius": c.radius_miles or 5}
               if c.lat is not None and c.lng is not None
               else self._loc_params(c.location))
        params = {
            **geo,
            "propertyType": _PTYPE_MAP.get(c.property_types[0]) if c.property_types else None,
            "bedrooms": int(c.beds_min) if c.beds_min else None,
            "bathrooms": c.baths_min,
            "limit": c.limit,
            "offset": c.offset,
        }
        data = await self._get(path, params)
        rows = data if isinstance(data, list) else data.get("listings", data.get("data", []))
        items = [self._map_listing(r, status) for r in rows]
        # client-side price filter (RentCast filters server-side on plan tiers)
        if c.min_price:
            items = [x for x in items if (x.price or 0) >= c.min_price]
        if c.max_price:
            items = [x for x in items if (x.price or 10**12) <= c.max_price]
        return items, len(items)

    async def search_listings(self, c: SearchCriteria) -> Tuple[List[Listing], int]:
        return await self._search(c, "/listings/sale", "for_sale")

    async def search_rentals(self, c: SearchCriteria) -> Tuple[List[Listing], int]:
        return await self._search(c, "/listings/rental/long-term", "for_rent")

    async def get_listing(self, listing_id: str) -> Optional[Listing]:
        data = await self._get(f"/listings/sale/{listing_id}", {})
        row = data[0] if isinstance(data, list) and data else data
        return self._map_listing(row, "for_sale") if row else None

    async def estimate_value(self, address: str) -> Optional[Valuation]:
        data = await self._get("/avm/value", {"address": address})
        val = data.get("price") or data.get("value")
        if val is None:
            return None
        return Valuation(address=address, kind="sale", value=int(val),
                         low=int(data.get("priceRangeLow", val * 0.95)),
                         high=int(data.get("priceRangeHigh", val * 1.05)),
                         confidence=0.7, as_of=now_iso(), source="rentcast")

    async def estimate_rent(self, address: str) -> Optional[Valuation]:
        data = await self._get("/avm/rent/long-term", {"address": address})
        val = data.get("rent") or data.get("price")
        if val is None:
            return None
        return Valuation(address=address, kind="rent", value=int(val),
                         low=int(data.get("rentRangeLow", val * 0.9)),
                         high=int(data.get("rentRangeHigh", val * 1.1)),
                         confidence=0.7, as_of=now_iso(), source="rentcast")

    async def market_stats(self, area: str) -> Optional[MarketStats]:
        zip_code = "".join(ch for ch in area if ch.isdigit())[:5]
        data = await self._get("/markets", {"zipCode": zip_code or area})
        sale = (data.get("saleData") or {}) if isinstance(data, dict) else {}
        rent = (data.get("rentalData") or {}) if isinstance(data, dict) else {}
        return MarketStats(
            area=f"{zip_code or area}",
            median_list_price=sale.get("medianPrice"),
            median_ppsf=sale.get("medianPricePerSquareFoot"),
            median_dom=sale.get("medianDaysOnMarket"),
            active_inventory=sale.get("totalListings"),
            new_listings=sale.get("newListings"),
            as_of=now_iso(), source="rentcast",
        )

    async def find_comps(self, listing_id: str, limit: int = 5) -> List[Comp]:
        # RentCast returns comparables embedded in the AVM response; resolve the
        # subject address first, then read avm/value comparables.
        subj = await self.get_listing(listing_id)
        if not subj:
            return []
        data = await self._get("/avm/value", {"address": subj.address, "compCount": limit})
        comps = data.get("comparables", []) if isinstance(data, dict) else []
        out: List[Comp] = []
        for row in comps[:limit]:
            lst = self._map_listing(row, "for_sale")
            out.append(Comp(listing=lst, similarity=float(row.get("correlation", 0.7)),
                            distance_mi=row.get("distance")))
        return out

    async def _property_record(self, listing_id: str) -> Optional[dict]:
        """Fetch the RentCast property record (assessments, taxes, owner, sale
        history) for a listing id. Tries the by-id endpoint first, then falls
        back to resolving the listing's address via /properties."""
        try:
            data = await self._get(f"/properties/{listing_id}", {})
            rec = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) and data else None)
            if rec:
                return rec
        except httpx.HTTPStatusError:
            pass
        subj = await self.get_listing(listing_id)
        if not subj:
            return None
        data = await self._get("/properties", {"address": subj.address})
        return data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) and data else None)

    async def property_features(self, listing_id: str) -> dict:
        """Return the RentCast property-record ``features`` dict (garage,
        garageSpaces, pool, fireplace, etc.) for a listing id, or ``{}`` when no
        record/features are available. One record lookup per call; used by the
        radius-search garage filter."""
        rec = await self._property_record(listing_id)
        feats = (rec or {}).get("features")
        return feats if isinstance(feats, dict) else {}

    @staticmethod
    def _years_since(date_str: Optional[str]) -> Optional[int]:
        if not date_str:
            return None
        try:
            d = datetime.fromisoformat(str(date_str).replace("Z", "+00:00"))
            return max(0, int((datetime.now(timezone.utc) - d).days // 365))
        except Exception:
            return None

    async def price_history(self, listing_id: str) -> List[PriceHistoryEvent]:
        """Sale / listing price history from the RentCast property record."""
        rec = await self._property_record(listing_id)
        hist = (rec or {}).get("history") or {}
        _EVENT = {"sale": "sold", "sold": "sold", "listing": "listed",
                  "listed": "listed", "price change": "price_change",
                  "pricechange": "price_change", "pending": "pending"}
        events: List[PriceHistoryEvent] = []
        if isinstance(hist, dict):
            for key, ev in hist.items():
                if not isinstance(ev, dict):
                    continue
                raw = str(ev.get("event", "")).strip().lower()
                events.append(PriceHistoryEvent(
                    date=str(ev.get("date") or key or "")[:10],
                    event=_EVENT.get(raw, raw or "event"),
                    price=ev.get("price"),
                ))
        events.sort(key=lambda e: e.date)
        return events

    async def tax_history(self, listing_id: str) -> List[dict]:
        """Assessed value + property tax by year from the RentCast property record."""
        rec = await self._property_record(listing_id)
        if not rec:
            return []
        assessments = rec.get("taxAssessments") or {}
        taxes = rec.get("propertyTaxes") or {}
        years = sorted({int(y) for y in list(assessments.keys()) + list(taxes.keys())
                        if str(y).isdigit()})
        out: List[dict] = []
        for y in years:
            ys = str(y)
            a = assessments.get(ys) or {}
            t = taxes.get(ys) or {}
            assessed = a.get("value")
            tax_amount = t.get("total")
            rate = round(tax_amount / assessed * 100, 3) if (assessed and tax_amount) else None
            out.append({"year": y, "assessed_value": assessed,
                        "tax_amount": tax_amount, "tax_rate_pct": rate})
        return out

    async def ownership(self, listing_id: str) -> Optional[dict]:
        """Owner, last sale, hold period, and prior sales from the property record."""
        rec = await self._property_record(listing_id)
        if not rec:
            return None
        owner = rec.get("owner") or {}
        last_sale_date = rec.get("lastSaleDate")
        hist = rec.get("history") or {}
        prior: List[dict] = []
        if isinstance(hist, dict):
            for key, ev in hist.items():
                if isinstance(ev, dict) and str(ev.get("event", "")).strip().lower() in ("sale", "sold") and ev.get("price"):
                    prior.append({"date": str(ev.get("date") or key or "")[:10],
                                  "price": ev.get("price")})
        prior.sort(key=lambda p: p["date"], reverse=True)
        return {
            "owner_type": (str(owner.get("type", "")).lower() or None),
            "owner_names": owner.get("names"),
            "owner_occupied": rec.get("ownerOccupied"),
            "last_sale_date": (str(last_sale_date)[:10] if last_sale_date else None),
            "last_sale_price": rec.get("lastSalePrice"),
            "years_held": self._years_since(last_sale_date),
            "deed_type": None,
            "prior_sales": prior,
        }
