"""Developer tools: residual land value, construction pro forma, buildable-units
density math, and subdivision feasibility.
"""
from __future__ import annotations

import json
from typing import Annotated, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def register_developer_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="land_residual_value", annotations={"title": "Residual Land Value", **RO})
    async def land_residual_value(
        gross_development_value: Annotated[int, Field(description="GDV: total value of the finished project USD", ge=1)],
        construction_cost: Annotated[int, Field(description="Total hard construction cost USD", ge=0)],
        soft_cost_pct: Annotated[float, Field(description="Soft costs as % of construction (design, permits, fees)", ge=0, le=60)] = 20.0,
        developer_profit_pct: Annotated[float, Field(description="Required profit as % of GDV", ge=0, le=50)] = 20.0,
        selling_cost_pct: Annotated[float, Field(description="Sales/marketing as % of GDV", ge=0, le=15)] = 5.0,
    ) -> str:
        """Residual land value: what you can pay for land after costs and required profit.

        Residual = GDV - construction - soft costs - selling costs - profit. Use to
        back into a land offer. Returns JSON with the residual and the cost stack.
        """
        try:
            soft = construction_cost * soft_cost_pct / 100
            profit = gross_development_value * developer_profit_pct / 100
            selling = gross_development_value * selling_cost_pct / 100
            residual = gross_development_value - construction_cost - soft - selling - profit
            return json.dumps({
                "gross_development_value": gross_development_value,
                "construction_cost": construction_cost,
                "soft_costs": round(soft), "selling_costs": round(selling),
                "required_profit": round(profit),
                "residual_land_value": round(residual),
                "note": "Max supportable land cost. Negative => project infeasible at these inputs.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="construction_pro_forma", annotations={"title": "Construction Pro Forma", **RO})
    async def construction_pro_forma(
        land_cost: Annotated[int, Field(description="Land acquisition cost USD", ge=0)],
        building_sqft: Annotated[int, Field(description="Gross buildable square feet", ge=1)],
        hard_cost_per_sqft: Annotated[float, Field(description="Hard construction cost $/sqft", ge=1)],
        gross_development_value: Annotated[int, Field(description="Expected sale value of the finished project USD", ge=1)],
        soft_cost_pct: Annotated[float, Field(ge=0, le=60)] = 20.0,
        contingency_pct: Annotated[float, Field(ge=0, le=30)] = 10.0,
        selling_cost_pct: Annotated[float, Field(ge=0, le=15)] = 5.0,
    ) -> str:
        """Build a development pro forma: total cost, profit, and margin on GDV.

        Sums land, hard costs (sqft x $/sqft), soft costs, contingency, and selling
        costs, then compares to GDV for profit and margin. Returns JSON.
        """
        try:
            hard = building_sqft * hard_cost_per_sqft
            soft = hard * soft_cost_pct / 100
            contingency = hard * contingency_pct / 100
            selling = gross_development_value * selling_cost_pct / 100
            total_cost = land_cost + hard + soft + contingency + selling
            profit = gross_development_value - total_cost
            return json.dumps({
                "land_cost": land_cost, "hard_cost": round(hard), "soft_cost": round(soft),
                "contingency": round(contingency), "selling_cost": round(selling),
                "total_cost": round(total_cost),
                "gross_development_value": gross_development_value,
                "profit": round(profit),
                "margin_on_gdv_pct": round(profit / gross_development_value * 100, 2),
                "cost_per_sqft": round(total_cost / building_sqft, 2),
                "verdict": "feasible" if profit > 0 else "infeasible",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="buildable_units", annotations={"title": "Buildable Units", **RO})
    async def buildable_units(
        lot_sqft: Annotated[int, Field(description="Lot area in square feet", ge=1)],
        units_per_acre: Annotated[Optional[float], Field(description="Allowed density (units/acre); or use min_lot_sqft_per_unit", ge=0)] = None,
        min_lot_sqft_per_unit: Annotated[Optional[int], Field(description="Minimum lot area per unit (sqft)", ge=1)] = None,
        max_floor_area_ratio: Annotated[Optional[float], Field(description="FAR cap; optional buildable-area check", ge=0)] = None,
        avg_unit_sqft: Annotated[Optional[int], Field(description="Avg unit size for the FAR check", ge=1)] = None,
        coverage_loss_pct: Annotated[float, Field(description="Reduction for roads/setbacks/open space %", ge=0, le=80)] = 20.0,
    ) -> str:
        """Estimate the buildable unit count for a lot from zoning density (and optional FAR).

        Uses units/acre or a minimum-lot-per-unit, net of a coverage-loss factor for
        roads/setbacks. If FAR + avg unit size are given, also reports the FAR-implied
        cap and takes the binding (smaller) number. Returns JSON. Verify against the
        actual zoning code.
        """
        try:
            usable = lot_sqft * (1 - coverage_loss_pct / 100)
            by_density = None
            if units_per_acre:
                by_density = usable / 43560 * units_per_acre
            elif min_lot_sqft_per_unit:
                by_density = usable / min_lot_sqft_per_unit
            far_units = None
            if max_floor_area_ratio and avg_unit_sqft:
                far_units = (lot_sqft * max_floor_area_ratio) / avg_unit_sqft
            candidates = [x for x in (by_density, far_units) if x is not None]
            if not candidates:
                return "Error: Provide units_per_acre or min_lot_sqft_per_unit (or FAR + avg_unit_sqft)."
            binding = min(candidates)
            return json.dumps({
                "lot_sqft": lot_sqft, "usable_sqft": round(usable),
                "by_density_units": round(by_density, 1) if by_density else None,
                "by_far_units": round(far_units, 1) if far_units else None,
                "max_units": int(binding),
                "binding_constraint": ("FAR" if far_units is not None and binding == far_units
                                       else "density"),
                "note": "Estimate; confirm setbacks, parking, and overlays in the zoning code.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="subdivision_analysis", annotations={"title": "Subdivision Analysis", **RO})
    async def subdivision_analysis(
        land_cost: Annotated[int, Field(description="Raw land cost USD", ge=0)],
        num_lots: Annotated[int, Field(description="Number of finished lots", ge=1, le=2000)],
        price_per_lot: Annotated[int, Field(description="Sale price per finished lot USD", ge=1)],
        development_cost_per_lot: Annotated[int, Field(description="Site work/utilities cost per lot USD", ge=0)],
        soft_cost_pct: Annotated[float, Field(ge=0, le=60)] = 15.0,
        selling_cost_pct: Annotated[float, Field(ge=0, le=15)] = 6.0,
    ) -> str:
        """Subdivision feasibility: revenue, total cost, profit, margin, and profit-per-lot.

        Revenue = lots x price/lot; cost = land + (dev/lot x lots) + soft + selling.
        Returns JSON with the full stack and per-lot economics.
        """
        try:
            revenue = num_lots * price_per_lot
            dev = num_lots * development_cost_per_lot
            soft = dev * soft_cost_pct / 100
            selling = revenue * selling_cost_pct / 100
            total_cost = land_cost + dev + soft + selling
            profit = revenue - total_cost
            return json.dumps({
                "num_lots": num_lots, "gross_revenue": revenue,
                "land_cost": land_cost, "development_cost": dev,
                "soft_cost": round(soft), "selling_cost": round(selling),
                "total_cost": round(total_cost), "profit": round(profit),
                "margin_pct": round(profit / revenue * 100, 2),
                "profit_per_lot": round(profit / num_lots),
                "break_even_price_per_lot": round(total_cost / num_lots),
                "verdict": "feasible" if profit > 0 else "infeasible",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
