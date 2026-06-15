"""Deterministic in-memory provider seeded with metro-Atlanta sample data.

This lets the entire server (every tool, resource, and prompt) run with zero
API keys and powers the test suite. The dataset is intentionally focused on the
Smyrna / Mableton / Vinings / Austell corridor inside a ~30-minute commute of
the Cumberland/Galleria submarket, mostly under $450K.
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from models import Listing, Valuation, PriceHistoryEvent, MarketStats, Area, Comp
from providers.base import RealEstateProvider, SearchCriteria
from geo import haversine_miles
from utils import now_iso


def _l(**kw) -> Listing:
    return Listing(**kw)


_LISTINGS: List[Listing] = [
    _l(id="GA1001", source="mock", status="for_sale", line="1423 Spring Rd SE", city="Smyrna",
       state="GA", zip="30080", property_type="single_family", list_price=419000, beds=3, baths=2.5,
       sqft=1980, lot_sqft=8700, year_built=2004, lat=33.8721, lng=-84.5102, days_on_market=12,
       hoa_fee=0, url="https://example.com/GA1001",
       description="Updated brick ranch near Smyrna Market Village; new HVAC, fenced yard."),
    _l(id="GA1002", source="mock", status="for_sale", line="2870 Atlanta Rd SE", city="Smyrna",
       state="GA", zip="30080", property_type="townhouse", list_price=389900, beds=3, baths=3.0,
       sqft=1820, lot_sqft=1300, year_built=2018, lat=33.8609, lng=-84.5128, days_on_market=5,
       hoa_fee=185, url="https://example.com/GA1002",
       description="End-unit townhome, 2-car garage, walkable to the Battery."),
    _l(id="GA1003", source="mock", status="for_sale", line="945 Veterans Memorial Hwy", city="Mableton",
       state="GA", zip="30126", property_type="single_family", list_price=365000, beds=4, baths=2.0,
       sqft=2150, lot_sqft=11200, year_built=1998, lat=33.8201, lng=-84.5523, days_on_market=27,
       hoa_fee=0, url="https://example.com/GA1003",
       description="Large 4BR on a third-acre lot; original kitchen, great bones."),
    _l(id="GA1004", source="mock", status="for_sale", line="612 Concord Rd SE", city="Smyrna",
       state="GA", zip="30082", property_type="single_family", list_price=445000, beds=4, baths=3.0,
       sqft=2480, lot_sqft=9600, year_built=2011, lat=33.8553, lng=-84.5331, days_on_market=9,
       hoa_fee=0, url="https://example.com/GA1004",
       description="Two-story craftsman, open plan, finished bonus room."),
    _l(id="GA1005", source="mock", status="for_sale", line="330 Floyd Rd SW", city="Mableton",
       state="GA", zip="30126", property_type="condo", list_price=239000, beds=2, baths=2.0,
       sqft=1240, lot_sqft=0, year_built=2006, lat=33.8334, lng=-84.5611, days_on_market=41,
       hoa_fee=265, url="https://example.com/GA1005",
       description="Move-in ready condo, gated community, pool and gym."),
    _l(id="GA1006", source="mock", status="for_sale", line="1190 Oakdale Rd SE", city="Vinings",
       state="GA", zip="30080", property_type="single_family", list_price=448000, beds=3, baths=2.5,
       sqft=2090, lot_sqft=7400, year_built=2009, lat=33.8662, lng=-84.4701, days_on_market=18,
       hoa_fee=55, url="https://example.com/GA1006",
       description="Vinings cottage minutes from Cumberland; hardwoods throughout."),
    _l(id="GA1007", source="mock", status="for_sale", line="58 Maple Springs Dr", city="Austell",
       state="GA", zip="30168", property_type="single_family", list_price=312000, beds=3, baths=2.0,
       sqft=1670, lot_sqft=10100, year_built=2001, lat=33.8155, lng=-84.6201, days_on_market=33,
       hoa_fee=0, url="https://example.com/GA1007",
       description="Affordable 3BR with a level backyard and new roof."),
    _l(id="GA1008", source="mock", status="for_sale", line="775 Powder Springs St", city="Powder Springs",
       state="GA", zip="30127", property_type="single_family", list_price=298500, beds=3, baths=2.0,
       sqft=1560, lot_sqft=12500, year_built=1995, lat=33.8601, lng=-84.6802, days_on_market=22,
       hoa_fee=0, url="https://example.com/GA1008",
       description="Ranch on a wooded lot just past the 30-minute commute line."),
    # rentals
    _l(id="GR2001", source="mock", status="for_rent", line="2401 Cumberland Pkwy SE", city="Atlanta",
       state="GA", zip="30339", property_type="condo", rent=2150, beds=2, baths=2.0, sqft=1180,
       year_built=2015, lat=33.8779, lng=-84.4690, days_on_market=7, hoa_fee=0,
       url="https://example.com/GR2001", description="Luxury rental walkable to Cumberland Mall."),
    _l(id="GR2002", source="mock", status="for_rent", line="880 Church St", city="Smyrna",
       state="GA", zip="30080", property_type="townhouse", rent=2450, beds=3, baths=2.5, sqft=1700,
       year_built=2019, lat=33.8836, lng=-84.5141, days_on_market=3, hoa_fee=0,
       url="https://example.com/GR2002", description="Newer townhome rental in downtown Smyrna."),
]

_AREAS: List[Area] = [
    Area(name="Smyrna", city="Smyrna", state="GA", zips=["30080", "30082"], population=56000,
         median_household_income=78500, median_home_value=412000, school_rating=6.5, walk_score=48,
         transit_score=31, description="Inner-ring suburb adjacent to the Battery/Cumberland.",
         amenities={"schools": ["Smyrna Elementary", "Campbell HS"],
                    "parks": ["Tolleson Park", "Taylor-Brawner Park"],
                    "shopping": ["Smyrna Market Village", "The Battery Atlanta"],
                    "healthcare": ["Wellstar Cobb (nearby)"]}),
    Area(name="Mableton", city="Mableton", state="GA", zips=["30126"], population=41000,
         median_household_income=66200, median_home_value=345000, school_rating=5.5, walk_score=29,
         transit_score=22, description="Affordable south-Cobb community, newly incorporated.",
         amenities={"schools": ["Mableton Elementary", "Pebblebrook HS"],
                    "parks": ["Mable House", "Riverline Park"],
                    "shopping": ["Mableton Walk", "East-West Connector retail"],
                    "healthcare": ["Wellstar urgent care"]}),
    Area(name="Vinings", city="Vinings", state="GA", zips=["30080", "30339"], population=12000,
         median_household_income=98000, median_home_value=525000, school_rating=7.0, walk_score=41,
         transit_score=28, description="Upscale enclave at the Chattahoochee, closest to Cumberland.",
         amenities={"schools": ["Teasley Elementary"], "parks": ["Vinings Park"],
                    "shopping": ["Vinings Jubilee"], "healthcare": ["Wellstar (short drive)"]}),
    Area(name="Austell", city="Austell", state="GA", zips=["30106", "30168"], population=8200,
         median_household_income=58000, median_home_value=288000, school_rating=4.5, walk_score=25,
         transit_score=18, description="Value-oriented west-Cobb town near Six Flags.",
         amenities={"schools": ["Austell Elementary"], "parks": ["Threadmill Complex"],
                    "shopping": ["Austell Crossing"], "healthcare": ["Wellstar Cobb"]}),
]

_MARKETS = {
    "30080": MarketStats(area="30080 (Smyrna)", median_list_price=429000, median_sale_price=418000,
                         median_ppsf=214, median_dom=16, active_inventory=132, new_listings=58,
                         months_supply=2.3, yoy_price_change_pct=4.1, as_of=now_iso(), source="mock"),
    "30126": MarketStats(area="30126 (Mableton)", median_list_price=359000, median_sale_price=351000,
                         median_ppsf=171, median_dom=24, active_inventory=98, new_listings=44,
                         months_supply=2.9, yoy_price_change_pct=5.6, as_of=now_iso(), source="mock"),
    "30339": MarketStats(area="30339 (Cumberland)", median_list_price=389000, median_sale_price=379000,
                         median_ppsf=246, median_dom=19, active_inventory=176, new_listings=71,
                         months_supply=3.1, yoy_price_change_pct=3.2, as_of=now_iso(), source="mock"),
}


def _match(lst: Listing, c: SearchCriteria) -> bool:
    if lst.status != c.status:
        return False
    price = lst.price
    if c.min_price and (price is None or price < c.min_price):
        return False
    if c.max_price and (price is None or price > c.max_price):
        return False
    if c.beds_min and (lst.beds is None or lst.beds < c.beds_min):
        return False
    if c.baths_min and (lst.baths is None or lst.baths < c.baths_min):
        return False
    if c.min_sqft and (lst.sqft is None or lst.sqft < c.min_sqft):
        return False
    if c.max_sqft and (lst.sqft is None or lst.sqft > c.max_sqft):
        return False
    if c.property_types and lst.property_type not in c.property_types:
        return False
    if c.location:
        loc = c.location.lower()
        hay = f"{lst.city} {lst.state} {lst.zip}".lower()
        if loc not in hay and lst.zip not in loc and lst.city.lower() not in loc:
            return False
    if c.keywords:
        kw = c.keywords.lower()
        blob = f"{lst.line} {lst.city} {lst.description or ''}".lower()
        if kw not in blob:
            return False
    return True


def _sort(items: List[Listing], sort: str) -> List[Listing]:
    if sort == "price_asc":
        return sorted(items, key=lambda x: (x.price is None, x.price or 0))
    if sort == "price_desc":
        return sorted(items, key=lambda x: (x.price or 0), reverse=True)
    if sort == "newest":
        return sorted(items, key=lambda x: (x.days_on_market is None, x.days_on_market or 0))
    return items


class MockProvider(RealEstateProvider):
    name = "mock"
    source_label = "Mock (sample data)"
    capabilities = {"search", "details", "comps", "valuation", "rentals", "market",
                    "price_history", "area", "tax", "ownership"}

    def _by_id(self, listing_id: str) -> Optional[Listing]:
        return next((l for l in _LISTINGS if l.id == listing_id), None)

    async def search_listings(self, c: SearchCriteria) -> Tuple[List[Listing], int]:
        hits = _sort([l for l in _LISTINGS if _match(l, c)], c.sort)
        return hits[c.offset: c.offset + c.limit], len(hits)

    async def get_listing(self, listing_id: str) -> Optional[Listing]:
        return self._by_id(listing_id)

    async def search_rentals(self, c: SearchCriteria) -> Tuple[List[Listing], int]:
        c.status = "for_rent"
        return await self.search_listings(c)

    async def find_comps(self, listing_id: str, limit: int = 5) -> List[Comp]:
        subj = self._by_id(listing_id)
        if not subj:
            return []
        comps: List[Comp] = []
        for cand in _LISTINGS:
            if cand.id == subj.id or cand.status != subj.status:
                continue
            sim = self._similarity(subj, cand)
            dist = (haversine_miles(subj.lat, subj.lng, cand.lat, cand.lng)
                    if None not in (subj.lat, subj.lng, cand.lat, cand.lng) else None)
            comps.append(Comp(listing=cand, similarity=sim, distance_mi=dist))
        comps.sort(key=lambda x: x.similarity, reverse=True)
        return comps[:limit]

    @staticmethod
    def _similarity(a: Listing, b: Listing) -> float:
        score = 1.0
        if a.price and b.price:
            score -= min(0.4, abs(a.price - b.price) / max(a.price, b.price) * 0.8)
        if a.sqft and b.sqft:
            score -= min(0.3, abs(a.sqft - b.sqft) / max(a.sqft, b.sqft) * 0.6)
        if a.beds and b.beds:
            score -= min(0.15, abs(a.beds - b.beds) * 0.07)
        if a.property_type != b.property_type:
            score -= 0.15
        return max(0.0, round(score, 3))

    async def estimate_value(self, address: str) -> Optional[Valuation]:
        subj = next((l for l in _LISTINGS if l.line.lower() in address.lower()
                     or address.lower() in l.address.lower()), None)
        base = subj.list_price if (subj and subj.list_price) else 395000
        return Valuation(address=address, kind="sale", value=base,
                         low=int(base * 0.94), high=int(base * 1.06),
                         confidence=0.78, as_of=now_iso(), source="mock")

    async def estimate_rent(self, address: str) -> Optional[Valuation]:
        base = 2300
        return Valuation(address=address, kind="rent", value=base,
                         low=int(base * 0.9), high=int(base * 1.1),
                         confidence=0.71, as_of=now_iso(), source="mock")

    async def market_stats(self, area: str) -> Optional[MarketStats]:
        key = area.strip().lower()
        for zc, stats in _MARKETS.items():
            if zc in key or key in stats.area.lower():
                return stats
        return _MARKETS["30080"]

    async def price_history(self, listing_id: str) -> List[PriceHistoryEvent]:
        subj = self._by_id(listing_id)
        if not subj or not subj.list_price:
            return []
        p = subj.list_price
        return [
            PriceHistoryEvent("2025-02-10", "listed", int(p * 1.05)),
            PriceHistoryEvent("2025-03-15", "price_change", int(p * 1.02)),
            PriceHistoryEvent("2025-04-01", "price_change", p),
        ]

    async def list_areas(self) -> List[Area]:
        return list(_AREAS)

    async def get_area(self, name: str) -> Optional[Area]:
        key = name.strip().lower()
        for a in _AREAS:
            if a.name.lower() == key or key in [z for z in a.zips]:
                return a
        return next((a for a in _AREAS if key in a.name.lower()), None)

    async def tax_history(self, listing_id: str) -> List[dict]:
        subj = self._by_id(listing_id)
        base = (subj.list_price if (subj and subj.list_price) else 350000)
        assessed = int(base * 0.92)
        out = []
        for i, year in enumerate(range(2022, 2026)):
            av = int(assessed * (1.03 ** i))
            out.append({"year": year, "assessed_value": av,
                        "tax_amount": int(av * 0.011), "tax_rate_pct": 1.1})
        return out

    async def ownership(self, listing_id: str) -> Optional[dict]:
        subj = self._by_id(listing_id)
        if not subj:
            return None
        last_price = int((subj.list_price or 320000) * 0.82)
        return {
            "owner_type": "individual",
            "owner_occupied": (subj.status != "for_rent"),
            "last_sale_date": "2019-06-14",
            "last_sale_price": last_price,
            "years_held": 6,
            "deed_type": "warranty",
            "prior_sales": [
                {"date": "2019-06-14", "price": last_price},
                {"date": "2011-04-02", "price": int(last_price * 0.7)},
            ],
        }
