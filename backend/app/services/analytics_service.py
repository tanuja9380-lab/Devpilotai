"""Real persisted engineering analytics service (zero fabricated metrics)."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.intelligence.llm_provider import estimate_token_cost
from app.models.agents import AgentExecution, Conversation, Message
from app.models.analysis import (
    CodeReview,
    DetectedIssue,
    GeneratedTest,
    RepositoryAnalysis,
    TestExecution,
)
from app.models.repository import Repository, RepositoryFile
from app.models.user import User


async def get_overview_analytics(db: AsyncSession, user: User) -> dict:
    repos = (
        await db.execute(select(Repository).where(Repository.user_id == user.id))
    ).scalars().all()
    repo_ids = [r.id for r in repos]

    if not repo_ids:
        return {
            "connected_repositories": 0,
            "total_analyzed_files": 0,
            "total_lines_of_code": 0,
            "issues_detected": 0,
            "open_issues": 0,
            "code_reviews_count": 0,
            "generated_tests_count": 0,
            "agent_executions_count": 0,
            "severity_distribution": [],
            "language_distribution": [],
            "recent_analyses": [],
            "recent_reviews": [],
            "recent_agent_executions": [],
        }

    files = (
        await db.execute(select(RepositoryFile).where(RepositoryFile.repository_id.in_(repo_ids)))
    ).scalars().all()
    issues = (
        await db.execute(select(DetectedIssue).where(DetectedIssue.repository_id.in_(repo_ids)))
    ).scalars().all()
    analyses = (
        await db.execute(
            select(RepositoryAnalysis)
            .where(RepositoryAnalysis.repository_id.in_(repo_ids))
            .order_by(RepositoryAnalysis.created_at.desc())
        )
    ).scalars().all()
    reviews = (
        await db.execute(
            select(CodeReview)
            .where(CodeReview.user_id == user.id)
            .order_by(CodeReview.created_at.desc())
        )
    ).scalars().all()
    tests = (
        await db.execute(select(GeneratedTest).where(GeneratedTest.repository_id.in_(repo_ids)))
    ).scalars().all()
    agent_runs = (
        await db.execute(
            select(AgentExecution)
            .where(AgentExecution.user_id == user.id)
            .order_by(AgentExecution.created_at.desc())
        )
    ).scalars().all()

    sev_counter = Counter(i.severity for i in issues)
    lang_counter = Counter(f.language or "other" for f in files)

    return {
        "connected_repositories": len(repos),
        "total_analyzed_files": len(files),
        "total_lines_of_code": sum(f.line_count for f in files),
        "issues_detected": len(issues),
        "open_issues": sum(1 for i in issues if i.status == "open"),
        "code_reviews_count": len(reviews),
        "generated_tests_count": len(tests),
        "agent_executions_count": len(agent_runs),
        "severity_distribution": [
            {"severity": sev, "count": sev_counter.get(sev, 0)}
            for sev in ["critical", "high", "medium", "low", "informational"]
            if sev_counter.get(sev, 0) > 0
        ],
        "language_distribution": [
            {"language": lang, "files": count}
            for lang, count in lang_counter.most_common(10)
        ],
        "recent_analyses": [
            {
                "id": a.id,
                "repository_id": a.repository_id,
                "type": a.analysis_type,
                "status": a.status,
                "summary": a.summary,
                "latency_ms": a.latency_ms,
                "created_at": a.created_at.isoformat(),
            }
            for a in analyses[:6]
        ],
        "recent_reviews": [
            {
                "id": r.id,
                "repository_id": r.repository_id,
                "target_ref": r.target_ref,
                "overall_rating": r.overall_rating,
                "findings_count": len(r.findings or []),
                "created_at": r.created_at.isoformat(),
            }
            for r in reviews[:5]
        ],
        "recent_agent_executions": [
            {
                "id": ag.id,
                "workflow_name": ag.workflow_name,
                "status": ag.status,
                "latency_ms": ag.latency_ms,
                "created_at": ag.created_at.isoformat(),
            }
            for ag in agent_runs[:5]
        ],
    }


async def get_repository_analytics(db: AsyncSession, user: User) -> list[dict]:
    repos = (
        await db.execute(select(Repository).where(Repository.user_id == user.id))
    ).scalars().all()
    rows = []
    for r in repos:
        issues = (
            await db.execute(select(DetectedIssue).where(DetectedIssue.repository_id == r.id))
        ).scalars().all()
        execs = (
            await db.execute(select(TestExecution).where(TestExecution.repository_id == r.id))
        ).scalars().all()
        cov_values = [e.coverage_percent for e in execs if e.coverage_percent is not None]
        rows.append(
            {
                "repository_id": r.id,
                "full_name": r.full_name,
                "status": r.status,
                "file_count": r.file_count,
                "total_lines": r.total_lines,
                "issues_count": len(issues),
                "high_or_critical_issues": sum(1 for i in issues if i.severity in {"high", "critical"}),
                "test_executions_count": len(execs),
                "tests_passed": sum(e.passed_count for e in execs),
                "tests_failed": sum(e.failed_count for e in execs),
                "avg_coverage_percent": round(sum(cov_values) / len(cov_values), 1) if cov_values else None,
            }
        )
    return rows


async def get_usage_analytics(db: AsyncSession, user: User) -> dict:
    settings = get_settings()
    analyses = (
        await db.execute(select(RepositoryAnalysis).where(RepositoryAnalysis.user_id == user.id))
    ).scalars().all()
    reviews = (
        await db.execute(select(CodeReview).where(CodeReview.user_id == user.id))
    ).scalars().all()
    tests = (
        await db.execute(select(GeneratedTest).where(GeneratedTest.user_id == user.id))
    ).scalars().all()
    agents = (
        await db.execute(select(AgentExecution).where(AgentExecution.user_id == user.id))
    ).scalars().all()
    conv_ids = (
        await db.execute(select(Conversation.id).where(Conversation.user_id == user.id))
    ).scalars().all()
    messages = (
        await db.execute(select(Message).where(Message.conversation_id.in_(conv_ids)))
    ).scalars().all() if conv_ids else []

    total_prompt = (
        sum(a.prompt_tokens for a in analyses)
        + sum(r.prompt_tokens for r in reviews)
        + sum(t.prompt_tokens for t in tests)
        + sum(ag.prompt_tokens for ag in agents)
        + sum(m.prompt_tokens for m in messages)
    )
    total_completion = (
        sum(a.completion_tokens for a in analyses)
        + sum(r.completion_tokens for r in reviews)
        + sum(t.completion_tokens for t in tests)
        + sum(ag.completion_tokens for ag in agents)
        + sum(m.completion_tokens for m in messages)
    )
    latencies = (
        [a.latency_ms for a in analyses if a.latency_ms]
        + [r.latency_ms for r in reviews if r.latency_ms]
        + [ag.latency_ms for ag in agents if ag.latency_ms]
        + [m.latency_ms for m in messages if m.latency_ms]
    )

    test_execs = (
        await db.execute(
            select(TestExecution).where(
                TestExecution.repository_id.in_(
                    select(Repository.id).where(Repository.user_id == user.id)
                )
            )
        )
    ).scalars().all()

    return {
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens": total_prompt + total_completion,
        "estimated_cost_usd": estimate_token_cost(total_prompt, total_completion, settings),
        "avg_latency_ms": int(sum(latencies) / len(latencies)) if latencies else 0,
        "token_breakdown_by_module": [
            {"module": "Analysis", "tokens": sum(a.prompt_tokens + a.completion_tokens for a in analyses)},
            {"module": "Code Review", "tokens": sum(r.prompt_tokens + r.completion_tokens for r in reviews)},
            {"module": "Testing", "tokens": sum(t.prompt_tokens + t.completion_tokens for t in tests)},
            {"module": "Agents", "tokens": sum(ag.prompt_tokens + ag.completion_tokens for ag in agents)},
            {"module": "Chat", "tokens": sum(m.prompt_tokens + m.completion_tokens for m in messages)},
        ],
        "test_execution_summary": {
            "total_runs": len(test_execs),
            "passed": sum(1 for e in test_execs if e.status == "passed"),
            "failed": sum(1 for e in test_execs if e.status == "failed"),
            "unavailable": sum(1 for e in test_execs if e.status == "unavailable"),
        },
    }
