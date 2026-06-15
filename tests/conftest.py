"""Shared fixtures. All tests run fully offline against the mock provider."""
from __future__ import annotations

import pytest

from config import Config
from geo import Geocoder
from providers.mock import MockProvider
from main import build_server


@pytest.fixture
def config(tmp_path):
    return Config(provider="mock", geocoder="mock",
                  saved_search_path=str(tmp_path / "saved_searches.json"))


@pytest.fixture
def server(config):
    # Function-scoped: each test gets an isolated server + in-memory state.
    return build_server(config)


@pytest.fixture
def provider():
    return MockProvider()


@pytest.fixture
def geocoder():
    return Geocoder("mock")
