"""Authentication endpoint tests."""
import pytest


@pytest.mark.asyncio
async def test_register_success(client):
    res = await client.post("/api/v1/auth/register", json={
        "email": "alice@example.com",
        "username": "alice",
        "full_name": "Alice Smith",
        "password": "SecurePass999!",
    })
    assert res.status_code == 201
    data = res.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["user"]["email"] == "alice@example.com"
    assert "password" not in data["user"]
    assert "password_hash" not in data["user"]


@pytest.mark.asyncio
async def test_register_duplicate_email(client, registered_user):
    res = await client.post("/api/v1/auth/register", json={
        "email": "testuser@example.com",
        "username": "other_user",
        "full_name": "Other",
        "password": "AnotherPass123!",
    })
    assert res.status_code == 409


@pytest.mark.asyncio
async def test_login_success(client, registered_user):
    res = await client.post("/api/v1/auth/login", json={
        "email_or_username": "testuser@example.com",
        "password": "TestPass123!",
    })
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_login_wrong_password(client, registered_user):
    res = await client.post("/api/v1/auth/login", json={
        "email_or_username": "testuser@example.com",
        "password": "WrongPassword",
    })
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_get_me_authenticated(client, auth_headers):
    res = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["email"] == "testuser@example.com"
    assert "password_hash" not in data


@pytest.mark.asyncio
async def test_get_me_unauthenticated(client):
    res = await client.get("/api/v1/auth/me")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client, registered_user):
    refresh = registered_user["refresh_token"]
    res = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data


@pytest.mark.asyncio
async def test_logout(client, auth_headers, registered_user):
    res = await client.post("/api/v1/auth/logout", headers=auth_headers, json={
        "refresh_token": registered_user["refresh_token"]
    })
    assert res.status_code in (200, 204)


@pytest.mark.asyncio
async def test_password_reset_request(client, registered_user):
    res = await client.post("/api/v1/auth/password-reset/request", json={
        "email": "testuser@example.com"
    })
    assert res.status_code == 200
    # Always returns success even if user not found (security)
    assert "message" in res.json()
