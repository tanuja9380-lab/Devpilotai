"""Software architecture analyzer generating verified component graphs and Mermaid diagrams."""

from collections import defaultdict
from pathlib import PurePosixPath
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import IntegrationNotConfiguredError
from app.intelligence.llm_provider import get_llm_provider
from app.models.repository import Repository, RepositoryFile


def _sanitize_mermaid_id(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


async def analyze_repository_architecture(
    db: AsyncSession,
    repo: Repository,
    *,
    include_ai_summary: bool = True,
    preferred_provider: str | None = None,
) -> dict:
    """Analyze indexed repository files to produce component, dependency, API, and ER Mermaid diagrams."""
    files_res = await db.execute(
        select(RepositoryFile)
        .where(RepositoryFile.repository_id == repo.id)
        .order_by(RepositoryFile.path.asc())
    )
    files = files_res.scalars().all()

    if not files:
        return {
            "repository_id": repo.id,
            "indexed": False,
            "summary": "Repository must be indexed before architecture analysis can run.",
            "components": [],
            "dependencies": [],
            "api_routes": [],
            "db_models": [],
            "architectural_notes": [],
            "diagrams": {},
        }

    # Group files by top-level component/package directory
    components: dict[str, dict] = defaultdict(lambda: {"files": 0, "lines": 0, "languages": set()})
    internal_modules: dict[str, str] = {}
    api_routes: list[dict] = []
    db_models: list[str] = []

    for f in files:
        parts = PurePosixPath(f.path).parts
        comp_name = parts[0] if len(parts) > 1 else "root"
        components[comp_name]["files"] += 1
        components[comp_name]["lines"] += f.line_count
        if f.language:
            components[comp_name]["languages"].add(f.language)

        stem = f.path.rsplit(".", 1)[0].replace("/", ".")
        internal_modules[stem] = comp_name

        if f.ast_summary:
            for route in f.ast_summary.get("api_routes", []):
                api_routes.append({"file": f.path, "component": comp_name, **route})
            db_models.extend(f.ast_summary.get("db_models", []))

    # Build verified component dependency edges from parsed imports
    dep_edges: set[tuple[str, str]] = set()
    for f in files:
        parts = PurePosixPath(f.path).parts
        src_comp = parts[0] if len(parts) > 1 else "root"
        imports = (f.ast_summary or {}).get("imports", [])
        for imp in imports:
            imp_norm = imp.lstrip(".")
            for mod_key, dst_comp in internal_modules.items():
                if dst_comp != src_comp and (imp_norm in mod_key or mod_key.endswith(imp_norm)):
                    dep_edges.add((src_comp, dst_comp))

    comp_list = [
        {
            "name": name,
            "file_count": info["files"],
            "line_count": info["lines"],
            "languages": sorted(info["languages"]),
            "verification": "verified_from_filesystem",
        }
        for name, info in sorted(components.items())
    ]

    diagrams = {
        "high_level": _build_high_level_mermaid(repo.name, comp_list, api_routes, db_models),
        "component": _build_component_mermaid(comp_list, sorted(dep_edges)),
        "dependency_graph": _build_dependency_mermaid(comp_list, sorted(dep_edges)),
        "api_interaction": _build_api_mermaid(api_routes),
    }
    unique_models = sorted(set(db_models))
    if unique_models:
        diagrams["database_er"] = _build_er_mermaid(unique_models)

    architectural_notes: list[dict] = [
        {
            "type": "verified",
            "message": f"Detected {len(comp_list)} top-level modules/directories across {len(files)} indexed files.",
        }
    ]
    if len(dep_edges) == 0 and len(comp_list) > 1:
        architectural_notes.append(
            {
                "type": "inferred",
                "message": "No direct cross-directory static imports matched; runtime wiring or relative imports may exist outside parsed AST patterns.",
            }
        )
    if api_routes:
        architectural_notes.append(
            {
                "type": "verified",
                "message": f"Detected {len(api_routes)} HTTP API route handlers via static AST/regex analysis.",
            }
        )
    if unique_models:
        architectural_notes.append(
            {
                "type": "verified",
                "message": f"Detected {len(unique_models)} database model classes ({', '.join(unique_models[:10])}).",
            }
        )

    summary = (
        f"Static architecture analysis across {len(files)} files identified {len(comp_list)} components, "
        f"{len(dep_edges)} cross-component dependencies, {len(api_routes)} API endpoints, and {len(unique_models)} DB models."
    )

    if include_ai_summary:
        try:
            provider = get_llm_provider(preferred_provider)
            prompt = (
                f"Repository: {repo.full_name}\n"
                f"Verified Components: {comp_list}\n"
                f"Verified Dependencies: {sorted(dep_edges)}\n"
                f"Verified API Routes (sample): {api_routes[:15]}\n"
                f"Verified DB Models: {unique_models}\n\n"
                "Provide a concise architectural assessment distinguishing verified structure from any inferred patterns or potential architectural bottlenecks."
            )
            llm_resp = await provider.generate(
                prompt,
                system_prompt="You are a principal software architect. Clearly label inferred observations vs verified facts.",
            )
            summary = llm_resp.content
            architectural_notes.append(
                {
                    "type": "inferred",
                    "message": "Narrative architectural assessment generated by AI from verified static AST metadata.",
                }
            )
        except IntegrationNotConfiguredError:
            pass

    result = {
        "repository_id": repo.id,
        "indexed": True,
        "summary": summary,
        "components": comp_list,
        "dependencies": [{"source": s, "target": t, "verification": "verified_ast_import"} for s, t in sorted(dep_edges)],
        "api_routes": api_routes[:50],
        "db_models": unique_models,
        "architectural_notes": architectural_notes,
        "diagrams": diagrams,
    }
    repo.architecture_cache = result
    await db.commit()
    return result


def _build_high_level_mermaid(
    repo_name: str, components: list[dict], api_routes: list[dict], db_models: list[str]
) -> str:
    lines = ["flowchart TB", f'    Repo["{repo_name} (Verified Layout)"]']
    for c in components[:12]:
        cid = _sanitize_mermaid_id(f"comp_{c['name']}")
        lines.append(f'    {cid}["{c["name"]} ({c["file_count"]} files)"]')
        lines.append(f"    Repo --> {cid}")
    if api_routes:
        lines.append('    API["HTTP API Layer"]')
        lines.append("    Repo --> API")
    if db_models:
        lines.append('    DB[("Database Models")]')
        lines.append("    Repo --> DB")
    return "\n".join(lines)


def _build_component_mermaid(components: list[dict], edges: list[tuple[str, str]]) -> str:
    lines = ["flowchart LR"]
    for c in components[:16]:
        cid = _sanitize_mermaid_id(c["name"])
        lines.append(f'    {cid}["{c["name"]}\\n{c["file_count"]} files"]')
    for src, dst in edges[:30]:
        lines.append(f"    {_sanitize_mermaid_id(src)} --> {_sanitize_mermaid_id(dst)}")
    return "\n".join(lines)


def _build_dependency_mermaid(components: list[dict], edges: list[tuple[str, str]]) -> str:
    lines = ["graph TD"]
    for c in components[:16]:
        cid = _sanitize_mermaid_id(c["name"])
        lines.append(f'    {cid}["{c["name"]}"]')
    if edges:
        for src, dst in edges[:30]:
            lines.append(f"    {_sanitize_mermaid_id(src)} -->|imports| {_sanitize_mermaid_id(dst)}")
    else:
        lines.append('    Note["No cross-module imports detected statically"]')
    return "\n".join(lines)


def _build_api_mermaid(api_routes: list[dict]) -> str:
    lines = ["sequenceDiagram", "    participant Client", "    participant API"]
    if not api_routes:
        lines.append("    Client->>API: No HTTP route decorators detected statically")
        return "\n".join(lines)
    for r in api_routes[:15]:
        handler = r.get("handler", r.get("component", "handler"))
        lines.append(f"    Client->>API: {r.get('method', 'GET')} {r.get('path', '/')} ({handler})")
        lines.append("    API-->>Client: JSON Response")
    return "\n".join(lines)


def _build_er_mermaid(models: list[str]) -> str:
    lines = ["erDiagram"]
    for m in models[:15]:
        lines.append(f"    {_sanitize_mermaid_id(m)} {{")
        lines.append("        string id PK")
        lines.append("    }")
    return "\n".join(lines)
