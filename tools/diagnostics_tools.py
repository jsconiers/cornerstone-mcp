"""Diagnostics: the `doctor` self-test tool.

Probes every configured provider/key and reports a health summary so you can
confirm the server is wired correctly before relying on live data.
"""
from __future__ import annotations

import json
from typing import Annotated

import httpx
from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO_OPEN = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

ATTOM_BASE = "https://api.gateway.attomdata.com/propertyapi/v1.0.0"
PROBE_ADDR1 = "2570 Spring Dr SE"
PROBE_ADDR2 = "Smyrna, GA 30080"


def register_diagnostics_tools(mcp, ctx: ServerContext) -> None:
    cfg = ctx.config

    @mcp.tool(name="doctor", annotations={"title": "Doctor / Self-Test", **RO_OPEN})
    async def doctor(
        probe: Annotated[bool, Field(description="Make a light live call to each configured service")] = True,
    ) -> str:
        """Health-check the server: providers, geocoder, and every API key.

        Reports, per component, whether it is configured and (when probe=True) a
        lightweight live reachability check. Use this right after setup or when a
        live tool misbehaves. Returns JSON with a checks list and a summary.
        """
        try:
            checks = []

            def add(name, configured, status, detail=""):
                checks.append({"component": name, "configured": bool(configured),
                               "status": status, "detail": detail})

            add("listings_provider", True, "ok", f"REALESTATE_PROVIDER={ctx.provider.name}")
            add("data_provider", True, "ok",
                f"REALESTATE_DATA_PROVIDER -> {ctx.data_provider.name} ({ctx.data_provider.source_label})")
            add("geocoder", cfg.geocoder != "mock", "ok", f"mode={cfg.geocoder}")

            if not probe:
                for key, label in (("rentcast_api_key", "RentCast"), ("attom_api_key", "ATTOM"),
                                   ("google_maps_api_key", "Google Maps"), ("fred_api_key", "FRED"),
                                   ("census_api_key", "Census"), ("walkscore_api_key", "Walk Score")):
                    present = bool(getattr(cfg, key, None))
                    add(label, present, "configured" if present else "unconfigured")
            else:
                async with httpx.AsyncClient(timeout=6) as client:
                    # FRED
                    if cfg.fred_api_key:
                        try:
                            r = await client.get("https://api.stlouisfed.org/fred/series/observations",
                                                 params={"series_id": "MORTGAGE30US", "api_key": cfg.fred_api_key,
                                                         "file_type": "json", "limit": 1, "sort_order": "desc"})
                            ok = r.status_code == 200 and r.json().get("observations")
                            add("FRED", True, "ok" if ok else "error",
                                "live rate retrieved" if ok else f"HTTP {r.status_code}")
                        except Exception as e:
                            add("FRED", True, "error", str(e)[:80])
                    else:
                        add("FRED", False, "unconfigured")
                    # Census
                    if cfg.census_api_key:
                        try:
                            r = await client.get("https://api.census.gov/data/2022/acs/acs5",
                                                 params={"get": "NAME", "for": "county:067", "in": "state:13",
                                                         "key": cfg.census_api_key})
                            add("Census", True, "ok" if r.status_code == 200 else "error", f"HTTP {r.status_code}")
                        except Exception as e:
                            add("Census", True, "error", str(e)[:80])
                    else:
                        add("Census", False, "unconfigured")
                    # Walk Score
                    if cfg.walkscore_api_key:
                        try:
                            r = await client.get("https://api.walkscore.com/score",
                                                 params={"format": "json", "address": PROBE_ADDR2,
                                                         "lat": 33.86, "lon": -84.51, "wsapikey": cfg.walkscore_api_key})
                            ok = r.status_code == 200 and r.json().get("status") == 1
                            add("Walk Score", True, "ok" if ok else "error",
                                "score retrieved" if ok else f"status={r.json().get('status') if r.status_code==200 else r.status_code}")
                        except Exception as e:
                            add("Walk Score", True, "error", str(e)[:80])
                    else:
                        add("Walk Score", False, "unconfigured")
                    # Google Maps geocode
                    if cfg.google_maps_api_key:
                        try:
                            r = await client.get("https://maps.googleapis.com/maps/api/geocode/json",
                                                 params={"address": "Atlanta, GA", "key": cfg.google_maps_api_key})
                            ok = r.status_code == 200 and r.json().get("status") == "OK"
                            add("Google Maps", True, "ok" if ok else "error",
                                r.json().get("status", f"HTTP {r.status_code}"))
                        except Exception as e:
                            add("Google Maps", True, "error", str(e)[:80])
                    else:
                        add("Google Maps", False, "unconfigured")
                    # RentCast
                    if cfg.rentcast_api_key:
                        try:
                            r = await client.get("https://api.rentcast.io/v1/markets",
                                                 params={"zipCode": "30080"},
                                                 headers={"X-Api-Key": cfg.rentcast_api_key, "Accept": "application/json"})
                            add("RentCast", True, "ok" if r.status_code == 200 else "error",
                                "reachable" if r.status_code == 200 else f"HTTP {r.status_code}")
                        except Exception as e:
                            add("RentCast", True, "error", str(e)[:80])
                    else:
                        add("RentCast", False, "unconfigured")
                    # ATTOM
                    if cfg.attom_api_key:
                        try:
                            r = await client.get(ATTOM_BASE + "/property/basicprofile",
                                                 params={"address1": PROBE_ADDR1, "address2": PROBE_ADDR2},
                                                 headers={"apikey": cfg.attom_api_key, "Accept": "application/json"})
                            if r.status_code == 401:
                                add("ATTOM", True, "error", "401 unauthorized (bad key)")
                            elif r.status_code in (200, 400, 404):
                                add("ATTOM", True, "ok", "reachable / key valid")
                            else:
                                add("ATTOM", True, "error", f"HTTP {r.status_code}")
                        except Exception as e:
                            add("ATTOM", True, "error", str(e)[:80])
                    else:
                        add("ATTOM", False, "unconfigured")

            ok = sum(1 for c in checks if c["status"] == "ok")
            err = sum(1 for c in checks if c["status"] == "error")
            unconf = sum(1 for c in checks if c["status"] == "unconfigured")
            return json.dumps({
                "probe": probe,
                "summary": {"ok": ok, "error": err, "unconfigured": unconf, "total": len(checks)},
                "checks": checks,
                "hint": "unconfigured items just need the matching key in .env; 'error' means the key/endpoint failed a live call.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
