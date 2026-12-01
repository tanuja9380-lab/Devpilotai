"""Shared pytest fixtures for DevPilot AI backend tests."""
from __future__ import annotations

import os
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Set test env BEFORE importing app modules
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-32ch"
os.environ["ENVIRONMENT"] = "test"
os.environ["AI_PROVIDER"] = "gemini"
os.environ["GEMINI_API_KEY"] = ""

from app.database.base import Base
from app.database.session import get_db
from app.main import app

# A single shared in-memory engine for the whole session
_TEST_ENGINE = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
)
_TEST_SESSION_FACTORY = async_sessionmaker(
    _TEST_ENGINE, class_=AsyncSession, expire_on_commit=False
)


@pytest.fixture(scope="function")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture(scope="function", autouse=True)
async def _ensure_tables():
    """Ensure tables exist and reset rate limiter between tests."""
    import app.models  # noqa: F401
    from app.core.security import rate_limiter

    rate_limiter.reset()
    async with _TEST_ENGINE.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Truncate between tests for isolation
    async with _TEST_ENGINE.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


@pytest_asyncio.fixture()
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with _TEST_SESSION_FACTORY() as session:
        yield session


@pytest_asyncio.fixture()
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with DB dependency overridden to the test session."""
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture()
async def registered_user(client: AsyncClient) -> dict:
    res = await client.post("/api/v1/auth/register", json={
        "email": "testuser@example.com",
        "username": "testuser",
        "full_name": "Test User",
        "password": "TestPass123!",
    })
    assert res.status_code == 201, res.text
    return res.json()


@pytest_asyncio.fixture()
async def auth_headers(registered_user: dict) -> dict:
    return {"Authorization": f"Bearer {registered_user['access_token']}"}
