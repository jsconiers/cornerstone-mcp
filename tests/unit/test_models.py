"""Unit tests for domain models and their to_dict serialization."""
from models import Listing, Valuation, PriceHistoryEvent, MarketStats, Area, Comp


def _sale(**kw):
    base = dict(id="X1", source="mock", status="for_sale", line="1 Main St",
                city="Smyrna", state="GA", zip="30080", property_type="single_family",
                list_price=400000, beds=4, baths=3, sqft=2000, lat=33.88, lng=-84.51)
    base.update(kw)
    return Listing(**base)


def test_address_property():
    assert _sale().address == "1 Main St, Smyrna, GA 30080"


def test_sale_price_is_list_price():
    assert _sale(list_price=425000).price == 425000


def test_rent_price_uses_rent_field():
    r = _sale(status="for_rent", list_price=None, rent=2400)
    assert r.price == 2400


def test_price_per_sqft():
    assert _sale(list_price=400000, sqft=2000).price_per_sqft == 200.0
    assert _sale(sqft=None).price_per_sqft is None


def test_listing_to_dict_has_computed_fields():
    d = _sale().to_dict()
    assert d["address"] == "1 Main St, Smyrna, GA 30080"
    assert d["price"] == 400000
    assert d["price_per_sqft"] == 200.0


def test_comp_to_dict_includes_similarity_and_distance():
    c = Comp(listing=_sale(), similarity=0.9123, distance_mi=1.4)
    d = c.to_dict()
    assert d["similarity"] == 0.912  # rounded to 3
    assert d["distance_mi"] == 1.4
    assert d["address"].startswith("1 Main St")


def test_valuation_to_dict():
    v = Valuation(address="a", kind="sale", value=400000, low=380000, high=420000,
                  confidence=0.8, as_of="now", source="mock")
    d = v.to_dict()
    assert d["kind"] == "sale" and d["value"] == 400000 and d["confidence"] == 0.8


def test_marketstats_and_area_to_dict_roundtrip_keys():
    ms = MarketStats(area="30080", median_sale_price=418000, months_supply=3.1)
    assert ms.to_dict()["median_sale_price"] == 418000
    a = Area(name="Smyrna", city="Smyrna", state="GA", zips=["30080"], school_rating=7.5)
    ad = a.to_dict()
    assert ad["zips"] == ["30080"] and ad["school_rating"] == 7.5


def test_price_history_event_to_dict():
    e = PriceHistoryEvent("2025-01-01", "listed", 410000)
    assert e.to_dict() == {"date": "2025-01-01", "event": "listed", "price": 410000}
