"""MCP resources: 5 static + 5 dynamic templates.

Resources expose read-only data by URI under the ``realestate://`` scheme. They
mirror tool data but are addressable for clients that prefer resource reads.
"""
from __future__ import annotations

import json

from context import ServerContext


def register_all_resources(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider
    cfg = ctx.config
    store = ctx.store

    # ---- Static resources -------------------------------------------------
    @mcp.resource("realestate://providers")
    async def providers_resource() -> str:
        """Active provider and its capabilities."""
        return json.dumps({"active_provider": prov.name, "source_label": prov.source_label,
                           "capabilities": sorted(prov.capabilities),
                           "requested_provider": cfg.provider}, indent=2)

    @mcp.resource("realestate://saved-searches")
    async def saved_searches_resource() -> str:
        """All saved searches."""
        return json.dumps({"count": len(store.list()),
                           "saved_searches": [s.to_dict() for s in store.list()]}, indent=2)

    @mcp.resource("realestate://areas")
    async def areas_resource() -> str:
        """All known areas/neighborhoods."""
        try:
            areas = await prov.list_areas()
            return json.dumps({"count": len(areas), "areas": [a.to_dict() for a in areas]}, indent=2)
        except Exception as e:  # provider may not support areas
            return json.dumps({"error": str(e), "areas": []}, indent=2)

    @mcp.resource("realestate://market/overview")
    async def market_overview_resource() -> str:
        """Market stats across all known areas."""
        try:
            areas = await prov.list_areas()
            out = []
            for a in areas:
                s = await prov.market_stats(a.zips[0] if a.zips else a.name)
                if s:
                    out.append(s.to_dict())
            return json.dumps({"count": len(out), "markets": out}, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e), "markets": []}, indent=2)

    @mcp.resource("realestate://config")
    async def config_resource() -> str:
        """Sanitized server configuration (no secrets)."""
        return json.dumps({
            "provider": cfg.provider, "geocoder": cfg.geocoder,
            "commute_avg_mph": cfg.commute_avg_mph, "cache_ttl_seconds": cfg.cache_ttl_seconds,
            "saved_search_persistence": bool(cfg.saved_search_path),
            "google_maps_configured": bool(cfg.google_maps_api_key),
        }, indent=2)

    # ---- Dynamic resource templates --------------------------------------
    @mcp.resource("realestate://property/{property_id}")
    async def property_resource(property_id: str) -> str:
        """Details for a single property by id."""
        lst = await prov.get_listing(property_id)
        if not lst:
            return json.dumps({"error": f"No property '{property_id}'"})
        return json.dumps(lst.to_dict(), indent=2)

    @mcp.resource("realestate://valuation/{address}")
    async def valuation_resource(address: str) -> str:
        """Sale valuation for an address."""
        v = await prov.estimate_value(address)
        return json.dumps(v.to_dict() if v else {"error": "no valuation"}, indent=2)

    @mcp.resource("realestate://market/{area}")
    async def market_resource(area: str) -> str:
        """Market stats for a ZIP/area."""
        s = await prov.market_stats(area)
        return json.dumps(s.to_dict() if s else {"error": "no market data"}, indent=2)

    @mcp.resource("realestate://area/{area}/report")
    async def area_report_resource(area: str) -> str:
        """Full area/neighborhood report."""
        a = await prov.get_area(area)
        return json.dumps(a.to_dict() if a else {"error": f"no area '{area}'"}, indent=2)

    @mcp.resource("realestate://saved-search/{search_id}/results")
    async def saved_search_results_resource(search_id: str) -> str:
        """Current results for a saved search."""
        from tools._common import build_criteria
        s = store.get(search_id)
        if not s:
            return json.dumps({"error": f"no saved search '{search_id}'"})
        cr = s.criteria
        c = build_criteria(location=cr.get("location"), min_price=cr.get("min_price"),
                           max_price=cr.get("max_price"), beds_min=cr.get("beds_min"),
                           property_type=cr.get("property_type"),
                           status=cr.get("status", "for_sale"), limit=25)
        items, total = (await prov.search_rentals(c) if c.status == "for_rent"
                        else await prov.search_listings(c))
        return json.dumps({"saved_search": s.name, "total": total,
                           "properties": [i.to_dict() for i in items]}, indent=2)
