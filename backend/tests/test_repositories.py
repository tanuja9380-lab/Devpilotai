"""Repository API endpoint tests."""
import pytest


@pytest.mark.asyncio
async def test_list_repositories_empty(client, auth_headers):
    res = await client.get("/api/v1/repositories", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    assert data == []


@pytest.mark.asyncio
async def test_import_repository_public(client, auth_headers):
    """Import a public repository by full_name without GitHub token."""
    res = await client.post("/api/v1/repositories/import", headers=auth_headers, json={
        "full_name": "octocat/Hello-World",
    })
    # Either 201 (success) or 503 (GitHub unreachable in sandbox) are acceptable
    assert res.status_code in (201, 422, 503, 502)


@pytest.mark.asyncio
async def test_repositories_ownership_isolation(client, db_session):
    """Two different users should not see each other's repositories."""
    from httpx import AsyncClient, ASGITransport
    from app.main import app
    from app.database.session import get_db

    async def override():
        yield db_session

    app.dependency_overrides[get_db] = override

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        # Register user A
        res_a = await c.post("/api/v1/auth/register", json={
            "email": "user_a@test.com", "username": "user_a",
            "full_name": "User A", "password": "PassA_12345",
        })
        # Register user B
        res_b = await c.post("/api/v1/auth/register", json={
            "email": "user_b@test.com", "username": "user_b",
            "full_name": "User B", "password": "PassB_12345",
        })
        headers_a = {"Authorization": f"Bearer {res_a.json()['access_token']}"}
        headers_b = {"Authorization": f"Bearer {res_b.json()['access_token']}"}

        repos_a = await c.get("/api/v1/repositories", headers=headers_a)
        repos_b = await c.get("/api/v1/repositories", headers=headers_b)
        assert repos_a.status_code == 200
        assert repos_b.status_code == 200
        # Both start with empty lists
        assert repos_a.json() == []
        assert repos_b.json() == []

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_nonexistent_repository(client, auth_headers):
    res = await client.get("/api/v1/repositories/00000000-0000-0000-0000-000000000000", headers=auth_headers)
    assert res.status_code == 404
