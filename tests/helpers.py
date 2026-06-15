"""Test helpers for invoking FastMCP tools/resources/prompts uniformly."""
from __future__ import annotations

import json
from typing import Any


def _content_text(result: Any) -> str:
    # FastMCP call_tool returns (content_list, meta) in current SDK; tolerate variants.
    if isinstance(result, tuple):
        content = result[0]
    elif hasattr(result, "content"):
        content = result.content
    else:
        content = result
    first = content[0]
    return first.text if hasattr(first, "text") else str(first)


async def call_text(server, tool, **args) -> str:
    res = await server.call_tool(tool, args)
    return _content_text(res)


async def call_json(server, tool, **args) -> Any:
    return json.loads(await call_text(server, tool, **args))


async def read_resource_text(server, uri: str) -> str:
    res = await server.read_resource(uri)
    item = res[0]
    return item.content if hasattr(item, "content") else str(item)


async def read_resource_json(server, uri: str) -> Any:
    return json.loads(await read_resource_text(server, uri))


async def prompt_text(server, prompt, **args) -> str:
    res = await server.get_prompt(prompt, args)
    return res.messages[0].content.text
