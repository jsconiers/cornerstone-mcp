"""Transaction tools: compare competing buyer offers and build a closing timeline."""
from __future__ import annotations

import json
from typing import Annotated, Optional

from pydantic import Field

from context import ServerContext
from utils import handle_provider_error

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def register_transaction_tools(mcp, ctx: ServerContext) -> None:

    @mcp.tool(name="compare_offers", annotations={"title": "Compare Offers", **RO})
    async def compare_offers(
        offers: Annotated[list, Field(description="List of offer objects. Each: {label, price, financing_type (cash|conventional|fha|va), contingencies (count or list), close_days, concessions (seller credits $)}")],
        loan_payoff: Annotated[int, Field(description="Seller mortgage payoff", ge=0)] = 0,
        commission_pct: Annotated[float, Field(description="Total commission % of price", ge=0, le=10)] = 6.0,
        other_closing_pct: Annotated[float, Field(description="Other seller closing costs as % of price", ge=0, le=5)] = 1.0,
    ) -> str:
        """Rank multiple buyer offers by net-to-seller and terms strength.

        For each offer computes net proceeds (price - concessions - commission - closing - payoff) and
        a terms-strength score (financing certainty, fewer contingencies, faster close), then ranks
        them and flags the highest-net and strongest-terms offers.
        """
        try:
            if not offers:
                return json.dumps({"error": "Provide a non-empty offers list."}, indent=2)
            strength_base = {"cash": 100, "conventional": 80, "va": 72, "fha": 65}
            rows = []
            for o in offers:
                price = float(o.get("price", 0) or 0)
                concessions = float(o.get("concessions", 0) or 0)
                ft = str(o.get("financing_type", "conventional")).lower()
                cont = o.get("contingencies", 0)
                cont_n = len(cont) if isinstance(cont, list) else int(cont or 0)
                close_days = int(o.get("close_days", 30) or 30)
                net = price - concessions - price * commission_pct / 100 - price * other_closing_pct / 100 - loan_payoff
                score = strength_base.get(ft, 70) - cont_n * 5 - max(close_days - 30, 0) * 0.3
                rows.append({"label": o.get("label", "offer"), "price": round(price, 2), "financing_type": ft,
                             "contingency_count": cont_n, "close_days": close_days,
                             "concessions": round(concessions, 2), "net_to_seller": round(net, 2),
                             "terms_strength_score": round(score, 1)})
            by_net = sorted(rows, key=lambda r: r["net_to_seller"], reverse=True)
            for i, r in enumerate(by_net, start=1):
                r["rank_by_net"] = i
            return json.dumps({
                "offers": by_net, "commission_pct": commission_pct, "loan_payoff": loan_payoff,
                "highest_net_offer": by_net[0]["label"],
                "strongest_terms_offer": max(rows, key=lambda r: r["terms_strength_score"])["label"],
                "note": "Net-to-seller is the primary ranking; terms strength weights financing certainty, contingencies, and close speed. Appraisal gaps, pre-approval quality, and buyer motivation also matter - judgment required.",
            }, indent=2)
        except Exception as e:
            return handle_provider_error(e)

    @mcp.tool(name="transaction_timeline", annotations={"title": "Transaction Timeline", **RO})
    async def transaction_timeline(
        contract_date: Annotated[str, Field(description="Binding contract date, YYYY-MM-DD", min_length=8)],
        inspection_days: Annotated[int, Field(description="Days for inspection contingency", ge=0)] = 10,
        appraisal_days: Annotated[int, Field(description="Days for appraisal", ge=0)] = 21,
        financing_days: Annotated[int, Field(description="Days for the financing/loan contingency", ge=0)] = 21,
        title_days: Annotated[int, Field(description="Days for title review", ge=0)] = 14,
        closing_days: Annotated[int, Field(description="Days from contract to closing", ge=1)] = 35,
        is_1031: Annotated[bool, Field(description="Add 1031 exchange 45/180-day deadlines")] = False,
        relinquished_sale_date: Annotated[Optional[str], Field(description="For 1031: date the relinquished property sold (defaults to contract_date)")] = None,
    ) -> str:
        """Generate a closing timeline from the contract date, with optional 1031 deadlines.

        Returns milestone dates (inspection, appraisal, financing, title, closing). For a 1031, adds
        the strict 45-day identification and 180-day exchange deadlines from the sale date.
        """
        try:
            from datetime import date, timedelta
            try:
                cd = date.fromisoformat(contract_date)
            except ValueError:
                return json.dumps({"error": "contract_date must be YYYY-MM-DD."}, indent=2)
            def mk(label, days):
                return {"milestone": label, "date": (cd + timedelta(days=days)).isoformat(), "days_from_contract": days}
            milestones = [
                {"milestone": "Contract / binding agreement", "date": cd.isoformat(), "days_from_contract": 0},
                mk("Inspection contingency ends", inspection_days),
                mk("Appraisal completed", appraisal_days),
                mk("Financing / loan contingency ends", financing_days),
                mk("Title review complete", title_days),
                mk("Closing", closing_days),
            ]
            out = {"contract_date": cd.isoformat(),
                   "milestones": sorted(milestones, key=lambda m: m["days_from_contract"])}
            if is_1031:
                try:
                    sd = date.fromisoformat(relinquished_sale_date) if relinquished_sale_date else cd
                except ValueError:
                    return json.dumps({"error": "relinquished_sale_date must be YYYY-MM-DD."}, indent=2)
                out["exchange_1031"] = {
                    "relinquished_sale_date": sd.isoformat(),
                    "identification_deadline_45_day": (sd + timedelta(days=45)).isoformat(),
                    "exchange_deadline_180_day": (sd + timedelta(days=180)).isoformat(),
                    "note": "1031 deadlines are strict calendar days (no weekend/holiday extensions) and run from the sale of the relinquished property. Use a Qualified Intermediary.",
                }
            out["note"] = "Typical timelines; your actual deadlines are governed by the contract and local norms. Confirm each date with your agent, lender, and closing attorney/title company."
            return json.dumps(out, indent=2)
        except Exception as e:
            return handle_provider_error(e)
