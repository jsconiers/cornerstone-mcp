"""Property search, lookup, comparables, and history tools."""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from tools._common import record_call
from tools._common import build_criteria, to_response_format, PROPERTY_TYPES, SORTS
from utils import format_collection, handle_provider_error, ResponseFormat, paginate

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_property_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="search_properties", annotations={"title": "Search Properties", **RO})
    async def search_properties(
        location: Annotated[str, Field(description="City/area or ZIP, e.g. 'Smyrna, GA' or '30080'")],
        keywords: Annotated[Optional[str], Field(description="Optional free-text, e.g. 'fenced yard'")] = None,
        max_price: Annotated[Optional[int], Field(description="Max price in USD", ge=0)] = None,
        min_price: Annotated[Optional[int], Field(description="Min price in USD", ge=0)] = None,
        limit: Annotated[int, Field(description="Max results (1-50)", ge=1, le=50)] = 25,
        offset: Annotated[int, Field(description="Pagination offset", ge=0)] = 0,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Search active for-sale listings by location with optional keyword and price bounds.

        Use for a quick location-first search. For multi-criteria filtering (beds,
        baths, sqft, property type) use ``filter_properties`` instead.

        Returns: JSON or Markdown with pagination metadata (total, count, offset,
        has_more, next_offset) and a ``properties`` list. Each property includes
        id, address, price, price_per_sqft, beds, baths, sqft, year_built,
        days_on_market, source, and url.
        """
        try:
            c = build_criteria(location=location, keywords=keywords, min_price=min_price,
                               max_price=max_price, status="for_sale", limit=limit, offset=offset)
            items, total = await prov.search_listings(c)
            meta = {"total": total, "count": len(items), "offset": offset, "limit": limit,
                    "has_more": offset + len(items) < total,
                    "next_offset": offset + len(items) if offset + len(items) < total else None}
            return format_collection([i.to_dict() for i in items], meta,
                                     to_response_format(response_format),
                                     f"For-sale properties in {location}")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="filter_properties", annotations={"title": "Filter Properties", **RO})
    async def filter_properties(
        location: Annotated[Optional[str], Field(description="City/area or ZIP")] = None,
        min_price: Annotated[Optional[int], Field(ge=0)] = None,
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        beds_min: Annotated[Optional[float], Field(description="Minimum bedrooms", ge=0)] = None,
        baths_min: Annotated[Optional[float], Field(description="Minimum bathrooms", ge=0)] = None,
        property_type: Annotated[Optional[Literal[PROPERTY_TYPES]], Field(description="Property type")] = None,
        min_sqft: Annotated[Optional[int], Field(ge=0)] = None,
        max_sqft: Annotated[Optional[int], Field(ge=0)] = None,
        sort: Literal[SORTS] = "relevance",
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        offset: Annotated[int, Field(ge=0)] = 0,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Filter for-sale listings by full structured criteria (beds, baths, sqft, type, price).

        This is the workhorse search. All filters are optional and combine with AND.
        ``sort`` accepts relevance, price_asc, price_desc, or newest.

        Returns: JSON/Markdown with pagination metadata and a ``properties`` list
        (same schema as search_properties).
        """
        try:
            c = build_criteria(location=location, min_price=min_price, max_price=max_price,
                               beds_min=beds_min, baths_min=baths_min, property_type=property_type,
                               min_sqft=min_sqft, max_sqft=max_sqft, sort=sort, status="for_sale",
                               limit=limit, offset=offset)
            items, total = await prov.search_listings(c)
            meta = {"total": total, "count": len(items), "offset": offset, "limit": limit,
                    "has_more": offset + len(items) < total,
                    "next_offset": offset + len(items) if offset + len(items) < total else None}
            return format_collection([i.to_dict() for i in items], meta,
                                     to_response_format(response_format), "Filtered properties")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="get_property", annotations={"title": "Get Property Details", **RO})
    async def get_property(
        property_id: Annotated[str, Field(description="Listing id from a search result", min_length=1)],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Get full details for one listing by its id.

        Returns: a single property object (JSON) or a formatted card (Markdown).
        Returns an error string if the id is not found.
        """
        try:
            lst = await record_call(ctx, "get_listing", property_id)
            if not lst:
                return f"Error: No property found with id '{property_id}'."
            d = lst.to_dict()
            if to_response_format(response_format) == ResponseFormat.JSON:
                return json.dumps(d, indent=2)
            from utils import listing_to_markdown
            extra = f"\n\n> {d['description']}" if d.get("description") else ""
            return listing_to_markdown(d) + extra
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="properties_by_area", annotations={"title": "Properties By Area", **RO})
    async def properties_by_area(
        area: Annotated[str, Field(description="City or ZIP to list everything available in")],
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        offset: Annotated[int, Field(ge=0)] = 0,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """List all for-sale properties in a given area, sorted newest-first.

        Returns: JSON/Markdown with pagination metadata and a ``properties`` list.
        """
        try:
            c = build_criteria(location=area, status="for_sale", sort="newest",
                               limit=limit, offset=offset)
            items, total = await prov.search_listings(c)
            meta = {"total": total, "count": len(items), "offset": offset, "limit": limit,
                    "has_more": offset + len(items) < total,
                    "next_offset": offset + len(items) if offset + len(items) < total else None}
            return format_collection([i.to_dict() for i in items], meta,
                                     to_response_format(response_format), f"Properties in {area}")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="find_comparables", annotations={"title": "Find Comparable Sales", **RO})
    async def find_comparables(
        property_id: Annotated[str, Field(description="Subject listing id", min_length=1)],
        limit: Annotated[int, Field(description="Number of comps (1-15)", ge=1, le=15)] = 5,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Find comparable properties for a subject listing, scored by similarity.

        Each comp includes a similarity score (0-1) and distance in miles. Use to
        sanity-check a list price or build a CMA.

        Returns: JSON/Markdown ``comparables`` list ordered by similarity desc.
        """
        try:
            comps = await prov.find_comps(property_id, limit=limit)
            if not comps:
                return f"No comparables found for '{property_id}'."
            data = [c.to_dict() for c in comps]
            meta = {"total": len(data), "count": len(data), "offset": 0, "limit": limit,
                    "has_more": False, "next_offset": None}
            return format_collection(data, meta, to_response_format(response_format),
                                     f"Comparables for {property_id}", key="comparables")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="find_similar_properties", annotations={"title": "Find Similar Listings", **RO})
    async def find_similar_properties(
        property_id: Annotated[str, Field(description="Reference listing id", min_length=1)],
        limit: Annotated[int, Field(ge=1, le=25)] = 10,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Find other active listings whose profile resembles a reference listing.

        Differs from find_comparables: this re-runs a live search using the
        reference's area, price band (+/-15%), and bed count to surface things you
        could actually go see, not valuation comps.

        Returns: JSON/Markdown ``properties`` list.
        """
        try:
            ref = await prov.get_listing(property_id)
            if not ref:
                return f"Error: No property found with id '{property_id}'."
            band = ref.price or 0
            c = build_criteria(location=f"{ref.city}, {ref.state}",
                               min_price=int(band * 0.85) if band else None,
                               max_price=int(band * 1.15) if band else None,
                               beds_min=ref.beds, property_type=ref.property_type,
                               status=ref.status, sort="price_asc", limit=limit + 1)
            items, _ = await prov.search_listings(c)
            items = [i for i in items if i.id != ref.id][:limit]
            meta = {"total": len(items), "count": len(items), "offset": 0, "limit": limit,
                    "has_more": False, "next_offset": None}
            return format_collection([i.to_dict() for i in items], meta,
                                     to_response_format(response_format),
                                     f"Listings similar to {ref.address}")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="get_price_history", annotations={"title": "Get Price History", **RO})
    async def get_price_history(
        property_id: Annotated[str, Field(min_length=1)],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Get the listing/price-change/sale history for a property.

        Returns: JSON list of {date, event, price} or a Markdown timeline.
        """
        try:
            events = await record_call(ctx, "price_history", property_id)
            if not events:
                return f"No price history available for '{property_id}'."
            data = [e.to_dict() for e in events]
            if to_response_format(response_format) == ResponseFormat.JSON:
                return json.dumps({"property_id": property_id, "history": data}, indent=2)
            from utils import money
            lines = [f"# Price history — {property_id}", ""]
            lines += [f"- **{e['date']}** · {e['event']} · {money(e['price'])}" for e in data]
            return "\n".join(lines)
        except Exception as e:
            return handle_provider_error(e)
