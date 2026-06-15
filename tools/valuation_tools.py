"""Valuation tools: sale AVM, rent AVM, value range, and market comparison."""
from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import Field

from context import ServerContext
from tools._common import record_call
from utils import handle_provider_error, ResponseFormat, money, now_iso

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def _valuation_md(v: dict) -> str:
    kind = "Estimated value" if v["kind"] == "sale" else "Estimated rent"
    unit = "" if v["kind"] == "sale" else "/mo"
    return "\n".join([
        f"# {kind} — {v['address']}",
        f"- **{kind}**: {money(v['value'])}{unit}",
        f"- **Range**: {money(v['low'])} – {money(v['high'])}{unit}",
        f"- **Confidence**: {v['confidence'] * 100:.0f}%",
        f"- _source={v['source']} · as of {v['as_of']}_",
    ])


def register_valuation_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="estimate_property_value", annotations={"title": "Estimate Sale Value", **RO})
    async def estimate_property_value(
        address: Annotated[str, Field(description="Full street address, e.g. '1423 Spring Rd SE, Smyrna, GA 30080'", min_length=4)],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Estimate the market sale value (AVM) for an address.

        Returns: {address, kind:'sale', value, low, high, confidence, as_of,
        source} as JSON, or a formatted card.
        """
        try:
            v = await record_call(ctx, "estimate_value", address)
            if not v:
                return f"No valuation available for '{address}'."
            return json.dumps(v.to_dict(), indent=2) if response_format == "json" else _valuation_md(v.to_dict())
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="estimate_rent_value", annotations={"title": "Estimate Rent", **RO})
    async def estimate_rent_value(
        address: Annotated[str, Field(min_length=4)],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Estimate the long-term monthly rent (AVM) for an address.

        Returns: {address, kind:'rent', value, low, high, confidence, ...} JSON or card.
        """
        try:
            v = await record_call(ctx, "estimate_rent", address)
            if not v:
                return f"No rent estimate available for '{address}'."
            return json.dumps(v.to_dict(), indent=2) if response_format == "json" else _valuation_md(v.to_dict())
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="get_value_range", annotations={"title": "Get Value Range", **RO})
    async def get_value_range(
        address: Annotated[str, Field(min_length=4)],
    ) -> str:
        """Return just the low/expected/high sale value band for an address (compact JSON).

        Returns: {address, low, expected, high, spread_pct}.
        """
        try:
            v = await record_call(ctx, "estimate_value", address)
            if not v:
                return f"No valuation available for '{address}'."
            spread = round((v.high - v.low) / v.value * 100, 1) if v.value else None
            return json.dumps({"address": v.address, "low": v.low, "expected": v.value,
                               "high": v.high, "spread_pct": spread}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="compare_to_market", annotations={"title": "Compare Value To Market", **RO})
    async def compare_to_market(
        address: Annotated[str, Field(min_length=4)],
        area: Annotated[str, Field(description="ZIP or area for the market benchmark, e.g. '30080'")],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Compare an address's estimated value against an area's median sale price.

        Combines estimate_property_value + market_stats and reports the delta.

        Returns: {address, estimated_value, area, median_sale_price,
        delta_vs_median, delta_pct} JSON, or a short Markdown summary.
        """
        try:
            v = await record_call(ctx, "estimate_value", address)
            stats = await prov.market_stats(area)
            if not v or not stats:
                return "Error: Need both a valuation and market stats; one was unavailable."
            median = stats.median_sale_price or stats.median_list_price
            delta = (v.value - median) if median else None
            pct = round(delta / median * 100, 1) if (median and delta is not None) else None
            payload = {"address": v.address, "estimated_value": v.value, "area": stats.area,
                       "median_sale_price": median, "delta_vs_median": delta, "delta_pct": pct,
                       "as_of": now_iso()}
            if response_format == "json":
                return json.dumps(payload, indent=2)
            verdict = "above" if (delta or 0) > 0 else "below"
            return (f"# Value vs market — {v.address}\n"
                    f"- **Estimated value**: {money(v.value)}\n"
                    f"- **{stats.area} median**: {money(median)}\n"
                    f"- **Delta**: {money(delta)} ({pct}% {verdict} the area median)")
        except Exception as e:
            return handle_provider_error(e)
