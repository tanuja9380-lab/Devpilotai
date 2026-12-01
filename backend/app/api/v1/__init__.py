"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.analysis import router as analysis_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.architecture import router as architecture_router
from app.api.v1.auth import router as auth_router
from app.api.v1.github import router as github_router
from app.api.v1.health import router as health_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.repositories import router as repositories_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.settings import router as settings_router
from app.api.v1.tests import router as tests_router

router = APIRouter()
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(settings_router)
router.include_router(github_router)
router.include_router(repositories_router)
router.include_router(intelligence_router)
router.include_router(analysis_router)
router.include_router(reviews_router)
router.include_router(tests_router)
router.include_router(architecture_router)
router.include_router(agents_router)
router.include_router(analytics_router)
