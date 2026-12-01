"""Multi-agent orchestration system built on a bounded LangGraph StateGraph with traceable execution."""

import asyncio
from dataclasses import dataclass
import logging
import operator
import time
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.architecture_analyzer import analyze_repository_architecture
from app.analysis.bug_detector import analyze_code_snippets_static, run_bug_and_security_analysis
from app.analysis.test_generator import generate_tests_for_target
from app.core.config import get_settings
from app.core.exceptions import IntegrationNotConfiguredError
from app.database.base import utcnow
from app.intelligence.llm_provider import estimate_token_cost, get_llm_provider
from app.intelligence.rag import generate_repository_summary
from app.models.agents import AgentExecution
from app.models.repository import CodeChunk, Repository, RepositoryFile
from app.models.user import User

logger = logging.getLogger(__name__)

MAX_ORCHESTRATOR_STEPS = 6
AGENT_STEP_TIMEOUT_SECONDS = 45.0


class OrchestratorState(TypedDict):
    goal: str
    workflow_name: str
    selected_agents: list[str]
    step_index: int
    traces: Annotated[list[dict[str, Any]], operator.add]
    outputs: dict[str, Any]
    prompt_tokens: int
    completion_tokens: int


@dataclass
class AgentContext:
    db: AsyncSession
    repo: Repository
    user: User
    preferred_provider: str | None = None


def select_agents_for_goal(workflow_name: str, goal: str) -> list[str]:
    """Deterministic bounded routing policy for the Orchestrator Agent."""
    if workflow_name == "full_audit":
        return [
            "repository_analyst",
            "bug_detector",
            "security_agent",
            "testing_agent",
            "documentation_agent",
        ]
    if workflow_name == "security_audit":
        return ["repository_analyst", "security_agent", "bug_detector"]
    if workflow_name == "review_and_test":
        return ["repository_analyst", "code_reviewer", "testing_agent"]
    if workflow_name == "documentation":
        return ["repository_analyst", "documentation_agent"]

    # Auto routing based on goal keywords (always bounded & acyclic)
    lower = goal.lower()
    agents = ["repository_analyst"]
    if any(k in lower for k in ("bug", "lint", "crash", "error", "fix", "audit")):
        agents.append("bug_detector")
    if any(k in lower for k in ("sec", "vuln", "auth", "secret", "bandit", "audit")):
        agents.append("security_agent")
    if any(k in lower for k in ("review", "diff", "quality", "refactor")):
        agents.append("code_reviewer")
    if any(k in lower for k in ("test", "pytest", "coverage")):
        agents.append("testing_agent")
    if any(k in lower for k in ("doc", "arch", "diagram", "explain", "summary")):
        agents.append("documentation_agent")
    if len(agents) == 1:
        agents.extend(["bug_detector", "documentation_agent"])
    return agents[:MAX_ORCHESTRATOR_STEPS]


async def _run_with_retry_and_timeout(coro_factory, timeout_sec: float = AGENT_STEP_TIMEOUT_SECONDS):
    """Run an agent step with timeout and single retry on transient failure."""
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            return await asyncio.wait_for(coro_factory(), timeout=timeout_sec)
        except IntegrationNotConfiguredError:
            raise
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(0.3)
    assert last_exc is not None
    raise last_exc


async def _execute_specialist(
    agent_name: str, ctx: AgentContext, goal: str, prior_outputs: dict[str, Any]
) -> dict[str, Any]:
    """Execute one specialist agent using deterministic tools first, then optional AI synthesis."""
    start = time.perf_counter()
    p_tok = 0
    c_tok = 0
    tool_calls: list[str] = []
    status = "completed"
    output: dict[str, Any] = {}

    try:
        if agent_name == "repository_analyst":
            tool_calls.append("read_indexed_files_and_ast")
            summary = await generate_repository_summary(
                ctx.db, ctx.repo, preferred_provider=ctx.preferred_provider
            )
            output = {
                "file_count": summary.get("file_count", 0),
                "languages": summary.get("languages", {}),
                "api_routes_count": len(summary.get("api_routes", [])),
                "db_models": summary.get("db_models", []),
                "summary": summary.get("summary", ""),
            }

        elif agent_name == "bug_detector":
            tool_calls.extend(["ruff_static_check", "python_ast_check"])
            analysis = await run_bug_and_security_analysis(
                ctx.db,
                ctx.repo,
                ctx.user,
                include_ai=True,
                max_ai_files=4,
                preferred_provider=ctx.preferred_provider,
            )
            p_tok = analysis.prompt_tokens
            c_tok = analysis.completion_tokens
            output = {
                "analysis_id": analysis.id,
                "summary": analysis.summary,
                "metrics": analysis.metrics,
            }

        elif agent_name == "security_agent":
            tool_calls.extend(["bandit_security_scan", "secret_regex_scan"])
            chunks_res = await ctx.db.execute(
                select(CodeChunk).where(
                    CodeChunk.repository_id == ctx.repo.id,
                    CodeChunk.chunk_type == "file_full",
                )
            )
            files_map = {c.file_path: c.content for c in chunks_res.scalars().all()}
            static_findings = analyze_code_snippets_static(files_map)
            sec_findings = [f for f in static_findings if f.get("category") == "security"]
            ai_assessment = "Deterministic Bandit and secret-pattern scan completed."
            try:
                provider = get_llm_provider(ctx.preferred_provider)
                tool_calls.append("llm_security_assessment")
                llm_resp = await provider.generate(
                    f"Goal: {goal}\nRepository: {ctx.repo.full_name}\n"
                    f"Deterministic security findings ({len(sec_findings)}): {sec_findings[:12]}\n"
                    "Summarize security posture and prioritized remediations without inventing unverified files.",
                    system_prompt="You are an application security engineer.",
                )
                ai_assessment = llm_resp.content
                p_tok = llm_resp.prompt_tokens
                c_tok = llm_resp.completion_tokens
            except IntegrationNotConfiguredError:
                pass
            output = {
                "security_findings_count": len(sec_findings),
                "top_findings": sec_findings[:10],
                "assessment": ai_assessment,
            }

        elif agent_name == "code_reviewer":
            tool_calls.append("inspect_source_files_for_review")
            files_res = await ctx.db.execute(
                select(CodeChunk)
                .where(CodeChunk.repository_id == ctx.repo.id, CodeChunk.chunk_type == "file_full")
                .limit(3)
            )
            sample_files = files_res.scalars().all()
            if not sample_files:
                output = {"note": "No indexed source files available to review."}
            else:
                try:
                    provider = get_llm_provider(ctx.preferred_provider)
                    tool_calls.append("llm_code_review")
                    snippet_bundle = "\n\n".join(
                        f"File: {f.file_path}\n{f.content[:2500]}" for f in sample_files
                    )
                    llm_resp = await provider.generate(
                        f"Review these files from {ctx.repo.full_name} for maintainability, error handling, and clarity:\n\n{snippet_bundle}",
                        system_prompt="You are a principal code reviewer. Cite only provided files.",
                    )
                    p_tok = llm_resp.prompt_tokens
                    c_tok = llm_resp.completion_tokens
                    output = {"reviewed_files": [f.file_path for f in sample_files], "review": llm_resp.content}
                except IntegrationNotConfiguredError as exc:
                    status = "skipped"
                    output = {"note": exc.message}

        elif agent_name == "testing_agent":
            tool_calls.append("select_python_source_target")
            files_res = await ctx.db.execute(
                select(RepositoryFile).where(
                    RepositoryFile.repository_id == ctx.repo.id,
                    RepositoryFile.language == "python",
                    RepositoryFile.classification == "source",
                )
            )
            py_target = files_res.scalars().first()
            if not py_target:
                output = {"note": "No non-test Python source files found for Pytest generation."}
            else:
                try:
                    tool_calls.append("generate_pytest_suite")
                    gen = await generate_tests_for_target(
                        ctx.db,
                        ctx.repo,
                        ctx.user,
                        target_file=py_target.path,
                        preferred_provider=ctx.preferred_provider,
                    )
                    p_tok = gen.prompt_tokens
                    c_tok = gen.completion_tokens
                    output = {
                        "generated_test_id": gen.id,
                        "target_file": gen.target_file,
                        "test_cases_count": len(gen.test_cases_summary),
                        "explanation": gen.explanation,
                    }
                except IntegrationNotConfiguredError as exc:
                    status = "skipped"
                    output = {"note": exc.message}

        elif agent_name == "documentation_agent":
            tool_calls.append("generate_architecture_and_mermaid")
            arch = await analyze_repository_architecture(
                ctx.db,
                ctx.repo,
                include_ai_summary=True,
                preferred_provider=ctx.preferred_provider,
            )
            output = {
                "components_count": len(arch.get("components", [])),
                "diagrams": list(arch.get("diagrams", {}).keys()),
                "summary": arch.get("summary", ""),
            }
    except Exception as exc:
        status = "failed"
        output = {"error": str(exc)}

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    trace = {
        "agent": agent_name,
        "status": status,
        "tool_calls": tool_calls,
        "duration_ms": elapsed_ms,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "output_preview": str(output)[:400],
    }
    return {"trace": trace, "output": output, "prompt_tokens": p_tok, "completion_tokens": c_tok}


async def run_orchestrated_workflow(
    db: AsyncSession,
    repo: Repository,
    user: User,
    *,
    workflow_name: str,
    goal: str,
    preferred_provider: str | None = None,
) -> AgentExecution:
    """Execute a bounded LangGraph multi-agent workflow and persist full execution trace."""
    start = time.perf_counter()
    selected = select_agents_for_goal(workflow_name, goal)

    execution = AgentExecution(
        user_id=user.id,
        repository_id=repo.id,
        workflow_name=workflow_name,
        goal=goal,
        status="running",
        selected_agents=selected,
        step_traces=[],
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)

    ctx = AgentContext(db=db, repo=repo, user=user, preferred_provider=preferred_provider)

    async def orchestrator_step(state: OrchestratorState) -> dict[str, Any]:
        idx = state["step_index"]
        agent_name = state["selected_agents"][idx]
        res = await _run_with_retry_and_timeout(
            lambda: _execute_specialist(agent_name, ctx, state["goal"], state["outputs"])
        )
        new_outputs = dict(state["outputs"])
        new_outputs[agent_name] = res["output"]
        return {
            "step_index": idx + 1,
            "traces": [res["trace"]],
            "outputs": new_outputs,
            "prompt_tokens": state["prompt_tokens"] + res["prompt_tokens"],
            "completion_tokens": state["completion_tokens"] + res["completion_tokens"],
        }

    def should_continue(state: OrchestratorState) -> Literal["run_step", "finish"]:
        if state["step_index"] < len(state["selected_agents"]) and state["step_index"] < MAX_ORCHESTRATOR_STEPS:
            return "run_step"
        return "finish"

    graph = StateGraph(OrchestratorState)
    graph.add_node("run_step", orchestrator_step)
    graph.set_entry_point("run_step")
    graph.add_conditional_edges("run_step", should_continue, {"run_step": "run_step", "finish": END})
    compiled = graph.compile()

    try:
        final_state = await compiled.ainvoke(
            {
                "goal": goal,
                "workflow_name": workflow_name,
                "selected_agents": selected,
                "step_index": 0,
                "traces": [],
                "outputs": {},
                "prompt_tokens": 0,
                "completion_tokens": 0,
            }
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        settings = get_settings()
        p_tok = final_state["prompt_tokens"]
        c_tok = final_state["completion_tokens"]

        execution.status = "completed"
        execution.step_traces = final_state["traces"]
        execution.final_output = final_state["outputs"]
        execution.latency_ms = elapsed_ms
        execution.prompt_tokens = p_tok
        execution.completion_tokens = c_tok
        execution.estimated_cost_usd = estimate_token_cost(p_tok, c_tok, settings)
        execution.completed_at = utcnow()
        await db.commit()
        await db.refresh(execution)
        return execution
    except Exception as exc:
        execution.status = "failed"
        execution.error_message = str(exc)
        execution.latency_ms = int((time.perf_counter() - start) * 1000)
        execution.completed_at = utcnow()
        await db.commit()
        raise
