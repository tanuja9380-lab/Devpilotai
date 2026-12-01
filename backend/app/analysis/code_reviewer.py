"""AI code review engine for GitHub PRs, commits, branch comparisons, and raw diffs."""

import time

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import utcnow
from app.intelligence.llm_provider import get_llm_provider
from app.models.analysis import CodeReview, PullRequest
from app.models.repository import Repository
from app.models.user import User
from app.schemas.analysis import CodeReviewRequest
from app.services import github_service
from app.services.audit_service import record_audit_log


class _ReviewFinding(BaseModel):
    title: str
    severity: str = Field(pattern="^(critical|high|medium|low|informational)$")
    category: str = "maintainability"
    file_path: str
    line_reference: str | None = None
    reasoning: str
    suggested_improvement: str
    suggested_code: str | None = None


class _ReviewEnvelope(BaseModel):
    summary: str
    overall_rating: str = Field(pattern="^(approve|comment|request_changes)$")
    missing_tests: list[str] = []
    findings: list[_ReviewFinding] = []


async def create_code_review(
    db: AsyncSession,
    repo: Repository,
    user: User,
    payload: CodeReviewRequest,
    preferred_provider: str | None = None,
) -> CodeReview:
    """Fetch requested diff from GitHub (or raw diff) and generate a structured AI code review."""
    start = time.perf_counter()
    token = await github_service.get_user_github_token(db, user)
    diff_text, target_ref, pr_row = await _collect_diff_context(db, repo, payload, token)

    if not diff_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No code diff content was found for the selected target.",
        )

    provider = get_llm_provider(preferred_provider)
    prompt = (
        f"Repository: {repo.full_name}\n"
        f"Review Target: {payload.target_type} ({target_ref})\n\n"
        f"Diff / Changes:\n{diff_text[:18000]}\n\n"
        "Review code quality, readability, maintainability, potential bugs, security concerns, "
        "performance, error handling, coding conventions, and missing tests. "
        "Cite exact file paths and line numbers from the diff."
    )
    parsed, llm_resp = await provider.generate_structured(
        prompt,
        _ReviewEnvelope,
        system_prompt=(
            "You are a principal software engineer performing a thorough, constructive code review. "
            "Never fabricate files or diff hunks."
        ),
    )

    findings = [f.model_dump() for f in parsed.findings]
    if parsed.missing_tests:
        findings.append(
            {
                "title": "Missing Test Coverage Recommendations",
                "severity": "medium",
                "category": "testing",
                "file_path": target_ref,
                "line_reference": None,
                "reasoning": "Suggested scenarios not covered in the reviewed changes.",
                "suggested_improvement": "; ".join(parsed.missing_tests),
                "suggested_code": None,
            }
        )

    review = CodeReview(
        repository_id=repo.id,
        user_id=user.id,
        pull_request_id=pr_row.id if pr_row else None,
        target_type=payload.target_type,
        target_ref=target_ref,
        summary=parsed.summary,
        overall_rating=parsed.overall_rating,
        findings=findings,
        latency_ms=int((time.perf_counter() - start) * 1000),
        prompt_tokens=llm_resp.prompt_tokens,
        completion_tokens=llm_resp.completion_tokens,
    )
    db.add(review)
    await db.commit()
    await db.refresh(review)
    return review


async def publish_review_to_github(
    db: AsyncSession,
    review: CodeReview,
    repo: Repository,
    user: User,
    *,
    approved: bool,
    event: str = "COMMENT",
) -> CodeReview:
    """Publish a review comment to a GitHub Pull Request ONLY after explicit user approval."""
    if not approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user approval (approved=true) is required before publishing to GitHub.",
        )
    if review.target_type != "pr":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pull request reviews can be published directly to a GitHub PR.",
        )

    token = await github_service.get_user_github_token(db, user)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Connect your GitHub account with PR write scope to publish review comments.",
        )

    pr_number = int(review.target_ref.lstrip("PR #").strip())
    body_lines = [
        "## DevPilot AI Code Review",
        "",
        review.summary,
        "",
        "### Key Findings",
    ]
    for f in review.findings[:15]:
        body_lines.append(
            f"- **[{f.get('severity', 'medium').upper()}] {f.get('title')}** "
            f"(`{f.get('file_path')}` {f.get('line_reference') or ''}): {f.get('reasoning')}"
        )

    resp = await github_service.publish_pr_review(
        repo.full_name, pr_number, token, "\n".join(body_lines), event=event
    )
    review.published_to_github = True
    review.published_at = utcnow()
    review.github_review_url = resp.get("html_url")
    await db.commit()
    await db.refresh(review)

    await record_audit_log(
        db,
        action="review.publish_github",
        resource_type="code_review",
        resource_id=review.id,
        user_id=user.id,
        details=f"repo={repo.full_name} pr={pr_number} event={event}",
    )
    return review


async def _collect_diff_context(
    db: AsyncSession, repo: Repository, payload: CodeReviewRequest, token: str | None
) -> tuple[str, str, PullRequest | None]:
    if payload.target_type == "raw_diff":
        if not payload.raw_diff:
            raise HTTPException(status_code=400, detail="raw_diff is required when target_type is raw_diff.")
        return payload.raw_diff, "custom-diff", None

    if payload.target_type == "pr":
        if not payload.pr_number:
            raise HTTPException(status_code=400, detail="pr_number is required when target_type is pr.")
        files = await github_service.fetch_pull_request_files(repo.full_name, payload.pr_number, token)
        diff_parts = [
            f"--- {f['filename']} ({f.get('status')}, +{f.get('additions')}/-{f.get('deletions')})\n{f.get('patch', '')}"
            for f in files
        ]
        from sqlalchemy import select

        pr_res = await db.execute(
            select(PullRequest).where(
                PullRequest.repository_id == repo.id, PullRequest.pr_number == payload.pr_number
            )
        )
        return "\n\n".join(diff_parts), f"PR #{payload.pr_number}", pr_res.scalar_one_or_none()

    if payload.target_type == "commit":
        if not payload.commit_sha:
            raise HTTPException(status_code=400, detail="commit_sha is required when target_type is commit.")
        commit_data = await github_service.fetch_commit_diff(repo.full_name, payload.commit_sha, token)
        files = commit_data.get("files", [])
        diff_parts = [
            f"--- {f['filename']} ({f.get('status')})\n{f.get('patch', '')}" for f in files
        ]
        return "\n\n".join(diff_parts), payload.commit_sha[:12], None

    # branch_diff
    base = payload.base_branch or repo.default_branch
    head = payload.head_branch or repo.selected_branch
    comp = await github_service.fetch_branch_compare(repo.full_name, base, head, token)
    files = comp.get("files", [])
    diff_parts = [f"--- {f['filename']} ({f.get('status')})\n{f.get('patch', '')}" for f in files]
    return "\n\n".join(diff_parts), f"{base}...{head}", None
