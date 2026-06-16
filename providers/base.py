"""Provider interface. Every data source implements RealEstateProvider.

Providers translate a native API into the shared models in ``models.py``.
Optional capabilities that a given source cannot serve should remain
unimplemented; the base methods raise NotSupportedError with an actionable
message, which tools surface to the user verbatim.
"""
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from models import Listing, Valuation, PriceHistoryEvent, MarketStats, Area, Comp
from utils import NotSupportedError


@dataclass
class SearchCriteria:
    """Normalized search inputs accepted by every provider."""
    location: Optional[str] = None          # "Smyrna, GA" or "30080"
    min_price: Optional[int] = None
    max_price: Optional[int] = None
    beds_min: Optional[float] = None
    baths_min: Optional[float] = None
    property_types: List[str] = field(default_factory=list)
    min_sqft: Optional[int] = None
    max_sqft: Optional[int] = None
    status: str = "for_sale"                 # "for_sale" | "for_rent"
    keywords: Optional[str] = None
    sort: str = "relevance"                  # relevance|price_asc|price_desc|newest
    limit: int = 25
    offset: int = 0
    lat: Optional[float] = None              # radius-search center latitude
    lng: Optional[float] = None              # radius-search center longitude
    radius_miles: Optional[float] = None     # straight-line radius for lat/lng search (miles)


class RealEstateProvider(ABC):
    """Abstract base for all real-estate data providers."""

    #: short id, e.g. "mock", "rentcast"
    name: str = "base"
    #: human label shown in provider_info, e.g. "RentCast"
    source_label: str = "Base"
    #: set of capability strings, e.g. {"search","valuation","market","area"}
    capabilities: set = set()

    async def search_listings(self, criteria: SearchCriteria) -> Tuple[List[Listing], int]:
        raise NotSupportedError(f"'{self.source_label}' does not support property search.")

    async def get_listing(self, listing_id: str) -> Optional[Listing]:
        raise NotSupportedError(f"'{self.source_label}' does not support listing lookup by id.")

    async def find_comps(self, listing_id: str, limit: int = 5) -> List[Comp]:
        raise NotSupportedError(f"'{self.source_label}' does not support comparables.")

    async def estimate_value(self, address: str) -> Optional[Valuation]:
        raise NotSupportedError(f"'{self.source_label}' does not support sale valuations.")

    async def estimate_rent(self, address: str) -> Optional[Valuation]:
        raise NotSupportedError(f"'{self.source_label}' does not support rent estimates.")

    async def search_rentals(self, criteria: SearchCriteria) -> Tuple[List[Listing], int]:
        raise NotSupportedError(f"'{self.source_label}' does not support rental search.")

    async def market_stats(self, area: str) -> Optional[MarketStats]:
        raise NotSupportedError(f"'{self.source_label}' does not support market stats.")

    async def price_history(self, listing_id: str) -> List[PriceHistoryEvent]:
        raise NotSupportedError(f"'{self.source_label}' does not support price history.")

    async def list_areas(self) -> List[Area]:
        raise NotSupportedError(f"'{self.source_label}' does not support area intelligence.")

    async def get_area(self, name: str) -> Optional[Area]:
        raise NotSupportedError(f"'{self.source_label}' does not support area intelligence.")

    async def tax_history(self, listing_id: str) -> List[dict]:
        raise NotSupportedError(f"'{self.source_label}' does not support tax history.")

    async def ownership(self, listing_id: str) -> Optional[dict]:
        raise NotSupportedError(f"'{self.source_label}' does not support ownership records.")
