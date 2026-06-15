"""ServerContext bundles the shared dependencies passed to every tool group."""
from __future__ import annotations

from dataclasses import dataclass

from config import Config
from geo import Geocoder
from providers.base import RealEstateProvider
from store import SavedSearchStore
from utils import TTLCache


@dataclass
class ServerContext:
    config: Config
    provider: RealEstateProvider          # listings/search backend
    data_provider: RealEstateProvider     # record/enrichment backend (ATTOM in hybrid; may == provider)
    geocoder: Geocoder
    cache: TTLCache
    store: SavedSearchStore
