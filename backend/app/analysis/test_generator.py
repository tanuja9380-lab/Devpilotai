"""AI-assisted Pytest test generation engine."""

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.llm_provider import get_llm_provider
from app.models.analysis import GeneratedTest
from app.models.repository import CodeChunk, Repository
from app.models.user import User
from app.services import github_service


class _TestCaseDoc(BaseModel):
    name: str
    category: str  # unit | edge_case | boundary | negative | integration
    description: str


class _GeneratedTestEnvelope(BaseModel):
    test_code: str
    explanation: str
    test_cases: list[_TestCaseDoc] = []
    expected_outcomes: list[str] = []


async def generate_tests_for_target(
    db: AsyncSession,
    repo: Repository,
    user: User,
    *,
    target_file: str,
    target_symbol: str | None = None,
    preferred_provider: str | None = None,
) -> GeneratedTest:
    """Retrieve target file/symbol source and generate a structured Pytest test suite."""
    safe_path = github_service.validate_repo_relative_path(target_file)
    source_code = await _load_source(db, repo, user, safe_path)

    provider = get_llm_provider(preferred_provider)
    symbol_clause = f"Focus specifically on `{target_symbol}`." if target_symbol else "Cover the primary functions and classes in the file."
    prompt = (
        f"Repository: {repo.full_name}\n"
        f"Target file: {safe_path}\n"
        f"{symbol_clause}\n\n"
        f"Source code:\n```python\n{source_code[:12000]}\n```\n\n"
        "Generate a clean, runnable Pytest test file covering:\n"
        "1. Standard unit behavior\n"
        "2. Edge cases\n"
        "3. Boundary conditions\n"
        "4. Negative / invalid-input cases\n"
        "5. Integration test suggestions (mocking external dependencies where needed)\n"
        "Do not invent imports that don't exist in the source or standard library/pytest."
    )
    parsed, llm_resp = await provider.generate_structured(
        prompt,
        _GeneratedTestEnvelope,
        system_prompt="You are a senior QA automation engineer specializing in Python and Pytest.",
    )

    test_row = GeneratedTest(
        repository_id=repo.id,
        user_id=user.id,
        target_file=safe_path,
        target_symbol=target_symbol,
        framework="pytest",
        test_code=parsed.test_code,
        explanation=parsed.explanation,
        test_cases_summary=[tc.model_dump() for tc in parsed.test_cases],
        expected_outcomes=parsed.expected_outcomes,
        prompt_tokens=llm_resp.prompt_tokens,
        completion_tokens=llm_resp.completion_tokens,
    )
    db.add(test_row)
    await db.commit()
    await db.refresh(test_row)
    return test_row


async def _load_source(db: AsyncSession, repo: Repository, user: User, safe_path: str) -> str:
    res = await db.execute(
        select(CodeChunk).where(
            CodeChunk.repository_id == repo.id,
            CodeChunk.file_path == safe_path,
            CodeChunk.chunk_type == "file_full",
        )
    )
    chunk = res.scalar_one_or_none()
    if chunk:
        return chunk.content

    token = await github_service.get_user_github_token(db, user)
    return await github_service.fetch_file_content(
        repo.full_name, safe_path, repo.selected_branch, token
    )
