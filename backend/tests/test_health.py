"""Tests for the health check endpoint."""
import pytest


@pytest.mark.asyncio
async def test_health_ok(client):
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    assert data["database"] == "connected"
    assert "service" in data
    assert "version" in data
    assert "integrations" in data


@pytest.mark.asyncio
async def test_health_integrations_keys(client):
    res = await client.get("/api/v1/health")
    integrations = res.json()["integrations"]
    assert "ai_provider" in integrations
    assert "ai_configured" in integrations
    assert "github_oauth_configured" in integrations
