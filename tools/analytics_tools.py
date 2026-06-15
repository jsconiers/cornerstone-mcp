"""Listing analytics tools: side-by-side comparison, new inventory, value ranking."""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from tools._common import build_criteria, to_response_format
from utils import (format_collection, handle_provider_error, money, num, ResponseFormat)

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_analytics_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="compare_listings", annotations={"title": "Compare Listings", **RO})
    async def compare_listings(
        property_ids: Annotated[str, Field(description="Comma-separated listing ids, e.g. 'GA1001, GA1003, GA1006'")],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Compare multiple listings side by side and highlight the standouts.

        Pulls each id, normalizes them, and flags the cheapest, best price-per-sqft,
        newest (lowest days-on-market), and largest. Unknown ids are reported.
        Returns JSON {count, listings, highlights, missing} or a Markdown table.
        """
        try:
            ids = [i.strip() for i in property_ids.split(",") if i.strip()]
            if not ids:
                return "Error: Provide at least one property id."
            rows, missing = [], []
            for pid in ids:
                lst = await prov.get_listing(pid)
                if lst:
                    rows.append(lst.to_dict())
                else:
                    missing.append(pid)
            if not rows:
                return f"Error: None of these ids were found: {property_ids}."

            def _min(key):
                vals = [r for r in rows if r.get(key) is not None]
                return min(vals, key=lambda r: r[key])["id"] if vals else None

            def _max(key):
                vals = [r for r in rows if r.get(key) is not None]
                return max(vals, key=lambda r: r[key])["id"] if vals else None

            highlights = {
                "cheapest": _min("price"),
                "best_price_per_sqft": _min("price_per_sqft"),
                "newest": _min("days_on_market"),
                "largest": _max("sqft"),
            }
            if response_format == "json":
                return json.dumps({"count": len(rows), "listings": rows,
                                   "highlights": highlights, "missing": missing}, indent=2)
            head = ("| Id | Address | Price | $/sqft | Beds/Baths | Sqft | DOM |\n"
                    "|---|---|---|---|---|---|---|")
            body = [f"| {r['id']} | {r['address']} | {money(r.get('price'))} "
                    f"| {money(r.get('price_per_sqft'))} | {r.get('beds','n/a')}/{r.get('baths','n/a')} "
                    f"| {num(r.get('sqft'))} | {r.get('days_on_market','n/a')} |" for r in rows]
            tail = (f"\n\n**Cheapest**: {highlights['cheapest']} · "
                    f"**Best $/sqft**: {highlights['best_price_per_sqft']} · "
                    f"**Newest**: {highlights['newest']} · **Largest**: {highlights['largest']}")
            extra = f"\n\n_Not found: {', '.join(missing)}_" if missing else ""
            return "# Listing comparison\n\n" + head + "\n" + "\n".join(body) + tail + extra
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="new_listings", annotations={"title": "New Listings", **RO})
    async def new_listings(
        area: Annotated[str, Field(description="City/area or ZIP")],
        max_days_on_market: Annotated[int, Field(description="Only listings on market <= this many days", ge=1, le=365)] = 14,
        status: Literal["for_sale", "for_rent"] = "for_sale",
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Surface fresh inventory: listings on the market for <= N days, newest first.

        Useful for monitoring an area for new arrivals. Returns JSON/Markdown with a
        ``properties`` list (each annotated with days_on_market) and pagination meta.
        """
        try:
            c = build_criteria(location=area, status=status, sort="newest", limit=200)
            items, _ = (await prov.search_rentals(c) if status == "for_rent"
                        else await prov.search_listings(c))
            fresh = [l for l in items if l.days_on_market is not None
                     and l.days_on_market <= max_days_on_market][:limit]
            meta = {"total": len(fresh), "count": len(fresh), "offset": 0, "limit": limit,
                    "has_more": False, "next_offset": None, "max_days_on_market": max_days_on_market}
            return format_collection([l.to_dict() for l in fresh], meta,
                                     to_response_format(response_format),
                                     f"New listings in {area} (<= {max_days_on_market} DOM)")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="rank_by_value", annotations={"title": "Rank By Value", **RO})
    async def rank_by_value(
        area: Annotated[str, Field(description="City/area or ZIP")],
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        beds_min: Annotated[Optional[float], Field(ge=0)] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
    ) -> str:
        """Rank for-sale listings by value vs the area's median price-per-sqft.

        Pulls the area's market $/sqft, then scores each listing's $/sqft against it;
        a positive discount_pct means it's priced below the area norm (a potential
        deal). Sorted by discount descending. Listings without sqft are skipped.
        Returns JSON.
        """
        try:
            stats = await prov.market_stats(area)
            median_ppsf = stats.median_ppsf if stats else None
            c = build_criteria(location=area, max_price=max_price, beds_min=beds_min,
                               status="for_sale", limit=200)
            items, _ = await prov.search_listings(c)
            ranked = []
            for l in items:
                ppsf = l.price_per_sqft
                if ppsf is None:
                    continue
                discount = (round((median_ppsf - ppsf) / median_ppsf * 100, 1)
                            if median_ppsf else None)
                ranked.append({"id": l.id, "address": l.address, "price": l.price,
                               "price_per_sqft": ppsf, "beds": l.beds, "baths": l.baths,
                               "sqft": l.sqft, "days_on_market": l.days_on_market,
                               "discount_vs_area_pct": discount})
            ranked.sort(key=lambda r: (r["discount_vs_area_pct"] is None,
                                       -(r["discount_vs_area_pct"] or 0)))
            ranked = ranked[:limit]
            return json.dumps({"area": stats.area if stats else area,
                               "area_median_ppsf": median_ppsf,
                               "count": len(ranked), "ranked": ranked,
                               "note": "Positive discount_vs_area_pct = priced below area $/sqft."},
                              indent=2)
        except Exception as e:
            return handle_provider_error(e)
