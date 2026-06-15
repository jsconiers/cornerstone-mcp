"""Deal-structure & financing calculators (pure functions, no external data).

Completes the investment-calculator suite: house hacking, syndication, portfolio
growth, mortgage qualification, DTI, loan comparison, construction draws,
subject-to, seller financing, hard money, joint ventures, management cost, rental
break-even occupancy, and a stateless deal-pipeline scorer. All outputs are JSON.
"""
from __future__ import annotations

import json
from typing import Annotated, List, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error
from tools.finance_tools import _pi
from tools.calculator_tools import _irr

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def register_deal_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="house_hack_analysis", annotations={"title": "House Hack Analysis", **RO})
    async def house_hack_analysis(
        price: Annotated[int, Field(gt=0)],
        down_payment_pct: Annotated[float, Field(ge=0, le=100)] = 5.0,
        interest_rate: Annotated[float, Field(ge=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        units: Annotated[int, Field(description="Total units (or bedrooms if renting by room)", ge=2, le=12)] = 2,
        rent_per_other_unit: Annotated[int, Field(description="Monthly rent from each unit you do NOT occupy", ge=0)] = 1200,
        monthly_expenses: Annotated[Optional[int], Field(description="Taxes+ins+maint+utilities; default ~30% of PITI", ge=0)] = None,
        your_unit_market_rent: Annotated[int, Field(description="What your own unit would rent for (for move-out scenario)", ge=0)] = 1200,
    ) -> str:
        """Owner-occupy multi-unit: your effective housing cost and move-out cash flow.

        Nets rent from the other units against PITI to get your out-of-pocket
        housing cost while living there, then shows full cash flow once you move
        out and rent your unit too. Returns JSON.
        """
        try:
            down = price * down_payment_pct / 100
            loan = price - down
            pi = _pi(loan, interest_rate, loan_term_years)
            opex = monthly_expenses if monthly_expenses is not None else round(pi * 0.30)
            other_income = rent_per_other_unit * (units - 1)
            effective_cost = pi + opex - other_income
            full_income = other_income + your_unit_market_rent
            full_cf = full_income - pi - opex
            return json.dumps({
                "cash_to_close_down_payment": round(down),
                "piti_proxy_monthly": round(pi + opex),
                "rental_income_while_living_in": round(other_income),
                "your_effective_monthly_housing_cost": round(effective_cost),
                "moveout_monthly_cash_flow": round(full_cf),
                "moveout_annual_cash_flow": round(full_cf * 12),
                "notes": "Low-down owner-occupant loan assumed. PMI not separately modeled.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="syndication_analysis", annotations={"title": "Syndication (LP) Analysis", **RO})
    async def syndication_analysis(
        investment: Annotated[int, Field(description="Your LP capital", gt=0)],
        pref_return_pct: Annotated[float, Field(description="Annual preferred return to LPs", ge=0, le=20)] = 8.0,
        hold_years: Annotated[int, Field(ge=1, le=15)] = 5,
        lp_split_pct: Annotated[float, Field(description="LP share of profit above pref", ge=0, le=100)] = 70.0,
        projected_annual_cash_pct: Annotated[float, Field(description="Annual cash distribution as % of investment", ge=0, le=20)] = 6.0,
        projected_equity_multiple: Annotated[float, Field(description="Total equity multiple at exit incl. distributions", ge=1.0, le=5.0)] = 1.8,
    ) -> str:
        """LP returns on a syndication: pref, cash flow, and exit IRR.

        Models annual cash distributions plus a lump exit sized to hit the target
        equity multiple, then computes the LP IRR. Returns JSON.
        """
        try:
            annual_cash = investment * projected_annual_cash_pct / 100
            total_target = investment * projected_equity_multiple
            distributed = annual_cash * hold_years
            exit_payment = max(0.0, total_target - distributed)
            flows = [-investment] + [annual_cash] * (hold_years - 1) + [annual_cash + exit_payment]
            irr = _irr(flows)
            return json.dumps({
                "investment": investment,
                "annual_cash_distribution": round(annual_cash),
                "total_cash_over_hold": round(distributed),
                "exit_payment": round(exit_payment),
                "total_profit": round(total_target - investment),
                "equity_multiple": projected_equity_multiple,
                "lp_irr_pct": round(irr * 100, 2) if irr is not None else None,
                "pref_return_pct": pref_return_pct, "lp_split_pct": lp_split_pct,
                "notes": "Simplified pref + exit model; waterfall tiers and fees not itemized.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="portfolio_growth_projection", annotations={"title": "Portfolio Growth Projection", **RO})
    async def portfolio_growth_projection(
        starting_value: Annotated[int, Field(description="Current total property value", gt=0)],
        starting_equity: Annotated[int, Field(description="Current total equity", ge=0)],
        annual_appreciation_pct: Annotated[float, Field(ge=-5, le=15)] = 3.5,
        annual_principal_paydown: Annotated[int, Field(description="Total principal paid down per year across the book", ge=0)] = 6000,
        annual_cash_flow: Annotated[int, Field(ge=0)] = 6000,
        years: Annotated[int, Field(ge=1, le=30)] = 10,
        reinvest_cash_flow: Annotated[bool, Field(description="Compound cash flow back into equity")] = True,
    ) -> str:
        """Project portfolio value, equity, and cumulative cash flow over N years.

        Compounds appreciation on value, adds principal paydown (and optionally
        cash flow) to equity each year. Returns JSON with a yearly table.
        """
        try:
            value, equity, cum_cash = float(starting_value), float(starting_equity), 0.0
            rows = []
            for yr in range(1, years + 1):
                value *= (1 + annual_appreciation_pct / 100)
                equity += annual_principal_paydown
                appreciation_gain = value - (value / (1 + annual_appreciation_pct / 100))
                equity += appreciation_gain
                cum_cash += annual_cash_flow
                if reinvest_cash_flow:
                    equity += annual_cash_flow
                rows.append({"year": yr, "portfolio_value": round(value),
                             "equity": round(equity), "cumulative_cash_flow": round(cum_cash)})
            return json.dumps({
                "starting_value": starting_value, "starting_equity": starting_equity,
                "ending_value": round(value), "ending_equity": round(equity),
                "total_cash_flow": round(cum_cash),
                "total_wealth_created": round(equity - starting_equity + (0 if reinvest_cash_flow else cum_cash)),
                "yearly": rows,
                "notes": "Single-book projection; new acquisitions not modeled.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="mortgage_qualification", annotations={"title": "Mortgage Qualification (DTI)", **RO})
    async def mortgage_qualification(
        annual_income: Annotated[int, Field(gt=0)],
        co_borrower_annual_income: Annotated[int, Field(ge=0)] = 0,
        monthly_debts: Annotated[int, Field(description="Car/student/credit-card minimums", ge=0)] = 0,
        interest_rate: Annotated[float, Field(gt=0, le=25)] = 7.0,
        loan_term_years: Annotated[int, Field(ge=1, le=40)] = 30,
        down_payment: Annotated[int, Field(ge=0)] = 0,
        front_end_dti_pct: Annotated[float, Field(description="Max housing-to-income", ge=10, le=50)] = 31.0,
        back_end_dti_pct: Annotated[float, Field(description="Max total-debt-to-income", ge=20, le=55)] = 43.0,
        taxes_ins_hoa_monthly: Annotated[int, Field(description="Est. monthly taxes+ins+HOA portion of payment", ge=0)] = 450,
    ) -> str:
        """Max loan and home price you qualify for, by front- and back-end DTI.

        Uses dual income, applies both DTI caps, removes taxes/ins/HOA to isolate
        P&I, then inverts the amortization factor to a max loan. Returns JSON.
        """
        try:
            gross_monthly = (annual_income + co_borrower_annual_income) / 12
            front_cap = gross_monthly * front_end_dti_pct / 100
            back_cap = gross_monthly * back_end_dti_pct / 100 - monthly_debts
            max_piti = max(0.0, min(front_cap, back_cap))
            max_pi = max(0.0, max_piti - taxes_ins_hoa_monthly)
            r = interest_rate / 100 / 12
            n = loan_term_years * 12
            factor = (r * (1 + r) ** n) / ((1 + r) ** n - 1) if r else 1 / n
            max_loan = max_pi / factor if factor else 0
            return json.dumps({
                "gross_monthly_income": round(gross_monthly),
                "max_total_housing_payment": round(max_piti),
                "binding_constraint": "front-end" if front_cap <= back_cap else "back-end",
                "max_principal_interest": round(max_pi),
                "max_loan_amount": round(max_loan),
                "max_home_price": round(max_loan + down_payment),
                "assumptions": {"front_end_dti_pct": front_end_dti_pct, "back_end_dti_pct": back_end_dti_pct,
                                "interest_rate": interest_rate, "taxes_ins_hoa_monthly": taxes_ins_hoa_monthly},
                "notes": "Guidance only; lender overlays, MI, and credit factors vary.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="debt_to_income", annotations={"title": "Debt-to-Income", **RO})
    async def debt_to_income(
        annual_income: Annotated[int, Field(gt=0)],
        proposed_housing_payment: Annotated[int, Field(ge=0)],
        monthly_debts: Annotated[int, Field(ge=0)] = 0,
        co_borrower_annual_income: Annotated[int, Field(ge=0)] = 0,
    ) -> str:
        """Front-end and back-end DTI ratios with a pass/fail vs common limits.

        Front-end = housing / income; back-end = (housing + debts) / income.
        Returns JSON with both ratios and typical-threshold flags (28/36 conv,
        31/43 FHA-ish). 
        """
        try:
            gm = (annual_income + co_borrower_annual_income) / 12
            front = proposed_housing_payment / gm * 100 if gm else None
            back = (proposed_housing_payment + monthly_debts) / gm * 100 if gm else None
            return json.dumps({
                "gross_monthly_income": round(gm),
                "front_end_dti_pct": round(front, 1) if front is not None else None,
                "back_end_dti_pct": round(back, 1) if back is not None else None,
                "within_conventional_28_36": bool(front <= 28 and back <= 36) if front is not None else None,
                "within_fha_31_43": bool(front <= 31 and back <= 43) if front is not None else None,
                "notes": "Qualified-mortgage back-end commonly caps near 43-50% with compensating factors.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="compare_loans", annotations={"title": "Compare Loans", **RO})
    async def compare_loans(
        loan_amount: Annotated[int, Field(gt=0)],
        loans: Annotated[List[dict], Field(description="Up to 4 options, each {label, rate_pct, term_years, points_pct, fees}")],
    ) -> str:
        """Compare up to four loan options on payment and lifetime cost.

        For each option computes monthly P&I, upfront points+fees, total interest,
        and total cost of credit, then flags the cheapest by lifetime cost.
        Returns JSON.
        """
        try:
            out = []
            for ln in loans[:4]:
                rate = float(ln.get("rate_pct", 0))
                term = int(ln.get("term_years", 30))
                points = float(ln.get("points_pct", 0))
                fees = float(ln.get("fees", 0))
                pi = _pi(loan_amount, rate, term)
                upfront = loan_amount * points / 100 + fees
                total_interest = pi * term * 12 - loan_amount
                out.append({
                    "label": ln.get("label", f"{rate}% / {term}y"),
                    "monthly_payment": round(pi),
                    "upfront_points_fees": round(upfront),
                    "total_interest": round(total_interest),
                    "total_cost_of_credit": round(total_interest + upfront),
                })
            if out:
                cheapest = min(out, key=lambda x: x["total_cost_of_credit"])
                for o in out:
                    o["cheapest_lifetime"] = (o["label"] == cheapest["label"])
            return json.dumps({"loan_amount": loan_amount, "options": out,
                               "notes": "Assumes loans held to term; refinancing/prepayment changes the ranking."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="construction_loan_analysis", annotations={"title": "Construction Loan Analysis", **RO})
    async def construction_loan_analysis(
        land_cost: Annotated[int, Field(ge=0)],
        construction_cost: Annotated[int, Field(gt=0)],
        loan_to_cost_pct: Annotated[float, Field(ge=0, le=100)] = 80.0,
        interest_rate: Annotated[float, Field(gt=0, le=25)] = 9.5,
        build_months: Annotated[int, Field(ge=1, le=36)] = 9,
        avg_outstanding_pct: Annotated[float, Field(description="Avg drawn balance over the build (ramps up)", ge=20, le=100)] = 55.0,
    ) -> str:
        """Construction financing: interest-during-build, reserve, and total cost.

        Interest-only on the average drawn balance over the build period (draws
        ramp up, so avg < full). Returns JSON with the interest reserve to budget
        and the all-in project cost.
        """
        try:
            total_cost = land_cost + construction_cost
            loan = total_cost * loan_to_cost_pct / 100
            avg_balance = loan * avg_outstanding_pct / 100
            monthly_interest = avg_balance * interest_rate / 100 / 12
            interest_reserve = monthly_interest * build_months
            return json.dumps({
                "total_project_cost": round(total_cost),
                "loan_amount": round(loan),
                "equity_required": round(total_cost - loan),
                "avg_outstanding_balance": round(avg_balance),
                "monthly_interest_during_build": round(monthly_interest),
                "interest_reserve_needed": round(interest_reserve),
                "all_in_cost_with_interest": round(total_cost + interest_reserve),
                "notes": "Interest-only on average draw. Refi/sale to perm financing not included.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="subject_to_analysis", annotations={"title": "Subject-To Analysis", **RO})
    async def subject_to_analysis(
        purchase_price: Annotated[int, Field(gt=0)],
        existing_loan_balance: Annotated[int, Field(gt=0)],
        existing_payment_piti: Annotated[int, Field(description="Current monthly PITI you take over", gt=0)],
        cash_to_seller: Annotated[int, Field(ge=0)] = 5000,
        monthly_rent: Annotated[int, Field(gt=0)] = 1800,
        other_monthly_expenses: Annotated[int, Field(description="Maint/mgmt/vacancy beyond PITI", ge=0)] = 250,
    ) -> str:
        """Buy 'subject-to' the existing loan: cash in, cash flow, and entry equity.

        You take over the seller's payments; cash invested is just cash-to-seller +
        closing. Returns JSON with monthly cash flow and day-one equity.
        """
        try:
            cash_flow = monthly_rent - existing_payment_piti - other_monthly_expenses
            entry_equity = purchase_price - existing_loan_balance - cash_to_seller
            cash_in = cash_to_seller
            return json.dumps({
                "cash_invested": round(cash_in),
                "monthly_cash_flow": round(cash_flow),
                "annual_cash_flow": round(cash_flow * 12),
                "cash_on_cash_pct": round(cash_flow * 12 / cash_in * 100, 1) if cash_in else None,
                "day_one_equity": round(entry_equity),
                "loan_balance_assumed": existing_loan_balance,
                "notes": "Due-on-sale clause risk; keep insurance/title structured properly. Not legal advice.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="seller_financing_analysis", annotations={"title": "Seller Financing Analysis", **RO})
    async def seller_financing_analysis(
        price: Annotated[int, Field(gt=0)],
        down_payment: Annotated[int, Field(ge=0)] = 0,
        seller_rate_pct: Annotated[float, Field(ge=0, le=20)] = 6.0,
        amortization_years: Annotated[int, Field(ge=1, le=40)] = 30,
        balloon_years: Annotated[int, Field(description="Years until balloon payoff (0 = none)", ge=0, le=40)] = 5,
        monthly_rent: Annotated[int, Field(ge=0)] = 0,
        monthly_expenses: Annotated[int, Field(ge=0)] = 0,
    ) -> str:
        """Seller-carried note: payment, balloon balance, and rental cash flow.

        Amortizes the carried balance at the seller's rate, computes the remaining
        balance at the balloon date, and (if rented) the monthly cash flow.
        Returns JSON.
        """
        try:
            principal = price - down_payment
            pi = _pi(principal, seller_rate_pct, amortization_years)
            r = seller_rate_pct / 100 / 12
            balance = principal
            months = (balloon_years or amortization_years) * 12
            for _ in range(months):
                interest = balance * r
                balance = max(0.0, balance - (pi - interest))
            cash_flow = (monthly_rent - pi - monthly_expenses) if monthly_rent else None
            return json.dumps({
                "amount_financed": round(principal),
                "monthly_payment": round(pi),
                "balloon_year": balloon_years or None,
                "balloon_balance_due": round(balance) if balloon_years else None,
                "monthly_cash_flow_if_rented": round(cash_flow) if cash_flow is not None else None,
                "notes": "Balloon requires refinance/sale at term. Verify usury limits and Dodd-Frank for owner-occupants.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="hard_money_analysis", annotations={"title": "Hard Money Loan Analysis", **RO})
    async def hard_money_analysis(
        loan_amount: Annotated[int, Field(gt=0)],
        interest_rate_pct: Annotated[float, Field(description="Annual rate", ge=0, le=30)] = 11.0,
        points_pct: Annotated[float, Field(ge=0, le=10)] = 2.0,
        term_months: Annotated[int, Field(ge=1, le=36)] = 6,
        other_fees: Annotated[int, Field(ge=0)] = 1500,
        interest_only: Annotated[bool, Field()] = True,
    ) -> str:
        """Short-term hard-money cost for a flip: interest + points + fees.

        Computes monthly interest (interest-only typical), upfront points, and the
        total financing cost over the term. Returns JSON.
        """
        try:
            monthly_interest = loan_amount * interest_rate_pct / 100 / 12
            total_interest = monthly_interest * term_months
            points_cost = loan_amount * points_pct / 100
            total_cost = total_interest + points_cost + other_fees
            return json.dumps({
                "loan_amount": loan_amount,
                "monthly_interest": round(monthly_interest),
                "total_interest_over_term": round(total_interest),
                "points_cost": round(points_cost),
                "other_fees": other_fees,
                "total_financing_cost": round(total_cost),
                "effective_cost_pct_of_loan": round(total_cost / loan_amount * 100, 1),
                "notes": "Interest-only assumed. Compare against the flip's projected profit.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="joint_venture_analysis", annotations={"title": "Joint Venture Analysis", **RO})
    async def joint_venture_analysis(
        total_cash_needed: Annotated[int, Field(gt=0)],
        partner_a_cash: Annotated[int, Field(ge=0)],
        projected_profit: Annotated[int, Field(description="Total projected profit to split", ge=0)],
        profit_split_a_pct: Annotated[float, Field(description="Partner A share of profit", ge=0, le=100)] = 50.0,
    ) -> str:
        """Two-partner JV: capital split, profit split, and each partner's return.

        Splits the required cash and the projected profit, then reports each
        partner's return on their own cash. Returns JSON.
        """
        try:
            partner_b_cash = max(0, total_cash_needed - partner_a_cash)
            a_profit = projected_profit * profit_split_a_pct / 100
            b_profit = projected_profit - a_profit
            return json.dumps({
                "total_cash_needed": total_cash_needed,
                "partner_a": {"cash": partner_a_cash, "profit": round(a_profit),
                              "return_on_cash_pct": round(a_profit / partner_a_cash * 100, 1) if partner_a_cash else None},
                "partner_b": {"cash": partner_b_cash, "profit": round(b_profit),
                              "return_on_cash_pct": round(b_profit / partner_b_cash * 100, 1) if partner_b_cash else None},
                "notes": "Capital-vs-profit split shown for negotiation; sweat equity not quantified.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="property_management_compare", annotations={"title": "Self vs Pro Management", **RO})
    async def property_management_compare(
        monthly_rent: Annotated[int, Field(gt=0)],
        mgmt_fee_pct: Annotated[float, Field(ge=0, le=20)] = 9.0,
        leasing_fee_pct_of_one_month: Annotated[float, Field(description="Leasing fee as % of one month, annualized over tenancy", ge=0, le=100)] = 50.0,
        avg_tenancy_years: Annotated[float, Field(gt=0)] = 2.0,
        your_hours_per_month: Annotated[float, Field(ge=0)] = 4.0,
        your_hourly_value: Annotated[float, Field(ge=0)] = 75.0,
    ) -> str:
        """Self-manage vs hire a PM: dollar cost vs the value of your time.

        Annual PM cost = monthly fee + amortized leasing fee. Self-manage 'cost' =
        your hours x hourly value. Returns JSON with the net difference.
        """
        try:
            annual_mgmt = monthly_rent * mgmt_fee_pct / 100 * 12
            leasing = monthly_rent * leasing_fee_pct_of_one_month / 100 / avg_tenancy_years
            pro_cost = annual_mgmt + leasing
            self_cost = your_hours_per_month * your_hourly_value * 12
            return json.dumps({
                "pro_annual_cost": round(pro_cost),
                "self_manage_time_value": round(self_cost),
                "net_savings_if_self_manage": round(pro_cost - self_cost),
                "recommendation": "Self-manage pays" if self_cost < pro_cost else "Hire a PM (time costs more than the fee)",
                "notes": "Ignores risk, expertise, and scalability benefits of professional management.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="breakeven_occupancy", annotations={"title": "Break-even Occupancy", **RO})
    async def breakeven_occupancy(
        gross_potential_rent_annual: Annotated[int, Field(gt=0)],
        operating_expenses_annual: Annotated[int, Field(ge=0)],
        annual_debt_service: Annotated[int, Field(ge=0)],
    ) -> str:
        """Occupancy needed to cover operating expenses plus debt service.

        Break-even occupancy = (opex + debt service) / gross potential rent.
        Returns JSON with the percentage and the implied vacancy cushion.
        """
        try:
            required = (operating_expenses_annual + annual_debt_service)
            be = required / gross_potential_rent_annual * 100 if gross_potential_rent_annual else None
            return json.dumps({
                "gross_potential_rent": gross_potential_rent_annual,
                "operating_expenses": operating_expenses_annual,
                "debt_service": annual_debt_service,
                "breakeven_occupancy_pct": round(be, 1) if be is not None else None,
                "vacancy_cushion_pct": round(100 - be, 1) if be is not None else None,
                "notes": "Below ~85% break-even is comfortable; above 95% is fragile.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="deal_pipeline", annotations={"title": "Deal Pipeline Scorer", **RO})
    async def deal_pipeline(
        deals: Annotated[List[dict], Field(description="Each {name, price, monthly_rent, [monthly_expenses]}")],
    ) -> str:
        """Score and rank a batch of candidate deals (stateless).

        For each deal computes the 1% rule, gross yield, and an estimated cap rate
        (opex defaulting to 45% of rent), then ranks by cap rate. Returns JSON.
        """
        try:
            scored = []
            for d in deals:
                price = float(d.get("price", 0)) or 1
                rent = float(d.get("monthly_rent", 0))
                opex = float(d.get("monthly_expenses", rent * 0.45))
                noi = (rent - opex) * 12
                scored.append({
                    "name": d.get("name", "deal"),
                    "price": round(price), "monthly_rent": round(rent),
                    "one_pct_rule_pct": round(rent / price * 100, 2),
                    "gross_yield_pct": round(rent * 12 / price * 100, 2),
                    "est_cap_rate_pct": round(noi / price * 100, 2),
                    "meets_1pct_rule": rent / price >= 0.01,
                })
            scored.sort(key=lambda x: x["est_cap_rate_pct"], reverse=True)
            for i, s in enumerate(scored, 1):
                s["rank"] = i
            return json.dumps({"count": len(scored), "ranked": scored,
                               "notes": "Quick screen only; verify rents, taxes, and condition before offers."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)
