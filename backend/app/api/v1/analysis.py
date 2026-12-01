"""Bug and security analysis endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.bug_detector import run_bug_and_security_analysis
from app.api.deps import get_current_user, get_owned_repository, rate_limit_dependency
from app.database.session import get_db
from app.models.analysis import DetectedIssue, RepositoryAnalysis
from app.models.user import User, UserSettings
from app.schemas.analysis import (
    BugAnalysisRequest,
    BugAnalysisResponse,
    DetectedIssueResponse,
    IssueStatusUpdate,
)

router = APIRouter(prefix="/analysis", tags=["Bug & Security Analysis"])


@router.post(
    "/bugs",
    response_model=BugAnalysisResponse,
    dependencies=[Depends(rate_limit_dependency("ai"))],
)
async def trigger_bug_analysis(
    payload: BugAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BugAnalysisResponse:
    repo = await get_owned_repository(payload.repository_id, current_user=current_user, db=db)
    cfg_res = await db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id))
    cfg = cfg_res.scalar_one_or_none()
    try:
        analysis = await run_bug_and_security_analysis(
            db,
            repo,
            current_user,
            include_ai=payload.include_ai,
            max_ai_files=payload.max_ai_files,
            preferred_provider=cfg.preferred_ai_provider if cfg else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return BugAnalysisResponse.model_validate(analysis)


@router.get("/bugs/repository/{repository_id}", response_model=list[BugAnalysisResponse])
async def list_repository_analyses(
    repository_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BugAnalysisResponse]:
    repo = await get_owned_repository(repository_id, current_user=current_user, db=db)
    res = await db.execute(
        select(RepositoryAnalysis)
        .where(
            RepositoryAnalysis.repository_id == repo.id,
            RepositoryAnalysis.analysis_type == "bug_security",
        )
        .order_by(RepositoryAnalysis.created_at.desc())
    )
    return [BugAnalysisResponse.model_validate(a) for a in res.scalars().all()]


@router.get("/bugs/{analysis_id}", response_model=BugAnalysisResponse)
async def get_bug_analysis(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BugAnalysisResponse:
    res = await db.execute(select(RepositoryAnalysis).where(RepositoryAnalysis.id == analysis_id))
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found.")
    await get_owned_repository(analysis.repository_id, current_user=current_user, db=db)
    return BugAnalysisResponse.model_validate(analysis)


@router.get("/bugs/{analysis_id}/issues", response_model=list[DetectedIssueResponse])
async def get_analysis_issues(
    analysis_id: str,
    severity: str | None = Query(default=None),
    detection_method: str | None = Query(default=None),
    category: str | None = Query(default=None),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DetectedIssueResponse]:
    res = await db.execute(select(RepositoryAnalysis).where(RepositoryAnalysis.id == analysis_id))
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found.")
    await get_owned_repository(analysis.repository_id, current_user=current_user, db=db)

    query = select(DetectedIssue).where(DetectedIssue.analysis_id == analysis_id)
    if severity:
        query = query.where(DetectedIssue.severity == severity.lower())
    if detection_method:
        query = query.where(DetectedIssue.detection_method.ilike(f"%{detection_method}%"))
    if category:
        query = query.where(DetectedIssue.category == category.lower())
    if search:
        query = query.where(
            or_(
                DetectedIssue.title.ilike(f"%{search}%"),
                DetectedIssue.description.ilike(f"%{search}%"),
                DetectedIssue.file_path.ilike(f"%{search}%"),
            )
        )
    issues_res = await db.execute(query.order_by(DetectedIssue.created_at.asc()))
    return [DetectedIssueResponse.model_validate(i) for i in issues_res.scalars().all()]


@router.patch("/issues/{issue_id}", response_model=DetectedIssueResponse)
async def update_issue_status(
    issue_id: str,
    payload: IssueStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DetectedIssueResponse:
    res = await db.execute(select(DetectedIssue).where(DetectedIssue.id == issue_id))
    issue = res.scalar_one_or_none()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found.")
    await get_owned_repository(issue.repository_id, current_user=current_user, db=db)
    issue.status = payload.status
    await db.commit()
    await db.refresh(issue)
    return DetectedIssueResponse.model_validate(issue)
