"""Alternative-acquisition tools: assumptions, distressed/foreclosure, FSBO, REO.

Pure calculators plus two ATTOM-backed lead tools. Nothing here fabricates data:
the data tools degrade gracefully when the backend lacks a record, and the
foreclosure/FSBO/REO discovery tools return authoritative search links (no
licensed FSBO/REO feed exists to query directly). Reference tools (assumability,
redemption periods) are general guidance, not legal advice.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional
from urllib.parse import quote_plus

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error
from tools.finance_tools import _pi

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
RO_OPEN = {**RO, "openWorldHint": True}


def register_acquisition_tools(mcp, ctx: ServerContext) -> None:

    # ---- assumption_analysis ---------------------------------------------
    @mcp.tool(name="assumption_analysis", annotations={"title": "Loan Assumption Analysis", **RO})
    async def assumption_analysis(
        purchase_price: Annotated[int, Field(gt=0)],
        assumable_balance: Annotated[int, Field(description="Remaining balance on the seller's assumable loan", gt=0)],
        assumable_rate_pct: Annotated[float, Field(description="The low rate you would inherit", ge=0, le=25)] = 3.0,
        assumable_remaining_years: Annotated[float, Field(description="Years left on the assumed loan", gt=0, le=40)] = 27.0,
        market_rate_pct: Annotated[float, Field(description="Today's rate, for the comparison and the gap loan", ge=0, le=25)] = 6.5,
        down_payment: Annotated[int, Field(description="Cash you put toward the equity gap", ge=0)] = 0,
        gap_financing_rate_pct: Annotated[Optional[float], Field(description="Rate on a 2nd loan for the gap; default = market rate", ge=0, le=30)] = None,
        gap_financing_years: Annotated[int, Field(ge=1, le=40)] = 30,
    ) -> str:
        """Assume a low-rate loan and finance the equity gap: blended payment vs market.

        Computes the payment on the assumed balance plus a second loan covering
        (price - balance - down payment), the blended payment and weighted rate,
        and the monthly/annual savings versus financing the whole purchase at
        today's market rate. Returns JSON. Very relevant when market rates are high
        and the seller has a sub-4 pct loan.
        """
        try:
            gap_rate = gap_financing_rate_pct if gap_financing_rate_pct is not None else market_rate_pct
            equity_gap = purchase_price - assumable_balance - down_payment
            gap_loan = max(0, equity_gap)
            assumed_pi = _pi(assumable_balance, assumable_rate_pct, assumable_remaining_years)
            gap_pi = _pi(gap_loan, gap_rate, gap_financing_years) if gap_loan > 0 else 0.0
            blended = assumed_pi + gap_pi
            market_pi = _pi(purchase_price - down_payment, market_rate_pct, 30)
            total_financed = assumable_balance + gap_loan
            wavg = ((assumable_balance * assumable_rate_pct + gap_loan * gap_rate) / total_financed) if total_financed else assumable_rate_pct
            monthly_savings = market_pi - blended
            horizon_years = min(assumable_remaining_years, 30)
            return json.dumps({
                "purchase_price": purchase_price,
                "cash_down_payment": down_payment,
                "assumed_loan": {"balance": assumable_balance, "rate_pct": assumable_rate_pct,
                                 "remaining_years": assumable_remaining_years, "monthly_pi": round(assumed_pi)},
                "equity_gap_to_finance": gap_loan,
                "gap_loan": {"amount": gap_loan, "rate_pct": gap_rate, "years": gap_financing_years,
                             "monthly_pi": round(gap_pi)} if gap_loan else None,
                "blended_monthly_pi": round(blended),
                "weighted_avg_rate_pct": round(wavg, 2),
                "market_rate_monthly_pi": round(market_pi),
                "monthly_savings_vs_market": round(monthly_savings),
                "annual_savings_vs_market": round(monthly_savings * 12),
                "approx_savings_over_assumed_term": round(monthly_savings * 12 * horizon_years),
                "notes": "Assumes the gap is covered by a 2nd lien (or cash). Lender/servicer assumption approval and fees not modeled; confirm the loan is actually assumable (see assumability_check).",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- assumability_check ----------------------------------------------
    @mcp.tool(name="assumability_check", annotations={"title": "Loan Assumability Check", **RO})
    async def assumability_check(
        loan_type: Annotated[str, Field(description="fha | va | usda | conventional")],
        buyer_is_veteran: Annotated[bool, Field(description="Relevant only for VA entitlement substitution")] = False,
    ) -> str:
        """Whether a loan type can be assumed, and the conditions (general guidance).

        FHA/VA/USDA loans are generally assumable with lender qualification;
        conventional loans almost never are (due-on-sale clause). Returns JSON with
        the verdict, requirements, and caveats. Not legal/lending advice.
        """
        try:
            lt = loan_type.strip().lower()
            data = {
                "fha": {"assumable": "yes (with qualification)",
                        "requirements": ["Buyer must qualify with the servicer (credit, income, DTI) for loans after Dec 1, 1986",
                                          "Owner-occupancy generally required", "Formal assumption + release of liability processed by the servicer"],
                        "caveats": ["FHA mortgage insurance continues", "Assumption fees apply"]},
                "va": {"assumable": "yes (with lender/VA approval)",
                       "requirements": ["Buyer (veteran OR non-veteran) must be approved by the servicer/VA",
                                         "Funding fee for assumptions applies", "Lender approval required"],
                       "caveats": (["Buyer is a veteran: can substitute entitlement, freeing the seller's entitlement"]
                                   if buyer_is_veteran else
                                   ["Non-veteran buyer: the seller's VA entitlement stays tied up until the loan is paid off - seller cannot get full entitlement back for a new VA loan"])},
                "usda": {"assumable": "yes (with approval)",
                         "requirements": ["Servicer approval + buyer income eligibility", "Property must remain in a USDA-eligible rural area"],
                         "caveats": ["New-rate vs same-rate assumption types exist", "Guarantee fee considerations"]},
                "conventional": {"assumable": "rarely (due-on-sale clause)",
                                 "requirements": ["Most fixed conventional loans are NOT assumable"],
                                 "caveats": ["Exceptions under Garn-St Germain: transfers on death, divorce, or to a living trust",
                                             "Some ARMs are assumable - check the note"]},
            }
            rec = data.get(lt)
            if not rec:
                return json.dumps({"status": "unknown_loan_type",
                                   "message": "Use one of: fha, va, usda, conventional."}, indent=2)
            verdict = ("Worth pursuing - government loans are assumable with qualification"
                       if lt in ("fha", "va", "usda") else
                       "Usually a dead end - confirm the exact note before counting on it")
            return json.dumps({"loan_type": lt, **rec, "bottom_line": verdict,
                               "disclaimer": "General guidance, not legal or lending advice. Verify with the servicer."}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- assumption_breakeven --------------------------------------------
    @mcp.tool(name="assumption_breakeven", annotations={"title": "Assumption Break-even", **RO})
    async def assumption_breakeven(
        monthly_savings: Annotated[float, Field(description="Payment saved vs a market-rate loan (from assumption_analysis)", gt=0)],
        upfront_cost: Annotated[float, Field(description="Assumption fee + 2nd-loan closing costs + any cash friction", ge=0)] = 4000,
    ) -> str:
        """How long the rate savings take to recoup the assumption's upfront cost.

        Break-even months = upfront cost / monthly savings. Returns JSON.
        """
        try:
            months = upfront_cost / monthly_savings if monthly_savings else None
            return json.dumps({
                "monthly_savings": round(monthly_savings),
                "upfront_cost": round(upfront_cost),
                "breakeven_months": round(months, 1) if months is not None else None,
                "breakeven_years": round(months / 12, 1) if months is not None else None,
                "notes": "Below ~24 months is compelling; beyond the time you plan to hold the loan, the assumption is not worth the friction.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- absentee_owner_check (ATTOM) ------------------------------------
    @mcp.tool(name="absentee_owner_check", annotations={"title": "Absentee Owner Check", **RO_OPEN})
    async def absentee_owner_check(
        address: Annotated[str, Field(min_length=4)],
    ) -> str:
        """Flag whether a property is owner-occupied or held by an absentee owner (ATTOM).

        Absentee owners with long tenure are classic motivated-seller leads.
        Returns JSON with occupancy, owner names, and years held. Degrades to a
        clear 'unavailable' note when the data backend lacks the record.
        """
        try:
            fn = getattr(ctx.data_provider, "ownership", None)
            if not callable(fn):
                return json.dumps({"status": "unavailable",
                                   "message": "Ownership data requires the ATTOM (or RentCast) data backend.",
                                   "active_data_provider": ctx.data_provider.name}, indent=2)
            data = await fn(address)
            if not data:
                return json.dumps({"address": address, "status": "no_record",
                                   "note": "No ownership record found for this address.",
                                   "source": ctx.data_provider.source_label}, indent=2)
            oo = data.get("owner_occupied")
            is_absentee = (oo is False)
            return json.dumps({
                "address": address,
                "owner_occupied": oo,
                "is_absentee_owner": is_absentee if oo is not None else None,
                "owner_names": data.get("owner_names"),
                "years_held": data.get("years_held"),
                "last_sale_date": data.get("last_sale_date"),
                "lead_flag": ("absentee + long tenure" if (is_absentee and (data.get("years_held") or 0) >= 7)
                              else "absentee" if is_absentee else "owner-occupied" if oo else "occupancy unknown"),
                "source": data.get("source"),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- equity_position_estimate (ATTOM) --------------------------------
    @mcp.tool(name="equity_position_estimate", annotations={"title": "Equity Position Estimate", **RO_OPEN})
    async def equity_position_estimate(
        address: Annotated[str, Field(min_length=4)],
        original_ltv_pct: Annotated[float, Field(description="Assumed loan-to-value at purchase", ge=0, le=100)] = 80.0,
        assumed_rate_pct: Annotated[float, Field(description="Assumed original mortgage rate for amortization", ge=0, le=25)] = 6.0,
    ) -> str:
        """Estimate an owner's equity: current AVM minus an amortized original loan.

        Pulls the current value (AVM) and the last sale price/date, assumes an
        original LTV and rate, amortizes to today, and reports estimated equity, a
        tenure figure, and a motivated-lead score. All estimate-based and clearly
        flagged. Returns JSON.
        """
        try:
            est_fn = getattr(ctx.data_provider, "estimate_value", None)
            own_fn = getattr(ctx.data_provider, "ownership", None)
            if not callable(est_fn) or not callable(own_fn):
                return json.dumps({"status": "unavailable",
                                   "message": "Requires a data backend with valuation + ownership (ATTOM recommended).",
                                   "active_data_provider": ctx.data_provider.name}, indent=2)
            val = await est_fn(address)
            own = await own_fn(address)
            current_value = getattr(val, "value", None) if val else None
            if current_value is None:
                return json.dumps({"address": address, "status": "no_valuation",
                                   "note": "No AVM available for this address."}, indent=2)
            last_price = (own or {}).get("last_sale_price")
            years_held = (own or {}).get("years_held")
            owner_occupied = (own or {}).get("owner_occupied")
            if not last_price or years_held is None:
                return json.dumps({"address": address, "current_value": current_value,
                                   "status": "insufficient_history",
                                   "note": "Current value available, but no usable last-sale record to estimate the loan balance.",
                                   "source": getattr(val, "source", None)}, indent=2)
            orig_loan = last_price * original_ltv_pct / 100.0
            r = assumed_rate_pct / 100.0 / 12.0
            n = 360
            p = min(int(max(years_held, 0) * 12), n)
            if r > 0 and 0 < p < n:
                factor = ((1 + r) ** n - (1 + r) ** p) / ((1 + r) ** n - 1)
                remaining = orig_loan * factor
            elif p <= 0:
                remaining = orig_loan
            else:
                remaining = 0.0
            equity = current_value - remaining
            equity_pct = round(equity / current_value * 100, 1) if current_value else None
            tenure_score = min(40, (years_held or 0) * 4)
            equity_score = max(0, min(45, (equity_pct or 0) * 0.5))
            absentee_bonus = 15 if owner_occupied is False else 0
            lead_score = round(tenure_score + equity_score + absentee_bonus)
            return json.dumps({
                "address": address,
                "current_value_avm": current_value,
                "last_sale_price": last_price,
                "last_sale_date": (own or {}).get("last_sale_date"),
                "years_held": years_held,
                "owner_occupied": owner_occupied,
                "estimated_remaining_loan": round(remaining),
                "estimated_equity": round(equity),
                "estimated_equity_pct": equity_pct,
                "motivated_lead_score_0_100": lead_score,
                "assumptions": {"original_ltv_pct": original_ltv_pct, "assumed_rate_pct": assumed_rate_pct, "amortization_years": 30},
                "notes": "Equity is an ESTIMATE from last sale + assumed financing, not a title search. HELOCs, refis, and cash purchases will skew it.",
                "source": getattr(val, "source", None),
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- distressed_deal_analyzer ----------------------------------------
    @mcp.tool(name="distressed_deal_analyzer", annotations={"title": "Distressed Deal Analyzer", **RO})
    async def distressed_deal_analyzer(
        arv: Annotated[int, Field(description="After-repair value", gt=0)],
        repair_cost: Annotated[int, Field(ge=0)] = 0,
        back_taxes: Annotated[int, Field(ge=0)] = 0,
        liens: Annotated[int, Field(ge=0)] = 0,
        holding_months: Annotated[int, Field(ge=0, le=36)] = 6,
        monthly_holding_cost: Annotated[Optional[int], Field(description="Taxes/insurance/utilities/interest while held; default ~1 pct of ARV/12", ge=0)] = None,
        redemption_eviction_cost: Annotated[int, Field(description="Cost to clear occupants / wait out redemption", ge=0)] = 0,
        auction_premium_pct: Annotated[float, Field(description="Buyer's premium added on top of the bid", ge=0, le=20)] = 0.0,
        target_profit_pct: Annotated[float, Field(description="Profit target as pct of ARV", ge=0, le=50)] = 20.0,
        max_arv_pct: Annotated[float, Field(description="Classic 70 pct-rule cap", ge=40, le=90)] = 70.0,
    ) -> str:
        """Maximum bid on a distressed/auction property after all the messy costs.

        Backs out a max bid from ARV minus profit, repairs, back taxes, liens,
        holding, and redemption/eviction, then removes the auction premium. Also
        shows the classic 70-pct-rule number and recommends the more conservative
        of the two. Returns JSON.
        """
        try:
            holding = monthly_holding_cost if monthly_holding_cost is not None else round(arv * 0.01 / 12)
            holding_total = holding * holding_months
            budget = (arv * (1 - target_profit_pct / 100.0) - repair_cost - back_taxes
                      - liens - holding_total - redemption_eviction_cost)
            max_bid = budget / (1 + auction_premium_pct / 100.0) if budget > 0 else 0.0
            rule70 = arv * max_arv_pct / 100.0 - repair_cost
            recommended = min(max_bid, rule70)
            return json.dumps({
                "arv": arv,
                "cost_breakdown": {"repairs": repair_cost, "back_taxes": back_taxes, "liens": liens,
                                   "holding_total": round(holding_total), "monthly_holding": holding,
                                   "redemption_eviction": redemption_eviction_cost},
                "target_profit": round(arv * target_profit_pct / 100.0),
                "budget_before_auction_premium": round(max(0, budget)),
                "auction_premium_pct": auction_premium_pct,
                "max_bid_detailed": round(max(0, max_bid)),
                "max_offer_70pct_rule": round(max(0, rule70)),
                "recommended_max_bid": round(max(0, recommended)),
                "notes": "Detailed model nets ALL distressed costs; the 70 pct rule is a sanity cap. Bid the lower one. Verify liens/taxes via title before bidding.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- redemption_period_reference -------------------------------------
    @mcp.tool(name="redemption_period_reference", annotations={"title": "Foreclosure / Redemption Reference", **RO})
    async def redemption_period_reference(
        state: Annotated[str, Field(description="2-letter state code (e.g. GA)", min_length=2, max_length=2)],
    ) -> str:
        """Foreclosure process type and post-sale redemption period by state (guidance).

        Returns whether the state is typically judicial or non-judicial and the
        general statutory right-of-redemption after a mortgage foreclosure sale.
        General guidance only - tax-sale redemption differs and rules change.
        """
        try:
            st = state.strip().upper()
            ref = {
                "GA": ("non-judicial (power of sale)", False, "None after a mortgage foreclosure sale (tax sales: 12 months)"),
                "AL": ("non-judicial", False, "Up to 1 year (180 days for some residential)"),
                "CA": ("non-judicial (trustee sale)", False, "None after a trustee sale; 1 year if judicially foreclosed"),
                "TX": ("non-judicial", False, "None for mortgages (tax sales: 6 months-2 years)"),
                "FL": ("judicial", True, "Until the certificate of sale is issued (no long statutory period)"),
                "NY": ("judicial", True, "Until the foreclosure sale"),
                "NC": ("non-judicial (power of sale)", False, "10-day upset-bid period; no long redemption"),
                "SC": ("judicial", True, "Generally none; upset-bid period may apply"),
                "TN": ("non-judicial", False, "2 years unless waived (commonly waived in the deed of trust)"),
                "VA": ("non-judicial", False, "None after sale"),
                "IL": ("judicial", True, "~7 months from service / 3 months after judgment"),
                "MI": ("non-judicial", False, "6 months (up to 1 year for larger/agricultural parcels)"),
                "OH": ("judicial", True, "Until the court confirms the sale"),
                "PA": ("judicial", True, "Generally none"),
                "NJ": ("judicial", True, "10 days after the sale"),
                "WA": ("non-judicial common", False, "None after a trustee sale; 8 months-1 year if judicial"),
                "AZ": ("non-judicial (trustee)", False, "None after a trustee sale"),
                "NV": ("non-judicial common", False, "None after a trustee sale"),
                "MA": ("non-judicial (power of sale)", False, "None statutory"),
                "MD": ("judicial-style (varies)", True, "Until the court ratifies the sale"),
            }
            hit = ref.get(st)
            if not hit:
                return json.dumps({"state": st, "status": "not_in_reference_set",
                                   "message": "Not in the curated set. Consult local counsel / the state statute.",
                                   "disclaimer": "General guidance only, not legal advice."}, indent=2)
            ftype, judicial, redemption = hit
            return json.dumps({
                "state": st, "primary_foreclosure_type": ftype, "judicial_required": judicial,
                "post_sale_redemption": redemption,
                "disclaimer": "General guidance only and subject to change; tax-sale redemption differs. Verify with a local attorney before acting.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- gov_reo_links ----------------------------------------------------
    @mcp.tool(name="gov_reo_links", annotations={"title": "Government REO / Auction Links", **RO})
    async def gov_reo_links(
        state: Annotated[Optional[str], Field(description="Optional 2-letter state to mention in notes")] = None,
    ) -> str:
        """Authoritative search portals for government-owned (REO) and seized property.

        Deterministic, keyless links to the official federal disposition sites.
        No single API aggregates these, so this returns the portals to search.
        Returns JSON.
        """
        try:
            portals = [
                {"name": "HUD Home Store", "url": "https://www.hudhomestore.gov/", "note": "FHA-foreclosed homes; owner-occupant bid priority windows."},
                {"name": "Fannie Mae HomePath", "url": "https://www.homepath.com/", "note": "Fannie Mae REO; First Look period for owner-occupants."},
                {"name": "Freddie Mac HomeSteps", "url": "https://www.homesteps.com/", "note": "Freddie Mac REO listings."},
                {"name": "VA / VRM", "url": "https://www.vrmproperties.com/", "note": "VA-acquired (vendee) properties."},
                {"name": "USDA Real Estate for Sale", "url": "https://properties.sc.egov.usda.gov/resales/public/home", "note": "USDA/Rural Development resales."},
                {"name": "GSA Auctions", "url": "https://gsaauctions.gov/", "note": "Federal surplus real and personal property."},
                {"name": "IRS Auctions", "url": "https://www.irsauctions.gov/", "note": "IRS-seized real property auctions."},
                {"name": "US Treasury (CWS Asset Mgmt)", "url": "https://www.cwsmarketing.com/", "note": "Treasury-forfeited real estate auctions."},
                {"name": "US Marshals Asset Forfeiture", "url": "https://www.usmarshals.gov/what-we-do/asset-forfeiture", "note": "DOJ-seized property sales."},
            ]
            return json.dumps({"state": (state or None),
                               "note": "Most federal portals filter by location on-site; search your county/ZIP there.",
                               "portals": portals}, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    # ---- fsbo_search_links ------------------------------------------------
    @mcp.tool(name="fsbo_search_links", annotations={"title": "FSBO Search Links", **RO})
    async def fsbo_search_links(
        location: Annotated[str, Field(description="City, ST or ZIP (e.g. 'Smyrna, GA' or '30080')", min_length=2)],
    ) -> str:
        """For-Sale-By-Owner search links for an area (no licensed FSBO feed exists).

        Builds deterministic search URLs for the major FSBO channels so you can
        find unrepresented sellers. Returns JSON. (An Apify/scraper actor could
        automate these but sits in a ToS gray area - not wired here.)
        """
        try:
            q = quote_plus(location)
            slug = location.lower().replace(",", "").replace("  ", " ").strip().replace(" ", "-")
            links = [
                {"name": "Zillow (FSBO filter)", "url": f"https://www.zillow.com/homes/fsbo/{slug}_rb/"},
                {"name": "FSBO.com", "url": "https://fsbo.com/listings/"},
                {"name": "ForSaleByOwner.com", "url": "https://www.forsalebyowner.com/search/list/"},
                {"name": "Facebook Marketplace (homes for sale)", "url": f"https://www.facebook.com/marketplace/search/?query={q}%20house%20for%20sale"},
                {"name": "Craigslist (real estate by owner)", "url": f"https://www.google.com/search?q=site:craigslist.org+{q}+real+estate+-+by+owner"},
                {"name": "Google (FSBO scan)", "url": f"https://www.google.com/search?q={q}+for+sale+by+owner+home"},
            ]
            return json.dumps({"location": location,
                               "note": "No licensed FSBO data feed exists; these are live search links. Verify each listing independently.",
                               "links": links}, indent=2)
        except Exception as e:
            return handle_provider_error(e)
