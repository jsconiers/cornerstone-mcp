"""External-data tools: live government & third-party APIs.

Each tool degrades gracefully when its key is missing (returns a short
"unavailable" payload with the signup URL) and never fabricates data. Backends:
FRED (mortgage rates), Walk Score (walkability), US Census ACS (demographics),
FCC (geography/broadband), Google Distance Matrix (multi-stop commute), and the
configured ATTOM data provider (pre-foreclosure). Blended valuation queries both
the data provider and the listings provider.
"""
from __future__ import annotations

import json
from typing import Annotated, List, Optional
from urllib.parse import quote_plus

import httpx
from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_external_tools(mcp, ctx: ServerContext) -> None:
    geocoder = ctx.geocoder
    config = ctx.config

    async def _geo(address: str):
        return await geocoder.geocode(address)

    # ---- FRED: mortgage rates --------------------------------------------
    @mcp.tool(name="mortgage_rate_trends", annotations={"title": "Mortgage Rate Trends (FRED)", **RO})
    async def mortgage_rate_trends(
        weeks: Annotated[int, Field(description="How many recent weekly observations to trend", ge=2, le=52)] = 8,
    ) -> str:
        """Current 30- and 15-year fixed mortgage rates with a recent trend (FRED).

        Pulls Freddie Mac PMMS series (MORTGAGE30US / MORTGAGE15US) from the St.
        Louis Fed. Returns JSON with the latest rate, the change vs the prior
        reading and vs N weeks ago, and the weekly series. Requires FRED_API_KEY
        (free: https://fredaccount.stlouisfed.org/apikeys).
        """
        try:
            if not config.fred_api_key:
                return json.dumps({"status": "unavailable",
                                   "message": "Set FRED_API_KEY to enable live rates.",
                                   "get_key": "https://fredaccount.stlouisfed.org/apikeys"}, indent=2)
            out = {}
            async with httpx.AsyncClient(timeout=20) as client:
                for label, series in (("30yr_fixed", "MORTGAGE30US"), ("15yr_fixed", "MORTGAGE15US")):
                    r = await client.get("https://api.stlouisfed.org/fred/series/observations",
                                         params={"series_id": series, "api_key": config.fred_api_key,
                                                 "file_type": "json", "sort_order": "desc", "limit": weeks})
                    r.raise_for_status()
                    obs = [o for o in r.json().get("observations", []) if o.get("value") not in (".", None)]
                    if not obs:
                        out[label] = None
                        continue
                    latest = float(obs[0]["value"])
                    prior = float(obs[1]["value"]) if len(obs) > 1 else latest
                    weeks_ago = float(obs[-1]["value"])
                    out[label] = {
                        "rate_pct": latest, "as_of": obs[0]["date"],
                        "change_vs_prior_pct": round(latest - prior, 2),
                        "change_vs_weeks_ago_pct": round(latest - weeks_ago, 2),
                        "series": [{"date": o["date"], "rate": float(o["value"])} for o in obs],
                    }
            out["source"] = "Freddie Mac PMMS via FRED"
            return json.dumps(out, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- Walk Score -------------------------------------------------------
    @mcp.tool(name="walk_transit_score", annotations={"title": "Walk/Transit/Bike Score", **RO})
    async def walk_transit_score(
        address: Annotated[str, Field(description="Full street address", min_length=4)],
    ) -> str:
        """Real Walk Score, Transit Score, and Bike Score for an address.

        Geocodes the address, then calls the Walk Score API. Returns JSON with
        each 0-100 score and its description. Requires WALKSCORE_API_KEY (free:
        https://www.walkscore.com/professional/api-sign-up.php).
        """
        try:
            if not config.walkscore_api_key:
                return json.dumps({"status": "unavailable",
                                   "message": "Set WALKSCORE_API_KEY to enable.",
                                   "get_key": "https://www.walkscore.com/professional/api-sign-up.php"}, indent=2)
            pt = await _geo(address)
            if not pt:
                return f"Error: could not geocode '{address}'."
            async with httpx.AsyncClient(timeout=20) as client:
                r = await client.get("https://api.walkscore.com/score",
                                     params={"format": "json", "address": address,
                                             "lat": pt.lat, "lon": pt.lng,
                                             "transit": 1, "bike": 1,
                                             "wsapikey": config.walkscore_api_key})
                r.raise_for_status()
                d = r.json()
            if d.get("status") != 1:
                return json.dumps({"status": "no_score", "walkscore_status_code": d.get("status"),
                                   "note": "Walk Score has no data for this point yet."}, indent=2)
            return json.dumps({
                "address": address,
                "walk_score": d.get("walkscore"),
                "walk_description": d.get("description"),
                "transit_score": (d.get("transit") or {}).get("score"),
                "transit_description": (d.get("transit") or {}).get("description"),
                "bike_score": (d.get("bike") or {}).get("score"),
                "updated": d.get("updated"),
                "source": "Walk Score API",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- Census ACS demographics -----------------------------------------
    @mcp.tool(name="census_demographics", annotations={"title": "Census ACS Demographics", **RO})
    async def census_demographics(
        address: Annotated[str, Field(description="Address or 'lat,lng' to resolve the county", min_length=3)],
    ) -> str:
        """Real county demographics from the US Census ACS 5-year tables.

        Resolves the address to a county (via FCC area lookup), then pulls median
        home value, median household income, median gross rent, population, and
        owner-occupancy rate. Returns JSON. Requires CENSUS_API_KEY (free:
        https://api.census.gov/data/key_signup.html).
        """
        try:
            if not config.census_api_key:
                return json.dumps({"status": "unavailable",
                                   "message": "Set CENSUS_API_KEY to enable.",
                                   "get_key": "https://api.census.gov/data/key_signup.html"}, indent=2)
            pt = await _geo(address)
            if not pt:
                return f"Error: could not geocode '{address}'."
            async with httpx.AsyncClient(timeout=20) as client:
                fcc = await client.get("https://geo.fcc.gov/api/census/area",
                                       params={"lat": pt.lat, "lon": pt.lng, "format": "json"})
                fcc.raise_for_status()
                res = (fcc.json().get("results") or [])
                if not res:
                    return "Error: could not resolve county FIPS for that location."
                county_fips = res[0]["county_fips"]  # 5-digit
                state, county = county_fips[:2], county_fips[2:]
                county_name = res[0].get("county_name")
                vars_ = "NAME,B25077_001E,B19013_001E,B25064_001E,B01003_001E,B25003_001E,B25003_002E"
                acs = await client.get("https://api.census.gov/data/2022/acs/acs5",
                                       params={"get": vars_, "for": f"county:{county}",
                                               "in": f"state:{state}", "key": config.census_api_key})
                acs.raise_for_status()
                rows = acs.json()
            hdr, val = rows[0], rows[1]
            rec = dict(zip(hdr, val))
            def _i(k):
                try:
                    return int(rec[k])
                except (KeyError, ValueError, TypeError):
                    return None
            occ_total, occ_owner = _i("B25003_001E"), _i("B25003_002E")
            ownership = round(occ_owner / occ_total * 100, 1) if (occ_total and occ_owner) else None
            return json.dumps({
                "county": county_name, "state_fips": state, "county_fips": county_fips,
                "median_home_value": _i("B25077_001E"),
                "median_household_income": _i("B19013_001E"),
                "median_gross_rent": _i("B25064_001E"),
                "population": _i("B01003_001E"),
                "owner_occupancy_pct": ownership,
                "source": "US Census ACS 5-year (2022)",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- FCC broadband / geography ---------------------------------------
    @mcp.tool(name="broadband_lookup", annotations={"title": "Broadband / Geography (FCC)", **RO})
    async def broadband_lookup(
        address: Annotated[str, Field(description="Full street address", min_length=4)],
    ) -> str:
        """Census block, county, and population for an address, plus the FCC
        National Broadband Map link for provider/speed detail.

        Uses the keyless FCC area API for geography. Provider-level availability
        requires the FCC BDC dataset; this returns the official map deep-link for
        that location so you can see carriers and speeds. Returns JSON.
        """
        try:
            pt = await _geo(address)
            if not pt:
                return f"Error: could not geocode '{address}'."
            async with httpx.AsyncClient(timeout=20) as client:
                r = await client.get("https://geo.fcc.gov/api/census/area",
                                     params={"lat": pt.lat, "lon": pt.lng, "format": "json"})
                r.raise_for_status()
                res = (r.json().get("results") or [])
            if not res:
                return "Error: FCC returned no geography for that point."
            g = res[0]
            return json.dumps({
                "address": address, "lat": pt.lat, "lng": pt.lng,
                "county_name": g.get("county_name"), "county_fips": g.get("county_fips"),
                "block_fips": g.get("block_fips"), "block_population_2020": g.get("block_pop_2020"),
                "broadband_map": f"https://broadbandmap.fcc.gov/location-summary/fixed?lat={pt.lat}&lon={pt.lng}",
                "note": "Carrier/speed detail is on the FCC map link (BDC dataset, not keyless).",
                "source": "FCC Census Area API",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- FEMA flood zone (graceful) --------------------------------------
    @mcp.tool(name="flood_zone", annotations={"title": "FEMA Flood Zone", **RO})
    async def flood_zone(
        address: Annotated[str, Field(description="Full street address", min_length=4)],
    ) -> str:
        """FEMA flood-zone lookup for an address.

        Geocodes the address and attempts the FEMA National Flood Hazard Layer.
        FEMA's public GIS endpoint is intermittently gated; when it is, this
        returns the official FEMA Map Service Center deep-link for the address
        (no fabricated zone). Returns JSON with the zone when available, otherwise
        a verified lookup link.
        """
        try:
            pt = await _geo(address)
            if not pt:
                return f"Error: could not geocode '{address}'."
            msc = f"https://msc.fema.gov/portal/search?AddressQuery={quote_plus(address)}"
            try:
                async with httpx.AsyncClient(timeout=10) as client:
                    r = await client.get(
                        "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer/28/query",
                        params={"geometry": f"{pt.lng},{pt.lat}", "geometryType": "esriGeometryPoint",
                                "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                                "outFields": "FLD_ZONE,ZONE_SUBTY,SFHA_TF", "returnGeometry": "false",
                                "f": "json"})
                ct = r.headers.get("content-type", "")
                if r.status_code == 200 and "json" in ct:
                    feats = r.json().get("features", [])
                    if feats:
                        a = feats[0]["attributes"]
                        return json.dumps({
                            "address": address, "flood_zone": a.get("FLD_ZONE"),
                            "zone_subtype": a.get("ZONE_SUBTY"),
                            "in_special_flood_hazard_area": a.get("SFHA_TF") == "T",
                            "source": "FEMA NFHL", "map": msc}, indent=2)
                    return json.dumps({"address": address, "flood_zone": "X (likely)",
                                       "note": "Point not within a mapped high-risk polygon; treat as minimal-risk Zone X.",
                                       "source": "FEMA NFHL", "map": msc}, indent=2)
            except Exception:
                pass
            return json.dumps({"address": address, "status": "lookup_link",
                               "note": "FEMA NFHL API not reachable (gated); use the official map link for the authoritative zone.",
                               "fema_map_service_center": msc}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- Multi-stop commute (Google Distance Matrix) ---------------------
    @mcp.tool(name="multi_stop_commute", annotations={"title": "Multi-Stop Commute", **RO})
    async def multi_stop_commute(
        home_address: Annotated[str, Field(description="Origin (the home being evaluated)", min_length=4)],
        destinations: Annotated[List[str], Field(description="Places you commute to, e.g. ['ICE Atlanta','my gym','New Gainesville SDA']", min_length=1)],
        mode: Annotated[str, Field(description="driving | transit | walking | bicycling")] = "driving",
        labels: Annotated[Optional[List[str]], Field(description="Optional names matching destinations order")] = None,
    ) -> str:
        """Drive/transit times from a home to several destinations (work, gym, church).

        Uses Google Distance Matrix for real-world travel time and distance to each
        stop in one call, and totals the round-trip daily minutes. Returns JSON.
        Requires GOOGLE_MAPS_API_KEY.
        """
        try:
            if not config.google_maps_api_key:
                return json.dumps({"status": "unavailable",
                                   "message": "Set GOOGLE_MAPS_API_KEY to enable commute times."}, indent=2)
            pt = await _geo(home_address)
            origin = f"{pt.lat},{pt.lng}" if pt else home_address
            async with httpx.AsyncClient(timeout=25) as client:
                r = await client.get("https://maps.googleapis.com/maps/api/distancematrix/json",
                                     params={"origins": origin, "destinations": "|".join(destinations),
                                             "mode": mode, "key": config.google_maps_api_key})
                r.raise_for_status()
                d = r.json()
            if d.get("status") != "OK":
                return json.dumps({"status": "error", "google_status": d.get("status"),
                                   "message": d.get("error_message", "Distance Matrix error")}, indent=2)
            elements = d["rows"][0]["elements"]
            stops, total_min = [], 0.0
            for i, el in enumerate(elements):
                lbl = (labels[i] if labels and i < len(labels) else None) or destinations[i]
                if el.get("status") == "OK":
                    mins = el["duration"]["value"] / 60.0
                    total_min += mins
                    stops.append({"destination": lbl, "duration": el["duration"]["text"],
                                  "duration_min": round(mins, 1), "distance": el["distance"]["text"]})
                else:
                    stops.append({"destination": lbl, "status": el.get("status")})
            return json.dumps({
                "home": home_address, "mode": mode, "stops": stops,
                "one_way_total_min": round(total_min, 1),
                "daily_roundtrip_min": round(total_min * 2, 1),
                "source": "Google Distance Matrix",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- Pre-foreclosure (ATTOM distress) --------------------------------
    @mcp.tool(name="pre_foreclosure_signals", annotations={"title": "Pre-Foreclosure Signals", **RO})
    async def pre_foreclosure_signals(
        address: Annotated[str, Field(description="Full street address", min_length=4)],
    ) -> str:
        """Pre-foreclosure / distress signal for an address (ATTOM).

        Calls the ATTOM data backend's pre-foreclosure endpoint when available.
        Returns JSON; if the active data provider isn't ATTOM or the foreclosure
        package isn't in the subscription, returns a clear 'not available' note
        rather than guessing.
        """
        try:
            distress = getattr(ctx.data_provider, "distress", None)
            if not callable(distress):
                return json.dumps({"status": "unavailable",
                                   "message": "Pre-foreclosure data requires the ATTOM data backend.",
                                   "active_data_provider": ctx.data_provider.name}, indent=2)
            result = await distress(address)
            if not result:
                return json.dumps({"address": address, "in_preforeclosure": False,
                                   "note": "No pre-foreclosure record found (or ATTOM foreclosure package not subscribed).",
                                   "source": ctx.data_provider.source_label}, indent=2)
            return json.dumps({"address": address, **result}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- Blended valuation (RentCast + ATTOM) ----------------------------
    @mcp.tool(name="blended_valuation", annotations={"title": "Blended Valuation", **RO})
    async def blended_valuation(
        address: Annotated[str, Field(description="Full street address", min_length=4)],
    ) -> str:
        """Cross-check value from both backends and blend them.

        Queries the data provider (ATTOM) and the listings provider (RentCast) for
        a sale AVM, then reports each estimate and a confidence-weighted blend.
        Falls back to whichever single source responds. Returns JSON.
        """
        try:
            dp, lp = ctx.data_provider, ctx.provider
            results = {}
            async def _try(p, key):
                try:
                    v = await p.estimate_value(address)
                    if v:
                        results[key] = v.to_dict()
                except Exception:
                    pass
            await _try(dp, dp.source_label)
            if lp is not dp:
                await _try(lp, lp.source_label)
            if not results:
                return json.dumps({"address": address, "status": "no_valuation",
                                   "note": "Neither backend returned a value for this address."}, indent=2)
            vals = list(results.values())
            if len(vals) == 1:
                only = vals[0]
                return json.dumps({"address": address, "sources": results,
                                   "blended_value": only["value"],
                                   "note": "Single source available."}, indent=2)
            # confidence-weighted blend
            wsum = sum(v["value"] * max(v.get("confidence", 0.5), 0.01) for v in vals)
            cw = sum(max(v.get("confidence", 0.5), 0.01) for v in vals)
            blended = round(wsum / cw)
            lo = min(v["low"] for v in vals)
            hi = max(v["high"] for v in vals)
            spread = round((max(v["value"] for v in vals) - min(v["value"] for v in vals))
                           / blended * 100, 1) if blended else None
            return json.dumps({
                "address": address, "sources": results,
                "blended_value": blended, "range_low": lo, "range_high": hi,
                "source_spread_pct": spread,
                "method": "confidence-weighted average of available AVMs",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
