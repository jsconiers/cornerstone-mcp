"""Meta tools: in-server discovery of the tool catalog."""
from __future__ import annotations

import json
from typing import Annotated, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def register_meta_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="catalog", annotations={"title": "Tool Catalog", **RO})
    async def catalog(
        query: Annotated[Optional[str], Field(description="Filter: only tools whose name or summary contains this text")] = None,
        limit: Annotated[int, Field(description="Max tools to return", ge=1, le=500)] = 250,
    ) -> str:
        """List this server's tools (name + one-line summary), optionally filtered by a keyword.

        A discovery aid for the full tool set: pass a query like 'rent', 'tax', or 'flood' to find
        relevant tools, or call with no query for the complete catalog.
        """
        try:
            items = []
            for t in mcp._tool_manager.list_tools():
                desc = (t.description or "").strip().split(chr(10))[0]
                items.append({"name": t.name, "summary": desc})
            items.sort(key=lambda x: x["name"])
            total = len(items)
            if query:
                q = query.lower()
                items = [it for it in items if q in it["name"].lower() or q in it["summary"].lower()]
            return json.dumps({"total_tools": total, "matched": len(items), "query": query,
                               "tools": items[:limit]}, indent=2)
        except Exception as e:
            return handle_provider_error(e)
