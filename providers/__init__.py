"""Provider factory. Selects the active data source from Config.

If a real provider is requested but its credentials are missing or invalid, the
factory logs a warning to stderr and falls back to MockProvider so the server
still boots. The active provider always reports its true identity via
``provider_info``.
"""
from __future__ import annotations

import sys

from config import Config
from providers.base import RealEstateProvider, SearchCriteria  # re-export
from providers.mock import MockProvider

__all__ = ["RealEstateProvider", "SearchCriteria", "MockProvider",
           "get_provider", "get_data_provider"]


def _warn(msg: str) -> None:
    print(f"[realestate_mcp] {msg}", file=sys.stderr)


def get_provider(config: Config) -> RealEstateProvider:
    """Return the configured provider, falling back to mock on misconfiguration."""
    name = (config.provider or "mock").lower()

    if name == "mock":
        return MockProvider()

    if name == "attom" and not config.attom_api_key:
        _warn("provider 'attom' selected but ATTOM_API_KEY is missing; using mock data.")
        return MockProvider()

    if name != "attom" and not config.provider_ready():
        _warn(f"provider '{name}' selected but credentials are missing; using mock data.")
        return MockProvider()

    try:
        if name == "rentcast":
            from providers.rentcast import RentCastProvider
            return RentCastProvider(config.rentcast_api_key)
        if name == "attom":
            from providers.attom import AttomProvider
            return AttomProvider(config.attom_api_key)
        if name == "rapidapi":
            from providers.rapidapi import RapidApiProvider
            return RapidApiProvider(config.rapidapi_key, config.rapidapi_host)
        if name == "apify":
            from providers.apify import ApifyProvider
            return ApifyProvider(config.apify_token, config.apify_actor)
    except Exception as e:  # noqa: BLE001 - boot resilience
        _warn(f"failed to initialize provider '{name}' ({type(e).__name__}); using mock data.")
        return MockProvider()

    _warn(f"unknown provider '{name}'; using mock data.")
    return MockProvider()


def get_data_provider(config: Config, base: RealEstateProvider) -> RealEstateProvider:
    """Resolve the record/enrichment provider for hybrid operation.

    Record tools (valuation, tax history, ownership, price history, details)
    consult this provider first, then fall back to ``base`` (the listings
    provider) when it can't serve a capability.

    Modes (REALESTATE_DATA_PROVIDER):
      auto     -> ATTOM if ATTOM_API_KEY is set (and base isn't already ATTOM), else base
      attom    -> ATTOM (falls back to base if the key is missing)
      rentcast -> the listings provider itself (no separate enrichment backend)
    """
    mode = (config.data_provider or "auto").lower()

    if base.name == "attom":
        return base

    if mode in ("attom", "auto") and config.attom_api_key:
        try:
            from providers.attom import AttomProvider
            return AttomProvider(config.attom_api_key)
        except Exception as e:  # noqa: BLE001
            _warn(f"failed to initialize ATTOM data backend ({type(e).__name__}); using listings provider for records.")
            return base

    if mode == "attom" and not config.attom_api_key:
        _warn("REALESTATE_DATA_PROVIDER=attom but ATTOM_API_KEY is missing; using listings provider for records.")

    return base
