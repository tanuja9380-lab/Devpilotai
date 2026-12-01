"""Health check endpoint."""
from __future__ import annotations

import shutil
import subprocess

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.session import get_db

router = APIRouter(tags=["Health"])


def _check_docker_available() -> bool:
    settings = get_settings()
    if not settings.enable_isolated_test_execution:
        return False
    if not shutil.which("docker"):
        return False
    try:
        res = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    redis_ok = False
    try:
        import redis.asyncio as aioredis
        client = aioredis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5)
        redis_ok = bool(await client.ping())
        await client.aclose()
    except Exception:
        redis_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "connected" if db_ok else "unavailable",
        "redis": "connected" if redis_ok else "unavailable",
        "integrations": {
            "ai_provider": settings.ai_provider,
            "ai_configured": settings.is_ai_configured,
            "github_oauth_configured": settings.is_github_oauth_configured,
            "isolated_test_execution": _check_docker_available(),
        },
    }
