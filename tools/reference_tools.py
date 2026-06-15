"""Reference tools: short-term-rental regulation pointers and landlord-tenant
law resources. These return authoritative links and a what-to-check framework
plus cautious, well-known flags - they are starting points, not legal advice.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional
from urllib.parse import quote_plus

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

STR_MARKETS = {
    "new york": ("Local Law 18 requires host registration; most rentals under 30 days are restricted unless the host is present and registered.", "https://www.nyc.gov"),
    "nyc": ("Local Law 18 requires host registration; most rentals under 30 days are restricted unless the host is present and registered.", "https://www.nyc.gov"),
    "new orleans": ("Permit required; residential short-term rentals are tightly limited.", "https://nola.gov"),
    "san francisco": ("Host registration with the Office of Short-Term Rentals; primary-residence requirement.", "https://www.sf.gov"),
    "santa monica": ("Home-sharing only - the host must be present; whole-home STRs are effectively prohibited.", "https://www.santamonica.gov"),
    "honolulu": ("Strict minimum-stay rules and limited zones for short-term rentals.", "https://www.honolulu.gov"),
    "los angeles": ("Home-Sharing Ordinance - primary-residence registration required.", "https://planning.lacity.gov"),
    "austin": ("STR licensing required; non-owner-occupied types have been restricted and contested.", "https://www.austintexas.gov"),
    "nashville": ("STR permit required; owner-occupied vs non-owner-occupied zoning rules.", "https://www.nashville.gov"),
    "denver": ("Primary-residence requirement plus a business license.", "https://www.denvergov.org"),
    "chicago": ("Shared-Housing registration; some precincts are restricted.", "https://www.chicago.gov"),
    "miami beach": ("Strict zoning limits and high fines for illegal STRs.", "https://www.miamibeachfl.gov"),
    "atlanta": ("STR license plus hotel-motel excise tax; limited number per host under recent ordinance.", "https://www.atlantaga.gov"),
    "savannah": ("STR certificate required, with ward caps in some areas.", "https://www.savannahga.gov"),
}


def register_reference_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="str_regulation_check", annotations={"title": "Short-Term Rental Rules", **RO})
    async def str_regulation_check(
        city: Annotated[Optional[str], Field(description="City name, e.g. Savannah")] = None,
        state: Annotated[Optional[str], Field(description="2-letter state code, helps disambiguate")] = None,
    ) -> str:
        """Starting-point pointers for short-term-rental (Airbnb/VRBO) legality in a city.

        STR rules are hyper-local and change often. Returns the categories of rules to verify, a
        targeted ordinance search, and - for widely-reported-restrictive markets - a heads-up note
        with the city's official site. Always confirm the current ordinance before relying on this.
        """
        try:
            place = (city or "").strip()
            key = place.lower()
            qterm = (place + " " + (state or "")).strip() + " short term rental ordinance"
            out = {
                "query": {"city": place or None, "state": (state or "").upper() or None},
                "what_to_check": [
                    "Registration / permit / license requirement",
                    "Primary-residence or owner-occupancy requirement",
                    "Annual night caps when the host is not present",
                    "Zoning districts where STRs are allowed",
                    "Occupancy, parking, and life-safety rules",
                    "Lodging/occupancy taxes (TOT) and how they are collected",
                    "HOA or condo bylaws (often stricter than the city)",
                ],
                "find_the_ordinance": [
                    {"name": "Google", "url": "https://www.google.com/search?q=" + quote_plus(qterm)},
                    {"name": "Municode library", "url": "https://library.municode.com/"},
                    {"name": "American Legal Publishing", "url": "https://codelibrary.amlegal.com/"},
                ],
                "disclaimer": "Not legal advice. STR rules change frequently and vary by district; verify with the city/county before relying on this.",
            }
            if key in STR_MARKETS:
                status, url = STR_MARKETS[key]
                out["heads_up"] = {"market": place, "widely_reported_as": status, "official_site": url,
                                   "note": "Widely reported as restrictive - confirm the current ordinance."}
            return json.dumps(out, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="landlord_tenant_reference", annotations={"title": "Landlord-Tenant Reference", **RO})
    async def landlord_tenant_reference(
        state: Annotated[Optional[str], Field(description="2-letter state code, e.g. GA", min_length=2, max_length=2)] = None,
    ) -> str:
        """Landlord-tenant law resources and a what-to-check framework for a state.

        Returns authoritative resource links, the items that vary by state (deposit limits, notice
        periods, entry rules, just-cause), and cautious well-known flags on rent regulation. Not
        legal advice - confirm the current statute for your state.
        """
        try:
            st = (state or "").upper()
            resources = [
                {"name": "HUD - state rental/tenant resources", "url": "https://www.hud.gov/topics/rental_assistance"},
                {"name": "Nolo - state landlord-tenant laws", "url": "https://www.nolo.com/legal-encyclopedia/state-landlord-tenant-laws"},
            ]
            if st:
                resources.append({"name": "State statute search",
                                  "url": "https://www.google.com/search?q=" + quote_plus(st + " landlord tenant act security deposit notice period")})
            return json.dumps({
                "state": st or None,
                "resources": resources,
                "what_to_check": [
                    "Security deposit limit and return deadline",
                    "Notice required to terminate a tenancy or raise rent",
                    "Landlord entry notice requirements",
                    "Just-cause eviction rules (if any)",
                    "Habitability and repair-and-deduct rights",
                    "Late-fee limits and required lease disclosures",
                ],
                "rent_regulation_flags": "As of recent years, statewide rent caps exist in California (AB 1482) and Oregon; rent regulation also exists in places such as New York, New Jersey, Maryland (local), Minnesota (local), Washington, Maine (local), and Washington DC. Most other states preempt local rent control. Verify the current law for your state.",
                "disclaimer": "Not legal advice. Landlord-tenant law varies by state and city and changes over time; confirm the current statute and local ordinances, or consult a local attorney.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
