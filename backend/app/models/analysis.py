from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, new_uuid, utcnow

if TYPE_CHECKING:
    from app.models.repository import Repository


class RepositoryAnalysis(Base, TimestampMixin):
    __tablename__ = "repository_analyses"
    __table_args__ = (Index("ix_repo_analyses_repo_type", "repository_id", "analysis_type"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    branch: Mapped[str] = mapped_column(String(128), default="main", nullable=False)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    metrics: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    repository: Mapped["Repository"] = relationship(back_populates="analyses")
    issues: Mapped[list[DetectedIssue]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )


class DetectedIssue(Base, TimestampMixin):
    __tablename__ = "detected_issues"
    __table_args__ = (
        Index("ix_detected_issues_repo_severity", "repository_id", "severity"),
        Index("ix_detected_issues_analysis", "analysis_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    analysis_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("repository_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    line_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    line_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    confidence: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    detection_method: Mapped[str] = mapped_column(String(64), default="static_ast", nullable=False)
    is_verified_static: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rule_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category: Mapped[str] = mapped_column(String(64), default="bug", nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_solution: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_fix: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)

    analysis: Mapped[RepositoryAnalysis] = relationship(back_populates="issues")


class PullRequest(Base, TimestampMixin):
    __tablename__ = "pull_requests"
    __table_args__ = (UniqueConstraint("repository_id", "pr_number", name="uq_repo_pr_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pr_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    state: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    author: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    base_branch: Mapped[str] = mapped_column(String(128), default="main", nullable=False)
    head_branch: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    head_sha: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    html_url: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    repository: Mapped["Repository"] = relationship(back_populates="pull_requests")


class CodeReview(Base, TimestampMixin):
    __tablename__ = "code_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pull_request_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("pull_requests.id", ondelete="SET NULL"), nullable=True
    )
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_ref: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    pr_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    overall_rating: Mapped[str] = mapped_column(String(32), default="comment", nullable=False)
    findings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    diff_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    published_to_github: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    github_review_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    repository: Mapped["Repository"] = relationship(back_populates="code_reviews")


class GeneratedTest(Base, TimestampMixin):
    __tablename__ = "generated_tests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_file: Mapped[str] = mapped_column(String(1024), nullable=False)
    target_symbol: Mapped[str | None] = mapped_column(String(256), nullable=True)
    framework: Mapped[str] = mapped_column(String(32), default="pytest", nullable=False)
    test_code: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    test_cases_summary: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    expected_outcomes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    repository: Mapped["Repository"] = relationship(back_populates="generated_tests")
    executions: Mapped[list[TestExecution]] = relationship(
        back_populates="generated_test", cascade="all, delete-orphan"
    )


class TestExecution(Base):
    __tablename__ = "test_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    generated_test_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("generated_tests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    execution_environment: Mapped[str] = mapped_column(
        String(64), default="docker_isolated", nullable=False
    )
    passed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stdout: Mapped[str | None] = mapped_column(Text, nullable=True)
    stderr: Mapped[str | None] = mapped_column(Text, nullable=True)
    coverage_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failure_analysis: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    generated_test: Mapped[GeneratedTest] = relationship(back_populates="executions")
