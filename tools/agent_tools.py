"""Agent & broker tools: commission, seller net sheet, buyer cash-to-close,
listing-price recommendation, days-to-sell estimate, and a programmatic CMA.
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error, money

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def register_agent_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="commission_calculator", annotations={"title": "Commission Calculator", **RO})
    async def commission_calculator(
        sale_price: Annotated[int, Field(description="Sale price USD", ge=1)],
        total_commission_pct: Annotated[float, Field(description="Total commission %", ge=0, le=15)] = 6.0,
        listing_side_pct: Annotated[float, Field(description="Listing side's share of the total commission %", ge=0, le=100)] = 50.0,
        agent_split_pct: Annotated[float, Field(description="Agent's split with their broker %", ge=0, le=100)] = 70.0,
        transaction_fee: Annotated[int, Field(description="Flat transaction/admin fee deducted from agent USD", ge=0)] = 0,
    ) -> str:
        """Break down a commission: gross, per-side, and the agent's net after the broker split.

        Returns JSON with total commission, listing/buyer-side dollars, and the
        agent's take-home after their split and any flat fee.
        """
        try:
            total = sale_price * total_commission_pct / 100
            listing_side = total * listing_side_pct / 100
            buyer_side = total - listing_side
            agent_gross = listing_side  # assume our agent is the listing side
            agent_net = agent_gross * agent_split_pct / 100 - transaction_fee
            return json.dumps({
                "sale_price": sale_price, "total_commission": round(total),
                "listing_side": round(listing_side), "buyer_side": round(buyer_side),
                "agent_split_pct": agent_split_pct, "transaction_fee": transaction_fee,
                "agent_net": round(agent_net),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="seller_net_sheet", annotations={"title": "Seller Net Sheet", **RO})
    async def seller_net_sheet(
        sale_price: Annotated[int, Field(description="Expected sale price USD", ge=1)],
        loan_payoff: Annotated[int, Field(description="Mortgage payoff balance USD", ge=0)] = 0,
        commission_pct: Annotated[float, Field(ge=0, le=15)] = 6.0,
        seller_concessions: Annotated[int, Field(description="Concessions/credits to buyer USD", ge=0)] = 0,
        other_closing_costs: Annotated[Optional[int], Field(description="Title/attorney/escrow; default 1% of price", ge=0)] = None,
    ) -> str:
        """Seller net proceeds at closing after commission, payoff, and costs.

        Net = sale price - commission - loan payoff - concessions - closing costs -
        Georgia transfer tax (~$1/$1,000). Returns JSON with the itemized deductions.
        """
        try:
            commission = sale_price * commission_pct / 100
            closing = other_closing_costs if other_closing_costs is not None else round(sale_price * 0.01)
            transfer_tax = round(sale_price * 0.001)
            deductions = commission + loan_payoff + seller_concessions + closing + transfer_tax
            net = sale_price - deductions
            return json.dumps({
                "sale_price": sale_price,
                "deductions": {
                    "commission": round(commission), "loan_payoff": loan_payoff,
                    "seller_concessions": seller_concessions, "closing_costs": closing,
                    "transfer_tax": transfer_tax,
                },
                "total_deductions": round(deductions),
                "estimated_net_proceeds": round(net),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="buyer_cash_to_close", annotations={"title": "Buyer Cash to Close", **RO})
    async def buyer_cash_to_close(
        price: Annotated[int, Field(description="Purchase price USD", ge=1)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 20.0,
        closing_cost_pct: Annotated[float, Field(description="Closing costs as % of price", ge=0, le=8)] = 3.0,
        earnest_money: Annotated[int, Field(description="Earnest money already deposited (credited) USD", ge=0)] = 0,
        seller_credit: Annotated[int, Field(description="Seller credit toward buyer costs USD", ge=0)] = 0,
    ) -> str:
        """Estimate a buyer's total cash to close: down payment + closing - credits.

        Returns JSON with down payment, estimated closing costs, credits, and the
        net cash required at the table.
        """
        try:
            down = price * down_payment_pct / 100
            closing = price * closing_cost_pct / 100
            cash = down + closing - earnest_money - seller_credit
            return json.dumps({
                "price": price, "down_payment": round(down),
                "estimated_closing_costs": round(closing),
                "earnest_money_credit": earnest_money, "seller_credit": seller_credit,
                "cash_to_close": round(cash),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="listing_price_recommendation", annotations={"title": "Listing Price Recommendation", **RO})
    async def listing_price_recommendation(
        address: Annotated[str, Field(description="Subject address", min_length=4)],
        area: Annotated[Optional[str], Field(description="ZIP/area for market context; inferred if omitted")] = None,
    ) -> str:
        """Recommend a list price from the AVM and current market direction.

        Combines the sale AVM with the area's median sale price and YoY trend to
        suggest a list price and a defensible range. Returns JSON with the inputs
        and the recommendation.
        """
        try:
            v = await prov.estimate_value(address)
            if not v:
                return f"No valuation available for '{address}'."
            stats = None
            if area:
                stats = await prov.market_stats(area)
            yoy = stats.yoy_price_change_pct if stats else 0.0
            # nudge toward the trend, modestly
            suggested = round(v.value * (1 + (yoy or 0) / 100 * 0.5))
            return json.dumps({
                "address": address, "avm_value": v.value,
                "avm_range": {"low": v.low, "high": v.high},
                "area": stats.area if stats else area,
                "area_yoy_pct": yoy,
                "suggested_list_price": suggested,
                "suggested_range": {"low": v.low, "high": round(v.high * 1.02)},
                "confidence": v.confidence,
                "note": "Anchor on comps via cma_report before finalizing.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="days_to_sell_estimate", annotations={"title": "Days to Sell Estimate", **RO})
    async def days_to_sell_estimate(
        area: Annotated[str, Field(description="ZIP/area")],
        list_price: Annotated[Optional[int], Field(description="Planned list price; compared to area median", ge=0)] = None,
    ) -> str:
        """Estimate days-to-sell from the area's median DOM and price positioning.

        Starts from the area median DOM and adjusts for how the list price sits
        versus the area median sale price (priced high => slower). Returns JSON.
        """
        try:
            stats = await prov.market_stats(area)
            if not stats:
                return f"No market data for '{area}'."
            base_dom = stats.median_dom or 30
            median = stats.median_sale_price or stats.median_list_price
            factor = 1.0
            positioning = "at market"
            if list_price and median:
                ratio = list_price / median
                if ratio > 1.05:
                    factor, positioning = 1.4, "above market"
                elif ratio < 0.97:
                    factor, positioning = 0.7, "below market"
            est = round(base_dom * factor)
            return json.dumps({
                "area": stats.area, "area_median_dom": base_dom,
                "list_price": list_price, "area_median_price": median,
                "positioning": positioning,
                "estimated_days_to_sell": est,
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="cma_report", annotations={"title": "CMA Report", **RO})
    async def cma_report(
        property_id: Annotated[str, Field(description="Subject listing id", min_length=1)],
        comps: Annotated[int, Field(description="Number of comps", ge=1, le=15)] = 5,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Assemble a comparative market analysis: subject + comps + AVM + suggested price.

        Pulls the subject, its comparables (with similarity/distance), and the AVM,
        then reconciles to a suggested price range. Returns JSON or a Markdown CMA.
        """
        try:
            subj = await prov.get_listing(property_id)
            if not subj:
                return f"Error: No property found with id '{property_id}'."
            comp_objs = await prov.find_comps(property_id, limit=comps)
            avm = await prov.estimate_value(subj.address)
            comp_ppsf = [c.listing.price_per_sqft for c in comp_objs if c.listing.price_per_sqft]
            avg_ppsf = round(sum(comp_ppsf) / len(comp_ppsf), 2) if comp_ppsf else None
            implied = round(avg_ppsf * subj.sqft) if (avg_ppsf and subj.sqft) else None
            anchors = [x for x in (avm.value if avm else None, implied) if x]
            suggested = round(sum(anchors) / len(anchors)) if anchors else None
            payload = {
                "subject": subj.to_dict(),
                "comparables": [c.to_dict() for c in comp_objs],
                "avm_value": avm.value if avm else None,
                "comp_avg_ppsf": avg_ppsf, "comp_implied_value": implied,
                "suggested_price": suggested,
                "suggested_range": ({"low": round(suggested * 0.97), "high": round(suggested * 1.03)}
                                    if suggested else None),
            }
            if response_format == "json":
                return json.dumps(payload, indent=2)
            lines = [f"# CMA — {subj.address}",
                     f"Subject: {money(subj.price)} · {money(subj.price_per_sqft)}/sqft · "
                     f"{subj.beds}bd/{subj.baths}ba · {subj.sqft} sqft", "",
                     f"**AVM**: {money(avm.value) if avm else 'n/a'} · "
                     f"**Comp avg $/sqft**: {money(avg_ppsf)} → implied {money(implied)}",
                     f"**Suggested**: {money(suggested)} "
                     f"({money(payload['suggested_range']['low']) if suggested else ''}–"
                     f"{money(payload['suggested_range']['high']) if suggested else ''})", "",
                     "## Comparables"]
            for c in comp_objs:
                d = c.to_dict()
                lines.append(f"- {d['address']} — {money(d['price'])} · {money(d.get('price_per_sqft'))}/sqft "
                             f"· {d['similarity']*100:.0f}% match"
                             + (f", {d['distance_mi']} mi" if d.get('distance_mi') is not None else ""))
            return "\n".join(lines)
        except Exception as e:
            return handle_provider_error(e)
