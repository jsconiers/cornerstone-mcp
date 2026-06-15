"""Monitoring tools: detect what changed in a saved search since it last ran."""
from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import Field

from context import ServerContext
from tools._common import build_criteria
from utils import handle_provider_error

WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}


def register_monitoring_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider
    store = ctx.store

    @mcp.tool(name="saved_search_diff", annotations={"title": "Saved Search Diff", **WRITE})
    async def saved_search_diff(
        search_id: Annotated[str, Field(description="Saved search id to re-run and diff", min_length=1)],
        update_snapshot: Annotated[bool, Field(description="Record this run as the new baseline")] = True,
    ) -> str:
        """Re-run a saved search and report what's new, removed, or price-changed.

        Compares the current matches against the snapshot stored from the last run
        (ids + prices), then optionally updates the baseline. On the first run
        everything is 'new'. Use to monitor an area without re-reading the full list.

        Returns JSON {saved_search, total, new, removed, price_changed,
        first_run, snapshot_updated}.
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
                               limit=200)
            items, total = (await prov.search_rentals(c) if c.status == "for_rent"
                            else await prov.search_listings(c))
            current = {i.id: i for i in items}
            prev_ids = set(s.last_seen_ids or [])
            first_run = s.last_run is None

            new_ids = [i for i in current if i not in prev_ids]
            removed_ids = [i for i in prev_ids if i not in current]
            # price-change detection uses the prior snapshot prices when present
            prev_prices = (s.criteria.get("_prices") or {}) if isinstance(s.criteria, dict) else {}
            price_changed = []
            for pid, lst in current.items():
                old = prev_prices.get(pid)
                if old is not None and lst.price is not None and old != lst.price:
                    price_changed.append({"id": pid, "old_price": old, "new_price": lst.price,
                                          "delta": lst.price - old})

            new_list = [current[i].to_dict() for i in new_ids]
            result = {
                "saved_search": s.name, "total": total, "first_run": first_run,
                "new": new_list, "new_count": len(new_list),
                "removed": removed_ids, "removed_count": len(removed_ids),
                "price_changed": price_changed,
            }
            if update_snapshot:
                store.update_snapshot(search_id, list(current.keys()))
                # stash current prices alongside criteria for next-run delta detection
                s.criteria["_prices"] = {pid: lst.price for pid, lst in current.items()
                                         if lst.price is not None}
                result["snapshot_updated"] = True
            else:
                result["snapshot_updated"] = False
            return json.dumps(result, indent=2)
        except Exception as e:
            return handle_provider_error(e)
