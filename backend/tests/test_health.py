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


def test_render_database_url_normalization():
    from app.core.config import Settings

    assert Settings.normalize_database_url("postgres://u:p@h:5432/db") == "postgresql+asyncpg://u:p@h:5432/db"
    assert (
        Settings.normalize_database_url("postgresql://u:p@h:5432/db?sslmode=require")
        == "postgresql+asyncpg://u:p@h:5432/db?ssl=require"
    )


@pytest.mark.asyncio
async def test_spa_static_serving_fallback(tmp_path, monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app.main import create_app

    (tmp_path / "index.html").write_text("<html><body>DevPilot SPA</body></html>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    monkeypatch.setenv("STATIC_FRONTEND_DIR", str(tmp_path))

    spa_app = create_app()
    async with AsyncClient(transport=ASGITransport(app=spa_app), base_url="http://test") as c:
        root_res = await c.get("/")
        assert root_res.status_code == 200
        assert "DevPilot SPA" in root_res.text

        route_res = await c.get("/assistant")
        assert route_res.status_code == 200
        assert "DevPilot SPA" in route_res.text

        asset_res = await c.get("/assets/app.js")
        assert asset_res.status_code == 200
        assert "console.log" in asset_res.text

        missing_api = await c.get("/api/v1/does-not-exist")
        assert missing_api.status_code == 404
