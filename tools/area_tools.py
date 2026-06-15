"""Area / neighborhood intelligence tools."""
from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error, money, num

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_area_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    async def _area_or_err(name: str):
        a = await prov.get_area(name)
        return a

    @mcp.tool(name="area_report", annotations={"title": "Area Report", **RO})
    async def area_report(
        area: Annotated[str, Field(description="Area/neighborhood name or ZIP, e.g. 'Smyrna'")],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Full neighborhood report: demographics, schools, walkability, amenities.

        Returns: an Area object (JSON) or a formatted brief (Markdown). Returns an
        error if the active provider has no area intelligence.
        """
        try:
            a = await _area_or_err(area)
            if not a:
                return f"No area report available for '{area}'."
            d = a.to_dict()
            if response_format == "json":
                return json.dumps(d, indent=2)
            lines = [f"# {d['name']}, {d['state']}", d.get("description") or "", "",
                     f"- **ZIPs**: {', '.join(d['zips'])}",
                     f"- **Population**: {num(d.get('population'))}",
                     f"- **Median household income**: {money(d.get('median_household_income'))}",
                     f"- **Median home value**: {money(d.get('median_home_value'))}",
                     f"- **School rating**: {d.get('school_rating','n/a')}/10",
                     f"- **Walk / Transit**: {d.get('walk_score','n/a')} / {d.get('transit_score','n/a')}"]
            am = d.get("amenities") or {}
            for cat, vals in am.items():
                if isinstance(vals, list):
                    lines.append(f"- **{cat.title()}**: {', '.join(map(str, vals))}")
            return "\n".join([x for x in lines if x is not None])
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="neighborhood_schools", annotations={"title": "Neighborhood Schools", **RO})
    async def neighborhood_schools(
        area: Annotated[str, Field(description="Area name or ZIP")],
    ) -> str:
        """Return the school rating and named schools for an area.

        Returns: {area, school_rating, schools[]} JSON.
        """
        try:
            a = await _area_or_err(area)
            if not a:
                return f"No school data for '{area}'."
            return json.dumps({"area": a.name, "school_rating": a.school_rating,
                               "schools": (a.amenities or {}).get("schools", [])}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="neighborhood_amenities", annotations={"title": "Neighborhood Amenities", **RO})
    async def neighborhood_amenities(
        area: Annotated[str, Field(description="Area name or ZIP")],
    ) -> str:
        """Return categorized amenities (parks, shopping, healthcare, schools) for an area.

        Returns: {area, amenities{...}} JSON.
        """
        try:
            a = await _area_or_err(area)
            if not a:
                return f"No amenity data for '{area}'."
            return json.dumps({"area": a.name, "amenities": a.amenities or {}}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="area_demographics", annotations={"title": "Area Demographics", **RO})
    async def area_demographics(
        area: Annotated[str, Field(description="Area name or ZIP")],
    ) -> str:
        """Return population, median household income, and median home value for an area.

        Returns: {area, population, median_household_income, median_home_value} JSON.
        """
        try:
            a = await _area_or_err(area)
            if not a:
                return f"No demographic data for '{area}'."
            return json.dumps({"area": a.name, "population": a.population,
                               "median_household_income": a.median_household_income,
                               "median_home_value": a.median_home_value}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="walkability_transit", annotations={"title": "Walkability & Transit", **RO})
    async def walkability_transit(
        area: Annotated[str, Field(description="Area name or ZIP")],
    ) -> str:
        """Return walk score and transit score (0-100) for an area.

        Returns: {area, walk_score, transit_score} JSON.
        """
        try:
            a = await _area_or_err(area)
            if not a:
                return f"No walkability data for '{area}'."
            return json.dumps({"area": a.name, "walk_score": a.walk_score,
                               "transit_score": a.transit_score}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="compare_neighborhoods", annotations={"title": "Compare Neighborhoods", **RO})
    async def compare_neighborhoods(
        areas: Annotated[str, Field(description="Comma-separated area names, e.g. 'Smyrna, Mableton, Vinings'")],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Compare multiple neighborhoods across price, schools, and walkability.

        Returns: list of area summaries (JSON) or a comparison table (Markdown).
        """
        try:
            names = [a.strip() for a in areas.split(",") if a.strip()]
            rows = []
            for nm in names:
                a = await prov.get_area(nm)
                if a:
                    rows.append(a.to_dict())
            if not rows:
                return f"No area data for any of: {areas}."
            if response_format == "json":
                return json.dumps({"count": len(rows), "areas": rows}, indent=2)
            head = ("| Area | Median home | Income | Schools | Walk | Transit |\n"
                    "|---|---|---|---|---|---|")
            body = [f"| {r['name']} | {money(r.get('median_home_value'))} "
                    f"| {money(r.get('median_household_income'))} | {r.get('school_rating','n/a')}/10 "
                    f"| {r.get('walk_score','n/a')} | {r.get('transit_score','n/a')} |" for r in rows]
            return "# Neighborhood comparison\n\n" + head + "\n" + "\n".join(body)
        except Exception as e:
            return handle_provider_error(e)
