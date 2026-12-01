"""AI code review and GitHub PR endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis import code_reviewer
from app.api.deps import get_current_user, get_owned_repository, rate_limit_dependency
from app.database.session import get_db
from app.models.analysis import CodeReview, PullRequest
from app.models.user import User, UserSettings
from app.schemas.analysis import CodeReviewRequest, CodeReviewResponse, PublishReviewRequest
from app.services import github_service

router = APIRouter(prefix="/reviews", tags=["Code Review"])


@router.get("/repository/{repository_id}/prs")
async def list_repository_prs(
    repository_id: str,
    state: str = Query(default="open"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    repo = await get_owned_repository(repository_id, current_user=current_user, db=db)
    token = await github_service.get_user_github_token(db, current_user)
    prs = await github_service.fetch_pull_requests(repo.full_name, token, state=state)

    out = []
    for pr in prs:
        pr_num = pr["number"]
        existing_res = await db.execute(
            select(PullRequest).where(
                PullRequest.repository_id == repo.id, PullRequest.pr_number == pr_num
            )
        )
        pr_row = existing_res.scalar_one_or_none()
        if not pr_row:
            pr_row = PullRequest(
                repository_id=repo.id,
                pr_number=pr_num,
                title=pr["title"][:500],
                state=pr["state"],
                author=(pr.get("user") or {}).get("login"),
                base_branch=(pr.get("base") or {}).get("ref", "main"),
                head_branch=(pr.get("head") or {}).get("ref", "head"),
                html_url=pr["html_url"],
            )
            db.add(pr_row)
        else:
            pr_row.state = pr["state"]
            pr_row.title = pr["title"][:500]
        out.append(
            {
                "number": pr_num,
                "title": pr["title"],
                "state": pr["state"],
                "author": (pr.get("user") or {}).get("login"),
                "base_branch": (pr.get("base") or {}).get("ref"),
                "head_branch": (pr.get("head") or {}).get("ref"),
                "html_url": pr["html_url"],
                "created_at": pr.get("created_at"),
            }
        )
    await db.commit()
    return out


@router.post(
    "",
    response_model=CodeReviewResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("ai"))],
)
async def create_review(
    payload: CodeReviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CodeReviewResponse:
    repo = await get_owned_repository(payload.repository_id, current_user=current_user, db=db)
    cfg_res = await db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id))
    cfg = cfg_res.scalar_one_or_none()
    review = await code_reviewer.create_code_review(
        db,
        repo,
        current_user,
        payload,
        preferred_provider=cfg.preferred_ai_provider if cfg else None,
    )
    return CodeReviewResponse.model_validate(review)


@router.get("", response_model=list[CodeReviewResponse])
async def list_reviews(
    repository_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CodeReviewResponse]:
    query = select(CodeReview).where(CodeReview.user_id == current_user.id)
    if repository_id:
        await get_owned_repository(repository_id, current_user=current_user, db=db)
        query = query.where(CodeReview.repository_id == repository_id)
    res = await db.execute(query.order_by(CodeReview.created_at.desc()))
    return [CodeReviewResponse.model_validate(r) for r in res.scalars().all()]


@router.get("/{review_id}", response_model=CodeReviewResponse)
async def get_review(
    review_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CodeReviewResponse:
    res = await db.execute(select(CodeReview).where(CodeReview.id == review_id))
    review = res.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Code review not found.")
    await get_owned_repository(review.repository_id, current_user=current_user, db=db)
    return CodeReviewResponse.model_validate(review)


@router.post("/{review_id}/publish", response_model=CodeReviewResponse)
async def publish_review(
    review_id: str,
    payload: PublishReviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CodeReviewResponse:
    res = await db.execute(select(CodeReview).where(CodeReview.id == review_id))
    review = res.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Code review not found.")
    repo = await get_owned_repository(review.repository_id, current_user=current_user, db=db)
    updated = await code_reviewer.publish_review_to_github(
        db, review, repo, current_user, approved=payload.approved, event=payload.event
    )
    return CodeReviewResponse.model_validate(updated)
