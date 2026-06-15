"""Configuration for the Cornerstone real-estate MCP server.

All configuration is read from environment variables so that no secrets ever
live in code. Import `load_config()` to get a populated, validated Config.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# Load a local .env (resolved relative to THIS file, not the process CWD) so
# all credentials live in one place and are honored no matter where the server
# is launched from. MCP hosts such as Claude Desktop spawn the process with an
# arbitrary working directory, hence Path(__file__). Real environment variables
# still take precedence over .env (override=False). If python-dotenv isn't
# installed the server still runs (it just won't auto-load .env).
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ModuleNotFoundError:
    pass


@dataclass
class Config:
    """Runtime configuration for the server.

    Attributes:
        provider: Active data provider id. One of:
            'mock'     - deterministic in-memory sample data (no keys, default)
            'rentcast' - RentCast API (https://app.rentcast.io) [licensed feed]
            'rapidapi' - a RapidAPI real-estate product (Zillow/Realtor wrappers)
            'apify'    - an Apify actor that aggregates Zillow/Redfin/Realtor.com
        rentcast_api_key: X-Api-Key for RentCast.
        rapidapi_key / rapidapi_host: credentials + host for the chosen RapidAPI product.
        apify_token / apify_actor: token + actor id for the chosen Apify actor.
        geocoder: 'mock' (canned coords, default), 'nominatim' (OpenStreetMap),
            or 'google' (requires google_maps_api_key).
        google_maps_api_key: enables Google geocoding + Distance Matrix drive-time commute.
        commute_avg_mph: average speed used to approximate drive time when no
            Distance Matrix provider is configured (straight-line proxy).
        cache_ttl_seconds: TTL for the in-memory response cache.
        saved_search_path: optional JSON file to persist saved searches across runs.
    """

    provider: str = "mock"
    rentcast_api_key: Optional[str] = None
    rapidapi_key: Optional[str] = None
    rapidapi_host: Optional[str] = None
    apify_token: Optional[str] = None
    apify_actor: Optional[str] = None

    geocoder: str = "mock"
    google_maps_api_key: Optional[str] = None
    commute_avg_mph: float = 30.0

    cache_ttl_seconds: int = 300
    saved_search_path: Optional[str] = None

    # Data/enrichment backend selection (records: valuation/tax/owner/history/details).
    #   'auto'     - use ATTOM when ATTOM_API_KEY is set, else the listings provider (default)
    #   'attom'    - force ATTOM for record tools
    #   'rentcast' - force the listings provider for record tools
    data_provider: str = "auto"
    attom_api_key: Optional[str] = None

    # Optional keys for external-data tools (each tool degrades gracefully without its key).
    fred_api_key: Optional[str] = None        # mortgage rates (https://fredaccount.stlouisfed.org/apikeys)
    census_api_key: Optional[str] = None      # demographics (https://api.census.gov/data/key_signup.html)
    walkscore_api_key: Optional[str] = None   # walk/transit score (https://www.walkscore.com/professional/api-sign-up.php)
    fbi_api_key: Optional[str] = None         # crime data (https://api.data.gov/signup/)
    airnow_api_key: Optional[str] = None      # air quality AQI (https://docs.airnowapi.org/)

    user_agent: str = "cornerstone-mcp/1.0 (+https://github.com/jsconiers/cornerstone-mcp)"

    def provider_ready(self) -> bool:
        """Return True if the selected real provider has the credentials it needs."""
        if self.provider == "mock":
            return True
        if self.provider == "rentcast":
            return bool(self.rentcast_api_key)
        if self.provider == "rapidapi":
            return bool(self.rapidapi_key and self.rapidapi_host)
        if self.provider == "apify":
            return bool(self.apify_token and self.apify_actor)
        return False


def _get(name: str, default=None):
    val = os.environ.get(name)
    return val if val not in (None, "") else default


def load_config() -> Config:
    """Build a Config from environment variables."""
    return Config(
        provider=_get("REALESTATE_PROVIDER", "mock").lower(),
        rentcast_api_key=_get("RENTCAST_API_KEY"),
        rapidapi_key=_get("RAPIDAPI_KEY"),
        rapidapi_host=_get("RAPIDAPI_HOST"),
        apify_token=_get("APIFY_TOKEN"),
        apify_actor=_get("APIFY_ACTOR"),
        geocoder=_get("REALESTATE_GEOCODER", "mock").lower(),
        google_maps_api_key=_get("GOOGLE_MAPS_API_KEY"),
        commute_avg_mph=float(_get("REALESTATE_COMMUTE_AVG_MPH", "30") or 30),
        cache_ttl_seconds=int(_get("REALESTATE_CACHE_TTL", "300") or 300),
        saved_search_path=_get("REALESTATE_SAVED_SEARCH_PATH"),
        data_provider=_get("REALESTATE_DATA_PROVIDER", "auto").lower(),
        attom_api_key=_get("ATTOM_API_KEY"),
        fred_api_key=_get("FRED_API_KEY"),
        census_api_key=_get("CENSUS_API_KEY"),
        walkscore_api_key=_get("WALKSCORE_API_KEY"),
        fbi_api_key=_get("FBI_API_KEY"),
        airnow_api_key=_get("AIRNOW_API_KEY"),
    )
