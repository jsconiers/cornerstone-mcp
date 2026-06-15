"""Investment & tax calculators (pure functions, no external data).

Parity with the common real-estate investment calculator suites: IRR, NPV,
cash-on-cash, cap rate, sensitivity, Monte Carlo, tax benefits, depreciation,
capital-gains/recapture, refinance break-even, short-term-rental revenue, and
1031 exchange. Every assumption is an explicit parameter with a sensible
default; outputs are JSON so the model can present them. None of these call a
provider, so they work on any backend including mock.
"""
from __future__ import annotations

import json
import random
from typing import Annotated, List, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error
from tools.finance_tools import _pi  # fully-amortizing monthly P&I

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def _npv(rate: float, flows: List[float]) -> float:
    """NPV of flows[0..n] where flows[0] is t=0 (usually negative)."""
    return sum(cf / ((1 + rate) ** t) for t, cf in enumerate(flows))


def _irr(flows: List[float]) -> Optional[float]:
    """IRR via bisection on NPV. Returns annual rate or None if no sign change."""
    if not flows or all(f >= 0 for f in flows) or all(f <= 0 for f in flows):
        return None
    lo, hi = -0.9999, 10.0
    f_lo, f_hi = _npv(lo, flows), _npv(hi, flows)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = _npv(mid, flows)
        if abs(f_mid) < 1e-6:
            return mid
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def register_calculator_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="irr_analysis", annotations={"title": "IRR Analysis", **RO})
    async def irr_analysis(
        initial_investment: Annotated[float, Field(description="Cash invested at t=0 (positive number)", gt=0)],
        annual_cash_flows: Annotated[List[float], Field(description="Pre-tax cash flow for each year, e.g. [6000,6200,6400]")],
        sale_proceeds: Annotated[float, Field(description="Net cash from sale added to the final year", ge=0)] = 0.0,
    ) -> str:
        """Internal Rate of Return for a hold with annual cash flows and a sale.

        Builds the flow series [-initial, cf1, cf2, ..., cfN + sale_proceeds] and
        solves for IRR, also reporting NPV at 8/10/12% and the equity multiple.
        Returns JSON.
        """
        try:
            flows = [-abs(initial_investment)] + list(annual_cash_flows)
            flows[-1] += sale_proceeds
            irr = _irr(flows)
            total_in = abs(initial_investment)
            total_out = sum(annual_cash_flows) + sale_proceeds
            return json.dumps({
                "irr_pct": round(irr * 100, 2) if irr is not None else None,
                "equity_multiple": round(total_out / total_in, 2) if total_in else None,
                "total_invested": round(total_in),
                "total_returned": round(total_out),
                "npv_at_8pct": round(_npv(0.08, flows)),
                "npv_at_10pct": round(_npv(0.10, flows)),
                "npv_at_12pct": round(_npv(0.12, flows)),
                "years": len(annual_cash_flows),
                "notes": "Pre-tax, annual compounding. IRR null if cash flows never change sign.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="npv_analysis", annotations={"title": "NPV Analysis", **RO})
    async def npv_analysis(
        initial_investment: Annotated[float, Field(gt=0)],
        annual_cash_flows: Annotated[List[float], Field(description="Cash flow per year")],
        discount_rate_pct: Annotated[float, Field(description="Required return / discount rate %", ge=0, le=50)] = 10.0,
        sale_proceeds: Annotated[float, Field(ge=0)] = 0.0,
    ) -> str:
        """Net Present Value of an investment at a chosen discount rate.

        Discounts [-initial, cf1..cfN + sale] at the given rate. A positive NPV
        means the deal beats your required return. Returns JSON with NPV, the
        profitability index, and IRR for context.
        """
        try:
            flows = [-abs(initial_investment)] + list(annual_cash_flows)
            flows[-1] += sale_proceeds
            r = discount_rate_pct / 100
            npv = _npv(r, flows)
            pv_inflows = sum(cf / ((1 + r) ** t) for t, cf in enumerate(flows) if t > 0)
            irr = _irr(flows)
            return json.dumps({
                "npv": round(npv),
                "discount_rate_pct": discount_rate_pct,
                "profitability_index": round(pv_inflows / abs(initial_investment), 2) if initial_investment else None,
                "irr_pct": round(irr * 100, 2) if irr is not None else None,
                "verdict": "accept" if npv > 0 else "reject",
                "notes": "NPV>0 means the project clears the discount rate.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="cash_on_cash_return", annotations={"title": "Cash-on-Cash Return", **RO})
    async def cash_on_cash_return(
        price: Annotated[int, Field(gt=0)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 25.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        monthly_rent: Annotated[int, Field(gt=0)] = 2000,
        monthly_expenses: Annotated[Optional[int], Field(description="Taxes+ins+HOA+maint+mgmt+vacancy; default ~45% of rent", ge=0)] = None,
        closing_and_rehab: Annotated[int, Field(description="Extra cash beyond down payment", ge=0)] = 0,
    ) -> str:
        """Cash-on-Cash Return: annual pre-tax cash flow / total cash invested.

        Cash in = down payment + closing/rehab. Cash flow = rent - operating
        expenses - debt service. Defaults operating expenses to ~45% of rent when
        not given. Returns JSON with CoC%, monthly cash flow, and cap rate.
        """
        try:
            down = price * down_payment_pct / 100
            loan = price - down
            pi = _pi(loan, interest_rate, loan_term_years)
            opex = monthly_expenses if monthly_expenses is not None else round(monthly_rent * 0.45)
            monthly_cf = monthly_rent - opex - pi
            annual_cf = monthly_cf * 12
            cash_in = down + closing_and_rehab
            noi_annual = (monthly_rent - opex) * 12
            return json.dumps({
                "cash_invested": round(cash_in),
                "monthly_cash_flow": round(monthly_cf),
                "annual_cash_flow": round(annual_cf),
                "cash_on_cash_pct": round(annual_cf / cash_in * 100, 2) if cash_in else None,
                "cap_rate_pct": round(noi_annual / price * 100, 2),
                "debt_service_monthly": round(pi),
                "operating_expenses_monthly": opex,
                "notes": "Pre-tax. Opex defaults to 45% of rent (taxes/ins/maint/mgmt/vacancy).",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="cap_rate", annotations={"title": "Cap Rate", **RO})
    async def cap_rate(
        price: Annotated[int, Field(gt=0)],
        monthly_rent: Annotated[int, Field(gt=0)],
        annual_operating_expenses: Annotated[Optional[int], Field(description="Default ~40% of gross rent", ge=0)] = None,
        vacancy_pct: Annotated[float, Field(ge=0, le=50)] = 5.0,
    ) -> str:
        """Capitalization rate: NOI / price, with an effective-gross-income haircut.

        Applies vacancy to gross rent, subtracts operating expenses (default 40%
        of gross), and divides NOI by price. Returns JSON with NOI and cap rate.
        """
        try:
            gross = monthly_rent * 12
            egi = gross * (1 - vacancy_pct / 100)
            opex = annual_operating_expenses if annual_operating_expenses is not None else round(gross * 0.40)
            noi = egi - opex
            return json.dumps({
                "gross_rent_annual": round(gross),
                "effective_gross_income": round(egi),
                "operating_expenses": opex,
                "noi": round(noi),
                "cap_rate_pct": round(noi / price * 100, 2),
                "grm": round(price / gross, 1),
                "notes": "NOI excludes debt service and capex reserves.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="sensitivity_analysis", annotations={"title": "Sensitivity Analysis", **RO})
    async def sensitivity_analysis(
        price: Annotated[int, Field(gt=0)],
        monthly_rent: Annotated[int, Field(gt=0)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 25.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        opex_pct_of_rent: Annotated[float, Field(ge=0, le=100)] = 45.0,
    ) -> str:
        """Two-way sensitivity grid of monthly cash flow vs rate and rent.

        Varies interest rate and rent around the base case and reports the monthly
        cash flow at each cell. Returns JSON with a labeled grid so you can see how
        fragile the deal is.
        """
        try:
            down = price * down_payment_pct / 100
            loan = price - down

            def cf(rate, rent):
                pi = _pi(loan, rate, loan_term_years)
                return round(rent - rent * opex_pct_of_rent / 100 - pi)

            rate_steps = [round(interest_rate + d, 2) for d in (-1.0, -0.5, 0.0, 0.5, 1.0, 1.5)]
            rent_steps = [round(monthly_rent * m) for m in (0.90, 0.95, 1.00, 1.05, 1.10)]
            grid = {f"{r}pct": {f"usd{rt}": cf(r, rt) for rt in rent_steps} for r in rate_steps}
            return json.dumps({
                "base_case": {"interest_rate": interest_rate, "monthly_rent": monthly_rent,
                              "monthly_cash_flow": cf(interest_rate, monthly_rent)},
                "rows_interest_rate": rate_steps,
                "cols_monthly_rent": rent_steps,
                "monthly_cash_flow_grid": grid,
                "notes": "Each cell = rent - opex - P&I. Down payment and term held constant.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="monte_carlo_simulation", annotations={"title": "Monte Carlo Simulation", **RO})
    async def monte_carlo_simulation(
        price: Annotated[int, Field(gt=0)],
        monthly_rent: Annotated[int, Field(gt=0)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 25.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        hold_years: Annotated[int, Field(ge=1, le=30)] = 5,
        mean_appreciation_pct: Annotated[float, Field(ge=-10, le=20)] = 3.0,
        appreciation_stddev_pct: Annotated[float, Field(ge=0, le=20)] = 4.0,
        runs: Annotated[int, Field(description="Number of simulations", ge=500, le=50000)] = 5000,
        seed: Annotated[Optional[int], Field(description="Set for reproducible output")] = 42,
    ) -> str:
        """Monte Carlo of total profit over a hold, randomizing appreciation & rent.

        Each run draws annual appreciation ~ Normal(mean, stddev) and a rent
        multiplier, accumulates cash flow + equity (paydown + appreciation) net of
        ~8% sale costs, and reports the distribution (p10/p50/p90), mean, and the
        probability of a positive return. Returns JSON.
        """
        try:
            if seed is not None:
                random.seed(seed)
            down = price * down_payment_pct / 100
            loan = price - down
            pi = _pi(loan, interest_rate, 30)
            mr = interest_rate / 100 / 12
            base_opex = monthly_rent * 0.45
            results = []
            for _ in range(runs):
                balance = loan
                cash = 0.0
                value = price
                for _y in range(hold_years):
                    appr = random.gauss(mean_appreciation_pct, appreciation_stddev_pct) / 100
                    rent_mult = random.gauss(1.0, 0.05)
                    value *= (1 + appr)
                    rent = monthly_rent * max(0.5, rent_mult)
                    for _m in range(12):
                        interest = balance * mr
                        principal = max(0.0, pi - interest)
                        balance = max(0.0, balance - principal)
                        cash += rent - base_opex - pi
                equity = value - balance
                proceeds = equity - value * 0.08
                results.append(cash + proceeds - down)
            results.sort()
            def pctile(p):
                return round(results[int(p / 100 * (len(results) - 1))])
            wins = sum(1 for r in results if r > 0)
            return json.dumps({
                "runs": runs, "hold_years": hold_years,
                "profit_p10": pctile(10), "profit_p50": pctile(50), "profit_p90": pctile(90),
                "profit_mean": round(sum(results) / len(results)),
                "prob_positive_pct": round(wins / len(results) * 100, 1),
                "assumptions": {"mean_appreciation_pct": mean_appreciation_pct,
                                "appreciation_stddev_pct": appreciation_stddev_pct},
                "notes": "Total profit incl. cash flow + equity, net of 8% sale costs. 30y amortization.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="depreciation_schedule", annotations={"title": "Depreciation Schedule", **RO})
    async def depreciation_schedule(
        purchase_price: Annotated[int, Field(gt=0)],
        land_value_pct: Annotated[float, Field(description="Non-depreciable land share of price", ge=0, le=80)] = 20.0,
        method: Annotated[str, Field(description="'residential' (27.5y) or 'commercial' (39y)")] = "residential",
        years_to_show: Annotated[int, Field(ge=1, le=39)] = 10,
        marginal_tax_rate_pct: Annotated[float, Field(ge=0, le=50)] = 24.0,
    ) -> str:
        """Straight-line depreciation schedule and the annual tax shield.

        Splits out land (non-depreciable), depreciates the improvement over 27.5y
        (residential) or 39y (commercial), and shows the yearly deduction plus the
        tax savings at your marginal rate. Returns JSON.
        """
        try:
            life = 27.5 if method.lower().startswith("res") else 39.0
            improvement = purchase_price * (1 - land_value_pct / 100)
            annual = improvement / life
            rows = []
            for yr in range(1, min(years_to_show, int(life) + 1) + 1):
                rows.append({
                    "year": yr,
                    "depreciation": round(annual),
                    "tax_savings": round(annual * marginal_tax_rate_pct / 100),
                    "cumulative_depreciation": round(annual * yr),
                })
            return json.dumps({
                "depreciable_basis": round(improvement),
                "land_value": round(purchase_price * land_value_pct / 100),
                "recovery_period_years": life,
                "annual_depreciation": round(annual),
                "annual_tax_savings": round(annual * marginal_tax_rate_pct / 100),
                "schedule": rows,
                "notes": "US MACRS straight-line. Recapture taxed up to 25% on sale (see capital_gains_tax).",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="tax_benefits", annotations={"title": "Rental Tax Benefits", **RO})
    async def tax_benefits(
        purchase_price: Annotated[int, Field(gt=0)],
        annual_rent: Annotated[int, Field(gt=0)],
        annual_operating_expenses: Annotated[int, Field(ge=0)],
        annual_mortgage_interest: Annotated[int, Field(ge=0)],
        land_value_pct: Annotated[float, Field(ge=0, le=80)] = 20.0,
        marginal_tax_rate_pct: Annotated[float, Field(ge=0, le=50)] = 24.0,
    ) -> str:
        """First-year rental tax picture: depreciation + interest + expenses.

        Computes taxable rental income = rent - opex - mortgage interest -
        depreciation, then the tax due (or paper loss / shelter) at your marginal
        rate. Returns JSON with the deduction stack and after-tax effect.
        """
        try:
            depreciation = purchase_price * (1 - land_value_pct / 100) / 27.5
            taxable = annual_rent - annual_operating_expenses - annual_mortgage_interest - depreciation
            tax = taxable * marginal_tax_rate_pct / 100
            return json.dumps({
                "gross_rent": annual_rent,
                "deductions": {
                    "operating_expenses": annual_operating_expenses,
                    "mortgage_interest": annual_mortgage_interest,
                    "depreciation": round(depreciation),
                },
                "taxable_rental_income": round(taxable),
                "tax_due": round(tax) if tax > 0 else 0,
                "paper_loss_shelter": round(-taxable) if taxable < 0 else 0,
                "estimated_tax_savings_from_loss": round(-tax) if tax < 0 else 0,
                "notes": "Passive-loss limits (25k active-participation cap, AGI phaseout) not modeled.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="capital_gains_tax", annotations={"title": "Capital Gains & Recapture", **RO})
    async def capital_gains_tax(
        purchase_price: Annotated[int, Field(gt=0)],
        sale_price: Annotated[int, Field(gt=0)],
        years_held: Annotated[float, Field(gt=0)] = 5.0,
        capital_improvements: Annotated[int, Field(ge=0)] = 0,
        depreciation_taken: Annotated[int, Field(ge=0)] = 0,
        selling_costs_pct: Annotated[float, Field(ge=0, le=12)] = 8.0,
        federal_ltcg_rate_pct: Annotated[float, Field(ge=0, le=37)] = 15.0,
        state_tax_rate_pct: Annotated[float, Field(ge=0, le=15)] = 5.75,
        is_primary_residence: Annotated[bool, Field(description="Apply Sec.121 exclusion")] = False,
        filing_jointly: Annotated[bool, Field()] = True,
    ) -> str:
        """Capital-gains tax on sale, including depreciation recapture.

        Adjusted basis = price + improvements - depreciation. Gain = net sale -
        basis. Splits recapture (taxed up to 25%) from the remaining LTCG, applies
        a Sec.121 primary-residence exclusion when elected (500k joint/250k
        single), and adds state tax. Returns JSON.
        """
        try:
            net_sale = sale_price * (1 - selling_costs_pct / 100)
            adjusted_basis = purchase_price + capital_improvements - depreciation_taken
            total_gain = net_sale - adjusted_basis
            recapture = min(depreciation_taken, max(0, total_gain))
            ltcg_gain = max(0, total_gain - recapture)
            exclusion = 0
            if is_primary_residence:
                exclusion = min(ltcg_gain, 500000 if filing_jointly else 250000)
                ltcg_gain -= exclusion
            recapture_tax = recapture * 0.25
            ltcg_tax = ltcg_gain * federal_ltcg_rate_pct / 100
            state_tax = max(0, total_gain - exclusion) * state_tax_rate_pct / 100
            total_tax = recapture_tax + ltcg_tax + state_tax
            return json.dumps({
                "net_sale_proceeds": round(net_sale),
                "adjusted_basis": round(adjusted_basis),
                "total_gain": round(total_gain),
                "depreciation_recapture": round(recapture),
                "sec121_exclusion": round(exclusion),
                "taxable_ltcg": round(ltcg_gain),
                "tax": {"recapture_25pct": round(recapture_tax), "ltcg": round(ltcg_tax),
                        "state": round(state_tax), "total": round(total_tax)},
                "after_tax_proceeds": round(net_sale - total_tax),
                "notes": "Excludes NIIT (3.8%) and AMT. Long-term assumed (>1y).",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="refinance_breakeven", annotations={"title": "Refinance Break-even", **RO})
    async def refinance_breakeven(
        current_balance: Annotated[int, Field(gt=0)],
        current_rate_pct: Annotated[float, Field(gt=0, le=25)],
        current_remaining_years: Annotated[int, Field(ge=1, le=40)],
        new_rate_pct: Annotated[float, Field(gt=0, le=25)],
        new_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        closing_costs: Annotated[int, Field(ge=0)] = 6000,
    ) -> str:
        """Refinance break-even: monthly savings vs closing costs, in months.

        Compares the current payment to the new payment and divides closing costs
        by the monthly saving to get the break-even month, plus lifetime interest
        impact. Returns JSON with a recommendation.
        """
        try:
            cur_pi = _pi(current_balance, current_rate_pct, current_remaining_years)
            new_pi = _pi(current_balance, new_rate_pct, new_term_years)
            monthly_savings = cur_pi - new_pi
            be_months = (closing_costs / monthly_savings) if monthly_savings > 0 else None
            cur_total_interest = cur_pi * current_remaining_years * 12 - current_balance
            new_total_interest = new_pi * new_term_years * 12 - current_balance
            return json.dumps({
                "current_payment": round(cur_pi),
                "new_payment": round(new_pi),
                "monthly_savings": round(monthly_savings),
                "closing_costs": closing_costs,
                "breakeven_months": round(be_months, 1) if be_months else None,
                "breakeven_years": round(be_months / 12, 1) if be_months else None,
                "lifetime_interest_change": round(new_total_interest - cur_total_interest),
                "recommendation": (
                    "No monthly savings - refinance not worthwhile at these terms."
                    if monthly_savings <= 0 else
                    f"Break even in ~{be_months/12:.1f} years; worthwhile if you stay longer."
                ),
                "notes": "Lower payment can still raise lifetime interest if the term resets.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="str_revenue_estimate", annotations={"title": "Short-Term Rental Revenue", **RO})
    async def str_revenue_estimate(
        average_daily_rate: Annotated[float, Field(description="ADR in USD", gt=0)],
        occupancy_pct: Annotated[float, Field(description="Annual occupancy %", ge=0, le=100)] = 65.0,
        cleaning_fee: Annotated[float, Field(ge=0)] = 90.0,
        avg_stay_nights: Annotated[float, Field(gt=0)] = 3.0,
        monthly_fixed_costs: Annotated[float, Field(description="Mortgage/HOA/utilities/insurance per month", ge=0)] = 2500.0,
        mgmt_fee_pct: Annotated[float, Field(description="STR mgmt fee % of revenue", ge=0, le=40)] = 20.0,
        supplies_pct: Annotated[float, Field(ge=0, le=30)] = 5.0,
    ) -> str:
        """Estimate Airbnb/STR annual revenue and net income.

        Revenue = ADR x occupancy x 365 plus per-stay cleaning fees. Nets out
        management, supplies, and fixed costs. Returns JSON with gross/net and
        effective monthly cash flow.
        """
        try:
            booked_nights = 365 * occupancy_pct / 100
            room_revenue = average_daily_rate * booked_nights
            stays = booked_nights / avg_stay_nights
            cleaning_revenue = stays * cleaning_fee
            gross = room_revenue
            mgmt = gross * mgmt_fee_pct / 100
            supplies = gross * supplies_pct / 100
            fixed = monthly_fixed_costs * 12
            net = gross - mgmt - supplies - fixed
            return json.dumps({
                "booked_nights": round(booked_nights),
                "gross_room_revenue": round(gross),
                "cleaning_fees_collected": round(cleaning_revenue),
                "expenses": {"management": round(mgmt), "supplies": round(supplies),
                             "fixed_costs_annual": round(fixed)},
                "net_operating_income": round(net),
                "monthly_net": round(net / 12),
                "revpar": round(gross / 365, 2),
                "notes": "Cleaning fees usually pass through to guests; shown separately. Excludes income tax.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="exchange_1031", annotations={"title": "1031 Exchange Helper", **RO})
    async def exchange_1031(
        relinquished_sale_price: Annotated[int, Field(gt=0)],
        relinquished_basis: Annotated[int, Field(ge=0)],
        relinquished_debt: Annotated[int, Field(ge=0)] = 0,
        replacement_price: Annotated[int, Field(description="Price of the property you will buy", gt=0)] = 0,
        replacement_debt: Annotated[int, Field(ge=0)] = 0,
        selling_costs_pct: Annotated[float, Field(ge=0, le=12)] = 8.0,
    ) -> str:
        """1031 like-kind exchange: deferred gain, boot, and reinvestment targets.

        Checks the two core rules - buy equal-or-greater value and replace the
        debt - computes realized gain, any taxable boot (cash or debt relief), and
        the deferred amount, plus the 45-day/180-day deadlines. Returns JSON.
        """
        try:
            net_sale = relinquished_sale_price * (1 - selling_costs_pct / 100)
            realized_gain = net_sale - relinquished_basis
            equity = net_sale - relinquished_debt
            value_shortfall = max(0, relinquished_sale_price - replacement_price) if replacement_price else None
            debt_relief = max(0, relinquished_debt - replacement_debt)
            cash_boot = max(0, equity - (replacement_price - replacement_debt)) if replacement_price else None
            boot = (cash_boot or 0) + debt_relief
            taxable = min(max(0, realized_gain), boot)
            deferred = max(0, realized_gain - taxable)
            return json.dumps({
                "net_sale_proceeds": round(net_sale),
                "realized_gain": round(realized_gain),
                "exchange_equity": round(equity),
                "rules": {
                    "must_buy_at_least": relinquished_sale_price,
                    "must_replace_debt": relinquished_debt,
                    "value_shortfall": value_shortfall,
                    "debt_relief_boot": round(debt_relief),
                    "cash_boot": round(cash_boot) if cash_boot is not None else None,
                },
                "taxable_boot": round(taxable),
                "deferred_gain": round(deferred),
                "deadlines": {"identify_within_days": 45, "close_within_days": 180},
                "notes": "Must use a Qualified Intermediary; cannot touch the proceeds. Consult a tax pro.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
