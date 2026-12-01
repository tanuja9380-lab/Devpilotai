"""Multi-layer bug and security detection combining Ruff, Bandit, AST/pattern checks, and AI reasoning."""

import ast
import json
import logging
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import IntegrationNotConfiguredError
from app.database.base import utcnow
from app.intelligence.llm_provider import get_llm_provider
from app.models.analysis import DetectedIssue, RepositoryAnalysis
from app.models.repository import CodeChunk, Repository, RepositoryFile
from app.models.user import User

logger = logging.getLogger(__name__)


class _AIFinding(BaseModel):
    title: str
    description: str
    file_path: str
    line_start: int | None = None
    line_end: int | None = None
    severity: str = Field(pattern="^(critical|high|medium|low|informational)$")
    confidence: str = Field(default="medium", pattern="^(high|medium|low)$")
    category: str = "bug"
    explanation: str
    recommended_solution: str
    suggested_fix: str | None = None


class _AIFindingsEnvelope(BaseModel):
    summary: str
    findings: list[_AIFinding] = []


_SECRET_REGEXES = [
    ("hardcoded_aws_key", "critical", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("hardcoded_private_key", "critical", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("hardcoded_secret_assignment", "high", re.compile(r"(?i)(password|secret|api_key|token)\s*=\s*['\"][^'\"]{8,}['\"]")),
]

_JS_SECURITY_REGEXES = [
    ("unsafe_eval", "high", "Use of eval() allows arbitrary code execution.", re.compile(r"\beval\s*\(")),
    ("unsafe_innerhtml", "medium", "Direct innerHTML assignment can introduce XSS.", re.compile(r"\.innerHTML\s*=")),
    ("dangerously_set_html", "medium", "dangerouslySetInnerHTML requires strict sanitization.", re.compile(r"dangerouslySetInnerHTML")),
]


def analyze_code_snippets_static(files_content: dict[str, str]) -> list[dict]:
    """Run deterministic Ruff, Bandit, AST, and pattern checks against in-memory file contents."""
    findings: list[dict] = []

    with tempfile.TemporaryDirectory(prefix="devpilot_static_") as tmpdir:
        root = Path(tmpdir)
        py_files: list[Path] = []

        for rel_path, content in files_content.items():
            # Strip any leading slashes or traversal cleanly inside temp sandbox
            safe_rel = Path(*[p for p in Path(rel_path).parts if p not in ("..", "/", "\\", "")])
            if not safe_rel.parts:
                continue
            target = root / safe_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", errors="replace")

            if rel_path.endswith(".py"):
                py_files.append(target)
                findings.extend(_run_python_ast_checks(rel_path, content))
            elif rel_path.endswith((".js", ".jsx", ".ts", ".tsx")):
                findings.extend(_run_js_pattern_checks(rel_path, content))

            findings.extend(_run_secret_regex_checks(rel_path, content))

        if py_files:
            findings.extend(_run_ruff(root))
            findings.extend(_run_bandit(root))
            if shutil.which("semgrep"):
                findings.extend(_run_semgrep(root))

    return findings


def _run_python_ast_checks(rel_path: str, content: str) -> list[dict]:
    issues: list[dict] = []
    try:
        tree = ast.parse(content)
    except SyntaxError as exc:
        issues.append(
            {
                "title": "Python SyntaxError",
                "description": f"Syntax error prevents module parsing: {exc.msg}",
                "file_path": rel_path,
                "line_start": exc.lineno,
                "line_end": exc.lineno,
                "severity": "high",
                "confidence": "high",
                "detection_method": "static_analysis:ast",
                "rule_id": "AST-SYNTAX",
                "category": "bug",
                "explanation": "Invalid Python syntax causes ImportError/SyntaxError at runtime.",
                "recommended_solution": "Fix the syntax error at the indicated line.",
                "suggested_fix": None,
            }
        )
        return issues

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            issues.append(
                {
                    "title": "Bare except clause",
                    "description": "Catching all exceptions with bare `except:` masks KeyboardInterrupt and system exits.",
                    "file_path": rel_path,
                    "line_start": node.lineno,
                    "line_end": getattr(node, "end_lineno", node.lineno),
                    "severity": "medium",
                    "confidence": "high",
                    "detection_method": "static_analysis:ast",
                    "rule_id": "AST-BARE-EXCEPT",
                    "category": "reliability",
                    "explanation": "Bare except catches BaseException including SystemExit and KeyboardInterrupt.",
                    "recommended_solution": "Catch `except Exception as exc:` or specific exception classes.",
                    "suggested_fix": "except Exception as exc:",
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    issues.append(
                        {
                            "title": f"Mutable default argument in `{node.name}`",
                            "description": "Mutable default arguments are shared across function calls in Python.",
                            "file_path": rel_path,
                            "line_start": node.lineno,
                            "line_end": node.lineno,
                            "severity": "medium",
                            "confidence": "high",
                            "detection_method": "static_analysis:ast",
                            "rule_id": "AST-MUTABLE-DEFAULT",
                            "category": "bug",
                            "explanation": "Default list/dict/set objects persist mutations across invocations.",
                            "recommended_solution": "Use `None` as default and initialize inside the function body.",
                            "suggested_fix": f"def {node.name}(..., items=None):\n    items = [] if items is None else items",
                        }
                    )
    return issues


def _run_secret_regex_checks(rel_path: str, content: str) -> list[dict]:
    if "test" in rel_path.lower():
        return []
    issues: list[dict] = []
    for idx, line in enumerate(content.splitlines(), start=1):
        for rule_id, sev, regex in _SECRET_REGEXES:
            if regex.search(line):
                issues.append(
                    {
                        "title": f"Potential hardcoded secret ({rule_id})",
                        "description": "Hardcoded credentials or secret tokens detected in source code.",
                        "file_path": rel_path,
                        "line_start": idx,
                        "line_end": idx,
                        "severity": sev,
                        "confidence": "medium",
                        "detection_method": "static_analysis:secret_scan",
                        "rule_id": rule_id.upper(),
                        "category": "security",
                        "explanation": "Committing secrets to source code exposes credentials to anyone with repo access.",
                        "recommended_solution": "Move secrets into environment variables or a secret manager.",
                        "suggested_fix": "os.environ.get('SECRET_VALUE')",
                    }
                )
    return issues


def _run_js_pattern_checks(rel_path: str, content: str) -> list[dict]:
    issues: list[dict] = []
    for idx, line in enumerate(content.splitlines(), start=1):
        for rule_id, sev, msg, regex in _JS_SECURITY_REGEXES:
            if regex.search(line):
                issues.append(
                    {
                        "title": f"Insecure JavaScript/TypeScript pattern ({rule_id})",
                        "description": msg,
                        "file_path": rel_path,
                        "line_start": idx,
                        "line_end": idx,
                        "severity": sev,
                        "confidence": "medium",
                        "detection_method": "static_analysis:pattern",
                        "rule_id": rule_id.upper(),
                        "category": "security",
                        "explanation": msg,
                        "recommended_solution": "Use safe DOM APIs or sanitize untrusted HTML with DOMPurify.",
                        "suggested_fix": None,
                    }
                )
    return issues


def _run_ruff(root: Path) -> list[dict]:
    ruff_bin = Path(sys.executable).parent / ("ruff.exe" if sys.platform == "win32" else "ruff")
    cmd = [str(ruff_bin) if ruff_bin.exists() else "ruff", "check", "--output-format", "json", "--no-cache", "."]
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=20, check=False)
        if not proc.stdout.strip():
            return []
        data = json.loads(proc.stdout)
    except Exception as exc:
        logger.warning("Ruff execution skipped/failed: %s", exc)
        return []

    issues: list[dict] = []
    for item in data:
        code = item.get("code") or "RUFF"
        rel = Path(item.get("filename", "")).relative_to(root).as_posix() if item.get("filename") else "unknown"
        loc = item.get("location") or {}
        end_loc = item.get("end_location") or loc
        sev = "high" if code.startswith(("F821", "S")) else ("medium" if code.startswith(("F", "B")) else "low")
        issues.append(
            {
                "title": f"[{code}] {item.get('message', 'Lint issue')[:180]}",
                "description": item.get("message", "Ruff static analysis finding"),
                "file_path": rel,
                "line_start": loc.get("row"),
                "line_end": end_loc.get("row"),
                "severity": sev,
                "confidence": "high",
                "detection_method": "static_analysis:ruff",
                "rule_id": code,
                "category": "security" if code.startswith("S") else "bug",
                "explanation": f"Verified by Ruff deterministic linter rule {code}.",
                "recommended_solution": "Refactor code to satisfy Ruff static rule.",
                "suggested_fix": None,
            }
        )
    return issues


def _run_bandit(root: Path) -> list[dict]:
    bandit_bin = Path(sys.executable).parent / ("bandit.exe" if sys.platform == "win32" else "bandit")
    cmd = [str(bandit_bin) if bandit_bin.exists() else "bandit", "-r", ".", "-f", "json", "-q"]
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=25, check=False)
        if not proc.stdout.strip():
            return []
        data = json.loads(proc.stdout)
    except Exception as exc:
        logger.warning("Bandit execution skipped/failed: %s", exc)
        return []

    issues: list[dict] = []
    for res in data.get("results", []):
        raw_file = res.get("filename", "")
        rel = raw_file.lstrip("./\\").replace("\\", "/")
        sev = str(res.get("issue_severity", "MEDIUM")).lower()
        if sev not in {"critical", "high", "medium", "low", "informational"}:
            sev = "medium"
        conf = str(res.get("issue_confidence", "MEDIUM")).lower()
        if conf not in {"high", "medium", "low"}:
            conf = "medium"
        issues.append(
            {
                "title": f"[{res.get('test_id', 'BANDIT')}] {res.get('test_name', 'Security issue')}",
                "description": res.get("issue_text", "Bandit security finding"),
                "file_path": rel,
                "line_start": res.get("line_number"),
                "line_end": res.get("line_number"),
                "severity": sev,
                "confidence": conf,
                "detection_method": "static_analysis:bandit",
                "rule_id": res.get("test_id"),
                "category": "security",
                "explanation": f"Verified by Bandit security scanner ({res.get('test_id')}): {res.get('issue_text')}",
                "recommended_solution": res.get("more_info") or "Remediate insecure construct.",
                "suggested_fix": None,
            }
        )
    return issues


def _run_semgrep(root: Path) -> list[dict]:
    try:
        proc = subprocess.run(
            ["semgrep", "--config", "auto", "--json", "--quiet", "."],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
    except Exception:
        return []
    issues = []
    for r in data.get("results", []):
        issues.append(
            {
                "title": f"[SEMGREP] {r.get('check_id', 'rule')}",
                "description": r.get("extra", {}).get("message", "Semgrep rule match"),
                "file_path": str(r.get("path", "")).replace("\\", "/"),
                "line_start": r.get("start", {}).get("line"),
                "line_end": r.get("end", {}).get("line"),
                "severity": "medium",
                "confidence": "high",
                "detection_method": "static_analysis:semgrep",
                "rule_id": r.get("check_id"),
                "category": "security",
                "explanation": "Detected by Semgrep rule engine.",
                "recommended_solution": "Review and remediate the flagged pattern.",
                "suggested_fix": None,
            }
        )
    return issues


async def run_bug_and_security_analysis(
    db: AsyncSession,
    repo: Repository,
    user: User,
    *,
    include_ai: bool = True,
    max_ai_files: int = 6,
    preferred_provider: str | None = None,
) -> RepositoryAnalysis:
    """Execute static analysis (Ruff/Bandit/AST) + optional AI reasoning over indexed repository files."""
    start = time.perf_counter()
    analysis = RepositoryAnalysis(
        repository_id=repo.id,
        user_id=user.id,
        analysis_type="bug_security",
        branch=repo.selected_branch,
        commit_sha=repo.last_indexed_commit_sha,
        status="running",
    )
    db.add(analysis)
    await db.commit()
    await db.refresh(analysis)

    try:
        chunks_res = await db.execute(
            select(CodeChunk)
            .where(CodeChunk.repository_id == repo.id, CodeChunk.chunk_type == "file_full")
        )
        file_chunks = chunks_res.scalars().all()
        if not file_chunks:
            # Fallback to symbol chunks if full files weren't cached
            sym_res = await db.execute(select(CodeChunk).where(CodeChunk.repository_id == repo.id))
            grouped: dict[str, list[str]] = {}
            for ch in sym_res.scalars().all():
                grouped.setdefault(ch.file_path, []).append(ch.content)
            files_content = {p: "\n".join(parts) for p, parts in grouped.items()}
        else:
            files_content = {c.file_path: c.content for c in file_chunks}

        if not files_content:
            raise ValueError("Repository has no indexed source files yet. Run repository indexing first.")

        static_findings = analyze_code_snippets_static(files_content)
        ai_findings: list[dict] = []
        prompt_tokens = 0
        completion_tokens = 0
        estimated_cost = 0.0
        ai_note = "AI reasoning skipped."

        if include_ai:
            try:
                provider = get_llm_provider(preferred_provider)
                source_candidates = [
                    (p, txt)
                    for p, txt in files_content.items()
                    if p.endswith((".py", ".ts", ".tsx", ".js", ".jsx")) and "test" not in p.lower()
                ][:max_ai_files]

                if source_candidates:
                    bundle = "\n\n".join(
                        f"=== FILE: {p} ===\n{txt[:4000]}" for p, txt in source_candidates
                    )
                    prompt = (
                        f"Analyze these source files from {repo.full_name} for logic bugs, edge-case crashes, "
                        "null/None dereferences, improper error handling, race conditions, or security flaws.\n"
                        "Only report real issues directly supported by the provided code. Never invent files or line numbers.\n\n"
                        f"{bundle}"
                    )
                    parsed, llm_resp = await provider.generate_structured(
                        prompt,
                        _AIFindingsEnvelope,
                        system_prompt="You are a senior security & reliability engineer. Return structured findings grounded strictly in the provided code.",
                    )
                    prompt_tokens = llm_resp.prompt_tokens
                    completion_tokens = llm_resp.completion_tokens
                    estimated_cost = llm_resp.estimated_cost_usd
                    ai_note = parsed.summary
                    for item in parsed.findings:
                        ai_findings.append(
                            {
                                **item.model_dump(),
                                "detection_method": "ai_reasoning",
                                "rule_id": "AI-AUDIT",
                            }
                        )
            except IntegrationNotConfiguredError as exc:
                ai_note = f"AI reasoning unavailable ({exc.message}); deterministic static analysis completed."
            except Exception as exc:
                logger.warning("AI bug reasoning failed softly: %s", exc)
                ai_note = f"AI reasoning error ({exc}); deterministic static analysis completed."

        all_findings = static_findings + ai_findings
        sev_counts: dict[str, int] = {}
        for f in all_findings:
            sev = f["severity"]
            sev_counts[sev] = sev_counts.get(sev, 0) + 1
            db.add(
                DetectedIssue(
                    analysis_id=analysis.id,
                    repository_id=repo.id,
                    title=f["title"][:255],
                    description=f["description"],
                    file_path=f["file_path"],
                    line_start=f.get("line_start"),
                    line_end=f.get("line_end"),
                    severity=sev,
                    confidence=f.get("confidence", "medium"),
                    detection_method=f["detection_method"],
                    rule_id=f.get("rule_id"),
                    category=f.get("category", "bug"),
                    explanation=f.get("explanation"),
                    recommended_solution=f.get("recommended_solution"),
                    suggested_fix=f.get("suggested_fix"),
                    status="open",
                )
            )

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        analysis.status = "completed"
        analysis.latency_ms = elapsed_ms
        analysis.prompt_tokens = prompt_tokens
        analysis.completion_tokens = completion_tokens
        analysis.estimated_cost_usd = estimated_cost
        analysis.completed_at = utcnow()
        analysis.metrics = {
            "files_scanned": len(files_content),
            "static_findings": len(static_findings),
            "ai_findings": len(ai_findings),
            "severity_distribution": sev_counts,
        }
        analysis.summary = (
            f"Scanned {len(files_content)} files: {len(static_findings)} verified static findings, "
            f"{len(ai_findings)} AI-reasoned findings. {ai_note}"
        )
        await db.commit()
        await db.refresh(analysis)
        return analysis

    except Exception as exc:
        analysis.status = "failed"
        analysis.error_message = str(exc)
        analysis.completed_at = utcnow()
        await db.commit()
        raise
