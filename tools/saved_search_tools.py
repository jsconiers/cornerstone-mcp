"""Saved-search tools: persist criteria and re-run them on demand."""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from tools._common import build_criteria, to_response_format, PROPERTY_TYPES, SORTS
from utils import format_collection, handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
DEL = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False}


def register_saved_search_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider
    store = ctx.store

    @mcp.tool(name="create_saved_search", annotations={"title": "Create Saved Search", **WRITE})
    async def create_saved_search(
        name: Annotated[str, Field(description="A label for this search, e.g. 'Smyrna 4BR under 450k'", min_length=1)],
        location: Annotated[Optional[str], Field(description="City/area or ZIP")] = None,
        min_price: Annotated[Optional[int], Field(ge=0)] = None,
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        beds_min: Annotated[Optional[float], Field(ge=0)] = None,
        baths_min: Annotated[Optional[float], Field(ge=0)] = None,
        property_type: Annotated[Optional[Literal[PROPERTY_TYPES]], Field()] = None,
        sort: Literal[SORTS] = "newest",
        status: Literal["for_sale", "for_rent"] = "for_sale",
    ) -> str:
        """Save a set of search criteria under a name so it can be re-run later.

        This is the only stateful tool group; searches persist to a JSON file when
        REALESTATE_SAVED_SEARCH_PATH is configured, otherwise they live for the
        session.

        Returns: the created saved search {id, name, criteria, created_at_iso} JSON.
        """
        try:
            criteria = {"location": location, "min_price": min_price, "max_price": max_price,
                        "beds_min": beds_min, "baths_min": baths_min, "property_type": property_type,
                        "sort": sort, "status": status}
            s = store.create(name=name, criteria={k: v for k, v in criteria.items() if v is not None})
            return json.dumps(s.to_dict(), indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="list_saved_searches", annotations={"title": "List Saved Searches", **RO})
    async def list_saved_searches() -> str:
        """List all saved searches, newest first.

        Returns: {count, saved_searches:[{id, name, criteria, created_at_iso}]} JSON.
        """
        try:
            items = [s.to_dict() for s in store.list()]
            return json.dumps({"count": len(items), "saved_searches": items}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="run_saved_search", annotations={"title": "Run Saved Search", **RO})
    async def run_saved_search(
        search_id: Annotated[str, Field(description="Saved search id", min_length=1)],
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        offset: Annotated[int, Field(ge=0)] = 0,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Execute a saved search by id and return current matching listings.

        Returns: JSON/Markdown ``properties`` list with pagination metadata, or an
        error if the id is unknown.
        """
        try:
            s = store.get(search_id)
            if not s:
                return f"Error: No saved search with id '{search_id}'."
            cr = s.criteria
            c = build_criteria(location=cr.get("location"), min_price=cr.get("min_price"),
                               max_price=cr.get("max_price"), beds_min=cr.get("beds_min"),
                               baths_min=cr.get("baths_min"), property_type=cr.get("property_type"),
                               sort=cr.get("sort", "newest"), status=cr.get("status", "for_sale"),
                               limit=limit, offset=offset)
            if c.status == "for_rent":
                items, total = await prov.search_rentals(c)
            else:
                items, total = await prov.search_listings(c)
            meta = {"total": total, "count": len(items), "offset": offset, "limit": limit,
                    "has_more": offset + len(items) < total,
                    "next_offset": offset + len(items) if offset + len(items) < total else None}
            return format_collection([i.to_dict() for i in items], meta,
                                     to_response_format(response_format), f"Saved search: {s.name}")
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="delete_saved_search", annotations={"title": "Delete Saved Search", **DEL})
    async def delete_saved_search(
        search_id: Annotated[str, Field(description="Saved search id to delete", min_length=1)],
    ) -> str:
        """Delete a saved search by id.

        Returns: {deleted: bool, search_id} JSON.
        """
        try:
            ok = store.delete(search_id)
            return json.dumps({"deleted": ok, "search_id": search_id}, indent=2)
        except Exception as e:
            return handle_provider_error(e)
