"""GitHub account connection and OAuth endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.github import (
    GitHubConnectPATRequest,
    GitHubOAuthCallbackRequest,
    GitHubOAuthUrlResponse,
    GitHubRepoItem,
    GitHubStatusResponse,
)
from app.services import github_service

router = APIRouter(prefix="/github", tags=["GitHub"])


@router.get("/status", response_model=GitHubStatusResponse)
async def github_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GitHubStatusResponse:
    return await github_service.get_github_status(db, current_user)


@router.get("/oauth/url", response_model=GitHubOAuthUrlResponse)
async def github_oauth_url(
    current_user: User = Depends(get_current_user),
) -> GitHubOAuthUrlResponse:
    return github_service.build_oauth_url(current_user)


@router.post("/oauth/callback", response_model=GitHubStatusResponse)
async def github_oauth_callback(
    payload: GitHubOAuthCallbackRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GitHubStatusResponse:
    return await github_service.exchange_oauth_code(db, current_user, payload.code, payload.state)


@router.post("/connect", response_model=GitHubStatusResponse)
async def github_connect_pat(
    payload: GitHubConnectPATRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GitHubStatusResponse:
    return await github_service.connect_with_token(db, current_user, payload.access_token)


@router.get("/repositories", response_model=list[GitHubRepoItem])
async def list_github_repositories(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GitHubRepoItem]:
    return await github_service.list_authorized_repositories(db, current_user, page=page, per_page=per_page)


@router.delete("/disconnect")
async def disconnect_github(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await github_service.disconnect_github(db, current_user)
    return {"message": "GitHub account disconnected."}
