"""Tool registration aggregator."""
from __future__ import annotations

from context import ServerContext


def register_all_tools(mcp, ctx: ServerContext) -> None:
    from tools.property_tools import register_property_tools
    from tools.valuation_tools import register_valuation_tools
    from tools.rental_tools import register_rental_tools
    from tools.market_tools import register_market_tools
    from tools.area_tools import register_area_tools
    from tools.geo_tools import register_geo_tools
    from tools.saved_search_tools import register_saved_search_tools
    from tools.system_tools import register_system_tools
    from tools.finance_tools import register_finance_tools
    from tools.map_tools import register_map_tools
    from tools.analytics_tools import register_analytics_tools
    from tools.place_tools import register_place_tools
    from tools.monitoring_tools import register_monitoring_tools
    from tools.landlord_tools import register_landlord_tools
    from tools.investor_tools import register_investor_tools
    from tools.developer_tools import register_developer_tools
    from tools.agent_tools import register_agent_tools
    from tools.mcp_features import register_mcp_feature_tools
    from tools.calculator_tools import register_calculator_tools
    from tools.external_tools import register_external_tools
    from tools.deal_tools import register_deal_tools
    from tools.marketing_tools import register_marketing_tools
    from tools.diagnostics_tools import register_diagnostics_tools
    from tools.acquisition_tools import register_acquisition_tools
    from tools.diligence_tools import register_diligence_tools
    from tools.finance_extra_tools import register_finance_extra_tools
    from tools.tax_extra_tools import register_tax_extra_tools
    from tools.transaction_tools import register_transaction_tools
    from tools.reference_tools import register_reference_tools
    from tools.hazard_tools import register_hazard_tools
    from tools.meta_tools import register_meta_tools

    register_property_tools(mcp, ctx)
    register_valuation_tools(mcp, ctx)
    register_rental_tools(mcp, ctx)
    register_market_tools(mcp, ctx)
    register_area_tools(mcp, ctx)
    register_geo_tools(mcp, ctx)
    register_saved_search_tools(mcp, ctx)
    register_system_tools(mcp, ctx)
    register_finance_tools(mcp, ctx)
    register_map_tools(mcp, ctx)
    register_analytics_tools(mcp, ctx)
    register_place_tools(mcp, ctx)
    register_monitoring_tools(mcp, ctx)
    register_landlord_tools(mcp, ctx)
    register_investor_tools(mcp, ctx)
    register_developer_tools(mcp, ctx)
    register_agent_tools(mcp, ctx)
    register_mcp_feature_tools(mcp, ctx)
    register_calculator_tools(mcp, ctx)
    register_external_tools(mcp, ctx)
    register_deal_tools(mcp, ctx)
    register_marketing_tools(mcp, ctx)
    register_diagnostics_tools(mcp, ctx)
    register_acquisition_tools(mcp, ctx)
    register_diligence_tools(mcp, ctx)
    register_finance_extra_tools(mcp, ctx)
    register_tax_extra_tools(mcp, ctx)
    register_transaction_tools(mcp, ctx)
    register_reference_tools(mcp, ctx)
    register_hazard_tools(mcp, ctx)
    register_meta_tools(mcp, ctx)
