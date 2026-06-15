"""Integration: the built server exposes the full advertised surface."""
import pytest

EXPECTED_TOOLS = {
    # property (7)
    "search_properties", "filter_properties", "get_property", "properties_by_area",
    "find_comparables", "find_similar_properties", "get_price_history",
    # valuation (4)
    "estimate_property_value", "estimate_rent_value", "get_value_range", "compare_to_market",
    # rental (3)
    "search_rentals", "get_rental", "rental_market_stats",
    # market (6)
    "market_overview", "area_market_stats", "price_trends", "investment_analysis",
    "compare_areas", "days_on_market_report",
    # area (6)
    "area_report", "neighborhood_schools", "neighborhood_amenities", "area_demographics",
    "walkability_transit", "compare_neighborhoods",
    # geo (5)
    "geocode_address", "filter_by_commute", "map_links_for_property",
    "directions_to_property", "area_boundary_box",
    # saved search (4)
    "create_saved_search", "list_saved_searches", "run_saved_search", "delete_saved_search",
    # system (3)
    "provider_info", "refresh_cache", "server_stats",
    # finance (5)
    "mortgage_payment", "affordability_estimate", "closing_costs_estimate",
    "rent_vs_buy", "monthly_cost_of_ownership",
    # map/distance (3)
    "search_by_radius", "map_for_listings", "drive_time",
    # analytics (3)
    "compare_listings", "new_listings", "rank_by_value",
    # place/data (7)
    "nearby_places", "school_search_links", "environmental_risk_links",
    "commute_shed", "current_mortgage_rates", "property_tax_history",
    "ownership_history",
    # monitoring (1)
    "saved_search_diff",
    # landlord (6)
    "rent_roll", "rental_cash_flow", "operating_expense_breakdown",
    "rent_increase_analysis", "vacancy_cost", "landlord_total_return",
    # investor (6)
    "brrrr_analysis", "max_allowable_offer", "wholesale_spread",
    "dscr_loan_sizing", "portfolio_analysis", "flip_analysis",
    # developer (4)
    "land_residual_value", "construction_pro_forma", "buildable_units",
    "subdivision_analysis",
    # agent/broker (6)
    "commission_calculator", "seller_net_sheet", "buyer_cash_to_close",
    "listing_price_recommendation", "days_to_sell_estimate", "cma_report",
    # mcp protocol features (4)
    "generate_listing_description", "guided_buyer_intake", "bulk_area_analysis",
    "market_snapshot",
}


async def test_tool_count_and_names(server):
    tools = await server.list_tools()
    names = {t.name for t in tools}
    assert len(tools) >= 83
    missing = EXPECTED_TOOLS - names
    assert not missing, f"missing tools: {missing}"


async def test_resource_and_template_counts(server):
    static = await server.list_resources()
    templates = await server.list_resource_templates()
    assert len(static) == 5
    assert len(templates) == 5
    assert len(static) + len(templates) == 10


async def test_prompt_count(server):
    prompts = await server.list_prompts()
    assert len(prompts) == 11


async def test_read_only_tools_are_annotated(server):
    tools = {t.name: t for t in await server.list_tools()}
    t = tools["search_properties"]
    ann = getattr(t, "annotations", None)
    assert ann is not None
    ro = getattr(ann, "readOnlyHint", None)
    if ro is None and isinstance(ann, dict):
        ro = ann.get("readOnlyHint")
    assert ro is True


async def test_write_tools_marked_not_readonly(server):
    tools = {t.name: t for t in await server.list_tools()}
    t = tools["create_saved_search"]
    ann = getattr(t, "annotations", None)
    ro = getattr(ann, "readOnlyHint", None)
    if ro is None and isinstance(ann, dict):
        ro = ann.get("readOnlyHint")
    assert ro is False
