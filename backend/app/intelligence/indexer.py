"""Incremental repository indexer: fetches changed files, parses AST/Tree-sitter, and generates embeddings."""

import asyncio
from collections import Counter
import logging
import time

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import IntegrationNotConfiguredError
from app.database.base import utcnow
from app.intelligence.llm_provider import get_llm_provider
from app.intelligence.parser import parse_source_file
from app.models.analysis import RepositoryAnalysis
from app.models.repository import CodeChunk, CodeEmbedding, Repository, RepositoryFile
from app.models.user import User
from app.services import github_service

logger = logging.getLogger(__name__)


async def index_repository(
    db: AsyncSession,
    repo: Repository,
    user: User,
    *,
    force_reindex: bool = False,
    max_files: int = 200,
) -> RepositoryAnalysis:
    """Incrementally index repository files, symbols, chunks, and pgvector embeddings."""
    start = time.perf_counter()
    analysis = RepositoryAnalysis(
        repository_id=repo.id,
        user_id=user.id,
        analysis_type="indexing",
        branch=repo.selected_branch,
        status="running",
    )
    db.add(analysis)
    repo.status = "indexing"
    await db.commit()
    await db.refresh(analysis)

    try:
        token = await github_service.get_user_github_token(db, user)
        commit_sha, tree_entries = await github_service.fetch_repository_tree(
            repo.full_name, repo.selected_branch, token
        )
        analysis.commit_sha = commit_sha
        tree_entries = tree_entries[:max_files]

        existing_res = await db.execute(
            select(RepositoryFile).where(RepositoryFile.repository_id == repo.id)
        )
        existing_files = {f.path: f for f in existing_res.scalars().all()}
        remote_paths = {entry["path"] for entry in tree_entries}

        # Remove files deleted upstream
        removed_paths = set(existing_files.keys()) - remote_paths
        for path in removed_paths:
            await db.delete(existing_files[path])

        # Determine changed or new files by blob SHA
        to_process = [
            entry
            for entry in tree_entries
            if force_reindex
            or entry["path"] not in existing_files
            or existing_files[entry["path"]].blob_sha != entry["sha"]
        ]

        semaphore = asyncio.Semaphore(8)

        async def fetch_one(entry: dict) -> tuple[dict, str | None]:
            async with semaphore:
                try:
                    content = await github_service.fetch_file_content(
                        repo.full_name, entry["path"], repo.selected_branch, token
                    )
                    return entry, content
                except Exception as exc:
                    logger.warning("Skipping %s during index: %s", entry["path"], exc)
                    return entry, None

        fetched = await asyncio.gather(*(fetch_one(e) for e in to_process))

        new_chunks_for_embedding: list[CodeChunk] = []
        processed_count = 0
        skipped_unchanged = len(tree_entries) - len(to_process)

        for entry, content in fetched:
            if content is None:
                continue
            parsed = parse_source_file(entry["path"], content)
            file_row = existing_files.get(entry["path"])
            ast_summary = {
                "symbols": parsed.symbols,
                "imports": parsed.imports,
                "api_routes": parsed.api_routes,
                "db_models": parsed.db_models,
            }

            if file_row:
                file_row.blob_sha = entry["sha"]
                file_row.language = parsed.language
                file_row.classification = parsed.classification
                file_row.content_hash = parsed.content_hash
                file_row.size_bytes = entry["size"]
                file_row.line_count = parsed.line_count
                file_row.is_indexed = True
                file_row.ast_summary = ast_summary
                await db.execute(delete(CodeChunk).where(CodeChunk.file_id == file_row.id))
            else:
                file_row = RepositoryFile(
                    repository_id=repo.id,
                    path=entry["path"],
                    language=parsed.language,
                    classification=parsed.classification,
                    blob_sha=entry["sha"],
                    content_hash=parsed.content_hash,
                    size_bytes=entry["size"],
                    line_count=parsed.line_count,
                    is_indexed=True,
                    ast_summary=ast_summary,
                )
                db.add(file_row)
                await db.flush()

            for ch in parsed.chunks:
                chunk_row = CodeChunk(
                    repository_id=repo.id,
                    file_id=file_row.id,
                    file_path=entry["path"],
                    language=parsed.language,
                    chunk_type=ch.chunk_type,
                    symbol_name=ch.symbol_name,
                    start_line=ch.start_line,
                    end_line=ch.end_line,
                    content=ch.content,
                    content_hash=ch.content_hash,
                    metadata_json=ch.metadata,
                )
                db.add(chunk_row)
                await db.flush()
                if ch.chunk_type != "file_full":
                    new_chunks_for_embedding.append(chunk_row)
            processed_count += 1

        # Generate vector embeddings when AI provider is configured
        embeddings_created = 0
        embedding_status = "skipped_ai_not_configured"
        try:
            provider = get_llm_provider()
            if new_chunks_for_embedding:
                texts = [
                    f"File: {c.file_path}\nSymbol: {c.symbol_name or 'module'}\nLines: {c.start_line}-{c.end_line}\n\n{c.content[:3000]}"
                    for c in new_chunks_for_embedding
                ]
                emb_result = await provider.embed(texts)
                for chunk_row, vector in zip(new_chunks_for_embedding, emb_result.vectors, strict=False):
                    db.add(
                        CodeEmbedding(
                            repository_id=repo.id,
                            chunk_id=chunk_row.id,
                            model_name=emb_result.model,
                            embedding=vector,
                        )
                    )
                    embeddings_created += 1
                embedding_status = f"embedded_with_{emb_result.model}"
            else:
                embedding_status = "up_to_date"
        except IntegrationNotConfiguredError:
            embedding_status = "skipped_ai_not_configured"
        except Exception as exc:
            logger.warning("Embedding step failed softly: %s", exc)
            embedding_status = f"embedding_error:{exc}"

        # Recompute repository stats from persisted files
        all_files_res = await db.execute(
            select(RepositoryFile).where(RepositoryFile.repository_id == repo.id)
        )
        all_files = all_files_res.scalars().all()
        lang_counts = Counter(f.language or "other" for f in all_files)

        repo.file_count = len(all_files)
        repo.total_lines = sum(f.line_count for f in all_files)
        repo.language_breakdown = dict(lang_counts)
        repo.last_indexed_commit_sha = commit_sha
        repo.last_synced_at = utcnow()
        repo.status = "indexed"

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        analysis.status = "completed"
        analysis.latency_ms = elapsed_ms
        analysis.completed_at = utcnow()
        analysis.metrics = {
            "total_files": repo.file_count,
            "processed_files": processed_count,
            "skipped_unchanged_files": skipped_unchanged,
            "removed_files": len(removed_paths),
            "embeddings_created": embeddings_created,
            "embedding_status": embedding_status,
        }
        analysis.summary = (
            f"Indexed {repo.file_count} files ({processed_count} updated, {skipped_unchanged} unchanged) "
            f"at commit {commit_sha[:7]}."
        )
        await db.commit()
        await db.refresh(analysis)
        return analysis

    except Exception as exc:
        repo.status = "error"
        analysis.status = "failed"
        analysis.error_message = str(exc)
        analysis.completed_at = utcnow()
        await db.commit()
        raise
