#!/usr/bin/env python3
"""realestate_mcp — a Model Context Protocol server for US real-estate data.

Exposes property search, rentals, valuations, comparables, market stats, area
intelligence, saved searches, and mapping/commute tools over a pluggable data
layer (mock | RentCast | RapidAPI Zillow/Realtor | Apify aggregator).

Transport: STDIO (local). Run directly:  python main.py
Tests import ``build_server(config)`` to introspect tools/resources/prompts.
"""
from __future__ import annotations

import logging
import sys

from mcp.server.fastmcp import FastMCP

from config import Config, load_config
from context import ServerContext
from geo import Geocoder
from providers import get_provider, get_data_provider
from prompts import register_all_prompts
from resources import register_all_resources
from store import SavedSearchStore
from tools import register_all_tools
from utils import TTLCache

# STDIO servers must never write logs to stdout (it carries the protocol).
logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                    format="%(asctime)s %(levelname)s [realestate_mcp] %(message)s")
log = logging.getLogger("realestate_mcp")


def build_context(config: Config) -> ServerContext:
    provider = get_provider(config)
    data_provider = get_data_provider(config, provider)
    geocoder = Geocoder(mode=config.geocoder, api_key=config.google_maps_api_key,
                        user_agent=config.user_agent)
    cache = TTLCache(ttl_seconds=config.cache_ttl_seconds)
    store = SavedSearchStore(path=config.saved_search_path)
    return ServerContext(config=config, provider=provider, data_provider=data_provider,
                         geocoder=geocoder, cache=cache, store=store)


def build_server(config: Config | None = None) -> FastMCP:
    """Construct and fully wire the FastMCP server. Importable for tests."""
    config = config or load_config()
    mcp = FastMCP("realestate_mcp")
    ctx = build_context(config)
    register_all_tools(mcp, ctx)
    register_all_resources(mcp, ctx)
    register_all_prompts(mcp, ctx)
    log.info("initialized with provider=%s geocoder=%s", ctx.provider.name, config.geocoder)
    return mcp


def main() -> None:
    config = load_config()
    server = build_server(config)
    log.info("starting realestate_mcp over STDIO")
    server.run()


if __name__ == "__main__":
    main()
