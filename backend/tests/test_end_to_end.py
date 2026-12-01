"""End-to-end integration tests for indexing, static bug detection, architecture, analytics, and workers."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_celery_tasks_importable():
    """Verify Celery tasks and session factory import cleanly."""
    from app.workers.tasks import bug_analysis_task, index_repository_task

    assert callable(index_repository_task)
    assert callable(bug_analysis_task)


@pytest.mark.asyncio
async def test_static_bug_detector_catches_real_issues():
    """Verify Ruff, Bandit, AST, and secret regexes detect real issues without AI."""
    from app.analysis.bug_detector import analyze_code_snippets_static

    buggy_py = '''
import os
import json  # unused import

AWS_KEY = "AKIA1234567890ABCDEF"

def bad_fn(items=[]):
    try:
        x = eval("1 + 1")
        return x
    except:
        return None
'''
    findings = analyze_code_snippets_static({"app/bad.py": buggy_py})
    titles = [f["title"].lower() for f in findings]
    methods = {f["detection_method"] for f in findings}

    assert len(findings) >= 3
    assert any("bare except" in t for t in titles)
    assert any("mutable default" in t for t in titles)
    assert any("aws" in t for t in titles)
    assert any(m.startswith("static_analysis:") for m in methods)


@pytest.mark.asyncio
async def test_full_pipeline_with_seeded_repo(client, auth_headers, db_session):
    """Test bug analysis, issue filtering, architecture, analytics, and isolated test runner on a repo."""
    from sqlalchemy import select
    from app.intelligence.parser import parse_source_file
    from app.models.repository import CodeChunk, Repository, RepositoryFile
    from app.models.analysis import GeneratedTest
    from app.models.user import User

    me_res = await client.get("/api/v1/auth/me", headers=auth_headers)
    user_id = me_res.json()["id"]

    # Seed a repository directly in DB (simulating GitHub import + indexing)
    repo = Repository(
        user_id=user_id,
        github_repo_id="999999",
        owner_name="qa",
        name="sample-app",
        full_name="qa/sample-app",
        description="Sample app for QA audit",
        html_url="https://github.com/qa/sample-app",
        default_branch="main",
        selected_branch="main",
        primary_language="Python",
        status="indexed",
        file_count=1,
        total_lines=15,
        language_breakdown={"python": 1},
    )
    db_session.add(repo)
    await db_session.flush()

    sample_code = '''
from fastapi import APIRouter
router = APIRouter()

@router.get("/ping")
def ping(items=[]):
    try:
        return {"ok": True}
    except:
        return {"ok": False}
'''
    parsed = parse_source_file("app/routes.py", sample_code)
    file_row = RepositoryFile(
        repository_id=repo.id,
        path="app/routes.py",
        language=parsed.language,
        classification=parsed.classification,
        blob_sha="abc123",
        content_hash=parsed.content_hash,
        size_bytes=len(sample_code),
        line_count=parsed.line_count,
        is_indexed=True,
        ast_summary={
            "symbols": parsed.symbols,
            "imports": parsed.imports,
            "api_routes": parsed.api_routes,
            "db_models": parsed.db_models,
        },
    )
    db_session.add(file_row)
    await db_session.flush()

    for ch in parsed.chunks:
        db_session.add(
            CodeChunk(
                repository_id=repo.id,
                file_id=file_row.id,
                file_path="app/routes.py",
                language=parsed.language,
                chunk_type=ch.chunk_type,
                symbol_name=ch.symbol_name,
                start_line=ch.start_line,
                end_line=ch.end_line,
                content=ch.content,
                content_hash=ch.content_hash,
                metadata_json=ch.metadata,
            )
        )

    gen_test = GeneratedTest(
        repository_id=repo.id,
        user_id=user_id,
        target_file="app/routes.py",
        target_symbol="ping",
        framework="pytest",
        test_code="def test_ping():\n    assert True\n",
        explanation="Basic ping test",
        test_cases_summary=[{"name": "test_ping", "category": "unit", "description": "Verifies ping"}],
        expected_outcomes=["Returns ok=True"],
    )
    db_session.add(gen_test)
    await db_session.commit()

    # 1. File tree & file content endpoints
    files_res = await client.get(f"/api/v1/repositories/{repo.id}/files", headers=auth_headers)
    assert files_res.status_code == 200
    assert len(files_res.json()) == 1
    assert files_res.json()[0]["is_indexed"] is True

    content_res = await client.get(
        f"/api/v1/repositories/{repo.id}/files/content",
        params={"path": "app/routes.py"},
        headers=auth_headers,
    )
    assert content_res.status_code == 200
    assert "def ping" in content_res.json()["content"]

    # 2. Bug analysis (static-only when AI not configured)
    bug_res = await client.post(
        "/api/v1/analysis/bugs",
        headers=auth_headers,
        json={"repository_id": repo.id, "include_ai": False},
    )
    assert bug_res.status_code == 200, bug_res.text
    analysis_id = bug_res.json()["id"]
    assert bug_res.json()["status"] == "completed"

    issues_res = await client.get(f"/api/v1/analysis/bugs/{analysis_id}/issues", headers=auth_headers)
    assert issues_res.status_code == 200
    issues = issues_res.json()
    assert len(issues) >= 2

    # Update issue status
    patch_res = await client.patch(
        f"/api/v1/analysis/issues/{issues[0]['id']}",
        headers=auth_headers,
        json={"status": "acknowledged"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "acknowledged"

    # 3. Architecture analysis (static AST-based diagrams)
    arch_res = await client.post(
        "/api/v1/architecture/analyse",
        headers=auth_headers,
        json={"repository_id": repo.id, "include_ai_summary": False},
    )
    assert arch_res.status_code == 200, arch_res.text
    arch_data = arch_res.json()
    assert "diagrams" in arch_data
    assert "high_level" in arch_data["diagrams"]

    # 4. Isolated test execution when disabled returns 'unavailable' safely
    exec_res = await client.post(
        "/api/v1/tests/execute",
        headers=auth_headers,
        json={"generated_test_id": gen_test.id},
    )
    assert exec_res.status_code == 200, exec_res.text
    assert exec_res.json()["status"] == "unavailable"

    # 5. Analytics overview & usage with populated DB rows (catches ORM/analytics mismatches)
    ov_res = await client.get("/api/v1/analytics/overview", headers=auth_headers)
    assert ov_res.status_code == 200
    assert ov_res.json()["connected_repositories"] == 1
    assert ov_res.json()["issues_detected"] >= 2
    assert ov_res.json()["generated_tests_count"] == 1

    us_res = await client.get("/api/v1/analytics/usage", headers=auth_headers)
    assert us_res.status_code == 200
    assert us_res.json()["test_execution_summary"]["total_runs"] == 1

    # 6. Code review without AI key returns explicit 503 (never fabricates output)
    rev_res = await client.post(
        "/api/v1/reviews",
        headers=auth_headers,
        json={
            "repository_id": repo.id,
            "target_type": "raw_diff",
            "raw_diff": "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a=1\n+a=2\n",
        },
    )
    assert rev_res.status_code == 503

    # 7. Multi-agent orchestrator workflow (documentation works without AI key)
    agent_res = await client.post(
        "/api/v1/agents/run",
        headers=auth_headers,
        json={
            "repository_id": repo.id,
            "workflow_name": "documentation",
            "goal": "Summarize repository architecture",
        },
    )
    assert agent_res.status_code == 201, agent_res.text
    agent_data = agent_res.json()
    assert agent_data["workflow_name"] == "documentation"
    assert isinstance(agent_data["step_traces"], list)
    assert len(agent_data["step_traces"]) >= 1

    list_agents_res = await client.get("/api/v1/agents/executions", headers=auth_headers)
    assert list_agents_res.status_code == 200
    assert any(e["id"] == agent_data["id"] for e in list_agents_res.json())
