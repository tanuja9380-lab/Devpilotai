"""Software architecture analysis and Mermaid diagram endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.architecture_analyzer import analyze_repository_architecture
from app.api.deps import get_current_user, get_owned_repository
from app.database.session import get_db
from app.models.repository import Repository
from app.models.user import User, UserSettings
from app.schemas.analysis import ArchitectureAnalysisRequest

router = APIRouter(prefix="/architecture", tags=["Architecture"])


@router.post("/analyse")
async def analyse_architecture(
    payload: ArchitectureAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = await get_owned_repository(payload.repository_id, current_user=current_user, db=db)
    cfg_res = await db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id))
    cfg = cfg_res.scalar_one_or_none()
    return await analyze_repository_architecture(
        db,
        repo,
        include_ai_summary=payload.include_ai_summary,
        preferred_provider=cfg.preferred_ai_provider if cfg else None,
    )


@router.get("/{repository_id}")
async def get_architecture(
    repo: Repository = Depends(get_owned_repository),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if repo.architecture_cache:
        return repo.architecture_cache
    return await analyze_repository_architecture(db, repo, include_ai_summary=False)
