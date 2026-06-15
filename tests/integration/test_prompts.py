"""Integration: every prompt renders non-empty guidance text."""
import pytest

from tests.helpers import prompt_text

PROMPT_ARGS = {
    "property_analysis": {"property_id": "GA1001"},
    "property_comparison": {"property_ids": "GA1001, GA1002"},
    "listing_red_flags": {"property_id": "GA1001"},
    "market_report": {"area": "30080"},
    "comparative_market_analysis": {"address": "1423 Spring Rd SE, Smyrna, GA 30080"},
    "price_trend_analysis": {"areas": "30080"},
    "investment_roi_analysis": {"address": "1423 Spring Rd SE, Smyrna, GA 30080"},
    "rental_yield_analysis": {"address": "1423 Spring Rd SE"},
    "fix_and_flip_analysis": {"address": "1423 Spring Rd SE", "arv": "500000",
                              "rehab_budget": "50000"},
    "buyer_consultation": {"location": "Smyrna, GA", "max_price": "450000"},
    "commute_tradeoff_analysis": {"commute_to": "Cumberland, GA", "areas": "Smyrna, GA"},
}


@pytest.mark.parametrize("name,args", list(PROMPT_ARGS.items()))
async def test_prompt_renders(server, name, args):
    text = await prompt_text(server, name, **args)
    assert isinstance(text, str) and len(text) > 20


async def test_all_prompts_have_args_defined(server):
    prompts = await server.list_prompts()
    names = {p.name for p in prompts}
    assert names == set(PROMPT_ARGS), f"prompt coverage mismatch: {names ^ set(PROMPT_ARGS)}"
