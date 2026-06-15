"""Tax-oriented calculators: forward property-tax estimate, a simplified
cost-segregation illustration, and a Schedule E organizer. Pure calculators;
the cost-seg and Schedule E tools are organizers/illustrations, not tax advice.
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def register_tax_extra_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="property_tax_estimate", annotations={"title": "Property Tax Estimate (forward)", **RO})
    async def property_tax_estimate(
        assessed_value: Annotated[int, Field(description="Assessed/taxable value before exemptions", gt=0)],
        millage_rate: Annotated[Optional[float], Field(description="Millage in mills (1 mill = $1 per $1,000); provide this OR effective_tax_rate_pct")] = None,
        effective_tax_rate_pct: Annotated[Optional[float], Field(description="Effective tax rate as % of assessed value; provide this OR millage_rate")] = None,
        homestead_exemption: Annotated[int, Field(description="Homestead/other exemption subtracted from assessed value", ge=0)] = 0,
        market_value: Annotated[Optional[int], Field(description="Market value, to also report the effective rate on market value")] = None,
    ) -> str:
        """Forward property-tax estimate from assessed value and a millage or effective rate.

        Subtracts the homestead exemption, then applies millage (mills/1000) or an effective rate.
        For historical actuals use property_tax_history. Many states reassess to market at sale and
        cap annual increases - confirm with the county assessor.
        """
        try:
            if millage_rate is None and effective_tax_rate_pct is None:
                return json.dumps({"error": "Provide millage_rate (mills) or effective_tax_rate_pct."}, indent=2)
            taxable = max(assessed_value - homestead_exemption, 0)
            if millage_rate is not None:
                annual = taxable * millage_rate / 1000; basis = "millage"
            else:
                annual = taxable * effective_tax_rate_pct / 100; basis = "effective_rate"
            out = {"assessed_value": assessed_value, "homestead_exemption": homestead_exemption,
                   "taxable_value": taxable, "basis": basis, "millage_rate": millage_rate,
                   "effective_tax_rate_pct": effective_tax_rate_pct,
                   "estimated_annual_tax": round(annual, 2), "estimated_monthly_tax": round(annual / 12, 2)}
            if market_value:
                out["effective_rate_on_market_value_pct"] = round(annual / market_value * 100, 3)
            out["note"] = "Forward estimate. Reassessment-on-sale and annual caps vary by state; verify with the county assessor and cross-check property_tax_history."
            return json.dumps(out, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="cost_segregation_estimate", annotations={"title": "Cost Segregation Estimate (illustrative)", **RO})
    async def cost_segregation_estimate(
        building_basis: Annotated[int, Field(description="Depreciable basis of improvements (EXCLUDES land)", gt=0)],
        property_class: Annotated[Literal["residential", "commercial"], Field(description="residential = 27.5yr, commercial = 39yr straight line")] = "residential",
        reclass_5yr_pct: Annotated[float, Field(description="% of basis reclassified to 5-year property (personal property)", ge=0, le=80)] = 20.0,
        reclass_15yr_pct: Annotated[float, Field(description="% of basis reclassified to 15-year property (land improvements)", ge=0, le=80)] = 10.0,
        bonus_depreciation_pct: Annotated[float, Field(description="Current bonus depreciation % applied to <20yr property (CONFIRM current law)", ge=0, le=100)] = 0.0,
        marginal_tax_rate_pct: Annotated[float, Field(description="Your marginal tax rate, for the tax-shield value", ge=0, le=50)] = 32.0,
    ) -> str:
        """Illustrative cost-segregation estimate: reclassified amounts and a first-year tax shield.

        Reclassifies part of the basis into 5- and 15-year buckets that can take bonus depreciation,
        and compares the rough first-year deduction to straight-line. SIMPLIFIED ESTIMATE - engage a
        cost-segregation professional and confirm the current bonus depreciation percentage.
        """
        try:
            if reclass_5yr_pct + reclass_15yr_pct > 100:
                return json.dumps({"error": "reclass_5yr_pct + reclass_15yr_pct cannot exceed 100."}, indent=2)
            life = 27.5 if property_class == "residential" else 39.0
            amt_5 = building_basis * reclass_5yr_pct / 100
            amt_15 = building_basis * reclass_15yr_pct / 100
            short_life = amt_5 + amt_15
            remaining = building_basis - short_life
            sl_year1 = building_basis / life
            bonus_year1 = short_life * bonus_depreciation_pct / 100
            short_life_sl = (amt_5 * (1 - bonus_depreciation_pct / 100) / 5) + (amt_15 * (1 - bonus_depreciation_pct / 100) / 15)
            seg_year1 = bonus_year1 + short_life_sl + (remaining / life)
            additional = seg_year1 - sl_year1
            return json.dumps({
                "building_basis": building_basis, "property_class": property_class, "straight_line_life_years": life,
                "reclassified": {"five_year": round(amt_5, 2), "fifteen_year": round(amt_15, 2),
                                 "structural_remainder": round(remaining, 2)},
                "bonus_depreciation_pct": bonus_depreciation_pct,
                "year1_depreciation_straight_line": round(sl_year1, 2),
                "year1_depreciation_with_cost_seg": round(seg_year1, 2),
                "additional_year1_deduction": round(additional, 2),
                "estimated_year1_tax_shield": round(additional * marginal_tax_rate_pct / 100, 2),
                "disclaimer": "ILLUSTRATIVE ONLY. A real study allocates components by engineering review; bonus depreciation is phasing down under current law (confirm the year's %). Consult a cost-seg specialist and your CPA. Depreciation is recaptured at sale.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="schedule_e_summary", annotations={"title": "Schedule E Summary", **RO})
    async def schedule_e_summary(
        rents_received: Annotated[float, Field(description="Line 3: total rents received", ge=0)],
        advertising: Annotated[float, Field(description="Line 5", ge=0)] = 0.0,
        auto_travel: Annotated[float, Field(description="Line 6", ge=0)] = 0.0,
        cleaning_maintenance: Annotated[float, Field(description="Line 7", ge=0)] = 0.0,
        commissions: Annotated[float, Field(description="Line 8", ge=0)] = 0.0,
        insurance: Annotated[float, Field(description="Line 9", ge=0)] = 0.0,
        legal_professional: Annotated[float, Field(description="Line 10", ge=0)] = 0.0,
        management_fees: Annotated[float, Field(description="Line 11", ge=0)] = 0.0,
        mortgage_interest: Annotated[float, Field(description="Line 12", ge=0)] = 0.0,
        other_interest: Annotated[float, Field(description="Line 13", ge=0)] = 0.0,
        repairs: Annotated[float, Field(description="Line 14", ge=0)] = 0.0,
        supplies: Annotated[float, Field(description="Line 15", ge=0)] = 0.0,
        taxes: Annotated[float, Field(description="Line 16", ge=0)] = 0.0,
        utilities: Annotated[float, Field(description="Line 17", ge=0)] = 0.0,
        depreciation: Annotated[float, Field(description="Line 18", ge=0)] = 0.0,
        other_expenses: Annotated[float, Field(description="Line 19", ge=0)] = 0.0,
    ) -> str:
        """Organize rental income and expenses into IRS Schedule E (Form 1040) lines.

        Totals the expense lines and computes net income or loss. Organizer only - not tax advice;
        passive-activity loss limits, QBI, and at-risk rules are not applied.
        """
        try:
            lines = {"5_advertising": advertising, "6_auto_travel": auto_travel,
                     "7_cleaning_maintenance": cleaning_maintenance, "8_commissions": commissions,
                     "9_insurance": insurance, "10_legal_professional": legal_professional,
                     "11_management_fees": management_fees, "12_mortgage_interest": mortgage_interest,
                     "13_other_interest": other_interest, "14_repairs": repairs, "15_supplies": supplies,
                     "16_taxes": taxes, "17_utilities": utilities, "18_depreciation": depreciation,
                     "19_other": other_expenses}
            total_exp = round(sum(lines.values()), 2)
            net = round(rents_received - total_exp, 2)
            return json.dumps({
                "line_3_rents_received": round(rents_received, 2),
                "expense_lines": {k: round(v, 2) for k, v in lines.items()},
                "line_20_total_expenses": total_exp, "line_21_net_income_or_loss": net,
                "result": "income" if net >= 0 else "loss",
                "note": "Organizes figures into Schedule E lines for your preparer. Not tax advice; passive-loss limits, QBI deduction, and at-risk rules are not applied.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)
