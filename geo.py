"""Geocoding, distance math, commute filtering, and map-link helpers.

The pure functions here (haversine_miles, bounding_box, point_in_radius,
straight_line_drive_minutes, and the *_url builders) require no network or API
keys and are fully unit-tested. The Geocoder performs live lookups only in
'nominatim' or 'google' mode; in 'mock' mode it resolves a small set of known
metro-Atlanta places from a table so the whole server runs offline.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, List, Tuple, Dict
from urllib.parse import quote_plus, urlencode

import httpx

EARTH_RADIUS_MI = 3958.7613


@dataclass
class GeoPoint:
    lat: float
    lng: float
    display_name: str = ""


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two lat/lng points in statute miles."""
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlng / 2) ** 2
    c = 2 * math.asin(min(1.0, math.sqrt(a)))
    return round(EARTH_RADIUS_MI * c, 4)


def bounding_box(lat: float, lng: float, radius_miles: float) -> Tuple[float, float, float, float]:
    """Return (min_lat, min_lng, max_lat, max_lng) bounding a radius in miles.

    Useful for pre-filtering API queries that accept a bounding box before doing
    precise haversine distance checks.
    """
    lat_delta = radius_miles / 69.0
    # 1 deg lng shrinks with latitude; guard against the poles.
    denom = max(0.00001, 69.172 * math.cos(math.radians(lat)))
    lng_delta = radius_miles / denom
    return (lat - lat_delta, lng - lng_delta, lat + lat_delta, lng + lng_delta)


def point_in_radius(lat: float, lng: float, center_lat: float, center_lng: float,
                    radius_miles: float) -> bool:
    """True if (lat,lng) is within radius_miles of the center point."""
    return haversine_miles(lat, lng, center_lat, center_lng) <= radius_miles


def straight_line_drive_minutes(miles: float, avg_mph: float = 30.0) -> float:
    """Approximate drive time in minutes from straight-line miles.

    This is a rough proxy used when no Distance Matrix provider is configured.
    Real drive time is always longer than straight-line; tune avg_mph down for
    dense urban cores (e.g. 22-26) and up for highway-dominated suburbs (35+).
    """
    if avg_mph <= 0:
        avg_mph = 30.0
    return round((miles / avg_mph) * 60.0, 1)


# ---- Map link builders (no key required) ---------------------------------

def google_maps_search_url(query: str) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}"


def google_maps_directions_url(origin: str, destination: str, mode: str = "driving") -> str:
    params = {"api": 1, "origin": origin, "destination": destination, "travelmode": mode}
    return f"https://www.google.com/maps/dir/?{urlencode(params)}"


def osm_marker_url(lat: float, lng: float, zoom: int = 15) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lng}#map={zoom}/{lat}/{lng}"


def static_map_url(lat: float, lng: float, zoom: int = 15, api_key: Optional[str] = None) -> Optional[str]:
    """Return a Google Static Maps image URL if an API key is supplied, else None.

    Static map *images* require a billed key. When none is available, callers
    should fall back to the keyless link builders above.
    """
    if not api_key:
        return None
    params = {
        "center": f"{lat},{lng}",
        "zoom": zoom,
        "size": "600x400",
        "markers": f"color:red|{lat},{lng}",
        "key": api_key,
    }
    return f"https://maps.googleapis.com/maps/api/staticmap?{urlencode(params)}"


# ---- Geocoder ------------------------------------------------------------

# Canned coordinates for offline 'mock' mode, centered on John's target metro.
_MOCK_PLACES: Dict[str, GeoPoint] = {
    "cumberland": GeoPoint(33.8782, -84.4683, "Cumberland, Atlanta, GA"),
    "smyrna": GeoPoint(33.8840, -84.5144, "Smyrna, GA"),
    "mableton": GeoPoint(33.8187, -84.5491, "Mableton, GA"),
    "vinings": GeoPoint(33.8645, -84.4666, "Vinings, GA"),
    "austell": GeoPoint(33.8132, -84.6346, "Austell, GA"),
    "marietta": GeoPoint(33.9526, -84.5499, "Marietta, GA"),
    "atlanta": GeoPoint(33.7490, -84.3880, "Atlanta, GA"),
    "powder springs": GeoPoint(33.8595, -84.6839, "Powder Springs, GA"),
}


class Geocoder:
    """Resolve free-text addresses to coordinates.

    Modes:
        'mock'      - resolve from the built-in metro-Atlanta table (offline).
        'nominatim' - OpenStreetMap Nominatim (free; respect its usage policy).
        'google'    - Google Geocoding API (requires api_key).
    """

    def __init__(self, mode: str = "mock", api_key: Optional[str] = None,
                 user_agent: str = "realestate-mcp/1.0"):
        self.mode = mode
        self.api_key = api_key
        self.user_agent = user_agent

    async def geocode(self, address: str) -> Optional[GeoPoint]:
        if not address or not address.strip():
            return None
        if self.mode == "mock":
            return self._mock_lookup(address)
        if self.mode == "google" and self.api_key:
            return await self._google_lookup(address)
        return await self._nominatim_lookup(address)

    def _mock_lookup(self, address: str) -> Optional[GeoPoint]:
        key = address.strip().lower()
        for name, pt in _MOCK_PLACES.items():
            if name in key:
                return pt
        return None

    async def _nominatim_lookup(self, address: str) -> Optional[GeoPoint]:
        url = "https://nominatim.openstreetmap.org/search"
        params = {"q": address, "format": "json", "limit": 1}
        headers = {"User-Agent": self.user_agent}
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.get(url, params=params, headers=headers)
            r.raise_for_status()
            data = r.json()
        if not data:
            return None
        top = data[0]
        return GeoPoint(float(top["lat"]), float(top["lon"]), top.get("display_name", address))

    async def _google_lookup(self, address: str) -> Optional[GeoPoint]:
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {"address": address, "key": self.api_key}
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.get(url, params=params)
            r.raise_for_status()
            data = r.json()
        results = data.get("results") or []
        if not results:
            return None
        loc = results[0]["geometry"]["location"]
        return GeoPoint(loc["lat"], loc["lng"], results[0].get("formatted_address", address))


def filter_listings_by_radius(listings, center: GeoPoint, radius_miles: float):
    """Return (kept, dropped_count). Listings without coordinates are dropped.

    Each kept listing is returned as a tuple (listing, distance_mi) sorted by
    distance ascending.
    """
    kept = []
    dropped = 0
    for lst in listings:
        if lst.lat is None or lst.lng is None:
            dropped += 1
            continue
        dist = haversine_miles(lst.lat, lst.lng, center.lat, center.lng)
        if dist <= radius_miles:
            kept.append((lst, dist))
        else:
            dropped += 1
    kept.sort(key=lambda t: t[1])
    return kept, dropped
