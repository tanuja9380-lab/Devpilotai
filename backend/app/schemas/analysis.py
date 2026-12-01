"""Pydantic schemas for bug detection, code reviews, automated tests, and architecture analysis."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class BugAnalysisRequest(BaseModel):
    repository_id: str
    include_ai: bool = True
    max_ai_files: int = Field(default=6, ge=1, le=20)


class DetectedIssueResponse(BaseModel):
    id: str
    analysis_id: str
    repository_id: str
    title: str
    description: str
    file_path: str
    line_start: int | None
    line_end: int | None
    severity: str
    confidence: str
    detection_method: str
    rule_id: str | None
    category: str
    explanation: str | None
    recommended_solution: str | None
    suggested_fix: str | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class BugAnalysisResponse(BaseModel):
    id: str
    repository_id: str
    analysis_type: str
    branch: str
    commit_sha: str | None
    status: str
    summary: str | None
    metrics: dict | None
    latency_ms: int | None
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class IssueStatusUpdate(BaseModel):
    status: Literal["open", "acknowledged", "resolved", "false_positive"]


class CodeReviewRequest(BaseModel):
    repository_id: str
    target_type: Literal["pr", "commit", "branch_diff", "raw_diff"]
    pr_number: int | None = None
    commit_sha: str | None = None
    base_branch: str | None = None
    head_branch: str | None = None
    raw_diff: str | None = None


class CodeReviewResponse(BaseModel):
    id: str
    repository_id: str
    target_type: str
    target_ref: str
    summary: str
    overall_rating: str
    findings: list[dict]
    published_to_github: bool
    published_at: datetime | None
    github_review_url: str | None
    latency_ms: int | None
    prompt_tokens: int
    completion_tokens: int
    created_at: datetime

    model_config = {"from_attributes": True}


class PublishReviewRequest(BaseModel):
    approved: bool
    event: Literal["COMMENT", "APPROVE", "REQUEST_CHANGES"] = "COMMENT"


class TestGenerationRequest(BaseModel):
    repository_id: str
    target_file: str = Field(min_length=1)
    target_symbol: str | None = None


class TestExecutionRequest(BaseModel):
    generated_test_id: str


class TestExecutionResponse(BaseModel):
    id: str
    generated_test_id: str
    status: str
    execution_environment: str
    passed_count: int
    failed_count: int
    coverage_percent: float | None
    stdout: str | None
    stderr: str | None
    failure_analysis: str | None
    duration_ms: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class GeneratedTestResponse(BaseModel):
    id: str
    repository_id: str
    target_file: str
    target_symbol: str | None
    framework: str
    test_code: str
    explanation: str
    test_cases_summary: list[dict]
    expected_outcomes: list[str]
    prompt_tokens: int
    completion_tokens: int
    created_at: datetime
    executions: list[TestExecutionResponse] = []

    model_config = {"from_attributes": True}


class ArchitectureAnalysisRequest(BaseModel):
    repository_id: str
    include_ai_summary: bool = True
