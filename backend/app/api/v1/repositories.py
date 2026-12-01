"""Repository import, branches, commits, file explorer, and indexing endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_repository
from app.database.session import get_db
from app.intelligence.indexer import index_repository
from app.models.repository import CodeChunk, Repository, RepositoryBranch, RepositoryFile
from app.models.user import User
from app.schemas.github import (
    BranchResponse,
    CommitResponse,
    FileContentResponse,
    FileTreeItem,
    RepositoryImportRequest,
    RepositoryResponse,
)
from app.services import github_service
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/repositories", tags=["Repositories"])


@router.get("", response_model=list[RepositoryResponse])
async def list_repositories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RepositoryResponse]:
    res = await db.execute(
        select(Repository)
        .where(Repository.user_id == current_user.id)
        .order_by(Repository.updated_at.desc())
    )
    return [RepositoryResponse.model_validate(r) for r in res.scalars().all()]


@router.post("/import", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def import_repository(
    payload: RepositoryImportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RepositoryResponse:
    repo = await github_service.import_repository(db, current_user, payload)
    return RepositoryResponse.model_validate(repo)


@router.get("/{repository_id}", response_model=RepositoryResponse)
async def get_repository(
    repo: Repository = Depends(get_owned_repository),
) -> RepositoryResponse:
    return RepositoryResponse.model_validate(repo)


@router.get("/{repository_id}/branches", response_model=list[BranchResponse])
async def get_branches(
    repo: Repository = Depends(get_owned_repository),
    db: AsyncSession = Depends(get_db),
) -> list[BranchResponse]:
    res = await db.execute(
        select(RepositoryBranch)
        .where(RepositoryBranch.repository_id == repo.id)
        .order_by(RepositoryBranch.is_default.desc(), RepositoryBranch.name.asc())
    )
    return [
        BranchResponse(name=b.name, head_commit_sha=b.head_commit_sha, is_default=b.is_default)
        for b in res.scalars().all()
    ]


@router.patch("/{repository_id}/branch", response_model=RepositoryResponse)
async def select_branch(
    branch: str = Query(min_length=1, max_length=120),
    repo: Repository = Depends(get_owned_repository),
    db: AsyncSession = Depends(get_db),
) -> RepositoryResponse:
    res = await db.execute(
        select(RepositoryBranch).where(
            RepositoryBranch.repository_id == repo.id,
            RepositoryBranch.name == branch,
        )
    )
    if not res.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Branch '{branch}' not found.")
    repo.selected_branch = branch
    await db.commit()
    await db.refresh(repo)
    return RepositoryResponse.model_validate(repo)


@router.get("/{repository_id}/commits", response_model=list[CommitResponse])
async def list_commits(
    branch: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    repo: Repository = Depends(get_owned_repository),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CommitResponse]:
    token = await github_service.get_user_github_token(db, current_user)
    return await github_service.fetch_branch_commits(
        repo.full_name, branch or repo.selected_branch, token, limit=limit
    )


@router.get("/{repository_id}/files", response_model=list[FileTreeItem])
async def list_files(
    search: str | None = Query(default=None),
    language: str | None = Query(default=None),
    repo: Repository = Depends(get_owned_repository),
    db: AsyncSession = Depends(get_db),
) -> list[FileTreeItem]:
    query = select(RepositoryFile).where(RepositoryFile.repository_id == repo.id)
    if language:
        query = query.where(RepositoryFile.language == language)
    if search:
        query = query.where(RepositoryFile.path.ilike(f"%{search}%"))
    query = query.order_by(RepositoryFile.path.asc())
    res = await db.execute(query)
    return [FileTreeItem.model_validate(f) for f in res.scalars().all()]


@router.get("/{repository_id}/files/content", response_model=FileContentResponse)
async def get_file_content(
    path: str = Query(min_length=1),
    branch: str | None = Query(default=None),
    repo: Repository = Depends(get_owned_repository),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileContentResponse:
    safe_path = github_service.validate_repo_relative_path(path)
    # Try reconstructing from indexed chunks if already indexed on matching branch
    file_res = await db.execute(
        select(RepositoryFile).where(
            RepositoryFile.repository_id == repo.id,
            RepositoryFile.path == safe_path,
        )
    )
    file_row = file_res.scalar_one_or_none()
    if file_row and branch is None:
        chunk_res = await db.execute(
            select(CodeChunk)
            .where(CodeChunk.file_id == file_row.id)
            .order_by(CodeChunk.start_line.asc())
        )
        chunks = chunk_res.scalars().all()
        if chunks and any(c.chunk_type == "file_full" for c in chunks):
            full_text = next(c.content for c in chunks if c.chunk_type == "file_full")
            return FileContentResponse(
                path=safe_path,
                language=file_row.language,
                line_count=file_row.line_count,
                content=full_text,
                source="index_cache",
            )

    token = await github_service.get_user_github_token(db, current_user)
    content = await github_service.fetch_file_content(
        repo.full_name, safe_path, branch or repo.selected_branch, token
    )
    return FileContentResponse(
        path=safe_path,
        language=file_row.language if file_row else None,
        line_count=len(content.splitlines()),
        content=content,
        source="github_api",
    )


@router.post("/{repository_id}/analyse")
async def analyse_repository(
    force: bool = Query(default=False),
    repo: Repository = Depends(get_owned_repository),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    analysis = await index_repository(db, repo, current_user, force_reindex=force)
    return {
        "analysis_id": analysis.id,
        "repository_id": repo.id,
        "status": analysis.status,
        "summary": analysis.summary,
        "metrics": analysis.metrics,
        "latency_ms": analysis.latency_ms,
    }


@router.post("/{repository_id}/refresh")
async def refresh_repository(
    repo: Repository = Depends(get_owned_repository),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Sync branch metadata first then run incremental index
    await github_service.import_repository(
        db,
        current_user,
        RepositoryImportRequest(full_name=repo.full_name, branch=repo.selected_branch),
    )
    analysis = await index_repository(db, repo, current_user, force_reindex=False)
    return {
        "analysis_id": analysis.id,
        "repository_id": repo.id,
        "status": analysis.status,
        "summary": analysis.summary,
        "metrics": analysis.metrics,
    }


@router.delete("/{repository_id}")
async def delete_repository(
    repo: Repository = Depends(get_owned_repository),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo_id = repo.id
    full_name = repo.full_name
    await db.delete(repo)
    await db.commit()
    await record_audit_log(
        db,
        action="repository.delete",
        resource_type="repository",
        resource_id=repo_id,
        user_id=current_user.id,
        details=f"full_name={full_name}",
    )
    return {"message": f"Repository '{full_name}' disconnected and removed."}
