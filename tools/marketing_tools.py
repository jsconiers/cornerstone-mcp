"""Marketing, media & export tools.

Self-contained generators for listing collateral and data export: print flyer,
social posts, single-property landing page, CMA comp grid, QR code (offline SVG
via segno), email campaigns, CSV/Markdown export, staging checklist, schematic
floor plan, photo virtual tour, static-map markup, and a composite community
rating. Media tools pass through provided photo/URL data and never fabricate it.
"""
from __future__ import annotations

import csv
import html
import io
import json
from typing import Annotated, Dict, List, Optional

import httpx
import segno
from pydantic import Field

from context import ServerContext
from utils import handle_provider_error
from geo import static_map_url, osm_marker_url

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
RO_OPEN = {**RO, "openWorldHint": True}
NL = chr(10)

_BASE_CSS = "<style>"
_BASE_CSS += "body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;margin:0;color:#1a1a2e;}"
_BASE_CSS += ".wrap{max-width:820px;margin:0 auto;padding:28px;}"
_BASE_CSS += ".price{font-size:34px;font-weight:800;color:#0b5fff;}"
_BASE_CSS += ".addr{font-size:20px;font-weight:600;margin:4px 0 14px;}"
_BASE_CSS += ".facts{display:flex;gap:22px;font-size:15px;margin:10px 0 18px;flex-wrap:wrap;}"
_BASE_CSS += ".facts b{font-size:20px;display:block;}"
_BASE_CSS += ".grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;}"
_BASE_CSS += ".grid img{width:100%;height:190px;object-fit:cover;border-radius:10px;}"
_BASE_CSS += "ul.feat{columns:2;font-size:14px;line-height:1.7;}"
_BASE_CSS += ".agent{margin-top:22px;padding-top:14px;border-top:2px solid #eee;font-size:14px;color:#555;}"
_BASE_CSS += "table.cma{border-collapse:collapse;width:100%;font-size:13px;}"
_BASE_CSS += "table.cma th,table.cma td{border:1px solid #ddd;padding:7px 9px;text-align:left;}"
_BASE_CSS += "table.cma th{background:#0b5fff;color:#fff;}"
_BASE_CSS += "table.cma tr.subject{background:#fff7d6;font-weight:700;}"
_BASE_CSS += ".btn{display:inline-block;background:#0b5fff;color:#fff;padding:11px 20px;border-radius:8px;text-decoration:none;font-weight:600;}"
_BASE_CSS += "</style>"


def _money(v) -> str:
    try:
        return "$" + format(int(round(float(v))), ",")
    except (TypeError, ValueError):
        return str(v)


def _esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def register_marketing_tools(mcp, ctx: ServerContext) -> None:
    config = ctx.config
    geocoder = ctx.geocoder

    # ---- listing flyer ----------------------------------------------------
    @mcp.tool(name="listing_flyer", annotations={"title": "Listing Flyer (HTML)", **RO})
    async def listing_flyer(
        address: Annotated[str, Field(min_length=4)],
        price: Annotated[int, Field(gt=0)],
        beds: Annotated[int, Field(ge=0)] = 3,
        baths: Annotated[float, Field(ge=0)] = 2.0,
        sqft: Annotated[int, Field(ge=0)] = 1800,
        features: Annotated[Optional[List[str]], Field(description="Bullet selling points")] = None,
        photo_urls: Annotated[Optional[List[str]], Field(description="Image URLs (passed through)")] = None,
        headline: Annotated[Optional[str], Field()] = None,
        agent_name: Annotated[Optional[str], Field()] = None,
        agent_phone: Annotated[Optional[str], Field()] = None,
    ) -> str:
        """Print-ready single-page HTML flyer for a listing (import to Canva/print to PDF).

        Returns a self-contained HTML document. Photos are passed through as-is.
        """
        try:
            feats = features or ["Updated kitchen", "Spacious primary suite", "Great location"]
            photos = (photo_urls or [])[:4]
            gallery = "".join(f'<img src="{_esc(u)}" alt="photo">' for u in photos)
            feat_li = "".join(f"<li>{_esc(f)}</li>" for f in feats)
            head = _esc(headline or "Just Listed")
            agent = ""
            if agent_name or agent_phone:
                agent = f'<div class="agent">Presented by <b>{_esc(agent_name)}</b> &nbsp; {_esc(agent_phone)}</div>'
            body = (
                '<div class="wrap">'
                f'<div style="color:#0b5fff;font-weight:700;letter-spacing:2px;">{head.upper()}</div>'
                f'<div class="price">{_money(price)}</div>'
                f'<div class="addr">{_esc(address)}</div>'
                f'<div class="grid">{gallery}</div>'
                '<div class="facts">'
                f'<div><b>{beds}</b>Beds</div><div><b>{baths}</b>Baths</div>'
                f'<div><b>{format(int(sqft),",")}</b>Sq Ft</div>'
                f'<div><b>{_money(round(price/sqft) if sqft else 0)}</b>$/sqft</div>'
                '</div>'
                f'<ul class="feat">{feat_li}</ul>'
                f'{agent}'
                '</div>'
            )
            doc = "<!doctype html><html><head><meta charset='utf-8'>" + _BASE_CSS + "</head><body>" + body + "</body></html>"
            return json.dumps({"format": "html", "html": doc, "photos_used": len(photos),
                               "note": "Self-contained flyer; print to PDF or import the HTML to Canva."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- social post ------------------------------------------------------
    @mcp.tool(name="social_media_post", annotations={"title": "Social Media Post", **RO})
    async def social_media_post(
        address: Annotated[str, Field(min_length=3)],
        price: Annotated[int, Field(gt=0)],
        beds: Annotated[int, Field(ge=0)] = 3,
        baths: Annotated[float, Field(ge=0)] = 2.0,
        sqft: Annotated[int, Field(ge=0)] = 1800,
        highlights: Annotated[Optional[List[str]], Field()] = None,
        platform: Annotated[str, Field(description="instagram | facebook | x | linkedin")] = "instagram",
        open_house: Annotated[Optional[str], Field(description="e.g. 'Sat 1-3pm'")] = None,
    ) -> str:
        """Platform-tuned caption + hashtags for a listing (deterministic, no LLM needed).

        Returns JSON with caption, hashtags, and character count tuned to the
        platform's norms.
        """
        try:
            hl = highlights or ["move-in ready", "great natural light", "prime location"]
            city = address.split(",")[1].strip() if "," in address else "town"
            oh = f" OPEN HOUSE {open_house}!" if open_house else ""
            base_tags = ["#realestate", "#forsale", "#justlisted", "#homesweethome",
                         "#dreamhome", f"#{city.replace(' ', '').lower()}realestate", "#househunting"]
            if platform == "linkedin":
                caption = (f"New listing: {address}. {beds}BR/{baths}BA, {format(int(sqft),',')} sq ft, "
                           f"offered at {_money(price)}.{oh} Highlights: {', '.join(hl)}. "
                           "Reach out for a private showing or the full marketing package.")
                tags = ["#realestate", "#realestateinvesting", "#property", f"#{city.replace(' ', '').lower()}"]
            elif platform == "x":
                caption = f"JUST LISTED {address} | {beds}BR/{baths}BA | {_money(price)}.{oh} {hl[0].capitalize()}. DM for a tour!"
                tags = base_tags[:4]
            elif platform == "facebook":
                caption = (f"Just Listed in {city}!{oh}{NL}{address}{NL}{_money(price)} | {beds} bed / {baths} bath / "
                           f"{format(int(sqft),',')} sq ft{NL}{NL}What you will love: {', '.join(hl)}.{NL}Message me to schedule a showing.")
                tags = base_tags
            else:  # instagram
                bullet = (NL).join(f"- {h}" for h in hl)
                caption = (f"JUST LISTED in {city}{oh}{NL}{_money(price)} | {beds}BR {baths}BA | {format(int(sqft),',')} sqft{NL}{NL}{bullet}{NL}{NL}Tap the link in bio or DM to tour.")
                tags = base_tags + ["#interiordesign", "#newhome", "#realtorlife"]
            full = caption + NL + NL + " ".join(tags)
            return json.dumps({"platform": platform, "caption": caption, "hashtags": tags,
                               "full_post": full, "char_count": len(full)}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- landing page -----------------------------------------------------
    @mcp.tool(name="landing_page", annotations={"title": "Property Landing Page (HTML)", **RO})
    async def landing_page(
        address: Annotated[str, Field(min_length=4)],
        price: Annotated[int, Field(gt=0)],
        description: Annotated[str, Field(min_length=10)],
        beds: Annotated[int, Field(ge=0)] = 3,
        baths: Annotated[float, Field(ge=0)] = 2.0,
        sqft: Annotated[int, Field(ge=0)] = 1800,
        photo_urls: Annotated[Optional[List[str]], Field()] = None,
        agent_name: Annotated[Optional[str], Field()] = None,
        agent_email: Annotated[Optional[str], Field()] = None,
    ) -> str:
        """Single-property landing page (hero, gallery, details, lead-capture markup, map link).

        Returns a self-contained HTML document with an OSM/Google map link for the
        address. The lead form is static markup (wire it to your CRM/endpoint).
        """
        try:
            photos = (photo_urls or [])[:8]
            hero = _esc(photos[0]) if photos else ""
            gallery = "".join(f'<img src="{_esc(u)}" alt="photo">' for u in photos[1:])
            from urllib.parse import quote_plus
            map_link = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(address)
            hero_css = "<style>.hero{height:380px;background:#222 center/cover no-repeat;"
            if hero:
                hero_css += "background-image:url('" + hero + "');"
            hero_css += "} .lead{background:#f4f7ff;padding:20px;border-radius:12px;margin-top:20px;}"
            hero_css += ".lead input,.lead textarea{width:100%;padding:10px;margin:6px 0;border:1px solid #ccc;border-radius:7px;box-sizing:border-box;}</style>"
            body = (
                '<div class="hero"></div><div class="wrap">'
                f'<div class="price">{_money(price)}</div><div class="addr">{_esc(address)}</div>'
                '<div class="facts">'
                f'<div><b>{beds}</b>Beds</div><div><b>{baths}</b>Baths</div><div><b>{format(int(sqft),",")}</b>Sq Ft</div></div>'
                f'<p style="line-height:1.7;font-size:15px;">{_esc(description)}</p>'
                f'<div class="grid">{gallery}</div>'
                f'<p><a class="btn" href="{map_link}" target="_blank">View on Map</a></p>'
                '<div class="lead"><h3>Request a private showing</h3>'
                '<input placeholder="Your name"><input placeholder="Email"><input placeholder="Phone">'
                '<textarea placeholder="Message" rows="3"></textarea>'
                '<a class="btn" href="#">Send request</a></div>'
            )
            if agent_name or agent_email:
                body += f'<div class="agent">Listing agent: <b>{_esc(agent_name)}</b> &nbsp; {_esc(agent_email)}</div>'
            body += "</div>"
            doc = "<!doctype html><html><head><meta charset='utf-8'>" + _BASE_CSS + hero_css + "</head><body>" + body + "</body></html>"
            return json.dumps({"format": "html", "html": doc, "map_link": map_link,
                               "note": "Static lead form; connect the button to your CRM/endpoint."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- CMA comp grid ----------------------------------------------------
    @mcp.tool(name="comp_grid", annotations={"title": "CMA Comp Grid (HTML+JSON)", **RO})
    async def comp_grid(
        subject: Annotated[Dict, Field(description="{address, price, beds, baths, sqft}")],
        comps: Annotated[List[Dict], Field(description="Each {address, price, beds, baths, sqft, sale_date?}")],
    ) -> str:
        """Side-by-side CMA grid: subject vs comps with $/sqft and a price indication.

        Returns JSON with an HTML table plus a summary (avg/median $/sqft, implied
        value range for the subject). Pure formatting over the rows you provide.
        """
        try:
            def ppsf(r):
                s = r.get("sqft") or 0
                return round(r["price"] / s) if (s and r.get("price")) else None
            rows = [{"role": "Subject", **subject}] + [{"role": "Comp", **c} for c in comps]
            header = ["", "Address", "Price", "Beds", "Baths", "SqFt", "$/SqFt", "Sale Date"]
            trs = ["<tr>" + "".join(f"<th>{h}</th>" for h in header) + "</tr>"]
            for r in rows:
                cls = ' class="subject"' if r["role"] == "Subject" else ""
                trs.append(
                    f'<tr{cls}><td>{r["role"]}</td><td>{_esc(r.get("address"))}</td>'
                    f'<td>{_money(r.get("price"))}</td><td>{_esc(r.get("beds"))}</td>'
                    f'<td>{_esc(r.get("baths"))}</td><td>{_esc(r.get("sqft"))}</td>'
                    f'<td>{_money(ppsf(r)) if ppsf(r) else "-"}</td><td>{_esc(r.get("sale_date","-"))}</td></tr>')
            table = '<table class="cma">' + "".join(trs) + "</table>"
            comp_ppsf = sorted([ppsf(c) for c in comps if ppsf(c)])
            summary = {}
            if comp_ppsf:
                avg = round(sum(comp_ppsf) / len(comp_ppsf))
                mid = comp_ppsf[len(comp_ppsf) // 2]
                ssf = subject.get("sqft") or 0
                summary = {
                    "comp_count": len(comp_ppsf),
                    "avg_price_per_sqft": avg, "median_price_per_sqft": mid,
                    "ppsf_low": comp_ppsf[0], "ppsf_high": comp_ppsf[-1],
                    "implied_value_low": round(comp_ppsf[0] * ssf) if ssf else None,
                    "implied_value_mid": round(mid * ssf) if ssf else None,
                    "implied_value_high": round(comp_ppsf[-1] * ssf) if ssf else None,
                }
            doc = "<!doctype html><html><head><meta charset='utf-8'>" + _BASE_CSS + "</head><body><div class='wrap'>" + table + "</div></body></html>"
            return json.dumps({"format": "html", "html": doc, "summary": summary}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- QR code ----------------------------------------------------------
    @mcp.tool(name="qr_code", annotations={"title": "QR Code (SVG)", **RO})
    async def qr_code(
        data: Annotated[str, Field(description="URL or text to encode", min_length=1)],
        scale: Annotated[int, Field(ge=1, le=20)] = 6,
        dark: Annotated[str, Field(description="Module color")] = "#000000",
        light: Annotated[str, Field(description="Background color")] = "#ffffff",
    ) -> str:
        """Generate an offline QR code as inline SVG (segno). No network needed.

        Encodes a URL (e.g. a listing landing page) or text. Returns JSON with the
        SVG string.
        """
        try:
            qr = segno.make(data, error="m")
            buff = io.BytesIO()
            qr.save(buff, kind="svg", scale=scale, dark=dark, light=light, xmldecl=False, svgns=True)
            svg = buff.getvalue().decode("utf-8")
            return json.dumps({"format": "svg", "data_encoded": data, "svg": svg}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- email campaign ---------------------------------------------------
    @mcp.tool(name="email_campaign", annotations={"title": "Email Campaign Draft", **RO})
    async def email_campaign(
        campaign_type: Annotated[str, Field(description="just_listed | open_house | price_drop | under_contract | buyer_nurture")] = "just_listed",
        address: Annotated[Optional[str], Field()] = None,
        price: Annotated[Optional[int], Field()] = None,
        highlights: Annotated[Optional[List[str]], Field()] = None,
        open_house: Annotated[Optional[str], Field()] = None,
        agent_name: Annotated[Optional[str], Field()] = None,
    ) -> str:
        """Draft a real-estate email (subject, preview, text + HTML body) by campaign type.

        Deterministic templates for the common listing lifecycle emails. Returns
        JSON ready to paste into your ESP.
        """
        try:
            hl = highlights or ["spacious layout", "updated finishes", "prime location"]
            addr = address or "this home"
            sign = ("- " + agent_name) if agent_name else "- Your agent"
            t = campaign_type
            if t == "open_house":
                subject = f"Open House {open_house or 'this weekend'}: {addr}"
                lead = f"You are invited to tour {addr} in person{(' ' + open_house) if open_house else ''}."
            elif t == "price_drop":
                subject = f"Price Improvement: {addr}" + (f" now {_money(price)}" if price else "")
                lead = f"Great news - the price on {addr} just improved" + (f" to {_money(price)}." if price else ".")
            elif t == "under_contract":
                subject = f"Under Contract: {addr}"
                lead = f"{addr} is now under contract. Looking for something similar? I have options."
            elif t == "buyer_nurture":
                subject = "New homes matching your search"
                lead = "A few new listings hit the market that fit what you are looking for."
            else:
                subject = f"Just Listed: {addr}" + (f" - {_money(price)}" if price else "")
                lead = f"I am excited to share a new listing: {addr}" + (f", offered at {_money(price)}." if price else ".")
            bullets = "".join(f"<li>{_esc(h)}</li>" for h in hl)
            body_text = lead + NL + NL + "Highlights: " + ", ".join(hl) + "." + NL + NL + "Reply to schedule a private showing." + NL + sign
            body_html = ("<div style='font-family:Arial,sans-serif;max-width:560px;'>"
                         f"<p>{_esc(lead)}</p><ul>{bullets}</ul>"
                         "<p><a href='#' style='background:#0b5fff;color:#fff;padding:10px 18px;border-radius:7px;text-decoration:none;'>Schedule a showing</a></p>"
                         f"<p>{_esc(sign)}</p></div>")
            return json.dumps({"campaign_type": t, "subject": subject,
                               "preview_text": lead[:90], "body_text": body_text, "body_html": body_html}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- export report ----------------------------------------------------
    @mcp.tool(name="export_report", annotations={"title": "Export Report (CSV/Markdown)", **RO})
    async def export_report(
        title: Annotated[str, Field(min_length=1)],
        rows: Annotated[List[Dict], Field(description="List of row objects (dicts)")],
        columns: Annotated[Optional[List[str]], Field(description="Column order; default = keys of first row")] = None,
        format: Annotated[str, Field(description="csv | markdown")] = "csv",
        output_path: Annotated[Optional[str], Field(description="Absolute path to also write the file")] = None,
    ) -> str:
        """Export rows to CSV or a Markdown table; optionally write to disk.

        Returns JSON with the rendered content and, if output_path is given and
        its directory exists, the path written. Turns any tool's row output into a
        shareable artifact.
        """
        try:
            if not rows:
                return json.dumps({"status": "empty", "message": "No rows to export."}, indent=2)
            cols = columns or list(rows[0].keys())
            if format == "markdown":
                head = "| " + " | ".join(cols) + " |"
                sep = "| " + " | ".join("---" for _ in cols) + " |"
                lines = [head, sep]
                for r in rows:
                    lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
                content = ("# " + title) + NL + NL + (NL).join(lines) + NL
            else:
                buff = io.StringIO()
                w = csv.DictWriter(buff, fieldnames=cols, extrasaction="ignore")
                w.writeheader()
                for r in rows:
                    w.writerow({c: r.get(c, "") for c in cols})
                content = buff.getvalue()
            written = None
            if output_path:
                import os
                d = os.path.dirname(output_path) or "."
                if os.path.isdir(d):
                    with open(output_path, "w") as fh:
                        fh.write(content)
                    written = output_path
                else:
                    written = f"(not written: directory does not exist: {d})"
            return json.dumps({"format": format, "title": title, "row_count": len(rows),
                               "columns": cols, "content": content, "written_to": written}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- staging suggestions ---------------------------------------------
    @mcp.tool(name="staging_suggestions", annotations={"title": "Staging Suggestions", **RO})
    async def staging_suggestions(
        property_type: Annotated[str, Field(description="single_family | condo | townhome | multifamily")] = "single_family",
        rooms: Annotated[Optional[List[str]], Field(description="Rooms to stage; default common set")] = None,
        condition: Annotated[str, Field(description="excellent | good | dated | needs_work")] = "good",
        season: Annotated[Optional[str], Field(description="spring | summer | fall | winter")] = None,
    ) -> str:
        """Room-by-room staging & prep checklist (deterministic, no LLM needed).

        Returns JSON keyed by room with concrete prep actions, plus whole-home and
        seasonal notes tuned to the stated condition.
        """
        try:
            rooms = rooms or ["exterior", "living_room", "kitchen", "primary_bedroom", "bathroom"]
            playbook = {
                "exterior": ["Pressure-wash siding and walkway", "Fresh mulch and trimmed shrubs", "Paint or clean the front door, add a new mat"],
                "living_room": ["Neutralize wall color", "Remove ~30 pct of furniture to open space", "Add warm lighting and a few accent pillows"],
                "kitchen": ["Clear all counters except 1-2 styled items", "Deep-clean appliances and grout", "Swap dated hardware/faucet if budget allows"],
                "primary_bedroom": ["Hotel-style neutral bedding", "Remove personal photos", "Symmetrical nightstands and lamps"],
                "bathroom": ["Fresh white towels and a clean liner", "Clear the counter; hide toiletries", "Re-caulk and polish fixtures"],
                "dining_room": ["Set the table simply", "Center a low arrangement", "Define the space with a rug"],
                "home_office": ["Cable-manage and declutter the desk", "Add greenery", "Ensure strong, even lighting"],
                "basement": ["Dehumidify and brighten", "Define zones (storage vs living)", "Add lighting to dark corners"],
            }
            out = {r: playbook.get(r, ["Declutter", "Deep clean", "Improve lighting"]) for r in rooms}
            whole = ["Maximize natural light (open blinds)", "Depersonalize", "Neutral, cohesive palette", "Fresh flowers/greenery in key rooms"]
            if condition in ("dated", "needs_work"):
                whole.append("Prioritize paint, flooring, and lighting - highest ROI cosmetic fixes")
            if condition == "excellent":
                whole.append("Light staging only; let the finishes speak")
            seasonal = {"spring": "Showcase the yard and natural light",
                        "summer": "Keep it cool and bright; highlight outdoor living",
                        "fall": "Warm textures and tidy leaves outside",
                        "winter": "Cozy lighting, set a comfortable temperature, clear walkways"}
            return json.dumps({"property_type": property_type, "condition": condition,
                               "rooms": out, "whole_home": whole,
                               "seasonal_note": seasonal.get(season) if season else None}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- floor plan (schematic) ------------------------------------------
    @mcp.tool(name="floor_plan", annotations={"title": "Schematic Floor Plan (SVG)", **RO})
    async def floor_plan(
        rooms: Annotated[List[Dict], Field(description="Each {name, width_ft, length_ft}")],
        px_per_ft: Annotated[int, Field(ge=3, le=20)] = 7,
    ) -> str:
        """Schematic (not measured) floor-plan SVG from room dimensions.

        Packs labeled, to-scale room boxes left-to-right and wraps rows. Useful as
        a quick visual; it is NOT an architectural drawing. Returns JSON with SVG.
        """
        try:
            pad, gap, maxw = 16, 8, 760
            x, y, row_h = pad, pad, 0
            boxes = []
            for r in rooms:
                w = max(1, float(r.get("width_ft", 10))) * px_per_ft
                h = max(1, float(r.get("length_ft", 10))) * px_per_ft
                if x + w + pad > maxw and x > pad:
                    x = pad
                    y += row_h + gap
                    row_h = 0
                boxes.append((x, y, w, h, r.get("name", "Room"),
                              f'{int(r.get("width_ft",10))}x{int(r.get("length_ft",10))} ft'))
                x += w + gap
                row_h = max(row_h, h)
            total_h = y + row_h + pad
            parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {maxw} {int(total_h)}" font-family="Arial">']
            parts.append(f'<rect x="0" y="0" width="{maxw}" height="{int(total_h)}" fill="#f8fafc"/>')
            for (bx, by, bw, bh, name, dim) in boxes:
                parts.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="#e7eefc" stroke="#0b5fff" stroke-width="2"/>')
                parts.append(f'<text x="{bx + bw/2}" y="{by + bh/2 - 2}" text-anchor="middle" font-size="13" font-weight="700" fill="#11264a">{_esc(name)}</text>')
                parts.append(f'<text x="{bx + bw/2}" y="{by + bh/2 + 14}" text-anchor="middle" font-size="11" fill="#5b6b86">{_esc(dim)}</text>')
            parts.append("</svg>")
            svg = "".join(parts)
            total_sqft = sum(float(r.get("width_ft", 10)) * float(r.get("length_ft", 10)) for r in rooms)
            return json.dumps({"format": "svg", "room_count": len(rooms),
                               "total_sqft_of_listed_rooms": int(total_sqft), "svg": svg,
                               "note": "Schematic only - not to architectural standards."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- virtual tour -----------------------------------------------------
    @mcp.tool(name="virtual_tour", annotations={"title": "Photo Virtual Tour (HTML)", **RO})
    async def virtual_tour(
        title: Annotated[str, Field(min_length=1)],
        photos: Annotated[List[Dict], Field(description="Each {url, caption?}")],
    ) -> str:
        """Self-contained HTML photo tour (CSS scroll-snap gallery, no JS).

        Passes provided photo URLs through into a swipeable/scrollable gallery.
        Returns JSON with the HTML document.
        """
        try:
            css = "<style>.tour{max-width:900px;margin:0 auto;}"
            css += ".film{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;gap:10px;padding:12px;}"
            css += ".slide{flex:0 0 100%;scroll-snap-align:center;text-align:center;}"
            css += ".slide img{width:100%;height:460px;object-fit:cover;border-radius:12px;}"
            css += ".cap{font-size:14px;color:#555;margin-top:6px;}"
            css += "h2{text-align:center;font-family:Arial;}</style>"
            slides = []
            for p in photos[:30]:
                cap = f'<div class="cap">{_esc(p.get("caption"))}</div>' if p.get("caption") else ""
                slides.append(f'<div class="slide"><img src="{_esc(p.get("url"))}" alt="tour">{cap}</div>')
            body = f'<div class="tour"><h2>{_esc(title)}</h2><div class="film">{"".join(slides)}</div></div>'
            doc = "<!doctype html><html><head><meta charset='utf-8'>" + css + "</head><body>" + body + "</body></html>"
            return json.dumps({"format": "html", "photo_count": len(photos[:30]), "html": doc,
                               "note": "Photos passed through as-is; no media is generated."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- map image --------------------------------------------------------
    @mcp.tool(name="map_image", annotations={"title": "Static Map Markup", **RO_OPEN})
    async def map_image(
        address: Annotated[Optional[str], Field(description="Address to geocode (or pass lat/lng)")] = None,
        lat: Annotated[Optional[float], Field()] = None,
        lng: Annotated[Optional[float], Field()] = None,
        zoom: Annotated[int, Field(ge=1, le=20)] = 15,
    ) -> str:
        """Static-map image URL (Google when keyed) + an OSM link for a location.

        Geocodes the address when lat/lng are not supplied. Returns JSON; the
        Google static-map URL is included only when GOOGLE_MAPS_API_KEY is set.
        """
        try:
            if lat is None or lng is None:
                if not address:
                    return "Error: provide an address or lat/lng."
                pt = await geocoder.geocode(address)
                if not pt:
                    return f"Error: could not geocode '{address}'."
                lat, lng = pt.lat, pt.lng
            gmap = static_map_url(lat, lng, api_key=config.google_maps_api_key) if config.google_maps_api_key else None
            return json.dumps({"lat": lat, "lng": lng, "zoom": zoom,
                               "google_static_map_url": gmap,
                               "osm_link": osm_marker_url(lat, lng),
                               "note": None if gmap else "Set GOOGLE_MAPS_API_KEY for a static-map image URL."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- community rating -------------------------------------------------
    @mcp.tool(name="community_rating", annotations={"title": "Community Livability Rating", **RO_OPEN})
    async def community_rating(
        address: Annotated[str, Field(min_length=4)],
        school_rating_0_10: Annotated[Optional[float], Field(description="GreatSchools-style 0-10 if known", ge=0, le=10)] = None,
        commute_minutes: Annotated[Optional[float], Field(description="One-way commute to your anchor", ge=0)] = None,
        amenity_count: Annotated[Optional[int], Field(description="Nearby amenities (groceries/parks/dining)", ge=0)] = None,
    ) -> str:
        """Composite 0-100 livability score from available signals (honest about gaps).

        Pulls walk/transit/bike from Walk Score (when keyed) and blends optional
        school/commute/amenity inputs with documented weights. Lists which signals
        were present vs estimated. Returns JSON.
        """
        try:
            components, sources, missing = {}, [], []
            walk = transit = bike = None
            if config.walkscore_api_key:
                pt = await geocoder.geocode(address)
                if pt:
                    async with httpx.AsyncClient(timeout=20) as client:
                        r = await client.get("https://api.walkscore.com/score",
                                             params={"format": "json", "address": address, "lat": pt.lat,
                                                     "lon": pt.lng, "transit": 1, "bike": 1,
                                                     "wsapikey": config.walkscore_api_key})
                        if r.status_code == 200 and r.json().get("status") == 1:
                            d = r.json()
                            walk = d.get("walkscore")
                            transit = (d.get("transit") or {}).get("score")
                            bike = (d.get("bike") or {}).get("score")
                            sources.append("Walk Score")
            if walk is not None:
                components["walkability"] = walk
            else:
                missing.append("walkability (set WALKSCORE_API_KEY)")
            if transit is not None:
                components["transit"] = transit
            if bike is not None:
                components["bike"] = bike
            if school_rating_0_10 is not None:
                components["schools"] = round(school_rating_0_10 * 10, 1)
                sources.append("schools (user-provided)")
            else:
                missing.append("schools (pass school_rating_0_10)")
            if commute_minutes is not None:
                components["commute"] = max(0, round(100 - commute_minutes * 1.5, 1))
                sources.append("commute (user-provided)")
            else:
                missing.append("commute (pass commute_minutes)")
            if amenity_count is not None:
                components["amenities"] = min(100, amenity_count * 10)
                sources.append("amenities (user-provided)")
            else:
                missing.append("amenities (pass amenity_count)")
            score = round(sum(components.values()) / len(components)) if components else None
            band = None
            if score is not None:
                band = ("Excellent" if score >= 80 else "Very good" if score >= 65
                        else "Average" if score >= 50 else "Below average" if score >= 35 else "Limited")
            return json.dumps({
                "address": address, "community_score_0_100": score, "rating": band,
                "components": components, "data_sources": sources, "missing_signals": missing,
                "method": "Equal-weighted average of available 0-100 components; commute scored as 100 - 1.5*minutes.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
