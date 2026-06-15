"""Diligence tools: crime/safety and HOA detection.

crime_safety returns authoritative crime-data resources for an area and, when
FBI_API_KEY is set, makes a best-effort live pull from the FBI Crime Data
Explorer (degrades gracefully on any error - no fabricated figures). detect_hoa
reads the HOA fee already carried on a listing record.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional

import httpx
from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO_OPEN = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_diligence_tools(mcp, ctx: ServerContext) -> None:
    cfg = ctx.config
    prov = ctx.provider

    @mcp.tool(name="crime_safety", annotations={"title": "Crime / Safety Lookup", **RO_OPEN})
    async def crime_safety(
        state: Annotated[Optional[str], Field(description="2-letter state code for a live FBI estimate (e.g. GA)", min_length=2, max_length=2)] = None,
        year: Annotated[Optional[int], Field(description="Year for the FBI estimate (defaults to latest available)", ge=1979, le=2100)] = None,
    ) -> str:
        """Crime data resources for an area, plus a live FBI estimate when keyed.

        Always returns the authoritative FBI Crime Data Explorer portal (address-
        level crime requires local PD or commercial sources). When FBI_API_KEY is
        set and a state is given, makes a best-effort pull of state-level violent
        and property crime estimates. Returns JSON; never fabricates figures.
        """
        try:
            out = {
                "resources": [
                    {"name": "FBI Crime Data Explorer", "url": "https://cde.ucr.cjis.gov/",
                     "note": "Official UCR/NIBRS data by state and agency."},
                    {"name": "FBI CDE API docs", "url": "https://cde.ucr.cjis.gov/LATEST/webapp/#/pages/docApi",
                     "note": "Set FBI_API_KEY (free at api.data.gov) to enable the live pull here."},
                ],
                "note": "Crime data is published at agency/state level; there is no reliable free address-level feed. For a specific block, also check the local police department's crime map.",
            }
            if not cfg.fbi_api_key:
                out["live_estimate"] = {"status": "unconfigured",
                                        "message": "Set FBI_API_KEY for a live state estimate.",
                                        "get_key": "https://api.data.gov/signup/"}
                return json.dumps(out, indent=2)
            if not state:
                out["live_estimate"] = {"status": "need_state", "message": "Pass a 2-letter state code for a live estimate."}
                return json.dumps(out, indent=2)
            st = state.strip().upper()
            yr = year or 2023
            try:
                async with httpx.AsyncClient(timeout=12) as client:
                    r = await client.get(
                        f"https://api.usa.gov/crime/fbi/cde/estimate/state/{st}",
                        params={"from": yr, "to": yr, "API_KEY": cfg.fbi_api_key})
                if r.status_code == 200:
                    out["live_estimate"] = {"status": "ok", "state": st, "year": yr,
                                            "data": r.json(),
                                            "source": "FBI Crime Data Explorer (estimate API)"}
                else:
                    out["live_estimate"] = {"status": "error", "http": r.status_code,
                                            "note": "FBI CDE endpoint returned non-200; verify the key/endpoint."}
            except Exception as e:
                out["live_estimate"] = {"status": "error", "detail": str(e)[:100]}
            return json.dumps(out, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="detect_hoa", annotations={"title": "Detect HOA", **RO_OPEN})
    async def detect_hoa(
        property_id: Annotated[str, Field(description="Listing id to inspect for an HOA fee", min_length=1)],
    ) -> str:
        """Detect an HOA and its fee for a listing, from the property record.

        Reads the HOA fee carried on the listing (RentCast/mock expose it; ATTOM
        records may not). Returns JSON with monthly/annual HOA and a clear note
        when the fee is not reported by the active provider - it does not guess.
        """
        try:
            lst = await prov.get_listing(property_id)
            if not lst:
                return json.dumps({"property_id": property_id, "status": "not_found",
                                   "note": "No listing found for that id on the active provider.",
                                   "provider": prov.name}, indent=2)
            fee = getattr(lst, "hoa_fee", None)
            if fee is None:
                return json.dumps({"property_id": property_id, "has_hoa": None,
                                   "note": "HOA fee not reported by the active provider for this listing.",
                                   "provider": prov.name, "source": getattr(prov, "source_label", prov.name)}, indent=2)
            monthly = int(fee)
            return json.dumps({
                "property_id": property_id,
                "address": getattr(lst, "address", None),
                "has_hoa": monthly > 0,
                "hoa_fee_monthly": monthly,
                "hoa_fee_annual": monthly * 12,
                "note": "No HOA reported (fee is 0)." if monthly == 0 else "HOA fee from the listing record.",
                "source": getattr(prov, "source_label", prov.name),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
