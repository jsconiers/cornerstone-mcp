"""Rental-property-ownership tools for landlords: rent roll, operating cash flow,
expense breakdown, rent-increase analysis, vacancy cost, and total return.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error, money

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def _pi(loan: float, rate_pct: float, years: int) -> float:
    mr = rate_pct / 100 / 12
    n = years * 12
    if n <= 0:
        return 0.0
    if mr <= 0:
        return loan / n
    return loan * (mr * (1 + mr) ** n) / ((1 + mr) ** n - 1)


def register_landlord_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="rent_roll", annotations={"title": "Rent Roll", **RO})
    async def rent_roll(
        property_ids: Annotated[str, Field(description="Comma-separated rental listing ids")],
        vacancy_pct: Annotated[float, Field(description="Portfolio vacancy allowance %", ge=0, le=100)] = 5.0,
    ) -> str:
        """Build a rent roll across rental units: per-unit and total gross/effective income.

        Pulls each listing's monthly rent, applies a vacancy allowance, and totals
        gross and effective annual/monthly income. Returns JSON {units, totals}.
        """
        try:
            ids = [i.strip() for i in property_ids.split(",") if i.strip()]
            units, missing = [], []
            gross_m = 0.0
            for pid in ids:
                lst = await prov.get_listing(pid)
                if not lst:
                    missing.append(pid)
                    continue
                rent = lst.rent or lst.price or 0
                gross_m += rent
                units.append({"id": pid, "address": lst.address, "beds": lst.beds,
                              "baths": lst.baths, "monthly_rent": rent})
            eff_m = gross_m * (1 - vacancy_pct / 100)
            return json.dumps({
                "unit_count": len(units), "units": units, "missing": missing,
                "totals": {
                    "gross_monthly": round(gross_m), "gross_annual": round(gross_m * 12),
                    "vacancy_pct": vacancy_pct,
                    "effective_monthly": round(eff_m), "effective_annual": round(eff_m * 12),
                },
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="rental_cash_flow", annotations={"title": "Rental Cash Flow", **RO})
    async def rental_cash_flow(
        property_id: Annotated[str, Field(description="Listing id", min_length=1)],
        monthly_rent: Annotated[Optional[int], Field(description="Override rent; else uses listing/estimate", ge=0)] = None,
        purchase_price: Annotated[Optional[int], Field(description="Override price; else listing price", ge=0)] = None,
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 25.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        vacancy_pct: Annotated[float, Field(ge=0, le=100)] = 5.0,
        management_pct: Annotated[float, Field(description="Property management % of rent", ge=0, le=100)] = 8.0,
        maintenance_pct: Annotated[float, Field(ge=0, le=100)] = 8.0,
    ) -> str:
        """Operating statement and cash flow for a rental: NOI, debt service, DSCR.

        Builds effective income from rent less vacancy, subtracts operating expenses
        (taxes, insurance, HOA, management, maintenance) for NOI, then nets mortgage
        debt service for monthly cash flow and a DSCR. Returns JSON with the full
        statement and key ratios.
        """
        try:
            lst = await prov.get_listing(property_id)
            if not lst:
                return f"Error: No property found with id '{property_id}'."
            price = purchase_price or lst.list_price
            if not price:
                av = await prov.estimate_value(lst.address)
                price = av.value if av else None
            if not price:
                return f"Error: No price for '{property_id}'."
            rent = monthly_rent if monthly_rent is not None else lst.rent
            if rent is None:
                v = await prov.estimate_rent(lst.address)
                rent = v.value if v else round(price * 0.007)
            gross = rent * 12
            vac = gross * vacancy_pct / 100
            mgmt = gross * management_pct / 100
            maint = gross * maintenance_pct / 100
            taxes = price * 0.011
            insurance = 1400
            hoa = (lst.hoa_fee or 0) * 12
            opex = mgmt + maint + taxes + insurance + hoa
            noi = (gross - vac) - opex
            loan = price * (1 - down_payment_pct / 100)
            pi = _pi(loan, interest_rate, loan_term_years)
            debt = pi * 12
            cash_flow = noi - debt
            dscr = round(noi / debt, 2) if debt else None
            return json.dumps({
                "property_id": property_id, "address": lst.address, "price": price,
                "monthly_rent": rent,
                "operating_statement": {
                    "gross_annual_rent": round(gross), "vacancy": round(vac),
                    "management": round(mgmt), "maintenance": round(maint),
                    "taxes": round(taxes), "insurance": insurance, "hoa": round(hoa),
                    "noi": round(noi),
                },
                "annual_debt_service": round(debt), "monthly_debt_service": round(pi),
                "annual_cash_flow": round(cash_flow), "monthly_cash_flow": round(cash_flow / 12),
                "dscr": dscr,
                "cap_rate_pct": round(noi / price * 100, 2),
                "cash_on_cash_pct": round(cash_flow / (price * down_payment_pct / 100) * 100, 2)
                if down_payment_pct else None,
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="operating_expense_breakdown", annotations={"title": "Operating Expense Breakdown", **RO})
    async def operating_expense_breakdown(
        monthly_rent: Annotated[int, Field(description="Gross monthly rent USD", ge=1)],
        annual_taxes: Annotated[Optional[int], Field(ge=0)] = None,
        annual_insurance: Annotated[Optional[int], Field(ge=0)] = None,
        monthly_hoa: Annotated[int, Field(ge=0)] = 0,
        management_pct: Annotated[float, Field(ge=0, le=100)] = 8.0,
        maintenance_pct: Annotated[float, Field(ge=0, le=100)] = 8.0,
        capex_pct: Annotated[float, Field(description="Capital-reserve % of rent", ge=0, le=100)] = 5.0,
        vacancy_pct: Annotated[float, Field(ge=0, le=100)] = 5.0,
    ) -> str:
        """Typical landlord operating-expense breakdown in dollars and % of rent.

        Itemizes management, maintenance, capex reserves, vacancy, taxes, insurance,
        and HOA, with a total expense ratio. Defaults: taxes proxy 0 unless given;
        insurance $1,400/yr. Returns JSON.
        """
        try:
            gross = monthly_rent * 12
            taxes = annual_taxes if annual_taxes is not None else 0
            insurance = annual_insurance if annual_insurance is not None else 1400
            items = {
                "management": round(gross * management_pct / 100),
                "maintenance": round(gross * maintenance_pct / 100),
                "capex_reserve": round(gross * capex_pct / 100),
                "vacancy": round(gross * vacancy_pct / 100),
                "taxes": taxes, "insurance": insurance, "hoa": monthly_hoa * 12,
            }
            total = sum(items.values())
            pct_of_rent = {k: round(v / gross * 100, 1) for k, v in items.items()} if gross else {}
            return json.dumps({
                "gross_annual_rent": gross, "annual_expenses": items,
                "percent_of_rent": pct_of_rent,
                "total_annual_expenses": total,
                "expense_ratio_pct": round(total / gross * 100, 1) if gross else None,
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="rent_increase_analysis", annotations={"title": "Rent Increase Analysis", **RO})
    async def rent_increase_analysis(
        current_rent: Annotated[int, Field(description="Current monthly rent USD", ge=1)],
        proposed_rent: Annotated[Optional[int], Field(description="Proposed new rent; or use market for a listing", ge=0)] = None,
        property_id: Annotated[Optional[str], Field(description="Listing id to pull market rent for")] = None,
        typical_cap_pct: Annotated[float, Field(description="Soft cap for tenant-retention framing %", ge=0, le=100)] = 10.0,
    ) -> str:
        """Analyze a rent increase: % change, annual gain, and a retention-risk flag.

        Compares current rent to a proposed rent (or a market estimate for a listing)
        and reports the increase %, added annual income, and whether it exceeds a
        typical retention cap. Returns JSON.
        """
        try:
            target = proposed_rent
            source = "proposed"
            if target is None and property_id:
                lst = await prov.get_listing(property_id)
                addr = lst.address if lst else property_id
                v = await prov.estimate_rent(addr)
                target = v.value if v else None
                source = "market_estimate"
            if target is None:
                return "Error: Provide proposed_rent or a property_id for market rent."
            delta = target - current_rent
            pct = round(delta / current_rent * 100, 1) if current_rent else None
            return json.dumps({
                "current_rent": current_rent, "target_rent": target, "rent_source": source,
                "monthly_delta": delta, "annual_delta": delta * 12, "increase_pct": pct,
                "exceeds_typical_cap": (pct is not None and pct > typical_cap_pct),
                "typical_cap_pct": typical_cap_pct,
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="vacancy_cost", annotations={"title": "Vacancy Cost", **RO})
    async def vacancy_cost(
        monthly_rent: Annotated[int, Field(description="Monthly rent USD", ge=1)],
        days_vacant: Annotated[int, Field(description="Expected days vacant", ge=0, le=365)] = 30,
        turn_cost: Annotated[int, Field(description="Make-ready/turn cost USD", ge=0)] = 1500,
        leasing_fee_pct: Annotated[float, Field(description="Leasing fee as % of one month's rent", ge=0, le=200)] = 50.0,
    ) -> str:
        """Total cost of a vacancy: lost rent + turn cost + leasing fee.

        Returns JSON {lost_rent, turn_cost, leasing_fee, total_cost,
        effective_days_rent_lost}.
        """
        try:
            daily = monthly_rent / 30
            lost = round(daily * days_vacant)
            leasing = round(monthly_rent * leasing_fee_pct / 100)
            total = lost + turn_cost + leasing
            return json.dumps({
                "monthly_rent": monthly_rent, "days_vacant": days_vacant,
                "lost_rent": lost, "turn_cost": turn_cost, "leasing_fee": leasing,
                "total_cost": total,
                "equivalent_months_rent": round(total / monthly_rent, 2),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="landlord_total_return", annotations={"title": "Landlord Total Return", **RO})
    async def landlord_total_return(
        property_id: Annotated[str, Field(description="Listing id", min_length=1)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 25.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        annual_appreciation_pct: Annotated[float, Field(ge=-10, le=20)] = 3.0,
        hold_years: Annotated[int, Field(ge=1, le=30)] = 1,
    ) -> str:
        """First-year (or N-year) total return: cash flow + principal paydown + appreciation.

        Decomposes annualized return on invested cash into cash flow, loan principal
        reduction, and price appreciation. Simplified; ignores tax effects. Returns
        JSON with each component and a combined return %.
        """
        try:
            lst = await prov.get_listing(property_id)
            if not lst:
                return f"Error: No property found with id '{property_id}'."
            price = lst.list_price
            if not price:
                av = await prov.estimate_value(lst.address)
                price = av.value if av else None
            if not price:
                return f"Error: No price for '{property_id}'."
            rent = lst.rent
            if rent is None:
                v = await prov.estimate_rent(lst.address)
                rent = v.value if v else round(price * 0.007)
            gross = rent * 12
            noi = gross * 0.6  # ~40% expense ratio proxy
            loan = price * (1 - down_payment_pct / 100)
            pi = _pi(loan, interest_rate, loan_term_years)
            annual_debt = pi * 12
            cash_flow = noi - annual_debt

            # principal paydown over hold (amortize)
            mr = interest_rate / 100 / 12
            balance = loan
            for _ in range(hold_years * 12):
                interest = balance * mr
                balance = max(0.0, balance - max(0.0, pi - interest))
            principal_paid = loan - balance
            appreciation = price * ((1 + annual_appreciation_pct / 100) ** hold_years) - price
            invested = price * down_payment_pct / 100

            total_gain = cash_flow * hold_years + principal_paid + appreciation
            annualized = round(total_gain / hold_years / invested * 100, 2) if invested else None
            return json.dumps({
                "property_id": property_id, "price": price, "cash_invested": round(invested),
                "hold_years": hold_years,
                "components": {
                    "cash_flow_total": round(cash_flow * hold_years),
                    "principal_paydown": round(principal_paid),
                    "appreciation": round(appreciation),
                },
                "total_gain": round(total_gain),
                "annualized_return_pct": annualized,
                "notes": "Pre-tax; NOI approximated at a 40% expense ratio.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
