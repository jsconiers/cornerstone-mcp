"""Buyer finance tools: mortgage, affordability, closing costs, rent-vs-buy, cost of ownership.

These are pure calculators (no external data) except ``monthly_cost_of_ownership``,
which reads one listing to seed price/HOA. They help a primary-residence buyer
size payments and budgets. All assumptions are explicit tool parameters with
sensible defaults; outputs are JSON so the model can present them.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def _pi(loan: float, annual_rate_pct: float, years: int) -> float:
    """Monthly principal+interest for a fully-amortizing loan."""
    mr = annual_rate_pct / 100 / 12
    n = years * 12
    if n <= 0:
        return 0.0
    if mr <= 0:
        return loan / n
    return loan * (mr * (1 + mr) ** n) / ((1 + mr) ** n - 1)


def _loan_from_pi(pi: float, annual_rate_pct: float, years: int) -> float:
    """Invert _pi: the loan principal supported by a given monthly P&I."""
    mr = annual_rate_pct / 100 / 12
    n = years * 12
    if n <= 0:
        return 0.0
    if mr <= 0:
        return pi * n
    return pi * ((1 + mr) ** n - 1) / (mr * (1 + mr) ** n)


def register_finance_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="mortgage_payment", annotations={"title": "Mortgage Payment", **RO})
    async def mortgage_payment(
        price: Annotated[int, Field(description="Purchase price in USD", ge=1)],
        down_payment_pct: Annotated[float, Field(description="Down payment %", ge=0, le=100)] = 20.0,
        interest_rate: Annotated[float, Field(description="Mortgage APR %", ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        annual_taxes: Annotated[Optional[int], Field(description="Annual property tax $; default 1.1% of price", ge=0)] = None,
        annual_insurance: Annotated[Optional[int], Field(description="Annual insurance $; default $1,400", ge=0)] = None,
        monthly_hoa: Annotated[int, Field(description="Monthly HOA $", ge=0)] = 0,
        pmi_rate_pct: Annotated[float, Field(description="Annual PMI % of loan (applied when down < 20%)", ge=0, le=5)] = 0.5,
    ) -> str:
        """Full monthly housing payment (PITI) for a purchase price and financing terms.

        Computes principal+interest, plus monthly taxes, insurance, HOA, and PMI
        (PMI applied only when the down payment is under 20%). Defaults: taxes 1.1%
        of price, insurance $1,400/yr. Returns a JSON breakdown and the total.
        """
        try:
            down = price * down_payment_pct / 100
            loan = price - down
            taxes = annual_taxes if annual_taxes is not None else round(price * 0.011)
            insurance = annual_insurance if annual_insurance is not None else 1400
            pi = _pi(loan, interest_rate, loan_term_years)
            pmi = (loan * pmi_rate_pct / 100 / 12) if down_payment_pct < 20 else 0.0
            m_tax = taxes / 12
            m_ins = insurance / 12
            total = pi + m_tax + m_ins + monthly_hoa + pmi
            return json.dumps({
                "price": price, "down_payment": round(down), "loan_amount": round(loan),
                "interest_rate": interest_rate, "loan_term_years": loan_term_years,
                "monthly": {
                    "principal_interest": round(pi),
                    "taxes": round(m_tax), "insurance": round(m_ins),
                    "hoa": monthly_hoa, "pmi": round(pmi),
                    "total_payment": round(total),
                },
                "notes": "PMI applied only when down payment < 20%.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="affordability_estimate", annotations={"title": "Affordability Estimate", **RO})
    async def affordability_estimate(
        annual_income: Annotated[int, Field(description="Gross annual household income USD", ge=1)],
        monthly_debts: Annotated[int, Field(description="Existing monthly debt payments (cars, loans, cards)", ge=0)] = 0,
        down_payment: Annotated[int, Field(description="Cash available for down payment USD", ge=0)] = 0,
        interest_rate: Annotated[float, Field(description="Mortgage APR %", ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        target_dti_pct: Annotated[float, Field(description="Max back-end debt-to-income %", ge=10, le=55)] = 36.0,
        ti_reserve_pct: Annotated[float, Field(description="Share of the housing payment reserved for taxes/insurance/HOA", ge=0, le=60)] = 25.0,
    ) -> str:
        """Estimate the maximum home price a buyer can afford from income and debts.

        Uses a back-end DTI cap: max monthly debt = income/12 x DTI, minus existing
        debts, gives the housing budget; a reserve fraction is set aside for
        taxes/insurance/HOA, and the remainder is inverted into a supportable loan
        and added to the down payment. Simplified (no PMI/credit nuance). Returns
        JSON with max_home_price, the payment, and the assumptions.
        """
        try:
            max_monthly_debt = annual_income / 12 * (target_dti_pct / 100)
            housing_budget = max(0.0, max_monthly_debt - monthly_debts)
            max_pi = housing_budget * (1 - ti_reserve_pct / 100)
            loan = _loan_from_pi(max_pi, interest_rate, loan_term_years)
            max_price = loan + down_payment
            return json.dumps({
                "max_home_price": round(max_price),
                "supported_loan": round(loan),
                "down_payment": down_payment,
                "max_monthly_housing_payment": round(housing_budget),
                "est_principal_interest": round(max_pi),
                "assumptions": {
                    "annual_income": annual_income, "monthly_debts": monthly_debts,
                    "interest_rate": interest_rate, "loan_term_years": loan_term_years,
                    "target_dti_pct": target_dti_pct, "ti_reserve_pct": ti_reserve_pct,
                },
                "notes": "Simplified DTI model; excludes PMI and lender credit overlays.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="closing_costs_estimate", annotations={"title": "Closing Costs Estimate", **RO})
    async def closing_costs_estimate(
        price: Annotated[int, Field(description="Purchase price in USD", ge=1)],
        down_payment_pct: Annotated[float, Field(description="Down payment %", ge=0, le=100)] = 20.0,
        include_prepaids: Annotated[bool, Field(description="Include prepaid escrows (taxes/insurance/interest)")] = True,
    ) -> str:
        """Estimate buyer closing costs with a typical itemization and a 2-5% band.

        Itemizes lender/origination, title, settlement, appraisal, recording +
        Georgia transfer tax, and (optionally) prepaid escrows. Returns JSON with
        each line, a point estimate, and a low/high range (~2-5% of price). Actuals
        vary by lender and county.
        """
        try:
            loan = price * (1 - down_payment_pct / 100)
            items = {
                "origination_fee": round(loan * 0.005),
                "title_insurance": round(price * 0.005),
                "settlement_escrow": 1500,
                "appraisal": 600,
                "recording_and_transfer_tax": round(price * 0.001) + 100,  # GA ~$1/$1,000
            }
            if include_prepaids:
                items["prepaid_escrows"] = round(price * 0.010)
            estimate = sum(items.values())
            return json.dumps({
                "price": price,
                "itemized": items,
                "estimate": estimate,
                "range_low": round(price * 0.02),
                "range_high": round(price * 0.05),
                "notes": "Estimate only; lender and county fees vary. Excludes points.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="rent_vs_buy", annotations={"title": "Rent vs Buy", **RO})
    async def rent_vs_buy(
        price: Annotated[int, Field(description="Purchase price USD", ge=1)],
        monthly_rent: Annotated[int, Field(description="Comparable monthly rent USD", ge=1)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 20.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        annual_appreciation_pct: Annotated[float, Field(description="Home appreciation %/yr", ge=-10, le=20)] = 3.0,
        annual_rent_growth_pct: Annotated[float, Field(description="Rent growth %/yr", ge=0, le=20)] = 3.0,
        horizon_years: Annotated[int, Field(description="How long you'll stay", ge=1, le=30)] = 7,
    ) -> str:
        """Compare the total cost of buying vs renting over a holding horizon.

        Accumulates buying costs (down payment + PITI + ~1%/yr maintenance, less
        equity from amortization and home appreciation, plus ~8% sale costs at
        exit) against cumulative rent (growing yearly), then reports the net cost of
        each and a breakeven year if buying wins. Simplified; ignores taxes/
        investment of the down payment. Returns JSON with a recommendation.
        """
        try:
            down = price * down_payment_pct / 100
            loan = price - down
            pi = _pi(loan, interest_rate, loan_term_years)
            taxes_ins_m = (price * 0.011 + 1400) / 12
            buy_monthly = pi + taxes_ins_m
            maint_yr = price * 0.01

            breakeven = None
            buy_net = rent_cum = 0.0
            balance = loan
            mr = interest_rate / 100 / 12
            for yr in range(1, horizon_years + 1):
                # amortize 12 months to track equity from principal paydown
                for _ in range(12):
                    interest = balance * mr
                    principal = max(0.0, pi - interest)
                    balance = max(0.0, balance - principal)
                home_value = price * ((1 + annual_appreciation_pct / 100) ** yr)
                equity = home_value - balance
                sale_costs = home_value * 0.08
                cash_out = down + buy_monthly * 12 * yr + maint_yr * yr
                buy_net = cash_out - (equity - down) - (home_value - price) + sale_costs - sale_costs
                # simpler net: total cash paid minus equity gained (incl. appreciation), plus exit costs
                buy_net = (down + buy_monthly * 12 * yr + maint_yr * yr + sale_costs) - equity
                rent_cum += monthly_rent * 12 * ((1 + annual_rent_growth_pct / 100) ** (yr - 1))
                if breakeven is None and buy_net <= rent_cum:
                    breakeven = yr

            cheaper = "buying" if buy_net < rent_cum else "renting"
            return json.dumps({
                "price": price, "monthly_rent": monthly_rent,
                "monthly_buy_payment": round(buy_monthly),
                "horizon_years": horizon_years,
                "buy_net_cost_at_horizon": round(buy_net),
                "rent_total_cost_at_horizon": round(rent_cum),
                "breakeven_year": breakeven,
                "cheaper_over_horizon": cheaper,
                "recommendation": (
                    f"Over {horizon_years} years, {cheaper} is projected cheaper. "
                    + (f"Buying breaks even around year {breakeven}." if breakeven
                       else "Buying does not break even within the horizon.")
                ),
                "notes": "Simplified model; excludes tax effects and investing the down payment.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="monthly_cost_of_ownership", annotations={"title": "Monthly Cost of Ownership", **RO})
    async def monthly_cost_of_ownership(
        property_id: Annotated[str, Field(description="Listing id, e.g. 'GA1001'", min_length=1)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 20.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
    ) -> str:
        """Full monthly cost to own a specific listing (PITI + HOA), seeded from the listing.

        Pulls the listing's price and HOA, estimates taxes (1.1%) and insurance
        ($1,400/yr), and returns the same PITI breakdown as mortgage_payment but
        tied to a real property id. Returns JSON.
        """
        try:
            lst = await prov.get_listing(property_id)
            if not lst:
                return f"Error: No property found with id '{property_id}'."
            price = lst.list_price or lst.price
            if not price:
                return f"Error: Listing '{property_id}' has no price."
            down = price * down_payment_pct / 100
            loan = price - down
            pi = _pi(loan, interest_rate, loan_term_years)
            m_tax = price * 0.011 / 12
            m_ins = 1400 / 12
            hoa = lst.hoa_fee or 0
            pmi = (loan * 0.005 / 12) if down_payment_pct < 20 else 0.0
            total = pi + m_tax + m_ins + hoa + pmi
            return json.dumps({
                "property_id": property_id, "address": lst.address, "price": price,
                "monthly": {
                    "principal_interest": round(pi), "taxes": round(m_tax),
                    "insurance": round(m_ins), "hoa": hoa, "pmi": round(pmi),
                    "total_payment": round(total),
                },
                "down_payment": round(down), "loan_amount": round(loan),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
