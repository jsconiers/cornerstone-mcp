"""ATTOM Data provider — property records, AVM, tax, ownership, sale history.

ATTOM is a property-DATA API, not an active-listings feed: it has no
for-sale search. It therefore implements the record/enrichment side of the
provider interface (valuation, tax history, ownership, price/sale history,
property details) and leaves search/rentals/market unsupported so the hybrid
layer can pair it with a listings provider such as RentCast.

API docs: https://api.developer.attomdata.com/docs
Base:     https://api.gateway.attomdata.com/propertyapi/v1.0.0
Auth:     header ``apikey: <ATTOM_API_KEY>``  (get one at
          https://api.developer.attomdata.com/ — free trial available)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Tuple

import httpx

from models import Area, Comp, Listing, MarketStats, PriceHistoryEvent, Valuation
from providers.base import RealEstateProvider, SearchCriteria
from utils import NotSupportedError

ATTOM_BASE = "https://api.gateway.attomdata.com/propertyapi/v1.0.0"


def _num(v):
    """Best-effort float; tolerates strings, None, and empty."""
    try:
        if v in (None, ""):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v):
    f = _num(v)
    return int(f) if f is not None else None


class AttomProvider(RealEstateProvider):
    """Property records and valuations from the ATTOM Data API."""

    name = "attom"
    source_label = "ATTOM Data"
    capabilities = {"valuation", "tax", "ownership", "price_history", "details"}

    def __init__(self, api_key: str, timeout: float = 25.0):
        if not api_key:
            raise ValueError("ATTOM provider requires an API key (ATTOM_API_KEY).")
        self._key = api_key
        self._timeout = timeout
        self._headers = {"apikey": api_key, "Accept": "application/json"}

    # ---- low-level ---------------------------------------------------------
    async def _get(self, path: str, params: dict) -> dict:
        url = f"{ATTOM_BASE}{path}"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            r = await client.get(url, headers=self._headers, params=params)
        if r.status_code == 401:
            raise NotSupportedError("ATTOM rejected the API key (401). Check ATTOM_API_KEY.")
        if r.status_code in (400, 404):
            # ATTOM uses 400/404 for 'no record' depending on endpoint; treat as empty.
            return {}
        r.raise_for_status()
        try:
            return r.json()
        except Exception:
            return {}

    @staticmethod
    def _addr_params(location: str) -> dict:
        """Split a free-form US address into ATTOM's address1 / address2.

        '2570 Spring Dr SE, Smyrna, GA 30080' ->
            address1='2570 Spring Dr SE', address2='Smyrna, GA 30080'
        A bare street with no comma is sent as address1 only.
        """
        loc = (location or "").strip()
        if "," in loc:
            street, rest = loc.split(",", 1)
            return {"address1": street.strip(), "address2": rest.strip()}
        return {"address1": loc}

    @staticmethod
    def _first_property(payload: dict) -> Optional[dict]:
        props = (payload or {}).get("property") or []
        return props[0] if props else None

    # ---- details -----------------------------------------------------------
    async def get_listing(self, listing_id: str) -> Optional[Listing]:
        """Map an ATTOM basic profile to a Listing (no list price — data only)."""
        data = await self._get("/property/basicprofile", self._addr_params(listing_id))
        p = self._first_property(data)
        if not p:
            return None
        addr = p.get("address") or {}
        building = p.get("building") or {}
        size = building.get("size") or {}
        rooms = building.get("rooms") or {}
        summary = p.get("summary") or {}
        lot = p.get("lot") or {}
        loc = p.get("location") or {}
        ident = p.get("identifier") or {}
        sale = p.get("sale") or {}
        sale_amt = (sale.get("amount") or {}).get("saleamt")
        return Listing(
            id=str(ident.get("attomId") or listing_id),
            source=self.source_label,
            status="sold",
            line=addr.get("line1") or "",
            city=addr.get("locality") or "",
            state=addr.get("countrySubd") or "",
            zip=str(addr.get("postal1") or ""),
            property_type=(summary.get("proptype") or summary.get("propclass") or "single_family"),
            list_price=_int(sale_amt),
            beds=_num(rooms.get("beds")),
            baths=_num(rooms.get("bathstotal")),
            sqft=_int(size.get("livingsize") or size.get("universalsize") or size.get("bldgsize")),
            lot_sqft=_int(lot.get("lotsize2")),
            year_built=_int(summary.get("yearbuilt")),
            lat=_num(loc.get("latitude")),
            lng=_num(loc.get("longitude")),
        )

    # ---- valuation ---------------------------------------------------------
    async def estimate_value(self, address: str) -> Optional[Valuation]:
        data = await self._get("/avm/detail", self._addr_params(address))
        p = self._first_property(data)
        if not p:
            return None
        amount = (p.get("avm") or {}).get("amount") or {}
        value = _int(amount.get("value"))
        if value is None:
            return None
        scr = _num(amount.get("scr"))
        confidence = round((scr or 0) / 100.0, 3) if scr is not None else 0.5
        return Valuation(
            address=address,
            kind="sale",
            value=value,
            low=_int(amount.get("low")) or value,
            high=_int(amount.get("high")) or value,
            confidence=confidence,
            as_of=datetime.now(timezone.utc).date().isoformat(),
            source=self.source_label,
        )

    # ---- tax history -------------------------------------------------------
    async def tax_history(self, listing_id: str) -> List[dict]:
        # Prefer multi-year assessment history; fall back to single-year detail.
        out: List[dict] = []
        hist = await self._get("/assessmenthistory/detail", self._addr_params(listing_id))
        p = self._first_property(hist)
        rows = (p or {}).get("assessmenthistory") or []
        for row in rows:
            tax = (row.get("tax") or {})
            assessment = (row.get("assessment") or {})
            out.append({
                "year": _int(tax.get("taxyear")),
                "tax_amount": _num(tax.get("taxamt")),
                "assessed_value": _int(assessment.get("assdttlvalue")),
                "market_value": _int(assessment.get("mktttlvalue")),
            })
        if out:
            return [r for r in out if r.get("year")]
        # fallback: single current year
        detail = await self._get("/assessment/detail", self._addr_params(listing_id))
        pd = self._first_property(detail)
        tax = ((pd or {}).get("assessment") or {}).get("tax") or {}
        if tax:
            out.append({
                "year": _int(tax.get("taxyear")),
                "tax_amount": _num(tax.get("taxamt")),
                "assessed_value": None,
                "market_value": None,
            })
        return out

    # ---- ownership ---------------------------------------------------------
    async def ownership(self, listing_id: str) -> Optional[dict]:
        data = await self._get("/property/detailowner", self._addr_params(listing_id))
        p = self._first_property(data)
        if not p:
            # fall back to basic profile, which carries a lighter owner block
            data = await self._get("/property/basicprofile", self._addr_params(listing_id))
            p = self._first_property(data)
        if not p:
            return None
        owner = p.get("owner") or {}
        sale = p.get("sale") or {}
        amount = sale.get("amount") or {}
        summary = p.get("summary") or {}
        names: List[str] = []
        for k in ("owner1", "owner2", "owner3", "owner4"):
            o = owner.get(k) or {}
            full = " ".join(x for x in [o.get("firstnameandmi"), o.get("lastname")] if x).strip()
            if not full and o.get("fullname"):
                full = o["fullname"]
            if full:
                names.append(full)
        last_sale_date = sale.get("salesearchdate") or sale.get("saleTransDate")
        years_held = None
        if last_sale_date:
            try:
                yr = int(str(last_sale_date)[:4])
                years_held = datetime.now(timezone.utc).year - yr
            except ValueError:
                years_held = None
        absentee = (summary.get("absenteeInd") or "").upper()
        owner_occupied = None
        if absentee:
            owner_occupied = absentee.startswith("O")  # 'OWNER OCCUPIED'
        return {
            "owner_names": names,
            "owner_occupied": owner_occupied,
            "last_sale_date": last_sale_date,
            "last_sale_price": _int(amount.get("saleamt")),
            "years_held": years_held,
            "deed_type": (amount.get("saledoctype") or None),
            "source": self.source_label,
        }

    # ---- sale / price history ---------------------------------------------
    async def price_history(self, listing_id: str) -> List[PriceHistoryEvent]:
        data = await self._get("/saleshistory/detail", self._addr_params(listing_id))
        p = self._first_property(data)
        events: List[PriceHistoryEvent] = []
        for row in (p or {}).get("salehistory") or []:
            amount = row.get("amount") or {}
            date = row.get("saleTransDate") or row.get("salesearchdate") or amount.get("salerecdate")
            price = _int(amount.get("saleamt"))
            if date:
                events.append(PriceHistoryEvent(date=str(date)[:10], event="sold", price=price))
        events.sort(key=lambda e: e.date, reverse=True)
        return events

    # ---- distress / pre-foreclosure ---------------------------------------
    async def distress(self, address: str) -> dict:
        """Pre-foreclosure / auction signal lookup. Returns {} when the ATTOM
        subscription doesn't include the foreclosure package (handled upstream).
        """
        data = await self._get("/preforeclosure/detail", self._addr_params(address))
        p = self._first_property(data)
        if not p:
            return {}
        pf = p.get("preforeclosure") or p.get("foreclosure") or {}
        return {
            "in_preforeclosure": bool(pf),
            "details": pf or None,
            "source": self.source_label,
        }

    # ---- explicitly unsupported (listings/market live on the search feed) --
    async def search_listings(self, criteria: SearchCriteria) -> Tuple[List[Listing], int]:
        raise NotSupportedError(
            "ATTOM is a property-data API and does not provide for-sale search. "
            "Use hybrid mode (RentCast for listings + ATTOM for data) or set "
            "REALESTATE_PROVIDER=rentcast."
        )

    async def search_rentals(self, criteria: SearchCriteria) -> Tuple[List[Listing], int]:
        raise NotSupportedError("ATTOM does not provide rental search.")

    async def estimate_rent(self, address: str) -> Optional[Valuation]:
        raise NotSupportedError("ATTOM AVM covers sale value, not rent. Use RentCast for rent estimates.")

    async def market_stats(self, area: str) -> Optional[MarketStats]:
        raise NotSupportedError("ATTOM market/community trends are not wired in this build.")
