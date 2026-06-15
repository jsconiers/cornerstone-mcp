"""Typed domain models shared across providers, tools, and resources.

These are plain dataclasses with explicit ``to_dict`` methods so that JSON
output is stable and provider-independent. Every provider maps its native API
response into these models, which keeps tools and formatting logic identical
regardless of whether data comes from the mock source, RentCast, RapidAPI, or
an Apify aggregator.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any


PropertyType = str  # "single_family" | "condo" | "townhouse" | "multi_family" | "land"
ListingStatus = str  # "for_sale" | "for_rent" | "pending" | "sold"


@dataclass
class Listing:
    """A single property listing (sale or rental)."""

    id: str
    source: str
    status: ListingStatus
    line: str
    city: str
    state: str
    zip: str
    property_type: PropertyType = "single_family"
    list_price: Optional[int] = None
    rent: Optional[int] = None
    beds: Optional[float] = None
    baths: Optional[float] = None
    sqft: Optional[int] = None
    lot_sqft: Optional[int] = None
    year_built: Optional[int] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    days_on_market: Optional[int] = None
    hoa_fee: Optional[int] = None
    url: Optional[str] = None
    photo: Optional[str] = None
    description: Optional[str] = None

    @property
    def address(self) -> str:
        return f"{self.line}, {self.city}, {self.state} {self.zip}".strip()

    @property
    def price(self) -> Optional[int]:
        """Unified price: list_price for sales, rent for rentals."""
        return self.rent if self.status == "for_rent" else self.list_price

    @property
    def price_per_sqft(self) -> Optional[float]:
        p = self.price
        if p and self.sqft:
            return round(p / self.sqft, 2)
        return None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["address"] = self.address
        d["price"] = self.price
        d["price_per_sqft"] = self.price_per_sqft
        return d


@dataclass
class Valuation:
    """An automated valuation (AVM) for a sale price or monthly rent."""

    address: str
    kind: str  # "sale" | "rent"
    value: int
    low: int
    high: int
    confidence: float  # 0.0 - 1.0
    as_of: str
    source: str = "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PriceHistoryEvent:
    date: str
    event: str  # "listed" | "price_change" | "pending" | "sold" | "delisted"
    price: Optional[int]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MarketStats:
    """Aggregate market statistics for a ZIP code or named area."""

    area: str
    median_list_price: Optional[int] = None
    median_sale_price: Optional[int] = None
    median_ppsf: Optional[int] = None
    median_dom: Optional[int] = None
    active_inventory: Optional[int] = None
    new_listings: Optional[int] = None
    months_supply: Optional[float] = None
    yoy_price_change_pct: Optional[float] = None
    as_of: str = ""
    source: str = "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Area:
    """Neighborhood / area intelligence."""

    name: str
    city: str
    state: str
    zips: List[str] = field(default_factory=list)
    population: Optional[int] = None
    median_household_income: Optional[int] = None
    median_home_value: Optional[int] = None
    school_rating: Optional[float] = None  # 0-10
    walk_score: Optional[int] = None  # 0-100
    transit_score: Optional[int] = None  # 0-100
    amenities: Dict[str, Any] = field(default_factory=dict)
    description: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Comp:
    """A comparable property with a similarity score and distance."""

    listing: Listing
    similarity: float  # 0.0 - 1.0
    distance_mi: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        d = self.listing.to_dict()
        d["similarity"] = round(self.similarity, 3)
        d["distance_mi"] = self.distance_mi
        return d
