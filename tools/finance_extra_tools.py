"""Extra financing calculators: amortization schedule, rate buydowns,
cash-out refinance / HELOC, refi-vs-sell, and a homeowner's-insurance estimate.

All are pure calculators (no external data). insurance_estimate is an explicitly
documented rough heuristic that links out for real quotes - it does not price a policy.
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from tools.finance_tools import _pi
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def register_finance_extra_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="amortization_schedule", annotations={"title": "Amortization Schedule", **RO})
    async def amortization_schedule(
        loan_amount: Annotated[int, Field(description="Loan principal", gt=0)],
        annual_rate_pct: Annotated[float, Field(description="Annual interest rate %", ge=0, le=30)],
        years: Annotated[int, Field(description="Amortization term in years", ge=1, le=50)] = 30,
        extra_monthly: Annotated[float, Field(description="Extra principal paid every month", ge=0)] = 0.0,
        extra_annual: Annotated[float, Field(description="Extra principal paid once each year (month 12, 24, ...)", ge=0)] = 0.0,
        one_time_extra: Annotated[float, Field(description="A single extra principal payment", ge=0)] = 0.0,
        one_time_month: Annotated[int, Field(description="Month index for the one-time extra payment", ge=1)] = 12,
        include_monthly: Annotated[bool, Field(description="Include the full month-by-month rows (can be long)")] = False,
    ) -> str:
        """Full amortization with optional extra principal: payoff acceleration and interest saved.

        Returns the base monthly P&I, an annual summary (principal/interest/balance per year), total
        interest with and without the extra payments, and the months and dollars saved. Set
        include_monthly=true for the complete per-payment schedule.
        """
        try:
            mr = annual_rate_pct / 100 / 12
            n = years * 12
            base_pi = _pi(loan_amount, annual_rate_pct, years)

            def run(extra_m, extra_a, ot, ot_m):
                bal = float(loan_amount); tot_int = 0.0; rows = []; m = 0
                while bal > 0.005 and m < n + 600:
                    m += 1
                    interest = bal * mr
                    extra = extra_m + (extra_a if (extra_a and m % 12 == 0) else 0) + (ot if (ot and m == ot_m) else 0)
                    principal = (base_pi - interest) + extra
                    if principal > bal:
                        principal = bal
                    bal -= principal
                    tot_int += interest
                    rows.append({"month": m, "interest": round(interest, 2),
                                 "principal": round(principal, 2), "extra": round(extra, 2),
                                 "balance": round(max(bal, 0), 2)})
                return rows, tot_int, m

            base_rows, base_int, base_m = run(0, 0, 0, 0)
            has_extra = bool(extra_monthly or extra_annual or one_time_extra)
            rows, tot_int, months = (run(extra_monthly, extra_annual, one_time_extra, one_time_month)
                                     if has_extra else (base_rows, base_int, base_m))

            annual = []; ip = pp = 0.0
            for r in rows:
                ip += r["interest"]; pp += r["principal"]
                if r["month"] % 12 == 0 or r["month"] == months:
                    annual.append({"year": (r["month"] + 11) // 12, "interest_paid": round(ip, 2),
                                   "principal_paid": round(pp, 2), "end_balance": r["balance"]})
                    ip = pp = 0.0

            out = {"loan_amount": loan_amount, "annual_rate_pct": annual_rate_pct, "term_years": years,
                   "base_monthly_pi": round(base_pi, 2), "payoff_months": months,
                   "payoff_years": round(months / 12, 1), "total_interest": round(tot_int, 2),
                   "total_interest_no_extra": round(base_int, 2),
                   "interest_saved": round(base_int - tot_int, 2), "months_saved": base_m - months,
                   "annual_summary": annual}
            if include_monthly:
                out["monthly_schedule"] = rows
            if not has_extra:
                out["note"] = "No extra payments supplied; add extra_monthly/extra_annual/one_time_extra to see payoff acceleration."
            return json.dumps(out, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="rate_buydown_analysis", annotations={"title": "Rate Buydown Analysis", **RO})
    async def rate_buydown_analysis(
        loan_amount: Annotated[int, Field(description="Loan principal", gt=0)],
        note_rate_pct: Annotated[float, Field(description="Permanent note rate %", ge=0, le=30)],
        years: Annotated[int, Field(description="Loan term in years", ge=1, le=50)] = 30,
        buydown_type: Annotated[Literal["3-2-1", "2-1", "1-0", "permanent_points"], Field(description="Temporary buydown structure, or 'permanent_points'")] = "2-1",
        points: Annotated[float, Field(description="Discount points for permanent_points (1 point = 1% of loan)", ge=0, le=10)] = 0.0,
        bought_down_rate_pct: Annotated[Optional[float], Field(description="Resulting permanent rate after points (permanent_points mode)")] = None,
    ) -> str:
        """Cost and payment path of a temporary buydown (3-2-1 / 2-1 / 1-0) or permanent points.

        Temporary: payment rises each year to the note rate; reports the per-year payment and the
        total subsidy (usually seller/builder funded into escrow). Permanent points: reports the
        points cost, monthly savings vs the note rate, and the breakeven in months.
        """
        try:
            note_pi = _pi(loan_amount, note_rate_pct, years)
            if buydown_type == "permanent_points":
                if bought_down_rate_pct is None:
                    return json.dumps({"error": "permanent_points mode needs bought_down_rate_pct (the rate after paying the points)."}, indent=2)
                cost = round(points / 100 * loan_amount, 2)
                new_pi = _pi(loan_amount, bought_down_rate_pct, years)
                monthly_savings = round(note_pi - new_pi, 2)
                be = round(cost / monthly_savings, 1) if monthly_savings > 0 else None
                return json.dumps({
                    "mode": "permanent_points", "loan_amount": loan_amount, "note_rate_pct": note_rate_pct,
                    "bought_down_rate_pct": bought_down_rate_pct, "points": points, "points_cost": cost,
                    "monthly_pi_at_note": round(note_pi, 2), "monthly_pi_bought_down": round(new_pi, 2),
                    "monthly_savings": monthly_savings, "breakeven_months": be,
                    "five_year_savings_net_of_cost": (round(monthly_savings * 60 - cost, 2) if monthly_savings > 0 else None),
                    "note": "Permanent buydown via discount points. Breakeven beyond your expected hold/refi horizon means the points are not worth it.",
                }, indent=2)
            reductions = {"3-2-1": [3, 2, 1], "2-1": [2, 1], "1-0": [1]}[buydown_type]
            schedule = []; subsidy = 0.0
            for i, red in enumerate(reductions, start=1):
                yr_rate = max(note_rate_pct - red, 0)
                yr_pi = _pi(loan_amount, yr_rate, years)
                subsidy += (note_pi - yr_pi) * 12
                schedule.append({"year": i, "rate_pct": round(yr_rate, 3), "monthly_pi": round(yr_pi, 2),
                                 "monthly_savings_vs_note": round(note_pi - yr_pi, 2)})
            schedule.append({"year": str(len(reductions) + 1) + "+", "rate_pct": note_rate_pct,
                             "monthly_pi": round(note_pi, 2), "monthly_savings_vs_note": 0.0})
            return json.dumps({
                "mode": "temporary_buydown", "buydown_type": buydown_type, "loan_amount": loan_amount,
                "note_rate_pct": note_rate_pct, "full_monthly_pi": round(note_pi, 2),
                "payment_schedule": schedule, "total_subsidy_cost": round(subsidy, 2),
                "note": "Temporary buydown: the subsidy is typically paid by the seller/builder into escrow and the payment steps up to the full note rate after the buydown period. You qualify at the note rate.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="cash_out_refinance", annotations={"title": "Cash-Out Refinance / HELOC", **RO})
    async def cash_out_refinance(
        current_value: Annotated[int, Field(description="Current property value", gt=0)],
        current_loan_balance: Annotated[int, Field(description="Current mortgage balance", ge=0)],
        new_rate_pct: Annotated[float, Field(description="Rate on the new loan / line %", ge=0, le=30)],
        mode: Annotated[Literal["cash_out_refi", "heloc"], Field(description="Replace the first mortgage (cash_out_refi) or add a second lien/line (heloc)")] = "cash_out_refi",
        max_cltv_pct: Annotated[float, Field(description="Max combined loan-to-value the lender allows", ge=1, le=100)] = 80.0,
        new_term_years: Annotated[int, Field(description="Term for the new loan (refi) or amortizing HELOC", ge=1, le=50)] = 30,
        closing_cost_pct: Annotated[float, Field(description="Closing costs as % of the new loan (refi) or draw", ge=0, le=10)] = 2.0,
        requested_cash_out: Annotated[Optional[int], Field(description="Specific cash you want to pull (capped at available equity)")] = None,
    ) -> str:
        """Equity you can pull at a max CLTV, the new payment, and net cash after costs.

        cash_out_refi replaces the first mortgage with a new loan up to the CLTV cap. heloc keeps the
        first mortgage and adds a second lien on the available equity (interest-only and amortizing shown).
        """
        try:
            max_total_debt = current_value * max_cltv_pct / 100
            available_equity = max(max_total_debt - current_loan_balance, 0)
            pull = available_equity if requested_cash_out is None else min(float(requested_cash_out), available_equity)
            if mode == "cash_out_refi":
                new_loan = current_loan_balance + pull
                closing = new_loan * closing_cost_pct / 100
                new_pi = _pi(new_loan, new_rate_pct, new_term_years)
                return json.dumps({
                    "mode": "cash_out_refi", "current_value": current_value,
                    "current_loan_balance": current_loan_balance, "max_cltv_pct": max_cltv_pct,
                    "max_total_debt_at_cltv": round(max_total_debt, 2),
                    "available_equity_to_pull": round(available_equity, 2), "cash_out_gross": round(pull, 2),
                    "estimated_closing_costs": round(closing, 2), "cash_out_net": round(pull - closing, 2),
                    "new_loan_amount": round(new_loan, 2), "new_monthly_pi": round(new_pi, 2),
                    "note": "Cash-out refi replaces your first mortgage; the new payment is on the full new balance and the rate/term reset.",
                }, indent=2)
            closing = pull * closing_cost_pct / 100
            io_payment = pull * (new_rate_pct / 100 / 12)
            amort_payment = _pi(pull, new_rate_pct, new_term_years)
            return json.dumps({
                "mode": "heloc", "current_value": current_value,
                "first_mortgage_balance": current_loan_balance, "max_cltv_pct": max_cltv_pct,
                "available_equity_to_draw": round(available_equity, 2), "draw_amount": round(pull, 2),
                "estimated_costs": round(closing, 2), "interest_only_monthly": round(io_payment, 2),
                "amortizing_monthly": round(amort_payment, 2),
                "note": "A HELOC sits behind your first mortgage; many are interest-only during the draw period then amortize. Rates are usually variable - confirm the index, margin, and caps.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="refi_vs_sell", annotations={"title": "Refi vs Sell", **RO})
    async def refi_vs_sell(
        current_value: Annotated[int, Field(description="Current property value", gt=0)],
        current_loan_balance: Annotated[int, Field(description="Current mortgage balance", ge=0)],
        selling_cost_pct: Annotated[float, Field(description="Total selling costs (commission + closing) as % of price", ge=0, le=15)] = 7.0,
        capital_gains_tax: Annotated[int, Field(description="Estimated capital-gains tax due on sale (0 if exempt)", ge=0)] = 0,
        annual_cash_flow: Annotated[float, Field(description="Annual pre-tax cash flow you keep by NOT selling", ge=0)] = 0.0,
        appreciation_pct: Annotated[float, Field(description="Assumed annual appreciation you keep by NOT selling", ge=0, le=20)] = 3.0,
        max_cltv_pct: Annotated[float, Field(description="Max CLTV for a cash-out refi", ge=1, le=100)] = 75.0,
        refi_closing_cost_pct: Annotated[float, Field(description="Cash-out refi closing costs as % of new loan", ge=0, le=10)] = 2.0,
    ) -> str:
        """Compare selling now vs a cash-out refi (keep the asset). Numbers only; you decide.

        Sell: net proceeds after costs, payoff, and capital-gains tax. Refi/keep: net cash you can
        pull today, plus the annual cash flow and appreciation you retain by holding.
        """
        try:
            sale_costs = current_value * selling_cost_pct / 100
            sale_net = current_value - sale_costs - current_loan_balance - capital_gains_tax
            max_debt = current_value * max_cltv_pct / 100
            equity_pull = max(max_debt - current_loan_balance, 0)
            refi_closing = (current_loan_balance + equity_pull) * refi_closing_cost_pct / 100
            refi_cash_net = equity_pull - refi_closing
            retained_appr = current_value * appreciation_pct / 100
            return json.dumps({
                "sell": {"gross_price": current_value, "selling_costs": round(sale_costs, 2),
                         "loan_payoff": current_loan_balance, "capital_gains_tax": capital_gains_tax,
                         "net_proceeds": round(sale_net, 2),
                         "tradeoff": "One-time cash; ends future cash flow and appreciation."},
                "refi_and_keep": {"max_cltv_pct": max_cltv_pct, "cash_out_net_today": round(refi_cash_net, 2),
                                  "retained_annual_cash_flow": round(annual_cash_flow, 2),
                                  "retained_year1_appreciation": round(retained_appr, 2),
                                  "retained_year1_total_benefit": round(annual_cash_flow + retained_appr, 2),
                                  "tradeoff": "Less cash now, but you keep the asset working (cash flow + appreciation + principal paydown)."},
                "cash_now_difference_sell_minus_refi": round(sale_net - refi_cash_net, 2),
                "note": "Decision aid only, not tax or financial advice. Sale tax depends on basis, depreciation recapture, and exemptions - see capital_gains_tax / exchange_1031.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="insurance_estimate", annotations={"title": "Homeowner Insurance Estimate (rough)", **RO})
    async def insurance_estimate(
        dwelling_replacement_cost: Annotated[int, Field(description="Cost to rebuild the dwelling (not land/market value)", gt=0)],
        state: Annotated[Optional[str], Field(description="2-letter state code for a rough regional factor", min_length=2, max_length=2)] = None,
        rate_per_1000: Annotated[float, Field(description="Premium per $1,000 of coverage (national rough default ~3.5)", ge=0)] = 3.5,
        high_risk: Annotated[bool, Field(description="Coastal/wind/wildfire exposure (applies a rough surcharge)")] = False,
    ) -> str:
        """A rough homeowner's-insurance premium estimate - NOT a quote.

        Uses a simple per-$1,000-of-coverage heuristic with an optional regional factor and a
        high-risk surcharge. Always get real quotes; this is only for first-pass budgeting.
        """
        try:
            factors = {"FL": 2.4, "LA": 2.1, "TX": 1.5, "OK": 1.6, "CA": 1.3, "CO": 1.4, "MS": 1.6, "AL": 1.5}
            st = (state or "").upper()
            region_factor = factors.get(st, 1.0)
            surcharge = 1.35 if high_risk else 1.0
            annual = dwelling_replacement_cost / 1000 * rate_per_1000 * region_factor * surcharge
            return json.dumps({
                "dwelling_replacement_cost": dwelling_replacement_cost,
                "assumptions": {"rate_per_1000": rate_per_1000, "state": st or None,
                                "regional_factor": region_factor, "high_risk_surcharge": surcharge},
                "estimated_annual_premium": round(annual, 2), "estimated_monthly_premium": round(annual / 12, 2),
                "method": "replacement_cost / 1000 * rate_per_1000 * regional_factor * risk_surcharge (documented heuristic).",
                "disclaimer": "ROUGH ESTIMATE ONLY - not a quote. Actual premiums depend on claims history, deductible, roof age, credit, carrier, and coverage. Get quotes from licensed carriers or an independent agent.",
                "resources": [{"name": "NFIP / flood insurance", "url": "https://www.floodsmart.gov/"},
                              {"name": "NAIC consumer guide", "url": "https://content.naic.org/consumer.htm"}],
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
