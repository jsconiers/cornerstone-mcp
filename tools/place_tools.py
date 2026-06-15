"""Place & data tools: nearby POIs, schools, environmental risk, commute shed,
mortgage rates, and property tax / ownership history.

The link-builder tools (nearby_places, school_search_links,
environmental_risk_links) are keyless and offline. commute_shed approximates an
isochrone with a radius derived from the configured average speed. tax/ownership
history and live mortgage rates are provider/feed-backed: the mock provider
returns synthetic data; real providers (RentCast/ATTOM, FRED/Freddie Mac PMMS)
require keys and a one-time endpoint check.
"""
from __future__ import annotations

import json
from typing import Annotated, List, Literal, Optional
from urllib.parse import quote_plus

from pydantic import Field

from context import ServerContext
from tools._common import record_call
from geo import (haversine_miles, straight_line_drive_minutes,
                 google_maps_search_url, osm_marker_url)
from utils import handle_provider_error, listing_to_markdown

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

POI_CATEGORIES = ("grocery", "schools", "parks", "restaurants", "transit",
                  "gym", "hospital", "coffee", "pharmacy", "shopping")


def register_place_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider
    geocoder = ctx.geocoder
    cfg = ctx.config

    async def _resolve(address: Optional[str], property_id: Optional[str]):
        """Return (label, lat, lng) from an address or a listing id."""
        if property_id:
            lst = await prov.get_listing(property_id)
            if not lst:
                return None
            return lst.address, lst.lat, lst.lng
        if address:
            pt = await geocoder.geocode(address)
            if pt:
                return address, pt.lat, pt.lng
            return address, None, None
        return None

    @mcp.tool(name="nearby_places", annotations={"title": "Nearby Places", **RO})
    async def nearby_places(
        address: Annotated[Optional[str], Field(description="Address/place; or pass property_id")] = None,
        property_id: Annotated[Optional[str], Field(description="Listing id instead of an address")] = None,
        categories: Annotated[Optional[str], Field(description="Comma-separated categories; default a useful set")] = None,
    ) -> str:
        """Build map-search links to nearby amenities (grocery, schools, parks, transit, …).

        Keyless: returns Google Maps and OpenStreetMap "near here" search links per
        category for an address or listing. Use to gauge convenience/walkability
        without a Places API key. Returns JSON {location, lat, lng, places:[...]}.
        """
        try:
            resolved = await _resolve(address, property_id)
            if not resolved:
                return "Error: Provide an address or a property_id."
            label, lat, lng = resolved
            cats = [c.strip() for c in (categories.split(",") if categories else POI_CATEGORIES) if c.strip()]
            places = []
            for cat in cats:
                q = f"{cat} near {label}"
                osm = (f"https://www.openstreetmap.org/search?query={quote_plus(q)}"
                       if lat is None else osm_marker_url(lat, lng))
                places.append({"category": cat, "google_maps": google_maps_search_url(q),
                               "openstreetmap": osm})
            return json.dumps({"location": label, "lat": lat, "lng": lng,
                               "places": places}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="school_search_links", annotations={"title": "School Search Links", **RO})
    async def school_search_links(
        address: Annotated[Optional[str], Field(description="Address/place; or pass property_id")] = None,
        property_id: Annotated[Optional[str], Field(description="Listing id instead of an address")] = None,
    ) -> str:
        """Authoritative school-lookup links (GreatSchools, Niche, NCES) for an address.

        Keyless. For attendance-zone-accurate ratings, wire a GreatSchools/NCES key
        into a provider method. Returns JSON {location, links:{...}}.
        """
        try:
            resolved = await _resolve(address, property_id)
            if not resolved:
                return "Error: Provide an address or a property_id."
            label, lat, lng = resolved
            q = quote_plus(label)
            return json.dumps({
                "location": label, "lat": lat, "lng": lng,
                "links": {
                    "greatschools": f"https://www.greatschools.org/search/search.page?q={q}",
                    "niche": f"https://www.niche.com/k12/search/best-schools/?q={q}",
                    "nces_search": "https://nces.ed.gov/ccd/schoolsearch/",
                },
                "note": "Attendance-zone-accurate ratings need a schools API key.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="environmental_risk_links", annotations={"title": "Environmental Risk Links", **RO})
    async def environmental_risk_links(
        address: Annotated[Optional[str], Field(description="Address/place; or pass property_id")] = None,
        property_id: Annotated[Optional[str], Field(description="Listing id instead of an address")] = None,
    ) -> str:
        """Flood/climate risk lookup links (FEMA flood map, NOAA, USGS) for an address.

        Keyless. For a numeric flood-zone/risk score, wire FEMA NFHL or a risk API
        into a provider method. Returns JSON {location, links:{...}}.
        """
        try:
            resolved = await _resolve(address, property_id)
            if not resolved:
                return "Error: Provide an address or a property_id."
            label, lat, lng = resolved
            q = quote_plus(label)
            links = {
                "fema_flood_map": f"https://msc.fema.gov/portal/search?AddressQuery={q}",
                "noaa_climate": "https://www.climate.gov/maps-data",
            }
            if lat is not None and lng is not None:
                links["fema_nfhl_viewer"] = (
                    "https://hazards-fema.maps.arcgis.com/apps/webappviewer/index.html"
                    f"?find={lat},{lng}")
                links["usgs_topo"] = f"https://www.usgs.gov/programs/national-geospatial-program?lat={lat}&lng={lng}"
            return json.dumps({"location": label, "lat": lat, "lng": lng, "links": links,
                               "note": "Numeric flood-zone/risk scoring needs a FEMA/risk API."},
                              indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="commute_shed", annotations={"title": "Commute Shed", **RO})
    async def commute_shed(
        commute_to: Annotated[str, Field(description="Anchor destination, e.g. 'Cumberland, GA'", min_length=2)],
        max_minutes: Annotated[int, Field(description="Max one-way drive minutes", ge=1, le=180)] = 30,
        location: Annotated[Optional[str], Field(description="Area/ZIP to source listings from")] = None,
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Approximate a commute 'shed': listings reachable within N minutes of an anchor.

        Derives a radius from max_minutes x the configured average speed and keeps
        listings inside it (a circular approximation of an isochrone — a true
        drive-time polygon needs a routing API). Each result is annotated with
        approx_commute_min. Returns JSON/Markdown with the implied radius.
        """
        try:
            anchor = await geocoder.geocode(commute_to)
            if not anchor:
                return f"Error: Could not geocode anchor '{commute_to}'."
            radius = max_minutes / 60.0 * cfg.commute_avg_mph
            from tools._common import build_criteria
            c = build_criteria(location=location, max_price=max_price, status="for_sale", limit=200)
            items, _ = await prov.search_listings(c)
            kept = []
            for lst in items:
                if lst.lat is None or lst.lng is None:
                    continue
                miles = haversine_miles(lst.lat, lst.lng, anchor.lat, anchor.lng)
                if miles <= radius:
                    d = lst.to_dict()
                    d["distance_mi"] = miles
                    d["approx_commute_min"] = straight_line_drive_minutes(miles, cfg.commute_avg_mph)
                    kept.append(d)
            kept.sort(key=lambda d: d["approx_commute_min"])
            kept = kept[:limit]
            if response_format == "json":
                return json.dumps({"anchor": commute_to, "max_minutes": max_minutes,
                                   "implied_radius_mi": round(radius, 2),
                                   "avg_mph": cfg.commute_avg_mph, "count": len(kept),
                                   "properties": kept}, indent=2)
            head = [f"# Commute shed: <= {max_minutes} min of {commute_to}",
                    f"~{round(radius,1)} mi radius at {cfg.commute_avg_mph} mph (approx). "
                    f"{len(kept)} match.", ""]
            body = [f"{listing_to_markdown(d)}\n- **~{d['approx_commute_min']} min** "
                    f"({d['distance_mi']} mi)" for d in kept] or ["_None in the shed._"]
            return "\n".join(head) + "\n\n".join(body)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="current_mortgage_rates", annotations={"title": "Current Mortgage Rates", **RO})
    async def current_mortgage_rates() -> str:
        """Return current 30/15-yr fixed (and an estimated 5/1 ARM) mortgage rates.

        Uses LIVE FRED data (Freddie Mac PMMS: MORTGAGE30US / MORTGAGE15US) when
        FRED_API_KEY is set; otherwise returns a documented default with reference
        sources. Returns JSON {as_of, rates, source, references, note}.
        """
        try:
            from utils import now_iso
            if cfg.fred_api_key:
                import httpx
                rates = {}
                as_of = None
                try:
                    async with httpx.AsyncClient(timeout=15) as client:
                        for label, series in (("30yr_fixed_pct", "MORTGAGE30US"),
                                              ("15yr_fixed_pct", "MORTGAGE15US")):
                            r = await client.get(
                                "https://api.stlouisfed.org/fred/series/observations",
                                params={"series_id": series, "api_key": cfg.fred_api_key,
                                        "file_type": "json", "sort_order": "desc", "limit": 1})
                            r.raise_for_status()
                            obs = [o for o in r.json().get("observations", [])
                                   if o.get("value") not in (".", None)]
                            if obs:
                                rates[label] = float(obs[0]["value"])
                                as_of = obs[0]["date"]
                    if rates.get("30yr_fixed_pct") is not None:
                        rates["arm_5_1_pct"] = round(rates["30yr_fixed_pct"] - 0.4, 2)
                    if rates:
                        return json.dumps({
                            "as_of": as_of,
                            "rates": rates,
                            "source": "Freddie Mac PMMS via FRED (live)",
                            "references": ["https://fred.stlouisfed.org/series/MORTGAGE30US",
                                           "https://www.freddiemac.com/pmms"],
                            "note": "30/15-yr are live weekly PMMS averages; 5/1 ARM is estimated from the 30-yr.",
                        }, indent=2)
                except Exception:
                    pass
            return json.dumps({
                "as_of": now_iso(),
                "rates": {"30yr_fixed_pct": 7.0, "15yr_fixed_pct": 6.2, "arm_5_1_pct": 6.6},
                "source": "default_assumption",
                "references": ["https://fred.stlouisfed.org/series/MORTGAGE30US",
                               "https://www.freddiemac.com/pmms"],
                "note": "Defaults only - set FRED_API_KEY for live rates.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="property_tax_history", annotations={"title": "Property Tax History", **RO})
    async def property_tax_history(
        property_id: Annotated[str, Field(description="Listing id, e.g. 'GA1001'", min_length=1)],
    ) -> str:
        """Assessed value and property-tax history for a listing (by year).

        Provider-backed: mock returns synthetic history; RentCast/ATTOM provide real
        assessments. Returns JSON {property_id, history:[{year, assessed_value,
        tax_amount, tax_rate_pct}]}.
        """
        try:
            hist = await record_call(ctx, "tax_history", property_id)
            if not hist:
                return f"No tax history available for '{property_id}'."
            return json.dumps({"property_id": property_id, "history": hist}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="ownership_history", annotations={"title": "Ownership History", **RO})
    async def ownership_history(
        property_id: Annotated[str, Field(description="Listing id, e.g. 'GA1001'", min_length=1)],
    ) -> str:
        """Owner, last sale, hold period, and prior sales for a listing.

        Provider-backed: mock returns synthetic records; RentCast/ATTOM provide real
        deed/owner data. Returns JSON with owner_type, owner_occupied,
        last_sale_date/price, years_held, deed_type, prior_sales.
        """
        try:
            data = await record_call(ctx, "ownership", property_id)
            if not data:
                return f"No ownership records available for '{property_id}'."
            return json.dumps({"property_id": property_id, **data}, indent=2)
        except Exception as e:
            return handle_provider_error(e)
