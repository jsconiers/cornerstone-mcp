"""Integration: area / neighborhood intelligence tools."""
import pytest

from tests.helpers import call_json


async def test_area_report(server):
    d = await call_json(server, "area_report", area="Smyrna", response_format="json")
    assert d["name"] == "Smyrna"


async def test_neighborhood_schools(server):
    d = await call_json(server, "neighborhood_schools", area="Smyrna")
    assert d["area"] == "Smyrna" and "school_rating" in d


async def test_neighborhood_amenities(server):
    d = await call_json(server, "neighborhood_amenities", area="Smyrna")
    assert "amenities" in d


async def test_area_demographics(server):
    d = await call_json(server, "area_demographics", area="Smyrna")
    assert "population" in d


async def test_walkability_transit(server):
    d = await call_json(server, "walkability_transit", area="Smyrna")
    assert "walk_score" in d and "transit_score" in d


async def test_compare_neighborhoods(server):
    d = await call_json(server, "compare_neighborhoods", areas="Smyrna, Mableton",
                        response_format="json")
    assert d["count"] == 2
