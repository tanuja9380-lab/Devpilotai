from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AgentRunRequest(BaseModel):
    repository_id: str
    goal: str = Field(min_length=5, max_length=2000)
    workflow_type: str = Field(
        default="auto",
        pattern=r"^(auto|full_audit|security_audit|review_and_test|documentation)$",
    )


class AgentExecutionPublic(BaseModel):
    id: str
    repository_id: str | None
    workflow_type: str
    goal: str
    orchestrator_plan: list[str]
    status: str
    steps_trace: list[dict[str, Any]]
    final_output: dict[str, Any]
    total_tokens: int
    estimated_cost_usd: float
    latency_ms: int
    error_message: str
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class AnalyticsOverviewResponse(BaseModel):
    total_repositories: int
    total_indexed_files: int
    total_issues: int
    critical_issues: int
    high_issues: int
    medium_issues: int
    low_issues: int
    total_reviews: int
    total_tests_generated: int
    total_agent_executions: int
    languages: dict[str, int]
    indexed_repositories: int
    total_tokens_used: int
    estimated_cost_usd: float


class RepositoryMetrics(BaseModel):
    id: str
    full_name: str
    index_status: str
    indexed_files_count: int
    total_issues: int
    critical_issues: int
    high_issues: int
    reviews_count: int
    tests_generated: int
    primary_language: str
    last_indexed_at: datetime | None


class UsageDataPoint(BaseModel):
    date: str
    tokens_used: int
    estimated_cost_usd: float
    agent_executions: int
    reviews: int
