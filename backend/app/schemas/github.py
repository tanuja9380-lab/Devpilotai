"""Pydantic schemas for GitHub integration and repository management."""

from datetime import datetime
from pydantic import BaseModel, Field


class GitHubConnectPATRequest(BaseModel):
    access_token: str = Field(min_length=10, max_length=500)


class GitHubOAuthUrlResponse(BaseModel):
    configured: bool
    authorize_url: str | None = None
    state: str | None = None
    message: str | None = None


class GitHubOAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=4)
    state: str = Field(min_length=8)


class GitHubStatusResponse(BaseModel):
    connected: bool
    oauth_configured: bool
    github_login: str | None = None
    avatar_url: str | None = None
    scopes: str | None = None
    connected_at: datetime | None = None


class GitHubRepoItem(BaseModel):
    github_repo_id: str
    owner: str
    name: str
    full_name: str
    description: str | None = None
    html_url: str
    default_branch: str
    primary_language: str | None = None
    is_private: bool
    stargazers_count: int = 0
    updated_at: str | None = None


class RepositoryImportRequest(BaseModel):
    full_name: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    branch: str | None = Field(default=None, max_length=120)


class RepositoryResponse(BaseModel):
    id: str
    owner_name: str
    name: str
    full_name: str
    description: str | None
    html_url: str
    default_branch: str
    selected_branch: str
    primary_language: str | None
    is_private: bool
    status: str
    last_indexed_commit_sha: str | None
    last_synced_at: datetime | None
    file_count: int
    total_lines: int
    language_breakdown: dict | None
    summary_cache: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BranchResponse(BaseModel):
    name: str
    head_commit_sha: str
    is_default: bool


class CommitResponse(BaseModel):
    sha: str
    short_sha: str
    message: str
    author_name: str | None
    author_email: str | None
    committed_at: str | None
    html_url: str | None = None


class FileTreeItem(BaseModel):
    id: str
    path: str
    language: str | None
    classification: str
    size_bytes: int
    line_count: int
    is_indexed: bool
    ast_summary: dict | None = None

    model_config = {"from_attributes": True}


class FileContentResponse(BaseModel):
    path: str
    language: str | None
    line_count: int
    content: str
    source: str
