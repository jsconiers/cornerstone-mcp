"""Geospatial tools: geocoding, commute filtering, map links, bounding boxes.

These add mapping capability on top of the listing data — the main feature the
upstream demo/aggregator servers lack. Commute filtering uses a straight-line
drive-time proxy by default (no key); set REALESTATE_GEOCODER=google with a key
for real geocoding (and wire Distance Matrix for true drive times).
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from tools._common import build_criteria, PROPERTY_TYPES
from geo import (haversine_miles, bounding_box, straight_line_drive_minutes,
                 google_maps_search_url, google_maps_directions_url, osm_marker_url,
                 static_map_url)
from utils import handle_provider_error, money

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_geo_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider
    geocoder = ctx.geocoder
    cfg = ctx.config

    @mcp.tool(name="geocode_address", annotations={"title": "Geocode Address", **RO})
    async def geocode_address(
        address: Annotated[str, Field(description="Address or place, e.g. 'Cumberland, GA'", min_length=2)],
    ) -> str:
        """Resolve an address/place to latitude, longitude, and a display name.

        Geocoder backend is set by REALESTATE_GEOCODER (mock|nominatim|google).

        Returns: {address, lat, lng, display_name, geocoder} JSON, or an error if
        the address could not be resolved.
        """
        try:
            pt = await geocoder.geocode(address)
            if not pt:
                return f"Error: Could not geocode '{address}' with the '{geocoder.mode}' backend."
            return json.dumps({"address": address, "lat": pt.lat, "lng": pt.lng,
                               "display_name": pt.display_name, "geocoder": geocoder.mode}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="filter_by_commute", annotations={"title": "Filter By Commute", **RO})
    async def filter_by_commute(
        location: Annotated[str, Field(description="Search area (city/ZIP) to pull listings from")],
        commute_to: Annotated[str, Field(description="Anchor destination, e.g. 'Cumberland, GA'")],
        max_minutes: Annotated[int, Field(description="Max one-way drive minutes (straight-line proxy)", ge=1, le=180)] = 30,
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        beds_min: Annotated[Optional[float], Field(ge=0)] = None,
        property_type: Annotated[Optional[Literal[PROPERTY_TYPES]], Field()] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Search for-sale listings near a location and keep only those within a commute budget.

        Geocodes the anchor (commute_to), pulls listings, and keeps those whose
        approximate one-way drive time (straight-line miles at the configured
        average speed, default 30 mph) is within max_minutes. Each result is
        annotated with distance_mi and approx_commute_min, sorted nearest-first.

        Returns: JSON/Markdown ``properties`` list plus the anchor and how many
        listings were dropped for distance or missing coordinates.
        """
        try:
            anchor = await geocoder.geocode(commute_to)
            if not anchor:
                return f"Error: Could not geocode commute anchor '{commute_to}'."
            c = build_criteria(location=location, max_price=max_price, beds_min=beds_min,
                               property_type=property_type, status="for_sale", limit=200)
            items, _ = await prov.search_listings(c)
            kept = []
            dropped = 0
            for lst in items:
                if lst.lat is None or lst.lng is None:
                    dropped += 1
                    continue
                miles = haversine_miles(lst.lat, lst.lng, anchor.lat, anchor.lng)
                mins = straight_line_drive_minutes(miles, cfg.commute_avg_mph)
                if mins <= max_minutes:
                    d = lst.to_dict()
                    d["distance_mi"] = miles
                    d["approx_commute_min"] = mins
                    kept.append(d)
                else:
                    dropped += 1
            kept.sort(key=lambda d: d["approx_commute_min"])
            kept = kept[:limit]
            if response_format == "json":
                return json.dumps({"anchor": {"query": commute_to, "lat": anchor.lat, "lng": anchor.lng},
                                   "max_minutes": max_minutes, "count": len(kept),
                                   "dropped": dropped, "avg_mph": cfg.commute_avg_mph,
                                   "properties": kept}, indent=2)
            head = [f"# Within ~{max_minutes} min of {commute_to}",
                    f"{len(kept)} match (avg {cfg.commute_avg_mph} mph proxy; {dropped} dropped).", ""]
            from utils import listing_to_markdown
            body = [f"{listing_to_markdown(d)}\n- **Commute**: ~{d['approx_commute_min']} min "
                    f"({d['distance_mi']} mi)" for d in kept] or ["_No listings within the commute budget._"]
            return "\n".join(head) + "\n\n".join(body)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="map_links_for_property", annotations={"title": "Map Links For Property", **RO})
    async def map_links_for_property(
        property_id: Annotated[str, Field(min_length=1)],
    ) -> str:
        """Build map links (Google Maps, OpenStreetMap, optional static image) for a listing.

        Returns: {property_id, address, lat, lng, google_maps, openstreetmap,
        static_map} JSON. static_map is null unless GOOGLE_MAPS_API_KEY is set.
        """
        try:
            lst = await prov.get_listing(property_id)
            if not lst:
                return f"Error: No property found with id '{property_id}'."
            gmaps = google_maps_search_url(lst.address)
            osm = osm_marker_url(lst.lat, lst.lng) if lst.lat and lst.lng else None
            static = (static_map_url(lst.lat, lst.lng, api_key=cfg.google_maps_api_key)
                      if lst.lat and lst.lng else None)
            return json.dumps({"property_id": property_id, "address": lst.address,
                               "lat": lst.lat, "lng": lst.lng, "google_maps": gmaps,
                               "openstreetmap": osm, "static_map": static}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="directions_to_property", annotations={"title": "Directions To Property", **RO})
    async def directions_to_property(
        property_id: Annotated[str, Field(min_length=1)],
        origin: Annotated[str, Field(description="Starting address/place", min_length=2)],
        mode: Literal["driving", "walking", "bicycling", "transit"] = "driving",
    ) -> str:
        """Build a directions link from an origin to a listing and estimate distance.

        Returns: {property_id, origin, destination, mode, directions_url,
        straight_line_mi, approx_min} JSON. approx_min/straight_line_mi require
        coordinates and the mock/geocoded anchor.
        """
        try:
            lst = await prov.get_listing(property_id)
            if not lst:
                return f"Error: No property found with id '{property_id}'."
            url = google_maps_directions_url(origin, lst.address, mode)
            o = await geocoder.geocode(origin)
            miles = approx = None
            if o and lst.lat and lst.lng:
                miles = haversine_miles(o.lat, o.lng, lst.lat, lst.lng)
                approx = straight_line_drive_minutes(miles, cfg.commute_avg_mph)
            return json.dumps({"property_id": property_id, "origin": origin,
                               "destination": lst.address, "mode": mode,
                               "directions_url": url, "straight_line_mi": miles,
                               "approx_min": approx}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="area_boundary_box", annotations={"title": "Area Bounding Box", **RO})
    async def area_boundary_box(
        center: Annotated[str, Field(description="Center place/address, e.g. 'Smyrna, GA'", min_length=2)],
        radius_miles: Annotated[float, Field(description="Radius in miles", gt=0, le=100)] = 5.0,
    ) -> str:
        """Compute a lat/lng bounding box of a given radius around a center place.

        Useful for feeding bbox-based listing queries.

        Returns: {center, lat, lng, radius_miles, bbox{min_lat,min_lng,max_lat,max_lng}} JSON.
        """
        try:
            pt = await geocoder.geocode(center)
            if not pt:
                return f"Error: Could not geocode '{center}'."
            min_lat, min_lng, max_lat, max_lng = bounding_box(pt.lat, pt.lng, radius_miles)
            return json.dumps({"center": center, "lat": pt.lat, "lng": pt.lng,
                               "radius_miles": radius_miles,
                               "bbox": {"min_lat": round(min_lat, 6), "min_lng": round(min_lng, 6),
                                        "max_lat": round(max_lat, 6), "max_lng": round(max_lng, 6)}},
                              indent=2)
        except Exception as e:
            return handle_provider_error(e)
