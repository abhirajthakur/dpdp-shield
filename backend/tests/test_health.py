"""Tests for the health endpoint and settings loading."""

from fastapi.testclient import TestClient

from dpdp_shield.api.app import create_app
from dpdp_shield.core.config import settings


def test_health_returns_ok():
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_loaded_from_env():
    assert settings.app_name == "dpdp-shield"
    assert settings.environment == "development"
