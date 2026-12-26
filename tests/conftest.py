"""Shared pytest fixtures for TalentOps AI."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.approvals import ApprovalStore
from backend.config import Settings, get_settings
from backend.data.store import LocalDemoStore
from backend.main import create_app
from backend.security import rate_limiter


@pytest.fixture(autouse=True)
def _reset_caches() -> None:
    get_settings.cache_clear()
    rate_limiter.reset()
    yield
    get_settings.cache_clear()
    rate_limiter.reset()


@pytest.fixture()
def demo_store() -> LocalDemoStore:
    return LocalDemoStore()


@pytest.fixture()
def approval_store() -> ApprovalStore:
    return ApprovalStore()


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(app_env="test", groq_api_key="", api_auth_key="")


@pytest.fixture()
def client(test_settings: Settings, demo_store: LocalDemoStore) -> TestClient:
    app = create_app(settings=test_settings, store=demo_store)
    return TestClient(app)
