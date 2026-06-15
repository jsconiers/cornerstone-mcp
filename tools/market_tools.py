"""Market intelligence tools: overview, area stats, trends, investment, comparisons."""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error, money, num, now_iso

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def _market_md(s: dict) -> str:
    return "\n".join([
        f"## {s['area']}",
        f"- **Median list / sale**: {money(s.get('median_list_price'))} / {money(s.get('median_sale_price'))}",
        f"- **$/sqft**: {money(s.get('median_ppsf'))} | **Median DOM**: {s.get('median_dom', 'n/a')}",
        f"- **Active inventory**: {num(s.get('active_inventory'))} | **New listings**: {num(s.get('new_listings'))}",
        f"- **Months supply**: {s.get('months_supply', 'n/a')} | **YoY price**: {s.get('yoy_price_change_pct', 'n/a')}%",
    ])


def _amortized_pi(loan: float, annual_rate_pct: float, years: int) -> float:
    mr = annual_rate_pct / 100 / 12
    n = years * 12
    if mr <= 0:
        return loan / n
    return loan * (mr * (1 + mr) ** n) / ((1 + mr) ** n - 1)


def register_market_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="market_overview", annotations={"title": "Market Overview", **RO})
    async def market_overview(
        area: Annotated[Optional[str], Field(description="ZIP/area; omit to summarize all known areas")] = None,
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """High-level market snapshot for one area, or all known areas if omitted.

        Returns: a single MarketStats object, or a list of them, as JSON/Markdown.
        """
        try:
            if area:
                s = await prov.market_stats(area)
                if not s:
                    return f"No market data for '{area}'."
                return json.dumps(s.to_dict(), indent=2) if response_format == "json" else _market_md(s.to_dict())
            areas = await prov.list_areas()
            stats = []
            for a in areas:
                s = await prov.market_stats(a.zips[0] if a.zips else a.name)
                if s:
                    stats.append(s.to_dict())
            if response_format == "json":
                return json.dumps({"count": len(stats), "markets": stats}, indent=2)
            return "# Market overview\n\n" + "\n\n".join(_market_md(s) for s in stats)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="area_market_stats", annotations={"title": "Area Market Stats", **RO})
    async def area_market_stats(
        area: Annotated[str, Field(description="ZIP or area name")],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Full market statistics for a single ZIP/area.

        Returns: MarketStats {median_list_price, median_sale_price, median_ppsf,
        median_dom, active_inventory, new_listings, months_supply,
        yoy_price_change_pct, as_of} JSON or Markdown.
        """
        try:
            s = await prov.market_stats(area)
            if not s:
                return f"No market data for '{area}'."
            return json.dumps(s.to_dict(), indent=2) if response_format == "json" else _market_md(s.to_dict())
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="price_trends", annotations={"title": "Price Trends", **RO})
    async def price_trends(
        area: Annotated[str, Field(description="ZIP or area name")],
    ) -> str:
        """Report current median price and year-over-year trend for an area.

        Returns: {area, median_price, yoy_price_change_pct, direction, as_of}.
        Note: point-in-time providers expose YoY rather than a full time series.
        """
        try:
            s = await prov.market_stats(area)
            if not s:
                return f"No market data for '{area}'."
            median = s.median_sale_price or s.median_list_price
            yoy = s.yoy_price_change_pct
            direction = ("appreciating" if (yoy or 0) > 0.5 else
                         "cooling" if (yoy or 0) < -0.5 else "flat")
            return json.dumps({"area": s.area, "median_price": median,
                               "yoy_price_change_pct": yoy, "direction": direction,
                               "as_of": s.as_of or now_iso()}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="days_on_market_report", annotations={"title": "Days On Market Report", **RO})
    async def days_on_market_report(
        area: Annotated[str, Field(description="ZIP or area name")],
    ) -> str:
        """Assess supply/demand balance for an area from DOM, inventory, and months-supply.

        Returns: {area, median_dom, active_inventory, months_supply,
        market_condition} where condition is seller/balanced/buyer market.
        """
        try:
            s = await prov.market_stats(area)
            if not s:
                return f"No market data for '{area}'."
            ms = s.months_supply
            condition = ("seller's market" if (ms is not None and ms < 3) else
                         "buyer's market" if (ms is not None and ms > 6) else "balanced market")
            return json.dumps({"area": s.area, "median_dom": s.median_dom,
                               "active_inventory": s.active_inventory, "months_supply": ms,
                               "market_condition": condition}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="compare_areas", annotations={"title": "Compare Areas", **RO})
    async def compare_areas(
        areas: Annotated[str, Field(description="Comma-separated ZIPs/areas, e.g. '30080, 30126, 30339'")],
        response_format: Literal["markdown", "json"] = "markdown",
    ) -> str:
        """Compare market statistics across multiple areas side by side.

        Returns: a list of MarketStats (JSON) or a comparison table (Markdown).
        """
        try:
            names = [a.strip() for a in areas.split(",") if a.strip()]
            rows = []
            for nm in names:
                s = await prov.market_stats(nm)
                if s:
                    rows.append(s.to_dict())
            if not rows:
                return f"No market data for any of: {areas}."
            if response_format == "json":
                return json.dumps({"count": len(rows), "markets": rows}, indent=2)
            head = ("| Area | Median sale | $/sqft | DOM | Mo. supply | YoY |\n"
                    "|---|---|---|---|---|---|")
            body = [f"| {r['area']} | {money(r.get('median_sale_price') or r.get('median_list_price'))} "
                    f"| {money(r.get('median_ppsf'))} | {r.get('median_dom','n/a')} "
                    f"| {r.get('months_supply','n/a')} | {r.get('yoy_price_change_pct','n/a')}% |"
                    for r in rows]
            return "# Area comparison\n\n" + head + "\n" + "\n".join(body)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="investment_analysis", annotations={"title": "Investment Analysis", **RO})
    async def investment_analysis(
        address: Annotated[str, Field(description="Property address to analyze", min_length=4)],
        purchase_price: Annotated[Optional[int], Field(description="Override price; defaults to AVM", ge=0)] = None,
        monthly_rent: Annotated[Optional[int], Field(description="Override rent; defaults to rent AVM", ge=0)] = None,
        down_payment_pct: Annotated[float, Field(description="Down payment %", ge=0, le=100)] = 20.0,
        interest_rate: Annotated[float, Field(description="Mortgage APR %", ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        expense_ratio: Annotated[float, Field(description="Operating expense ratio (taxes/ins/maint/vacancy/mgmt)", ge=0, le=0.9)] = 0.40,
    ) -> str:
        """Run a buy-and-hold investment analysis for an address.

        Pulls the sale AVM and rent AVM (unless overridden), then computes NOI, cap
        rate, gross rent multiplier, the 1% rule, monthly debt service, monthly
        cash flow, and cash-on-cash return assuming 3% closing costs.

        Returns: JSON with inputs and computed metrics plus a short verdict.
        """
        try:
            if purchase_price is None:
                val = await prov.estimate_value(address)
                purchase_price = val.value if val else None
            if monthly_rent is None:
                rv = await prov.estimate_rent(address)
                monthly_rent = rv.value if rv else None
            if not purchase_price or not monthly_rent:
                return "Error: Could not determine purchase price and/or rent for this address."

            annual_gross = monthly_rent * 12
            noi = annual_gross * (1 - expense_ratio)
            cap_rate = round(noi / purchase_price * 100, 2)
            grm = round(purchase_price / annual_gross, 1)
            one_pct = round(monthly_rent / purchase_price * 100, 2)
            down = purchase_price * down_payment_pct / 100
            loan = purchase_price - down
            pi_m = _amortized_pi(loan, interest_rate, loan_term_years)
            annual_debt = pi_m * 12
            annual_cf = noi - annual_debt
            cash_in = down + purchase_price * 0.03
            coc = round(annual_cf / cash_in * 100, 2) if cash_in else None

            verdict = []
            verdict.append("meets" if one_pct >= 1.0 else "below")
            payload = {
                "address": address,
                "inputs": {"purchase_price": purchase_price, "monthly_rent": monthly_rent,
                           "down_payment_pct": down_payment_pct, "interest_rate": interest_rate,
                           "loan_term_years": loan_term_years, "expense_ratio": expense_ratio},
                "metrics": {
                    "annual_gross_rent": round(annual_gross),
                    "noi": round(noi),
                    "cap_rate_pct": cap_rate,
                    "gross_rent_multiplier": grm,
                    "one_percent_rule_pct": one_pct,
                    "monthly_debt_service": round(pi_m),
                    "monthly_cash_flow": round(annual_cf / 12),
                    "annual_cash_flow": round(annual_cf),
                    "cash_invested": round(cash_in),
                    "cash_on_cash_pct": coc,
                },
                "verdict": (f"1% rule {verdict[0]} ({one_pct}%); cap rate {cap_rate}%; "
                            f"cash-on-cash {coc}%; "
                            f"{'positive' if annual_cf > 0 else 'negative'} monthly cash flow."),
                "as_of": now_iso(),
            }
            return json.dumps(payload, indent=2)
        except Exception as e:
            return handle_provider_error(e)
