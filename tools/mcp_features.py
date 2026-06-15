"""MCP protocol-feature demonstrations: argument completions, sampling,
elicitation, progress + logging, and structured (typed) output.

Each tool that depends on a client capability (sampling, elicitation) degrades
gracefully when the connected client doesn't support it, so the server is useful
everywhere and remains testable offline.
"""
from __future__ import annotations

import json
from typing import Annotated, List, Optional

from pydantic import BaseModel, Field

import mcp.types as types
from mcp.server.fastmcp import Context

from context import ServerContext

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

# A few ZIPs/areas the metro mock knows; used to seed completions.
_KNOWN_AREAS = ["Smyrna", "Mableton", "Vinings", "Austell", "Cumberland", "Marietta"]
_KNOWN_ZIPS = ["30080", "30082", "30126", "30168", "30127", "30339"]


def suggest_completions(arg_name: str, partial: str, areas: List[str],
                        ids: List[str]) -> List[str]:
    """Pure completion logic (testable without the protocol).

    Picks a candidate pool from the argument name, then prefix-filters by the
    partial value (case-insensitive).
    """
    name = (arg_name or "").lower()
    partial_l = (partial or "").lower()
    if "property_id" in name or name in ("id", "property_ids"):
        pool = ids
    elif "zip" in name:
        pool = _KNOWN_ZIPS
    elif any(k in name for k in ("area", "location", "center", "commute", "destination", "origin")):
        pool = sorted(set(areas) | set(_KNOWN_AREAS))
    else:
        pool = []
    if partial_l:
        pool = [p for p in pool if p.lower().startswith(partial_l)]
    return pool[:25]


class BuyerIntake(BaseModel):
    """Elicitation schema for missing buyer criteria."""
    location: str = Field(description="City/area or ZIP to search")
    max_price: int = Field(description="Maximum price in USD")
    beds_min: int = Field(default=3, description="Minimum bedrooms")


class MarketSnapshot(BaseModel):
    """Typed market snapshot returned as structured output (with an output schema)."""
    area: str
    median_sale_price: Optional[int] = None
    median_ppsf: Optional[int] = None
    median_dom: Optional[int] = None
    months_supply: Optional[float] = None
    yoy_price_change_pct: Optional[float] = None
    market_balance: str = "unknown"


def register_mcp_feature_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    # ---- Completions: autocomplete prompt/resource-template arguments --------
    @mcp.completion()
    async def handle_completion(ref, argument, context):
        try:
            areas = [a.name for a in await prov.list_areas()]
        except Exception:
            areas = []
        try:
            items, _ = await prov.search_listings(_all_for_sale())
            ids = [i.id for i in items]
        except Exception:
            ids = []
        values = suggest_completions(getattr(argument, "name", ""),
                                     getattr(argument, "value", ""), areas, ids)
        if not values:
            return None
        return types.Completion(values=values, total=len(values), hasMore=False)

    # ---- Sampling: ask the client's LLM to draft copy (fallback to template) -
    @mcp.tool(name="generate_listing_description", annotations={"title": "Generate Listing Description", **RO})
    async def generate_listing_description(
        property_id: Annotated[str, Field(description="Listing id to describe", min_length=1)],
        tone: Annotated[str, Field(description="Desired tone, e.g. 'professional', 'warm'")] = "professional",
        ctx: Context = None,
    ) -> str:
        """Draft a marketing description for a listing using MCP sampling.

        Asks the connected client's LLM (via sampling) to write the copy; if the
        client doesn't support sampling, returns a deterministic template built from
        the listing's facts. Returns JSON {property_id, description, method}.
        """
        lst = await prov.get_listing(property_id)
        if not lst:
            return f"Error: No property found with id '{property_id}'."
        facts = (f"{lst.beds}-bed/{lst.baths}-bath {lst.property_type.replace('_', ' ')} "
                 f"at {lst.address}, {lst.sqft} sqft, built {lst.year_built}, "
                 f"listed at {lst.price}.")
        # Try sampling first.
        if ctx is not None:
            try:
                msg = types.SamplingMessage(
                    role="user",
                    content=types.TextContent(
                        type="text",
                        text=f"Write a {tone}, MLS-ready 2-3 sentence listing description. "
                             f"Facts: {facts} No fair-housing-sensitive language."))
                result = await ctx.session.create_message(
                    messages=[msg], max_tokens=200,
                    system_prompt="You are a real-estate copywriter.")
                text = result.content.text if hasattr(result.content, "text") else str(result.content)
                return json.dumps({"property_id": property_id, "description": text.strip(),
                                   "method": "sampling"}, indent=2)
            except Exception:
                pass
        # Fallback template.
        feat = []
        if lst.year_built and lst.year_built >= 2010:
            feat.append("newer construction")
        if lst.hoa_fee:
            feat.append("HOA community")
        extra = (" Features " + ", ".join(feat) + ".") if feat else ""
        desc = (f"Welcome to this {lst.beds}-bedroom, {lst.baths}-bath "
                f"{lst.property_type.replace('_', ' ')} in {lst.city}, offering {lst.sqft} sqft "
                f"of living space.{extra} Conveniently located with easy access to the area's "
                f"amenities and commute routes.")
        return json.dumps({"property_id": property_id, "description": desc,
                           "method": "fallback_template"}, indent=2)

    # ---- Elicitation: request missing criteria interactively ----------------
    @mcp.tool(name="guided_buyer_intake", annotations={"title": "Guided Buyer Intake", **RO})
    async def guided_buyer_intake(
        location: Annotated[Optional[str], Field(description="City/area or ZIP")] = None,
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        beds_min: Annotated[Optional[int], Field(ge=0)] = None,
        ctx: Context = None,
    ) -> str:
        """Collect buyer criteria via MCP elicitation, then run an initial search.

        If criteria are missing and the client supports elicitation, prompts the user
        for them; otherwise returns a structured request for the needed fields. With
        criteria in hand, runs filter-style search and returns the first matches.
        Returns JSON.
        """
        if (location is None or max_price is None) and ctx is not None:
            try:
                res = await ctx.elicit(
                    message="Tell me your search criteria to get started.",
                    schema=BuyerIntake)
                if getattr(res, "action", None) == "accept" and res.data:
                    location = res.data.location
                    max_price = res.data.max_price
                    beds_min = res.data.beds_min
                else:
                    return json.dumps({"status": "cancelled",
                                       "note": "User declined or cancelled intake."}, indent=2)
            except Exception:
                pass
        if location is None or max_price is None:
            return json.dumps({
                "status": "needs_input",
                "required": ["location", "max_price"],
                "optional": ["beds_min"],
                "note": "Client did not support elicitation; pass these as arguments.",
            }, indent=2)
        from tools._common import build_criteria
        c = build_criteria(location=location, max_price=max_price, beds_min=beds_min,
                           status="for_sale", sort="price_asc", limit=10)
        items, total = await prov.search_listings(c)
        return json.dumps({
            "status": "ok",
            "criteria": {"location": location, "max_price": max_price, "beds_min": beds_min},
            "total": total,
            "properties": [i.to_dict() for i in items],
        }, indent=2)

    # ---- Progress + logging: long-running work with notifications -----------
    @mcp.tool(name="bulk_area_analysis", annotations={"title": "Bulk Area Analysis", **RO})
    async def bulk_area_analysis(
        area: Annotated[str, Field(description="City/area or ZIP to analyze")],
        ctx: Context = None,
    ) -> str:
        """Analyze every active listing in an area, emitting progress and log events.

        Iterates the area's listings (reporting MCP progress and logging each step
        when a client is connected) and returns aggregate stats. Demonstrates
        progress notifications + structured logging. Returns JSON.
        """
        from tools._common import build_criteria
        c = build_criteria(location=area, status="for_sale", limit=200)
        items, _ = await prov.search_listings(c)
        n = len(items)
        prices, ppsf = [], []
        for idx, lst in enumerate(items, start=1):
            if lst.price:
                prices.append(lst.price)
            if lst.price_per_sqft:
                ppsf.append(lst.price_per_sqft)
            if ctx is not None:
                try:
                    await ctx.report_progress(progress=idx, total=n,
                                              message=f"Analyzed {lst.id}")
                    await ctx.info(f"Analyzed {lst.id} ({idx}/{n})")
                except Exception:
                    pass
        return json.dumps({
            "area": area, "analyzed": n,
            "avg_price": round(sum(prices) / len(prices)) if prices else None,
            "avg_price_per_sqft": round(sum(ppsf) / len(ppsf), 2) if ppsf else None,
            "min_price": min(prices) if prices else None,
            "max_price": max(prices) if prices else None,
        }, indent=2)

    # ---- Structured output: typed result with an output schema --------------
    @mcp.tool(name="market_snapshot", annotations={"title": "Market Snapshot (structured)", **RO})
    async def market_snapshot(
        area: Annotated[str, Field(description="ZIP/area")],
    ) -> MarketSnapshot:
        """Return a typed market snapshot as MCP structured output (with output schema).

        Unlike the JSON-string tools, this returns a typed model so the client gets
        a machine-readable structured result and a generated output schema.
        """
        s = await prov.market_stats(area)
        if not s:
            return MarketSnapshot(area=area)
        ms = s.months_supply
        balance = ("seller's market" if (ms is not None and ms < 4)
                   else "buyer's market" if (ms is not None and ms > 6)
                   else "balanced market" if ms is not None else "unknown")
        return MarketSnapshot(
            area=s.area, median_sale_price=s.median_sale_price, median_ppsf=s.median_ppsf,
            median_dom=s.median_dom, months_supply=ms,
            yoy_price_change_pct=s.yoy_price_change_pct, market_balance=balance)


def _all_for_sale():
    from providers.base import SearchCriteria
    return SearchCriteria(status="for_sale", limit=100)
