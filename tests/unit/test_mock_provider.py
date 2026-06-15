"""Async unit tests for the MockProvider data layer."""
import pytest

from providers.base import SearchCriteria
from providers.mock import MockProvider


def sale(**kw):
    kw.setdefault("status", "for_sale")
    kw.setdefault("limit", 100)
    return SearchCriteria(**kw)


@pytest.fixture
def prov():
    return MockProvider()


async def test_search_all_for_sale(prov):
    items, total = await prov.search_listings(sale())
    assert total == 8 and len(items) == 8
    assert all(l.status == "for_sale" for l in items)


async def test_search_location_filter(prov):
    items, total = await prov.search_listings(sale(location="Smyrna"))
    assert total == 3
    assert all(l.city == "Smyrna" for l in items)
    m, mt = await prov.search_listings(sale(location="Mableton"))
    assert mt == 2 and all(l.city == "Mableton" for l in m)


async def test_search_price_and_beds_filters(prov):
    items, _ = await prov.search_listings(sale(max_price=400000))
    assert all((l.price or 0) <= 400000 for l in items)
    b, _ = await prov.search_listings(sale(beds_min=4))
    assert all((l.beds or 0) >= 4 for l in b)


async def test_search_property_type_filter(prov):
    allitems, _ = await prov.search_listings(sale())
    ptype = allitems[0].property_type
    filtered, _ = await prov.search_listings(sale(property_types=[ptype]))
    assert len(filtered) >= 1
    assert all(l.property_type == ptype for l in filtered)


async def test_sort_price_ascending(prov):
    items, _ = await prov.search_listings(sale(sort="price_asc"))
    prices = [l.price for l in items]
    assert prices == sorted(prices)


async def test_pagination_offset(prov):
    page1, total = await prov.search_listings(sale(sort="price_asc", limit=3, offset=0))
    page2, _ = await prov.search_listings(sale(sort="price_asc", limit=3, offset=3))
    assert total == 8 and len(page1) == 3
    assert {l.id for l in page1}.isdisjoint({l.id for l in page2})


async def test_get_listing_found_and_missing(prov):
    assert (await prov.get_listing("GA1001")).id == "GA1001"
    assert await prov.get_listing("NOPE") is None


async def test_find_comps_sorted_desc_with_distance(prov):
    comps = await prov.find_comps("GA1001", limit=5)
    assert 1 <= len(comps) <= 5
    sims = [c.similarity for c in comps]
    assert sims == sorted(sims, reverse=True)
    assert all(0.0 <= c.similarity <= 1.0 for c in comps)
    assert all(c.listing.id != "GA1001" for c in comps)


async def test_estimate_value_and_rent(prov):
    v = await prov.estimate_value("1423 Spring Rd SE, Smyrna, GA 30080")
    assert v.kind == "sale" and v.low < v.value < v.high
    r = await prov.estimate_rent("anywhere")
    assert r.kind == "rent" and r.low < r.value < r.high


async def test_market_stats_known_and_fallback(prov):
    s = await prov.market_stats("30080")
    assert s is not None and "30080" in s.area
    # mock falls back rather than returning None
    assert await prov.market_stats("99999") is not None


async def test_price_history(prov):
    hist = await prov.price_history("GA1001")
    assert len(hist) >= 1
    assert hist[0].event == "listed"


async def test_areas(prov):
    areas = await prov.list_areas()
    assert len(areas) >= 4
    a = await prov.get_area("Smyrna")
    assert a and a.name == "Smyrna"
    assert await prov.get_area("Nowhereville") is None


async def test_search_rentals_only_rentals(prov):
    items, total = await prov.search_rentals(SearchCriteria(status="for_rent", limit=100))
    assert total == 2
    assert all(l.status == "for_rent" for l in items)
