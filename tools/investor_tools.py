"""Real-estate investor tools: BRRRR, max allowable offer, wholesale spread,
DSCR loan sizing, portfolio summary, and fix-and-flip P&L.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


def _pi(loan: float, rate_pct: float, years: int) -> float:
    mr = rate_pct / 100 / 12
    n = years * 12
    if n <= 0:
        return 0.0
    if mr <= 0:
        return loan / n
    return loan * (mr * (1 + mr) ** n) / ((1 + mr) ** n - 1)


def register_investor_tools(mcp, ctx: ServerContext) -> None:
    prov = ctx.provider

    @mcp.tool(name="brrrr_analysis", annotations={"title": "BRRRR Analysis", **RO})
    async def brrrr_analysis(
        purchase_price: Annotated[int, Field(description="Purchase price USD", ge=1)],
        rehab_budget: Annotated[int, Field(description="Rehab budget USD", ge=0)],
        after_repair_value: Annotated[int, Field(description="ARV after rehab USD", ge=1)],
        monthly_rent: Annotated[int, Field(description="Expected monthly rent USD", ge=1)],
        refinance_ltv_pct: Annotated[float, Field(description="Cash-out refi LTV %", ge=0, le=100)] = 75.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.5,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        closing_and_holding: Annotated[Optional[int], Field(description="Closing+holding costs; default 5% of purchase", ge=0)] = None,
        expense_ratio: Annotated[float, Field(ge=0, le=0.9)] = 0.4,
    ) -> str:
        """Full BRRRR workup: cash left in the deal and post-refinance cash-on-cash.

        Computes the all-in basis, the cash-out refinance loan at the target LTV, the
        cash recovered vs. left in the deal, the new debt service, monthly cash flow,
        and cash-on-cash on the trapped capital (infinite if fully recovered).
        Returns JSON.
        """
        try:
            extra = closing_and_holding if closing_and_holding is not None else round(purchase_price * 0.05)
            all_in = purchase_price + rehab_budget + extra
            refi_loan = after_repair_value * refinance_ltv_pct / 100
            cash_recovered = min(refi_loan, all_in)
            cash_left_in = max(0.0, all_in - refi_loan)
            pi = _pi(refi_loan, interest_rate, loan_term_years)
            noi = monthly_rent * 12 * (1 - expense_ratio)
            annual_cf = noi - pi * 12
            coc = (round(annual_cf / cash_left_in * 100, 2) if cash_left_in > 0
                   else None)  # None => capital fully recovered (effectively infinite)
            return json.dumps({
                "all_in_basis": round(all_in),
                "arv": after_repair_value,
                "refi_loan": round(refi_loan),
                "cash_recovered": round(cash_recovered),
                "cash_left_in_deal": round(cash_left_in),
                "new_monthly_debt_service": round(pi),
                "monthly_cash_flow": round(annual_cf / 12),
                "annual_cash_flow": round(annual_cf),
                "cash_on_cash_pct": coc,
                "capital_fully_recovered": cash_left_in <= 0,
                "equity_after_refi": round(after_repair_value - refi_loan),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="max_allowable_offer", annotations={"title": "Max Allowable Offer", **RO})
    async def max_allowable_offer(
        after_repair_value: Annotated[int, Field(description="ARV USD", ge=1)],
        rehab_budget: Annotated[int, Field(description="Rehab budget USD", ge=0)],
        rule_pct: Annotated[float, Field(description="ARV multiplier (70% rule => 70)", ge=10, le=100)] = 70.0,
        desired_profit: Annotated[Optional[int], Field(description="Subtract a target profit instead of relying on the rule margin", ge=0)] = None,
        holding_costs: Annotated[int, Field(description="Holding/closing/selling costs USD", ge=0)] = 0,
    ) -> str:
        """Max allowable offer for a flip/BRRRR via the ARV rule (default 70%).

        MAO = ARV x rule% - rehab - holding (- desired_profit if given). Returns JSON
        with the MAO and the implied margin.
        """
        try:
            mao = after_repair_value * rule_pct / 100 - rehab_budget - holding_costs
            if desired_profit is not None:
                mao = after_repair_value - rehab_budget - holding_costs - desired_profit
            mao = round(mao)
            return json.dumps({
                "arv": after_repair_value, "rehab_budget": rehab_budget,
                "rule_pct": rule_pct, "holding_costs": holding_costs,
                "desired_profit": desired_profit,
                "max_allowable_offer": mao,
                "implied_total_basis": mao + rehab_budget + holding_costs,
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="wholesale_spread", annotations={"title": "Wholesale Spread", **RO})
    async def wholesale_spread(
        contract_price: Annotated[int, Field(description="Your price under contract USD", ge=1)],
        after_repair_value: Annotated[int, Field(description="ARV USD", ge=1)],
        rehab_budget: Annotated[int, Field(description="Rehab budget USD", ge=0)],
        end_buyer_rule_pct: Annotated[float, Field(description="End-buyer ARV rule %", ge=10, le=100)] = 70.0,
        assignment_fee: Annotated[Optional[int], Field(description="Your target assignment fee USD", ge=0)] = None,
    ) -> str:
        """Wholesale assignment math: spread between your contract and the end-buyer's MAO.

        Computes the end buyer's max offer (ARV rule - rehab), the available spread
        over your contract price, and whether your target assignment fee fits.
        Returns JSON.
        """
        try:
            buyer_mao = after_repair_value * end_buyer_rule_pct / 100 - rehab_budget
            spread = buyer_mao - contract_price
            fits = (assignment_fee is None) or (assignment_fee <= spread)
            return json.dumps({
                "contract_price": contract_price, "arv": after_repair_value,
                "end_buyer_mao": round(buyer_mao), "available_spread": round(spread),
                "target_assignment_fee": assignment_fee,
                "fee_fits": fits,
                "buyer_price_with_fee": round(contract_price + (assignment_fee or 0)),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="dscr_loan_sizing", annotations={"title": "DSCR Loan Sizing", **RO})
    async def dscr_loan_sizing(
        monthly_rent: Annotated[int, Field(description="Gross monthly rent USD", ge=1)],
        target_dscr: Annotated[float, Field(description="Target debt-service-coverage ratio", ge=0.8, le=2.0)] = 1.25,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.5,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        expense_ratio: Annotated[float, Field(ge=0, le=0.9)] = 0.4,
    ) -> str:
        """Size the max DSCR-loan a rental supports at a target coverage ratio.

        NOI = rent x 12 x (1 - expense_ratio); max annual debt service = NOI / DSCR;
        invert the amortization to the supported loan principal. Returns JSON.
        """
        try:
            noi = monthly_rent * 12 * (1 - expense_ratio)
            max_debt_annual = noi / target_dscr if target_dscr else 0
            max_pi = max_debt_annual / 12
            mr = interest_rate / 100 / 12
            n = loan_term_years * 12
            loan = (max_pi * n if mr <= 0
                    else max_pi * ((1 + mr) ** n - 1) / (mr * (1 + mr) ** n))
            return json.dumps({
                "monthly_rent": monthly_rent, "noi_annual": round(noi),
                "target_dscr": target_dscr, "max_annual_debt_service": round(max_debt_annual),
                "max_monthly_payment": round(max_pi), "max_loan": round(loan),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="portfolio_analysis", annotations={"title": "Portfolio Analysis", **RO})
    async def portfolio_analysis(
        property_ids: Annotated[str, Field(description="Comma-separated listing ids in the portfolio")],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 25.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        expense_ratio: Annotated[float, Field(ge=0, le=0.9)] = 0.4,
    ) -> str:
        """Aggregate a portfolio of properties: total value, equity, cash flow, blended cap.

        For each id, estimates NOI (rent x 12 x (1-expense_ratio)), debt service, and
        cash flow, then totals value, loan balances, equity, and monthly cash flow,
        plus a blended cap rate. Returns JSON with per-property and totals.
        """
        try:
            ids = [i.strip() for i in property_ids.split(",") if i.strip()]
            rows, missing = [], []
            tot_value = tot_loan = tot_noi = tot_cf = 0.0
            for pid in ids:
                lst = await prov.get_listing(pid)
                if not lst:
                    missing.append(pid)
                    continue
                price = lst.list_price
                if not price:
                    av = await prov.estimate_value(lst.address)
                    price = av.value if av else 0
                rent = lst.rent
                if rent is None:
                    v = await prov.estimate_rent(lst.address)
                    rent = v.value if v else round(price * 0.007)
                noi = rent * 12 * (1 - expense_ratio)
                loan = price * (1 - down_payment_pct / 100)
                pi = _pi(loan, interest_rate, loan_term_years)
                cf = noi - pi * 12
                tot_value += price; tot_loan += loan; tot_noi += noi; tot_cf += cf
                rows.append({"id": pid, "price": price, "monthly_rent": rent,
                             "noi": round(noi), "monthly_cash_flow": round(cf / 12),
                             "loan": round(loan)})
            return json.dumps({
                "property_count": len(rows), "properties": rows, "missing": missing,
                "totals": {
                    "value": round(tot_value), "loans": round(tot_loan),
                    "equity": round(tot_value - tot_loan),
                    "monthly_cash_flow": round(tot_cf / 12),
                    "annual_cash_flow": round(tot_cf),
                    "blended_cap_rate_pct": round(tot_noi / tot_value * 100, 2) if tot_value else None,
                },
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="flip_analysis", annotations={"title": "Flip Analysis", **RO})
    async def flip_analysis(
        purchase_price: Annotated[int, Field(description="Purchase price USD", ge=1)],
        rehab_budget: Annotated[int, Field(description="Rehab budget USD", ge=0)],
        after_repair_value: Annotated[int, Field(description="ARV USD", ge=1)],
        hold_months: Annotated[int, Field(description="Months to rehab + sell", ge=1, le=36)] = 6,
        financing_rate_pct: Annotated[float, Field(description="Annual rate on purchase+rehab", ge=0, le=30)] = 10.0,
        selling_cost_pct: Annotated[float, Field(description="Selling costs as % of ARV", ge=0, le=15)] = 7.0,
    ) -> str:
        """Fix-and-flip P&L: gross profit, margin, and annualized ROI.

        Accumulates purchase, rehab, financing (interest over the hold), and selling
        costs against ARV to get gross profit, margin on ARV, ROI on cash, and an
        annualized ROI. Returns JSON.
        """
        try:
            financed = purchase_price + rehab_budget
            interest = financed * (financing_rate_pct / 100) * (hold_months / 12)
            selling = after_repair_value * selling_cost_pct / 100
            total_cost = financed + interest + selling
            profit = after_repair_value - total_cost
            roi = round(profit / financed * 100, 2) if financed else None
            annualized = round(roi * (12 / hold_months), 2) if roi is not None else None
            return json.dumps({
                "purchase_price": purchase_price, "rehab_budget": rehab_budget,
                "arv": after_repair_value, "hold_months": hold_months,
                "financing_interest": round(interest), "selling_costs": round(selling),
                "total_cost": round(total_cost), "gross_profit": round(profit),
                "margin_on_arv_pct": round(profit / after_repair_value * 100, 2),
                "roi_on_cost_pct": roi, "annualized_roi_pct": annualized,
                "verdict": "go" if profit > 0 else "no-go",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
