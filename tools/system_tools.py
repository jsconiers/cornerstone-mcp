"""System tools: provider info, cache refresh, server stats."""
from __future__ import annotations

import json
from typing import Annotated

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error, now_iso

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def register_system_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider
    cfg = ctx.config

    @mcp.tool(name="provider_info", annotations={"title": "Provider Info", **RO})
    async def provider_info() -> str:
        """Report the active data provider, its capabilities, and config summary.

        Use this first to learn what the current backend can do — area/market/comp
        support varies by provider. The mock provider supports everything offline.

        Returns: {requested_provider, active_provider, source_label, capabilities,
        geocoder, commute_avg_mph, cache_ttl_seconds} JSON.
        """
        try:
            return json.dumps({
                "requested_provider": cfg.provider,
                "active_provider": prov.name,
                "source_label": prov.source_label,
                "capabilities": sorted(prov.capabilities),
                "geocoder": cfg.geocoder,
                "commute_avg_mph": cfg.commute_avg_mph,
                "cache_ttl_seconds": cfg.cache_ttl_seconds,
                "as_of": now_iso(),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="refresh_cache", annotations={"title": "Refresh Cache", **WRITE})
    async def refresh_cache() -> str:
        """Clear the in-memory response cache.

        Returns: {cleared_entries} JSON.
        """
        try:
            n = ctx.cache.clear()
            return json.dumps({"cleared_entries": n}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="server_stats", annotations={"title": "Server Stats", **RO})
    async def server_stats() -> str:
        """Report runtime stats: active provider, cache size, saved-search count.

        Returns: {active_provider, cache_entries, saved_searches, geocoder} JSON.
        """
        try:
            return json.dumps({
                "active_provider": prov.name,
                "cache_entries": len(ctx.cache),
                "saved_searches": len(ctx.store.list()),
                "geocoder": cfg.geocoder,
                "as_of": now_iso(),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
