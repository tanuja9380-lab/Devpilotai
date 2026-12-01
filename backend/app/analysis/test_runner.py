"""Isolated Docker test execution engine. Never executes untrusted repository code on the host."""

import logging
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.analysis import GeneratedTest, TestExecution
from app.models.repository import CodeChunk, Repository
from app.models.user import User
from app.services.audit_service import record_audit_log

logger = logging.getLogger(__name__)


async def execute_generated_test_isolated(
    db: AsyncSession,
    generated_test: GeneratedTest,
    repo: Repository,
    user: User,
) -> TestExecution:
    """Execute generated Pytest tests inside an ephemeral, network-disabled Docker container."""
    settings = get_settings()

    if not settings.enable_isolated_test_execution:
        execution = TestExecution(
            generated_test_id=generated_test.id,
            repository_id=repo.id,
            status="unavailable",
            execution_environment="docker_isolated",
            stderr=(
                "Isolated test execution is disabled (ENABLE_ISOLATED_TEST_EXECUTION=false). "
                "Untrusted repository code is never executed directly on the host server."
            ),
            failure_analysis="Enable ENABLE_ISOLATED_TEST_EXECUTION=true with a running Docker daemon to run tests safely.",
        )
        db.add(execution)
        await db.commit()
        await db.refresh(execution)
        return execution

    if not shutil.which("docker") or not _is_docker_daemon_ready():
        execution = TestExecution(
            generated_test_id=generated_test.id,
            repository_id=repo.id,
            status="unavailable",
            execution_environment="docker_isolated",
            stderr="Docker CLI or Docker daemon is unreachable in the current runtime.",
            failure_analysis="Start Docker daemon and pull python:3.12-slim to execute generated tests in isolation.",
        )
        db.add(execution)
        await db.commit()
        await db.refresh(execution)
        return execution

    # Collect target file & generated test into a clean temporary directory
    chunk_res = await db.execute(
        select(CodeChunk).where(
            CodeChunk.repository_id == repo.id,
            CodeChunk.chunk_type == "file_full",
        )
    )
    file_chunks = chunk_res.scalars().all()

    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="devpilot_testbox_") as tmpdir:
        root = Path(tmpdir)
        for ch in file_chunks:
            safe_rel = Path(*[p for p in Path(ch.file_path).parts if p not in ("..", "/", "\\", "")])
            if safe_rel.parts:
                dest = root / safe_rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(ch.content, encoding="utf-8", errors="replace")

        test_file = root / "test_devpilot_generated.py"
        test_file.write_text(generated_test.test_code, encoding="utf-8")

        cmd = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--memory",
            settings.test_sandbox_memory_limit,
            "--cpus",
            "0.5",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "-v",
            f"{root.resolve()}:/workspace:ro",
            "-w",
            "/workspace",
            settings.test_sandbox_image,
            "sh",
            "-c",
            "python -m pytest test_devpilot_generated.py -q --tb=short -o cache_dir=/tmp/pytest_cache",
        ]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=settings.test_sandbox_timeout_seconds,
                check=False,
            )
            duration_ms = int((time.perf_counter() - start) * 1000)
            stdout = proc.stdout[-8000:] if proc.stdout else ""
            stderr = proc.stderr[-4000:] if proc.stderr else ""
            passed, failed = _parse_pytest_counts(stdout + "\n" + stderr)
            cov = _parse_coverage_percent(stdout)
            status_val = "passed" if proc.returncode == 0 else ("failed" if failed > 0 else "error")
            failure_analysis = None if status_val == "passed" else (stderr or stdout or "Test run failed.")
        except subprocess.TimeoutExpired:
            duration_ms = settings.test_sandbox_timeout_seconds * 1000
            stdout = ""
            stderr = f"Execution exceeded timeout of {settings.test_sandbox_timeout_seconds}s."
            passed, failed, cov = 0, 0, None
            status_val = "error"
            failure_analysis = stderr

    execution = TestExecution(
        generated_test_id=generated_test.id,
        repository_id=repo.id,
        status=status_val,
        execution_environment="docker_isolated",
        passed_count=passed,
        failed_count=failed,
        coverage_percent=cov,
        stdout=stdout,
        stderr=stderr,
        failure_analysis=failure_analysis,
        duration_ms=duration_ms,
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)

    await record_audit_log(
        db,
        action="tests.execute_isolated",
        resource_type="test_execution",
        resource_id=execution.id,
        user_id=user.id,
        details=f"status={status_val} passed={passed} failed={failed}",
    )
    return execution


def _is_docker_daemon_ready() -> bool:
    try:
        proc = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=4, check=False)
        return proc.returncode == 0
    except Exception:
        return False


def _parse_pytest_counts(output: str) -> tuple[int, int]:
    passed = 0
    failed = 0
    m_pass = re.search(r"(\d+)\s+passed", output)
    m_fail = re.search(r"(\d+)\s+failed", output)
    if m_pass:
        passed = int(m_pass.group(1))
    if m_fail:
        failed = int(m_fail.group(1))
    return passed, failed


def _parse_coverage_percent(output: str) -> float | None:
    m = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", output)
    return float(m.group(1)) if m else None
