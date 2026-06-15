"""MCP prompts: 11 user-invocable workflow templates.

Prompts are reusable, parameterized instructions that orchestrate this server's
tools end to end. They reuse the demo's analysis themes (property analysis,
comparables/CMA, market reports, investment ROI) but are rewritten for this
server's tool names and extended with commute/mapping and buyer workflows.
"""
from __future__ import annotations

from context import ServerContext


def register_all_prompts(mcp, ctx: ServerContext) -> None:

    # ---- Property prompts -------------------------------------------------
    @mcp.prompt()
    def property_analysis(property_id: str) -> str:
        """Deep-dive analysis of a single property."""
        return (
            f"Analyze property '{property_id}' thoroughly and write a buyer-focused brief.\n\n"
            "Steps:\n"
            f"1. Call get_property('{property_id}') for the full record.\n"
            f"2. Call get_price_history('{property_id}') and note any price cuts or relistings.\n"
            f"3. Call find_comparables('{property_id}', limit=5) and compare price/sqft vs the comps.\n"
            f"4. Call estimate_property_value(<address>) and compare to the list price.\n"
            f"5. Call map_links_for_property('{property_id}') and include the map link.\n\n"
            "Then summarize: is it priced at/above/below comps and AVM, what stands out, "
            "what to verify in person, and a suggested offer range with reasoning."
        )

    @mcp.prompt()
    def property_comparison(property_ids: str) -> str:
        """Side-by-side comparison of multiple properties."""
        return (
            f"Compare these properties: {property_ids} (comma-separated ids).\n\n"
            "For each id, call get_property to pull price, beds/baths, sqft, $/sqft, year built, "
            "DOM, and HOA. Build a comparison table across all of them. Call find_comparables on "
            "each to gauge whether each is well priced. Conclude with a ranked recommendation that "
            "weighs price-per-sqft, condition/age, days on market, and carrying costs (HOA)."
        )

    @mcp.prompt()
    def listing_red_flags(property_id: str) -> str:
        """Scan a listing for risk signals."""
        return (
            f"Investigate property '{property_id}' for red flags a buyer should question.\n\n"
            f"Use get_property and get_price_history. Flag: long days on market relative to the "
            "area's median DOM (get area_market_stats for the ZIP), multiple price reductions, "
            "price-per-sqft far from comps (find_comparables), unusually high HOA, very old "
            "build year without renovation notes, or a list price well above the AVM "
            "(estimate_property_value). Present findings as a prioritized risk list with the "
            "evidence behind each, and questions to ask the listing agent."
        )

    # ---- Market prompts ---------------------------------------------------
    @mcp.prompt()
    def market_report(area: str) -> str:
        """Comprehensive market report for an area."""
        return (
            f"Produce a market report for {area}.\n\n"
            f"1. area_market_stats('{area}') for medians, $/sqft, inventory.\n"
            f"2. days_on_market_report('{area}') for the supply/demand read.\n"
            f"3. price_trends('{area}') for the YoY direction.\n"
            f"4. If available, area_report('{area}') for schools/walkability context.\n\n"
            "Synthesize into: current pricing, whether it's a buyer's or seller's market, the "
            "12-month trend, and what it means for someone buying in the next 60-90 days."
        )

    @mcp.prompt()
    def comparative_market_analysis(address: str) -> str:
        """Full CMA for a subject address."""
        return (
            f"Build a Comparative Market Analysis (CMA) for: {address}.\n\n"
            "1. estimate_property_value(address) for the AVM and value range.\n"
            "2. Identify the subject listing (search_properties / properties_by_area) and call "
            "find_comparables on it for 5-7 comps with similarity and distance.\n"
            "3. compare_to_market(address, <zip>) to position it against the area median.\n\n"
            "Deliver a CMA: adjusted value conclusion, the comp set with $/sqft, how the subject "
            "compares, and a defensible list-or-offer price with rationale."
        )

    @mcp.prompt()
    def price_trend_analysis(areas: str) -> str:
        """Compare price trends across areas."""
        return (
            f"Compare price trends across these areas: {areas}.\n\n"
            f"Call compare_areas('{areas}') for the side-by-side medians, $/sqft, months supply, "
            "and YoY change. For each area also call price_trends to confirm direction. Rank the "
            "areas by momentum and value, and explain which is heating up, which is cooling, and "
            "where the best value currently sits for a buyer."
        )

    # ---- Investment prompts ----------------------------------------------
    @mcp.prompt()
    def investment_roi_analysis(address: str, down_payment_pct: float = 20.0,
                                interest_rate: float = 7.0) -> str:
        """Buy-and-hold ROI analysis."""
        return (
            f"Evaluate {address} as a buy-and-hold rental.\n\n"
            f"Call investment_analysis(address='{address}', down_payment_pct={down_payment_pct}, "
            f"interest_rate={interest_rate}). Also call estimate_rent_value(address) and "
            "area_market_stats(<zip>) for context. Interpret the cap rate, GRM, the 1% rule, "
            "monthly cash flow, and cash-on-cash return. State clearly whether this cash-flows, "
            "the key risks (rate, vacancy, expense assumptions), and what purchase price would be "
            "needed to hit a 1% rule or a target cap rate."
        )

    @mcp.prompt()
    def rental_yield_analysis(address: str) -> str:
        """Gross/net rental yield for an address."""
        return (
            f"Compute the rental yield for {address}.\n\n"
            "Call estimate_property_value(address) for price and estimate_rent_value(address) for "
            "monthly rent. Compute gross yield (annual rent / price) and an estimated net yield "
            "assuming ~40% operating expenses. Compare against the area using rental_market_stats. "
            "Report gross and net yield with a one-line verdict on whether the yield is attractive "
            "for this submarket."
        )

    @mcp.prompt()
    def fix_and_flip_analysis(address: str, arv: int, rehab_budget: int) -> str:
        """Fix-and-flip feasibility using the 70% rule."""
        return (
            f"Assess a fix-and-flip on {address} with an after-repair value (ARV) of ${arv:,} and "
            f"an estimated rehab budget of ${rehab_budget:,}.\n\n"
            "Call estimate_property_value(address) for the current value and find_comparables to "
            "validate the ARV against recent comps. Apply the 70% rule: max allowable offer = "
            "0.70 * ARV - rehab. Compare that to the current price/AVM, estimate gross profit "
            "(ARV - purchase - rehab - ~10% selling/holding costs), and give a go/no-go with the "
            "breakeven purchase price."
        )

    # ---- Buyer prompts ----------------------------------------------------
    @mcp.prompt()
    def buyer_consultation(location: str, max_price: int, beds_min: int = 3) -> str:
        """Guide a buyer from criteria to a shortlist."""
        return (
            f"Act as a buyer's agent for someone shopping in {location} up to ${max_price:,} with "
            f"at least {beds_min} bedrooms.\n\n"
            f"1. filter_properties(location='{location}', max_price={max_price}, beds_min={beds_min}, "
            "sort='newest') to build the candidate set.\n"
            "2. For the top 3-5, call find_comparables and estimate_property_value to flag which "
            "are well priced.\n"
            "3. Pull area_report and days_on_market_report for the area context.\n"
            "4. Offer to save the search with create_saved_search.\n\n"
            "Return a shortlist with why each made the cut, pricing read, and recommended next steps."
        )

    @mcp.prompt()
    def commute_tradeoff_analysis(commute_to: str, areas: str, max_price: int = 450000,
                                  max_minutes: int = 30) -> str:
        """Weigh price vs commute across candidate areas."""
        return (
            f"Help decide where to buy by trading off price against commute to {commute_to} "
            f"(budget ${max_price:,}, max ~{max_minutes} min one-way).\n\n"
            f"For each area in [{areas}], call filter_by_commute(location=<area>, "
            f"commute_to='{commute_to}', max_minutes={max_minutes}, max_price={max_price}). "
            "Also call compare_areas for the same areas to bring in medians, $/sqft, and schools. "
            "Then summarize the tradeoff: which area offers the most house and best amenities "
            "inside the commute budget, and name the 2-3 strongest individual listings overall."
        )
