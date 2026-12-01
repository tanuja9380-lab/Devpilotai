"""Multi-agent orchestration endpoints."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import run_orchestrated_workflow
from app.api.deps import get_current_user, get_owned_repository, rate_limit_dependency
from app.database.session import get_db
from app.models.agents import AgentExecution
from app.models.user import User, UserSettings

router = APIRouter(prefix="/agents", tags=["Multi-Agent Orchestrator"])


class AgentRunRequest(BaseModel):
    repository_id: str
    workflow_name: Literal["auto", "full_audit", "security_audit", "review_and_test", "documentation"] = "auto"
    goal: str = Field(min_length=3, max_length=2000)


class AgentExecutionResponse(BaseModel):
    id: str
    repository_id: str | None
    workflow_name: str
    goal: str
    status: str
    selected_agents: list[str]
    step_traces: list[dict]
    final_output: dict | None
    error_message: str | None
    latency_ms: int | None
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


@router.post(
    "/run",
    response_model=AgentExecutionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("ai"))],
)
async def run_agents(
    payload: AgentRunRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentExecutionResponse:
    repo = await get_owned_repository(payload.repository_id, current_user=current_user, db=db)
    cfg_res = await db.execute(select(UserSettings).where(UserSettings.user_id == current_user.id))
    cfg = cfg_res.scalar_one_or_none()
    execution = await run_orchestrated_workflow(
        db,
        repo,
        current_user,
        workflow_name=payload.workflow_name,
        goal=payload.goal,
        preferred_provider=cfg.preferred_ai_provider if cfg else None,
    )
    return AgentExecutionResponse.model_validate(execution)


@router.get("/executions", response_model=list[AgentExecutionResponse])
async def list_agent_executions(
    repository_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AgentExecutionResponse]:
    query = select(AgentExecution).where(AgentExecution.user_id == current_user.id)
    if repository_id:
        await get_owned_repository(repository_id, current_user=current_user, db=db)
        query = query.where(AgentExecution.repository_id == repository_id)
    res = await db.execute(query.order_by(AgentExecution.created_at.desc()).limit(50))
    return [AgentExecutionResponse.model_validate(e) for e in res.scalars().all()]


@router.get("/executions/{execution_id}", response_model=AgentExecutionResponse)
async def get_agent_execution(
    execution_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentExecutionResponse:
    res = await db.execute(
        select(AgentExecution).where(
            AgentExecution.id == execution_id,
            AgentExecution.user_id == current_user.id,
        )
    )
    execution = res.scalar_one_or_none()
    if not execution:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent execution not found.")
    return AgentExecutionResponse.model_validate(execution)
