"""Map & distance tools: mileage-radius search, multi-listing maps, real drive time.

These extend the single-property mapping tools with set-level mapping and a true
drive-time path. ``drive_time`` calls the Google Distance Matrix API when a key
is configured (REALESTATE_GEOCODER=google + GOOGLE_MAPS_API_KEY); otherwise it
returns the straight-line proxy used elsewhere. All map links are keyless; the
static-map *image* URL requires GOOGLE_MAPS_API_KEY.
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

import httpx
from pydantic import Field

from context import ServerContext
from tools._common import build_criteria
from tools._common import PROPERTY_TYPES
from geo import (haversine_miles, bounding_box, straight_line_drive_minutes,
                 google_maps_search_url, google_maps_directions_url, osm_marker_url,
                 static_map_url)
from utils import handle_provider_error, listing_to_markdown

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_map_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider
    geocoder = ctx.geocoder
    cfg = ctx.config

    @mcp.tool(name="search_by_radius", annotations={"title": "Search By Radius", **RO})
    async def search_by_radius(
        center: Annotated[str, Field(description="Center place/address, e.g. 'Smyrna, GA'", min_length=2)],
        radius_miles: Annotated[float, Field(description="Search radius in miles", gt=0, le=100)] = 5.0,
        location: Annotated[Optional[str], Field(description="Optional area/ZIP to source listings from; omit to consider all")] = None,
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        beds_min: Annotated[Optional[float], Field(ge=0)] = None,
        property_type: Annotated[Optional[Literal[PROPERTY_TYPES]], Field()] = None,
        status: Literal["for_sale", "for_rent"] = "for_sale",
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Find listings within a straight-line mileage radius of a center point.

        Geocodes the center, pulls candidate listings (optionally pre-filtered by
        location/price/beds/type), and keeps those whose great-circle distance is
        within radius_miles, annotated with distance_mi and sorted nearest-first.
        Unlike filter_by_commute this is pure distance, not drive time.

        Returns JSON/Markdown with the center, radius, count, dropped, and a
        ``properties`` list.
        """
        try:
            pt = await geocoder.geocode(center)
            if not pt:
                return f"Error: Could not geocode center '{center}'."
            c = build_criteria(location=location, max_price=max_price, beds_min=beds_min,
                               property_type=property_type, status=status, limit=200)
            items, _ = (await prov.search_rentals(c) if status == "for_rent"
                        else await prov.search_listings(c))
            kept = []
            dropped = 0
            for lst in items:
                if lst.lat is None or lst.lng is None:
                    dropped += 1
                    continue
                dist = haversine_miles(lst.lat, lst.lng, pt.lat, pt.lng)
                if dist <= radius_miles:
                    d = lst.to_dict()
                    d["distance_mi"] = dist
                    kept.append(d)
                else:
                    dropped += 1
            kept.sort(key=lambda d: d["distance_mi"])
            kept = kept[:limit]
            if response_format == "json":
                return json.dumps({"center": {"query": center, "lat": pt.lat, "lng": pt.lng},
                                   "radius_miles": radius_miles, "count": len(kept),
                                   "dropped": dropped, "properties": kept}, indent=2)
            head = [f"# Within {radius_miles} mi of {center}",
                    f"{len(kept)} match ({dropped} dropped for distance/coords).", ""]
            body = [f"{listing_to_markdown(d)}\n- **Distance**: {d['distance_mi']} mi"
                    for d in kept] or ["_No listings within the radius._"]
            return "\n".join(head) + "\n\n".join(body)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="map_for_listings", annotations={"title": "Map For Listings", **RO})
    async def map_for_listings(
        location: Annotated[str, Field(description="Area/ZIP to map listings in")],
        max_price: Annotated[Optional[int], Field(ge=0)] = None,
        beds_min: Annotated[Optional[float], Field(ge=0)] = None,
        property_type: Annotated[Optional[Literal[PROPERTY_TYPES]], Field()] = None,
        status: Literal["for_sale", "for_rent"] = "for_sale",
        limit: Annotated[int, Field(ge=1, le=40)] = 20,
    ) -> str:
        """Build a map of a whole result set: GeoJSON, per-pin links, bbox, and a static map.

        Runs a search, then returns a GeoJSON FeatureCollection of the matching
        properties (drop into any map tool), a bounding box and center, per-listing
        Google/OSM pin links, and a multi-marker Google Static Maps image URL
        (null unless GOOGLE_MAPS_API_KEY is set). JSON only.
        """
        try:
            c = build_criteria(location=location, max_price=max_price, beds_min=beds_min,
                               property_type=property_type, status=status, limit=limit)
            items, _ = (await prov.search_rentals(c) if status == "for_rent"
                        else await prov.search_listings(c))
            geo_pts = [l for l in items if l.lat is not None and l.lng is not None]
            if not geo_pts:
                return json.dumps({"location": location, "count": 0,
                                   "note": "No geocoded listings to map."}, indent=2)
            lats = [l.lat for l in geo_pts]
            lngs = [l.lng for l in geo_pts]
            center = (sum(lats) / len(lats), sum(lngs) / len(lngs))
            bbox = {"min_lat": min(lats), "min_lng": min(lngs),
                    "max_lat": max(lats), "max_lng": max(lngs)}
            features = [{
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [l.lng, l.lat]},
                "properties": {"id": l.id, "address": l.address, "price": l.price,
                               "beds": l.beds, "baths": l.baths, "url": l.url},
            } for l in geo_pts]
            pins = [{"id": l.id, "address": l.address, "lat": l.lat, "lng": l.lng,
                     "google_maps": google_maps_search_url(l.address),
                     "openstreetmap": osm_marker_url(l.lat, l.lng)} for l in geo_pts]
            static = None
            if cfg.google_maps_api_key:
                markers = "&".join(f"markers=color:red%7C{l.lat},{l.lng}" for l in geo_pts)
                static = (f"https://maps.googleapis.com/maps/api/staticmap?size=640x400&{markers}"
                          f"&key={cfg.google_maps_api_key}")
            return json.dumps({
                "location": location, "count": len(geo_pts),
                "center": {"lat": round(center[0], 6), "lng": round(center[1], 6)},
                "bbox": {k: round(v, 6) for k, v in bbox.items()},
                "static_map": static,
                "pins": pins,
                "geojson": {"type": "FeatureCollection", "features": features},
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="drive_time", annotations={"title": "Drive Time", **RO})
    async def drive_time(
        origin: Annotated[str, Field(description="Start place/address", min_length=2)],
        destination: Annotated[str, Field(description="End place/address", min_length=2)],
        mode: Literal["driving", "walking", "bicycling", "transit"] = "driving",
    ) -> str:
        """Estimate travel time and distance between two places.

        Uses the Google Distance Matrix API for real drive time when configured
        (REALESTATE_GEOCODER=google + GOOGLE_MAPS_API_KEY); otherwise falls back to
        a straight-line proxy at the configured average speed. The ``method`` field
        states which was used. Always returns a Google Maps directions link.

        Returns: {origin, destination, mode, duration_min, distance_mi, method,
        directions_url} JSON.
        """
        try:
            url = google_maps_directions_url(origin, destination, mode)
            # Real drive time path (only attempted when a Google key is present).
            if cfg.google_maps_api_key and geocoder.mode == "google":
                try:
                    api = "https://maps.googleapis.com/maps/api/distancematrix/json"
                    params = {"origins": origin, "destinations": destination,
                              "mode": mode, "key": cfg.google_maps_api_key}
                    async with httpx.AsyncClient(timeout=20.0) as client:
                        r = await client.get(api, params=params)
                        r.raise_for_status()
                        el = r.json()["rows"][0]["elements"][0]
                    if el.get("status") == "OK":
                        return json.dumps({
                            "origin": origin, "destination": destination, "mode": mode,
                            "duration_min": round(el["duration"]["value"] / 60, 1),
                            "distance_mi": round(el["distance"]["value"] / 1609.34, 2),
                            "method": "google_distance_matrix", "directions_url": url,
                        }, indent=2)
                except Exception:
                    pass  # fall through to proxy
            # Straight-line proxy fallback.
            o = await geocoder.geocode(origin)
            d = await geocoder.geocode(destination)
            if not o or not d:
                return json.dumps({"origin": origin, "destination": destination, "mode": mode,
                                   "duration_min": None, "distance_mi": None,
                                   "method": "unavailable", "directions_url": url,
                                   "note": "Could not geocode one endpoint with the active backend."},
                                  indent=2)
            miles = haversine_miles(o.lat, o.lng, d.lat, d.lng)
            mins = straight_line_drive_minutes(miles, cfg.commute_avg_mph)
            return json.dumps({
                "origin": origin, "destination": destination, "mode": mode,
                "duration_min": mins, "distance_mi": miles,
                "method": "straight_line_proxy", "avg_mph": cfg.commute_avg_mph,
                "directions_url": url,
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
