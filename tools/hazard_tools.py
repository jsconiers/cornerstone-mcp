"""Hazard / livability data tools: FEMA National Risk Index (multi-hazard) and
EPA AirNow air quality. Both reach external services and degrade gracefully.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO_OPEN = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

NRI_HAZARDS = ["Avalanche", "Coastal Flooding", "Cold Wave", "Drought", "Earthquake", "Hail",
               "Heat Wave", "Hurricane", "Ice Storm", "Landslide", "Lightning", "Riverine Flooding",
               "Strong Wind", "Tornado", "Tsunami", "Volcanic Activity", "Wildfire", "Winter Weather"]


def register_hazard_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="fema_nri_risk", annotations={"title": "FEMA National Risk Index", **RO_OPEN})
    async def fema_nri_risk(
        address: Annotated[Optional[str], Field(description="Address to resolve to a county (or pass county_fips)")] = None,
        county_fips: Annotated[Optional[str], Field(description="5-digit county FIPS (skips geocoding)", min_length=5, max_length=5)] = None,
    ) -> str:
        """FEMA National Risk Index for a county: composite of 18 natural hazards.

        Resolves the county (via the address or a 5-digit FIPS), attempts a live NRI data pull, and
        always returns the official NRI county report and map links plus the hazard checklist. The
        FEMA NRI host is not reachable from every network; the report link always works in a browser.
        """
        try:
            import httpx
            fips = county_fips
            county_name = None
            if not fips:
                if not address:
                    return json.dumps({"error": "Provide an address or a 5-digit county_fips."}, indent=2)
                gp = await ctx.geocoder.geocode(address)
                if not gp:
                    return json.dumps({"error": "Could not geocode that address."}, indent=2)
                try:
                    async with httpx.AsyncClient(timeout=12) as client:
                        fcc = await client.get("https://geo.fcc.gov/api/census/area",
                                               params={"lat": gp.lat, "lon": gp.lng, "format": "json"})
                        fcc.raise_for_status()
                        res = (fcc.json().get("results") or [])
                    if not res:
                        return json.dumps({"error": "Could not resolve county FIPS for that location."}, indent=2)
                    fips = res[0]["county_fips"]
                    county_name = res[0].get("county_name")
                except Exception as e:
                    return json.dumps({"error": "county resolution failed", "detail": str(e)[:120]}, indent=2)
            out = {
                "county_fips": fips,
                "county_name": county_name,
                "official_report": "https://hazards.fema.gov/nri/report/viewer?dataLOD=Counties&dataIDs=C" + fips,
                "nri_map": "https://hazards.fema.gov/nri/map",
                "hazards_assessed": NRI_HAZARDS,
            }
            try:
                async with httpx.AsyncClient(timeout=6) as client:
                    r = await client.get("https://hazards.fema.gov/nri/api/v1/counties/" + fips)
                if r.status_code == 200:
                    data = r.json()
                    out["live_data"] = data[0] if isinstance(data, list) and data else data
                    out["live_source"] = "FEMA NRI API"
                else:
                    out["live_data_status"] = "unavailable (http " + str(r.status_code) + "); use the official report link"
            except Exception:
                out["live_data_status"] = "FEMA NRI API not reachable from this network; use the official report link (works in a browser)"
            out["note"] = "Composite risk combines expected annual loss, social vulnerability, and community resilience across 18 hazards. The report link is the authoritative source."
            return json.dumps(out, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="air_quality", annotations={"title": "Air Quality (AQI)", **RO_OPEN})
    async def air_quality(
        zip_code: Annotated[Optional[str], Field(description="US ZIP code (preferred)", min_length=5, max_length=5)] = None,
        address: Annotated[Optional[str], Field(description="Address to geocode if no ZIP is given")] = None,
    ) -> str:
        """Current air-quality index (AQI) for a US location via EPA AirNow.

        Requires AIRNOW_API_KEY (free). Without it, returns the AirNow link and signup. With a key,
        returns current AQI observations (ozone, PM2.5, PM10) and the category.
        """
        try:
            cfg = ctx.config
            if not cfg.airnow_api_key:
                return json.dumps({
                    "status": "unconfigured",
                    "message": "Set AIRNOW_API_KEY for live AQI.",
                    "get_key": "https://docs.airnowapi.org/account/request/",
                    "resource": "https://www.airnow.gov/",
                }, indent=2)
            import httpx
            params = {"format": "application/json", "distance": 25, "API_KEY": cfg.airnow_api_key}
            try:
                async with httpx.AsyncClient(timeout=12) as client:
                    if zip_code:
                        params["zipCode"] = zip_code
                        r = await client.get("https://www.airnowapi.org/aq/observation/zipCode/current/", params=params)
                    elif address:
                        gp = await ctx.geocoder.geocode(address)
                        if not gp:
                            return json.dumps({"error": "Could not geocode that address."}, indent=2)
                        params["latitude"] = gp.lat
                        params["longitude"] = gp.lng
                        r = await client.get("https://www.airnowapi.org/aq/observation/latLong/current/", params=params)
                    else:
                        return json.dumps({"error": "Provide zip_code or address."}, indent=2)
                    r.raise_for_status()
                    obs = r.json()
                readings = [{"parameter": o.get("ParameterName"), "aqi": o.get("AQI"),
                             "category": (o.get("Category") or {}).get("Name"),
                             "area": o.get("ReportingArea"), "state": o.get("StateCode")} for o in obs]
                worst = max((o.get("AQI") or 0 for o in obs), default=None)
                return json.dumps({"status": "ok", "readings": readings, "max_aqi": worst, "source": "EPA AirNow"}, indent=2)
            except Exception as e:
                return json.dumps({"status": "error", "detail": str(e)[:120], "resource": "https://www.airnow.gov/"}, indent=2)
        except Exception as e:
            return handle_provider_error(e)
