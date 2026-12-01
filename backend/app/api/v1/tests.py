"""Automated test generation and isolated execution endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analysis import test_generator, test_runner
from app.api.deps import get_current_user, get_owned_repository, rate_limit_dependency
from app.database.session import get_db
from app.models.analysis import GeneratedTest
from app.models.user import User, UserSettings
from app.schemas.analysis import (
    GeneratedTestResponse,
    TestExecutionRequest,
    TestExecutionResponse,
    TestGenerationRequest,
)

router = APIRouter(prefix="/tests", tags=["Automated Testing"])


@router.post(
    "/generate",
    response_model=GeneratedTestResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("ai"))],
)
async def generate_tests(
    payload: TestGenerationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GeneratedTestResponse:
    repo = await get_owned_repository(payload.repository_id, current_user=current_user, db=db)
    cfg_res = await db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id))
    cfg = cfg_res.scalar_one_or_none()
    test_row = await test_generator.generate_tests_for_target(
        db,
        repo,
        current_user,
        target_file=payload.target_file,
        target_symbol=payload.target_symbol,
        preferred_provider=cfg.preferred_ai_provider if cfg else None,
    )
    res = await db.execute(
        select(GeneratedTest)
        .options(selectinload(GeneratedTest.executions))
        .where(GeneratedTest.id == test_row.id)
    )
    return GeneratedTestResponse.model_validate(res.scalar_one())


@router.post("/execute", response_model=TestExecutionResponse)
async def execute_tests(
    payload: TestExecutionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TestExecutionResponse:
    res = await db.execute(
        select(GeneratedTest).where(GeneratedTest.id == payload.generated_test_id)
    )
    gen_test = res.scalar_one_or_none()
    if not gen_test:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated test not found.")
    repo = await get_owned_repository(gen_test.repository_id, current_user=current_user, db=db)
    execution = await test_runner.execute_generated_test_isolated(db, gen_test, repo, current_user)
    return TestExecutionResponse.model_validate(execution)


@router.get("/repository/{repository_id}", response_model=list[GeneratedTestResponse])
async def list_tests_for_repository(
    repository_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GeneratedTestResponse]:
    repo = await get_owned_repository(repository_id, current_user=current_user, db=db)
    res = await db.execute(
        select(GeneratedTest)
        .options(selectinload(GeneratedTest.executions))
        .where(GeneratedTest.repository_id == repo.id)
        .order_by(GeneratedTest.created_at.desc())
    )
    return [GeneratedTestResponse.model_validate(t) for t in res.scalars().all()]


@router.get("/{test_id}", response_model=GeneratedTestResponse)
async def get_test(
    test_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GeneratedTestResponse:
    res = await db.execute(
        select(GeneratedTest)
        .options(selectinload(GeneratedTest.executions))
        .where(GeneratedTest.id == test_id)
    )
    gen_test = res.scalar_one_or_none()
    if not gen_test:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated test not found.")
    await get_owned_repository(gen_test.repository_id, current_user=current_user, db=db)
    return GeneratedTestResponse.model_validate(gen_test)
