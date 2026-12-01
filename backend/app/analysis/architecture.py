from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.intelligence.llm_provider import get_llm_provider
from app.models.repository import Repository, RepositoryFile
from app.models.user import User, UserSettings


def _safe_id(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", raw) or "node"


def analyze_repository_architecture(
    db: Session,
    repo: Repository,
    user: User,
    *,
    include_ai_summary: bool = True,
) -> dict[str, Any]:
    files = (
        db.query(RepositoryFile)
        .filter(RepositoryFile.repository_id == repo.id, RepositoryFile.is_excluded.is_(False))
        .all()
    )
    if not files:
        raise AppError(
            400,
            "repository_not_indexed",
            "Index the repository before generating architecture diagrams.",
        )

    components_map: dict[str, dict[str, Any]] = {}
    api_routes: list[dict[str, Any]] = []
    db_models: list[dict[str, Any]] = []
    edges: set[tuple[str, str]] = set()

    for f in files:
        parts = PurePosixPath(f.path).parts
        comp_name = "/".join(parts[:2]) if len(parts) > 2 else (parts[0] if len(parts) > 1 else "root")
        comp = components_map.setdefault(
            comp_name,
            {
                "name": comp_name,
                "file_count": 0,
                "languages": set(),
                "verified": True,
            },
        )
        comp["file_count"] += 1
        comp["languages"].add(f.language)

        ast_data = f.ast_summary or {}
        for r in ast_data.get("api_routes", []):
            api_routes.append({**r, "file_path": f.path})
        for m in ast_data.get("db_models", []):
            db_models.append({**m, "file_path": f.path})
        for imp in ast_data.get("imports", []):
            top_imp = imp.split(".")[0].strip("/")
            if top_imp and top_imp != comp_name:
                for candidate in components_map:
                    if top_imp in candidate and candidate != comp_name:
                        edges.add((comp_name, candidate))

    verified_components = [
        {
            "name": c["name"],
            "file_count": c["file_count"],
            "languages": sorted(c["languages"]),
            "source": "static_ast",
        }
        for c in sorted(components_map.values(), key=lambda x: -x["file_count"])[:20]
    ]

    inferred_relationships = [
        {"from": src, "to": dst, "relation": "imports", "source": "static_import_graph"}
        for src, dst in sorted(edges)[:35]
    ]

    # Build Mermaid Diagrams
    hl_lines = ["flowchart TB", f'    Repo["{repo.full_name} ({repo.selected_branch})"]']
    for comp in verified_components[:10]:
        cid = _safe_id(comp["name"])
        hl_lines.append(f'    {cid}["{comp["name"]} ({comp["file_count"]} files)"]')
        hl_lines.append(f"    Repo --> {cid}")
    high_level_mmd = "\n".join(hl_lines)

    comp_lines = ["flowchart LR"]
    for comp in verified_components[:14]:
        cid = _safe_id(comp["name"])
        comp_lines.append(f'    {cid}["{comp["name"]}"]')
    for rel in inferred_relationships[:25]:
        comp_lines.append(f'    {_safe_id(rel["from"])} -->|imports| {_safe_id(rel["to"])}')
    component_mmd = "\n".join(comp_lines)

    dep_lines = ["graph LR"]
    if inferred_relationships:
        for rel in inferred_relationships[:30]:
            dep_lines.append(f'    {_safe_id(rel["from"])} --> {_safe_id(rel["to"])}')
    else:
        dep_lines.append('    NoEdges["No cross-module imports extracted statically"]')
    dependency_mmd = "\n".join(dep_lines)

    api_lines = ["sequenceDiagram", "    participant Client", "    participant API"]
    if api_routes:
        for r in api_routes[:15]:
            api_lines.append(f'    Client->>API: {r.get("method", "GET")} {r.get("path", "/")}')
            api_lines.append(f'    Note right of API: {r.get("handler", "handler")} ({r.get("file_path", "")})')
    else:
        api_lines.append("    Note over Client,API: No FastAPI/Flask route decorators detected statically")
    api_mmd = "\n".join(api_lines)

    db_lines = ["erDiagram"]
    if db_models:
        for m in db_models[:12]:
            tbl = _safe_id(m.get("table_name") or m.get("class_name", "table"))
            db_lines.append(f"    {tbl} {{")
            for field_name in (m.get("fields") or ["id"])[:8]:
                db_lines.append(f"        string {_safe_id(field_name)}")
            db_lines.append("    }")
    else:
        db_lines.append("    NO_MODELS_DETECTED {")
        db_lines.append("        string note")
        db_lines.append("    }")
    db_mmd = "\n".join(db_lines)

    potential_issues: list[str] = []
    if len(verified_components) > 12:
        potential_issues.append("High top-level module fan-out (>12 directories); verify clear domain boundaries.")
    if not any(f.classification == "test" for f in files):
        potential_issues.append("No test files were indexed in this branch.")

    summary = (
        f"Static architectural extraction identified {len(verified_components)} module groups, "
        f"{len(inferred_relationships)} verified import edges, {len(api_routes)} API routes, "
        f"and {len(db_models)} ORM/data models."
    )

    if include_ai_summary:
        user_settings = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
        try:
            provider = get_llm_provider(
                preferred_provider=user_settings.preferred_ai_provider if user_settings else None,
                preferred_model=user_settings.preferred_model if user_settings else None,
            )
            res = provider.generate(
                system_prompt=(
                    "You are a software architect. Summarize the system architecture concisely using ONLY "
                    "the verified components, routes, and models below. Explicitly distinguish verified facts "
                    "from architectural inferences."
                ),
                user_prompt=(
                    f"Repo: {repo.full_name}\n"
                    f"Components: {verified_components[:12]}\n"
                    f"Routes: {api_routes[:15]}\n"
                    f"Models: {db_models[:10]}"
                ),
                max_tokens=600,
            )
            if res.text.strip():
                summary = res.text.strip()
        except Exception:
            pass

    payload = {
        "repository_id": repo.id,
        "full_name": repo.full_name,
        "summary": summary,
        "verified_components": verified_components,
        "inferred_relationships": inferred_relationships,
        "api_routes": api_routes,
        "db_models": db_models,
        "diagrams": {
            "high_level": high_level_mmd,
            "component": component_mmd,
            "dependency": dependency_mmd,
            "api_interaction": api_mmd,
            "database_er": db_mmd,
        },
        "potential_issues": potential_issues,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }
    repo.architecture_cache = payload
    db.commit()
    return payload
