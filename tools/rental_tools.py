"""Rental tools: rental search, rental detail, rental market stats."""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from tools._common import build_criteria, to_response_format, PROPERTY_TYPES
from utils import format_collection, handle_provider_error, ResponseFormat, listing_to_markdown

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_rental_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="search_rentals", annotations={"title": "Search Rentals", **RO})
    async def search_rentals(
        location: Annotated[str, Field(description="City/area or ZIP")],
        max_rent: Annotated[Optional[int], Field(description="Max monthly rent USD", ge=0)] = None,
        beds_min: Annotated[Optional[float], Field(ge=0)] = None,
        property_type: Annotated[Optional[Literal[PROPERTY_TYPES]], Field()] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        offset: Annotated[int, Field(ge=0)] = 0,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Search active long-term rental listings by location.

        Returns: JSON/Markdown with pagination metadata and a ``properties`` list;
        the unified ``price`` field carries monthly rent for rentals.
        """
        try:
            c = build_criteria(location=location, max_price=max_rent, beds_min=beds_min,
                               property_type=property_type, status="for_rent",
                               limit=limit, offset=offset)
            items, total = await prov.search_rentals(c)
            meta = {"total": total, "count": len(items), "offset": offset, "limit": limit,
                    "has_more": offset + len(items) < total,
                    "next_offset": offset + len(items) if offset + len(items) < total else None}
            return format_collection([i.to_dict() for i in items], meta,
                                     to_response_format(response_format), f"Rentals in {location}")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="get_rental", annotations={"title": "Get Rental Details", **RO})
    async def get_rental(
        property_id: Annotated[str, Field(min_length=1)],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Get details for a single rental listing by id.

        Returns: a property object (JSON) or card (Markdown); error if not found.
        """
        try:
            lst = await prov.get_listing(property_id)
            if not lst:
                return f"Error: No rental found with id '{property_id}'."
            d = lst.to_dict()
            return json.dumps(d, indent=2) if response_format == "json" else listing_to_markdown(d)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="rental_market_stats", annotations={"title": "Rental Market Stats", **RO})
    async def rental_market_stats(
        area: Annotated[str, Field(description="ZIP or area")],
        beds: Annotated[Optional[int], Field(description="Bedroom count to estimate typical rent for", ge=0, le=10)] = 3,
    ) -> str:
        """Summarize the rental market for an area using a representative rent estimate.

        Returns: {area, sample_beds, estimated_rent, low, high, source} JSON.
        """
        try:
            v = await prov.estimate_rent(f"{beds}BR in {area}")
            if not v:
                return f"No rental market data for '{area}'."
            return json.dumps({"area": area, "sample_beds": beds, "estimated_rent": v.value,
                               "low": v.low, "high": v.high, "source": v.source}, indent=2)
        except Exception as e:
            return handle_provider_error(e)
