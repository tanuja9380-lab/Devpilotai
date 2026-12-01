"""Hybrid pgvector + lexical RAG retrieval and grounded developer chat engine."""

from collections.abc import AsyncGenerator
import logging
import time

import numpy as np
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import IntegrationNotConfiguredError
from app.intelligence.llm_provider import get_llm_provider
from app.models.agents import Conversation, Message
from app.models.repository import CodeChunk, CodeEmbedding, Repository, RepositoryFile

logger = logging.getLogger(__name__)


async def semantic_search(
    db: AsyncSession,
    repository_id: str,
    query: str,
    *,
    top_k: int = 8,
    language: str | None = None,
    file_path_prefix: str | None = None,
) -> list[dict]:
    """Retrieve relevant code chunks using pgvector/cosine similarity + lexical fallback."""
    results_by_id: dict[str, dict] = {}

    # 1. Vector similarity search if embeddings exist & AI provider is configured
    try:
        provider = get_llm_provider()
        emb = await provider.embed([query])
        if emb.vectors:
            query_vec = emb.vectors[0]
            dialect_name = db.bind.dialect.name if db.bind else "sqlite"

            if dialect_name == "postgresql" and get_settings().use_pgvector:
                stmt = (
                    select(
                        CodeChunk,
                        CodeEmbedding.embedding.cosine_distance(query_vec).label("distance"),
                    )
                    .join(CodeEmbedding, CodeEmbedding.chunk_id == CodeChunk.id)
                    .where(CodeChunk.repository_id == repository_id)
                )
                if language:
                    stmt = stmt.where(CodeChunk.language == language)
                if file_path_prefix:
                    stmt = stmt.where(CodeChunk.file_path.ilike(f"{file_path_prefix}%"))
                stmt = stmt.order_by("distance").limit(top_k)
                rows = (await db.execute(stmt)).all()
                for chunk, dist in rows:
                    score = max(0.0, 1.0 - float(dist))
                    results_by_id[chunk.id] = _chunk_hit(chunk, score, "vector")
            else:
                stmt = (
                    select(CodeChunk, CodeEmbedding.embedding)
                    .join(CodeEmbedding, CodeEmbedding.chunk_id == CodeChunk.id)
                    .where(CodeChunk.repository_id == repository_id)
                )
                if language:
                    stmt = stmt.where(CodeChunk.language == language)
                if file_path_prefix:
                    stmt = stmt.where(CodeChunk.file_path.ilike(f"{file_path_prefix}%"))
                rows = (await db.execute(stmt)).all()
                q_arr = np.array(query_vec, dtype=np.float32)
                q_norm = float(np.linalg.norm(q_arr)) or 1.0
                scored = []
                for chunk, vec in rows:
                    v_arr = np.array(vec, dtype=np.float32)
                    v_norm = float(np.linalg.norm(v_arr)) or 1.0
                    sim = float(np.dot(q_arr, v_arr) / (q_norm * v_norm))
                    scored.append((chunk, sim))
                scored.sort(key=lambda x: x[1], reverse=True)
                for chunk, sim in scored[:top_k]:
                    results_by_id[chunk.id] = _chunk_hit(chunk, round(sim, 4), "vector")
    except IntegrationNotConfiguredError:
        pass
    except Exception as exc:
        logger.warning("Vector search skipped due to error: %s", exc)

    # 2. Lexical / symbol hybrid retrieval (always supplements and serves when embeddings absent)
    terms = [t.strip() for t in query.split() if len(t.strip()) >= 2][:6]
    stmt = select(CodeChunk).where(
        CodeChunk.repository_id == repository_id,
        CodeChunk.chunk_type != "file_full",
    )
    if language:
        stmt = stmt.where(CodeChunk.language == language)
    if file_path_prefix:
        stmt = stmt.where(CodeChunk.file_path.ilike(f"{file_path_prefix}%"))
    if terms:
        conds = []
        for term in terms:
            conds.append(CodeChunk.content.ilike(f"%{term}%"))
            conds.append(CodeChunk.symbol_name.ilike(f"%{term}%"))
            conds.append(CodeChunk.file_path.ilike(f"%{term}%"))
        stmt = stmt.where(or_(*conds))
    stmt = stmt.limit(top_k * 2)
    lexical_chunks = (await db.execute(stmt)).scalars().all()

    for chunk in lexical_chunks:
        lower_blob = f"{chunk.file_path} {chunk.symbol_name or ''} {chunk.content}".lower()
        matches = sum(1 for t in terms if t.lower() in lower_blob) if terms else 1
        lex_score = round(min(0.95, 0.35 + 0.15 * matches), 4)
        if chunk.id in results_by_id:
            results_by_id[chunk.id]["score"] = round(
                min(1.0, results_by_id[chunk.id]["score"] + 0.15), 4
            )
            results_by_id[chunk.id]["match_type"] = "hybrid"
        else:
            results_by_id[chunk.id] = _chunk_hit(chunk, lex_score, "lexical")

    ranked = sorted(results_by_id.values(), key=lambda x: x["score"], reverse=True)
    return ranked[:top_k]


def _chunk_hit(chunk: CodeChunk, score: float, match_type: str) -> dict:
    return {
        "chunk_id": chunk.id,
        "file_path": chunk.file_path,
        "language": chunk.language,
        "chunk_type": chunk.chunk_type,
        "symbol_name": chunk.symbol_name,
        "start_line": chunk.start_line,
        "end_line": chunk.end_line,
        "content": chunk.content,
        "score": score,
        "match_type": match_type,
    }


async def generate_repository_summary(
    db: AsyncSession, repo: Repository, preferred_provider: str | None = None
) -> dict:
    """Summarize repository structure and generate an AI architecture overview if AI is configured."""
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
            "summary": "Repository has not been indexed yet. Run repository indexing first.",
            "file_count": 0,
            "languages": {},
            "entry_points": [],
            "api_routes": [],
            "db_models": [],
        }

    api_routes: list[dict] = []
    db_models: list[str] = []
    classifications: dict[str, int] = {}
    for f in files:
        classifications[f.classification] = classifications.get(f.classification, 0) + 1
        if f.ast_summary:
            for route in f.ast_summary.get("api_routes", []):
                api_routes.append({"file": f.path, **route})
            db_models.extend(f.ast_summary.get("db_models", []))

    file_list_preview = "\n".join(f"- {f.path} ({f.language or 'unknown'}, {f.line_count} lines)" for f in files[:60])

    summary_text = repo.summary_cache
    if not summary_text:
        try:
            provider = get_llm_provider(preferred_provider)
            prompt = (
                f"Repository: {repo.full_name} (branch: {repo.selected_branch})\n"
                f"Total indexed files: {len(files)}\n"
                f"Languages: {repo.language_breakdown}\n"
                f"Detected DB models: {sorted(set(db_models))}\n"
                f"Detected API routes: {api_routes[:20]}\n"
                f"Files:\n{file_list_preview}\n\n"
                "Provide a concise, grounded architectural summary referencing only the files listed above. "
                "Do not invent files or behavior not visible in the metadata."
            )
            llm_resp = await provider.generate(
                prompt,
                system_prompt="You are a principal software architect summarizing an indexed codebase accurately.",
            )
            summary_text = llm_resp.content
            repo.summary_cache = summary_text
            await db.commit()
        except IntegrationNotConfiguredError:
            summary_text = (
                f"Indexed {len(files)} files across {len(repo.language_breakdown or {})} languages. "
                "Configure an AI provider key (GEMINI_API_KEY or OPENAI_API_KEY) to generate natural-language architecture summaries."
            )

    return {
        "repository_id": repo.id,
        "indexed": True,
        "summary": summary_text,
        "file_count": len(files),
        "total_lines": repo.total_lines,
        "languages": repo.language_breakdown or {},
        "classifications": classifications,
        "api_routes": api_routes[:40],
        "db_models": sorted(set(db_models)),
    }


async def chat_with_repository(
    db: AsyncSession,
    conversation: Conversation,
    user_message: str,
    repo: Repository | None = None,
    preferred_provider: str | None = None,
) -> tuple[Message, Message]:
    """Execute grounded RAG retrieval + LLM answer and persist both user and assistant messages."""
    start = time.perf_counter()
    provider = get_llm_provider(preferred_provider)

    hits: list[dict] = []
    if repo:
        hits = await semantic_search(db, repo.id, user_message, top_k=6)

    history_res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(8)
    )
    recent_history = list(reversed(history_res.scalars().all()))

    user_msg_row = Message(
        conversation_id=conversation.id,
        role="user",
        content=user_message,
    )
    db.add(user_msg_row)
    await db.flush()

    prompt = _build_grounded_chat_prompt(repo, user_message, hits, recent_history)
    system_prompt = (
        "You are DevPilot AI, a senior software engineering assistant. "
        "STRICT GROUNDING RULES: Only cite file paths, symbols, and line numbers present in the Retrieved Repository Context. "
        "If the retrieved context is insufficient to answer confidently, state clearly what is missing and which files need to be indexed or inspected. "
        "Never fabricate file paths, functions, or line numbers."
    )

    llm_resp = await provider.generate(prompt, system_prompt=system_prompt, temperature=0.2)
    elapsed_ms = int((time.perf_counter() - start) * 1000)

    citations = [
        {
            "file_path": h["file_path"],
            "start_line": h["start_line"],
            "end_line": h["end_line"],
            "symbol_name": h["symbol_name"],
            "score": h["score"],
        }
        for h in hits
    ]

    assistant_msg_row = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=llm_resp.content,
        citations=citations,
        prompt_tokens=llm_resp.prompt_tokens,
        completion_tokens=llm_resp.completion_tokens,
        latency_ms=elapsed_ms,
    )
    db.add(assistant_msg_row)
    if conversation.title == "New Conversation":
        conversation.title = user_message[:80]
    await db.commit()
    await db.refresh(user_msg_row)
    await db.refresh(assistant_msg_row)
    return user_msg_row, assistant_msg_row


async def stream_chat_with_repository(
    db: AsyncSession,
    conversation: Conversation,
    user_message: str,
    repo: Repository | None = None,
    preferred_provider: str | None = None,
) -> AsyncGenerator[dict, None]:
    """Stream grounded assistant tokens via SSE events and persist conversation."""
    start = time.perf_counter()
    provider = get_llm_provider(preferred_provider)

    hits: list[dict] = []
    if repo:
        hits = await semantic_search(db, repo.id, user_message, top_k=6)

    history_res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(8)
    )
    recent_history = list(reversed(history_res.scalars().all()))

    user_msg_row = Message(conversation_id=conversation.id, role="user", content=user_message)
    db.add(user_msg_row)
    await db.flush()

    citations = [
        {
            "file_path": h["file_path"],
            "start_line": h["start_line"],
            "end_line": h["end_line"],
            "symbol_name": h["symbol_name"],
            "score": h["score"],
        }
        for h in hits
    ]
    yield {"event": "metadata", "data": {"conversation_id": conversation.id, "citations": citations}}

    prompt = _build_grounded_chat_prompt(repo, user_message, hits, recent_history)
    system_prompt = (
        "You are DevPilot AI. Ground every claim in the Retrieved Repository Context. "
        "Cite exact file paths and line ranges (e.g. `path/file.py:10-42`). "
        "If context is insufficient, state that explicitly."
    )

    chunks_collected: list[str] = []
    try:
        async for delta in provider.stream(prompt, system_prompt=system_prompt):
            chunks_collected.append(delta)
            yield {"event": "token", "data": delta}
    except Exception as exc:
        logger.exception("LLM streaming error: %s", exc)
        yield {"event": "error", "data": {"message": str(exc)}}
        # Persist whatever was streamed before the error
        if chunks_collected:
            full_text = "".join(chunks_collected) + f"\n\n[Stream error: {exc}]"
        else:
            full_text = f"[Stream error: {exc}]"
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        assistant_msg_row = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=full_text,
            citations=citations,
            latency_ms=elapsed_ms,
        )
        db.add(assistant_msg_row)
        if conversation.title == "New Conversation":
            conversation.title = user_message[:80]
        await db.commit()
        return

    full_text = "".join(chunks_collected)
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    assistant_msg_row = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=full_text,
        citations=citations,
        latency_ms=elapsed_ms,
    )
    db.add(assistant_msg_row)
    if conversation.title == "New Conversation":
        conversation.title = user_message[:80]
    await db.commit()
    yield {
        "event": "done",
        "data": {
            "conversation_id": conversation.id,
            "message_id": assistant_msg_row.id,
            "latency_ms": elapsed_ms,
        },
    }


def _build_grounded_chat_prompt(
    repo: Repository | None,
    user_message: str,
    hits: list[dict],
    history: list[Message],
) -> str:
    sections: list[str] = []
    if repo:
        sections.append(
            f"Active Repository: {repo.full_name} (branch: {repo.selected_branch}, indexed files: {repo.file_count})"
        )
    if history:
        hist_str = "\n".join(f"{m.role.upper()}: {m.content[:600]}" for m in history)
        sections.append(f"Recent Conversation:\n{hist_str}")

    if hits:
        ctx_blocks = []
        for idx, h in enumerate(hits, start=1):
            ctx_blocks.append(
                f"[{idx}] {h['file_path']}:{h['start_line']}-{h['end_line']} (symbol: {h['symbol_name'] or 'block'})\n"
                f"```{h['language'] or ''}\n{h['content'][:2200]}\n```"
            )
        sections.append("Retrieved Repository Context:\n" + "\n\n".join(ctx_blocks))
    elif repo:
        sections.append(
            "Retrieved Repository Context: NONE FOUND. No matching indexed code chunks were retrieved for this query."
        )

    sections.append(f"Developer Question: {user_message}")
    return "\n\n".join(sections)
