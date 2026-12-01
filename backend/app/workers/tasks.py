"""Celery background tasks bridging sync worker threads to async domain services."""

import asyncio
from sqlalchemy import select

from app.analysis.bug_detector import run_bug_and_security_analysis
from app.database.session import get_session_factory
from app.intelligence.indexer import index_repository
from app.models.repository import Repository
from app.models.user import User
from app.workers.celery_app import celery_app


@celery_app.task(name="devpilot.index_repository", bind=True, max_retries=2)
def index_repository_task(self, repository_id: str, user_id: str, force_reindex: bool = False) -> dict:
    async def _run() -> dict:
        factory = get_session_factory()
        async with factory() as db:
            repo = (await db.execute(select(Repository).where(Repository.id == repository_id))).scalar_one()
            user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
            analysis = await index_repository(db, repo, user, force_reindex=force_reindex)
            return {"analysis_id": analysis.id, "status": analysis.status}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10)


@celery_app.task(name="devpilot.bug_analysis", bind=True, max_retries=2)
def bug_analysis_task(self, repository_id: str, user_id: str, include_ai: bool = True) -> dict:
    async def _run() -> dict:
        factory = get_session_factory()
        async with factory() as db:
            repo = (await db.execute(select(Repository).where(Repository.id == repository_id))).scalar_one()
            user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
            analysis = await run_bug_and_security_analysis(db, repo, user, include_ai=include_ai)
            return {"analysis_id": analysis.id, "status": analysis.status}

    try:
        return asyncio.run(_run())
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10)
