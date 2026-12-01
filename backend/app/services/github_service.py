"""GitHub REST API v3 & OAuth integration with token encryption and secret-file filtering."""

import base64
import logging
import posixpath
from pathlib import PurePosixPath
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ExternalServiceError, IntegrationNotConfiguredError
from app.core.security import decrypt_secret, encrypt_secret, generate_secure_token
from app.database.base import utcnow
from app.models.repository import Repository, RepositoryBranch
from app.models.user import GitHubAccount
from app.models.user import User
from app.schemas.github import (
    BranchResponse,
    CommitResponse,
    GitHubOAuthUrlResponse,
    GitHubRepoItem,
    GitHubStatusResponse,
    RepositoryImportRequest,
)
from app.services.audit_service import record_audit_log

logger = logging.getLogger(__name__)

# In-memory OAuth CSRF state store (short-lived)
_OAUTH_STATES: dict[str, str] = {}

IGNORED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".next",
    "coverage",
    "htmlcov",
}

SENSITIVE_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    "id_rsa",
    "id_ed25519",
    "id_dsa",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "service-account.json",
}

SENSITIVE_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks", ".crt"}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".rar",
    ".woff", ".woff2", ".ttf", ".eot",
    ".exe", ".dll", ".so", ".dylib", ".pyc", ".pyo", ".class", ".wasm",
    ".db", ".sqlite", ".sqlite3", ".lock",
}

MAX_INDEXABLE_FILE_BYTES = 250_000


def validate_repo_relative_path(path: str) -> str:
    """Prevent path traversal and reject unsafe paths."""
    if not path or "\x00" in path or "\\" in path or path.startswith("/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid repository file path.")
    normalized = posixpath.normpath(path)
    if normalized.startswith("..") or normalized == ".":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path traversal is not permitted.")
    return normalized


def is_sensitive_or_ignored_path(path: str, size_bytes: int = 0) -> bool:
    """Return True if a file should be excluded from indexing for security or noise reasons."""
    posix = PurePosixPath(path)
    parts = set(posix.parts)
    if parts & IGNORED_DIRS:
        return True
    filename = posix.name.lower()
    if filename in SENSITIVE_FILENAMES or filename.startswith(".env."):
        return True
    suffix = posix.suffix.lower()
    if suffix in SENSITIVE_EXTENSIONS or suffix in BINARY_EXTENSIONS:
        return True
    if size_bytes > MAX_INDEXABLE_FILE_BYTES:
        return True
    return False


def build_oauth_url(user: User) -> GitHubOAuthUrlResponse:
    """Create a GitHub OAuth authorization URL if OAuth client credentials are configured."""
    settings = get_settings()
    if not settings.is_github_oauth_configured:
        return GitHubOAuthUrlResponse(
            configured=False,
            message="GitHub OAuth is not configured on the server (GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET missing). You can still connect with a Personal Access Token or import public repositories.",
        )

    state = generate_secure_token(24)
    _OAUTH_STATES[state] = user.id
    params = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": settings.github_oauth_redirect_uri,
            "scope": "read:user repo",
            "state": state,
        }
    )
    return GitHubOAuthUrlResponse(
        configured=True,
        authorize_url=f"https://github.com/login/oauth/authorize?{params}",
        state=state,
    )


async def exchange_oauth_code(db: AsyncSession, user: User, code: str, state: str) -> GitHubStatusResponse:
    """Exchange GitHub OAuth authorization code for an access token and store it encrypted."""
    settings = get_settings()
    if not settings.is_github_oauth_configured:
        raise IntegrationNotConfiguredError(
            "github_oauth", "GitHub OAuth client credentials are not configured."
        )

    expected_user = _OAUTH_STATES.pop(state, None)
    if expected_user != user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth state.")

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": settings.github_oauth_redirect_uri,
            },
        )
    if resp.status_code != 200:
        raise ExternalServiceError("github", "Failed to exchange GitHub OAuth code.")
    token_data = resp.json()
    access_token = token_data.get("access_token")
    if not access_token:
        raise ExternalServiceError("github", token_data.get("error_description") or "GitHub OAuth failed.")

    return await connect_with_token(
        db, user, access_token, scopes=token_data.get("scope", "read:user,repo")
    )


async def connect_with_token(
    db: AsyncSession, user: User, access_token: str, scopes: str | None = None
) -> GitHubStatusResponse:
    """Validate a GitHub token live via /user and persist it encrypted."""
    gh_user, resp_scopes = await _fetch_github_user(access_token)
    effective_scopes = scopes or resp_scopes or "pat"
    github_uid = str(gh_user["id"])

    existing_res = await db.execute(
        select(GitHubAccount).where(
            GitHubAccount.user_id == user.id,
            GitHubAccount.github_user_id == github_uid,
        )
    )
    account = existing_res.scalar_one_or_none()
    encrypted = encrypt_secret(access_token)

    if account:
        account.github_login = gh_user["login"]
        account.avatar_url = gh_user.get("avatar_url")
        account.encrypted_access_token = encrypted
        account.scopes = effective_scopes
        account.is_active = True
    else:
        # Deactivate previous accounts for clean active selection
        prev_res = await db.execute(select(GitHubAccount).where(GitHubAccount.user_id == user.id))
        for prev in prev_res.scalars().all():
            prev.is_active = False

        account = GitHubAccount(
            user_id=user.id,
            github_user_id=github_uid,
            github_login=gh_user["login"],
            avatar_url=gh_user.get("avatar_url"),
            encrypted_access_token=encrypted,
            scopes=effective_scopes,
            is_active=True,
        )
        db.add(account)

    await db.commit()
    await db.refresh(account)
    await record_audit_log(
        db,
        action="github.connect",
        resource_type="github_account",
        resource_id=account.id,
        user_id=user.id,
        details=f"login={account.github_login}",
    )

    return GitHubStatusResponse(
        connected=True,
        oauth_configured=get_settings().is_github_oauth_configured,
        github_login=account.github_login,
        avatar_url=account.avatar_url,
        scopes=account.scopes,
        connected_at=account.updated_at,
    )


async def get_github_status(db: AsyncSession, user: User) -> GitHubStatusResponse:
    account = await get_active_github_account(db, user)
    settings = get_settings()
    if not account:
        return GitHubStatusResponse(
            connected=False,
            oauth_configured=settings.is_github_oauth_configured,
        )
    return GitHubStatusResponse(
        connected=True,
        oauth_configured=settings.is_github_oauth_configured,
        github_login=account.github_login,
        avatar_url=account.avatar_url,
        scopes=account.scopes,
        connected_at=account.updated_at,
    )


async def disconnect_github(db: AsyncSession, user: User) -> None:
    res = await db.execute(select(GitHubAccount).where(GitHubAccount.user_id == user.id))
    accounts = res.scalars().all()
    for acc in accounts:
        await db.delete(acc)
    await db.commit()
    await record_audit_log(
        db, action="github.disconnect", resource_type="github_account", user_id=user.id
    )


async def get_active_github_account(db: AsyncSession, user: User) -> GitHubAccount | None:
    res = await db.execute(
        select(GitHubAccount)
        .where(GitHubAccount.user_id == user.id, GitHubAccount.is_active.is_(True))
        .order_by(GitHubAccount.updated_at.desc())
    )
    return res.scalar_one_or_none()


async def get_user_github_token(db: AsyncSession, user: User) -> str | None:
    account = await get_active_github_account(db, user)
    if not account:
        return None
    try:
        return decrypt_secret(account.encrypted_access_token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Stored GitHub token could not be decrypted. Please reconnect your GitHub account.",
        ) from exc


async def list_authorized_repositories(
    db: AsyncSession, user: User, page: int = 1, per_page: int = 30
) -> list[GitHubRepoItem]:
    token = await get_user_github_token(db, user)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No GitHub account connected. Connect GitHub or import a public repository directly.",
        )

    data = await github_request(
        "GET",
        "/user/repos",
        token=token,
        params={"sort": "updated", "per_page": per_page, "page": page, "affiliation": "owner,collaborator,organization_member"},
    )
    return [
        GitHubRepoItem(
            github_repo_id=str(item["id"]),
            owner=item["owner"]["login"],
            name=item["name"],
            full_name=item["full_name"],
            description=item.get("description"),
            html_url=item["html_url"],
            default_branch=item.get("default_branch", "main"),
            primary_language=item.get("language"),
            is_private=bool(item.get("private", False)),
            stargazers_count=int(item.get("stargazers_count", 0)),
            updated_at=item.get("updated_at"),
        )
        for item in data
    ]


async def import_repository(
    db: AsyncSession, user: User, payload: RepositoryImportRequest
) -> Repository:
    """Import repository metadata and branches from GitHub (supports public repos without auth)."""
    token = await get_user_github_token(db, user)
    account = await get_active_github_account(db, user)

    repo_meta = await github_request("GET", f"/repos/{payload.full_name}", token=token)
    default_branch = repo_meta.get("default_branch") or "main"
    selected_branch = payload.branch or default_branch

    branches_data = await github_request(
        "GET", f"/repos/{payload.full_name}/branches", token=token, params={"per_page": 50}
    )
    branch_names = {b["name"] for b in branches_data}
    if selected_branch not in branch_names:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{selected_branch}' not found in {payload.full_name}.",
        )

    existing_res = await db.execute(
        select(Repository).where(
            Repository.user_id == user.id,
            Repository.full_name == repo_meta["full_name"],
        )
    )
    repo = existing_res.scalar_one_or_none()
    if repo:
        repo.description = repo_meta.get("description")
        repo.default_branch = default_branch
        repo.selected_branch = selected_branch
        repo.primary_language = repo_meta.get("language")
        repo.is_private = bool(repo_meta.get("private", False))
        repo.last_synced_at = utcnow()
    else:
        repo = Repository(
            user_id=user.id,
            github_account_id=account.id if account else None,
            github_repo_id=str(repo_meta["id"]),
            owner_name=repo_meta["owner"]["login"],
            name=repo_meta["name"],
            full_name=repo_meta["full_name"],
            description=repo_meta.get("description"),
            html_url=repo_meta["html_url"],
            default_branch=default_branch,
            selected_branch=selected_branch,
            primary_language=repo_meta.get("language"),
            is_private=bool(repo_meta.get("private", False)),
            status="imported",
            last_synced_at=utcnow(),
        )
        db.add(repo)
        await db.flush()

    # Sync branch rows
    existing_branches_res = await db.execute(
        select(RepositoryBranch).where(RepositoryBranch.repository_id == repo.id)
    )
    existing_branches = {b.name: b for b in existing_branches_res.scalars().all()}
    for b in branches_data:
        b_name = b["name"]
        sha = b["commit"]["sha"]
        if b_name in existing_branches:
            existing_branches[b_name].head_commit_sha = sha
            existing_branches[b_name].is_default = b_name == default_branch
        else:
            db.add(
                RepositoryBranch(
                    repository_id=repo.id,
                    name=b_name,
                    head_commit_sha=sha,
                    is_default=b_name == default_branch,
                )
            )

    await db.commit()
    await db.refresh(repo)
    await record_audit_log(
        db,
        action="repository.import",
        resource_type="repository",
        resource_id=repo.id,
        user_id=user.id,
        details=f"full_name={repo.full_name} branch={selected_branch}",
    )
    return repo


async def fetch_branch_commits(
    full_name: str, branch: str, token: str | None, limit: int = 20
) -> list[CommitResponse]:
    data = await github_request(
        "GET",
        f"/repos/{full_name}/commits",
        token=token,
        params={"sha": branch, "per_page": limit},
    )
    commits: list[CommitResponse] = []
    for item in data:
        commit_obj = item.get("commit", {})
        author = commit_obj.get("author") or {}
        sha = item["sha"]
        commits.append(
            CommitResponse(
                sha=sha,
                short_sha=sha[:7],
                message=(commit_obj.get("message") or "").splitlines()[0],
                author_name=author.get("name"),
                author_email=author.get("email"),
                committed_at=author.get("date"),
                html_url=item.get("html_url"),
            )
        )
    return commits


async def fetch_repository_tree(full_name: str, branch: str, token: str | None) -> tuple[str, list[dict]]:
    """Fetch head commit SHA and recursive git tree entries, excluding sensitive/binary paths."""
    branch_data = await github_request("GET", f"/repos/{full_name}/branches/{branch}", token=token)
    commit_sha = branch_data["commit"]["sha"]
    tree_sha = branch_data["commit"]["commit"]["tree"]["sha"]

    tree_data = await github_request(
        "GET",
        f"/repos/{full_name}/git/trees/{tree_sha}",
        token=token,
        params={"recursive": "1"},
    )
    entries = []
    for item in tree_data.get("tree", []):
        if item.get("type") != "blob":
            continue
        path = item["path"]
        size = int(item.get("size") or 0)
        if is_sensitive_or_ignored_path(path, size):
            continue
        entries.append({"path": path, "sha": item["sha"], "size": size})
    return commit_sha, entries


async def fetch_file_content(
    full_name: str, path: str, branch: str, token: str | None
) -> str:
    """Retrieve UTF-8 file text from GitHub Contents API safely."""
    safe_path = validate_repo_relative_path(path)
    if is_sensitive_or_ignored_path(safe_path):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to sensitive or binary repository files is restricted.",
        )

    data = await github_request(
        "GET",
        f"/repos/{full_name}/contents/{safe_path}",
        token=token,
        params={"ref": branch},
    )
    if isinstance(data, list):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path refers to a directory.")

    encoding = data.get("encoding")
    raw_content = data.get("content", "")
    if encoding == "base64":
        try:
            return base64.b64decode(raw_content).decode("utf-8", errors="replace")
        except Exception as exc:
            raise ExternalServiceError("github", f"Unable to decode file {safe_path}.") from exc
    return raw_content


async def fetch_pull_requests(full_name: str, token: str | None, state: str = "open") -> list[dict]:
    return await github_request(
        "GET",
        f"/repos/{full_name}/pulls",
        token=token,
        params={"state": state, "per_page": 25},
    )


async def fetch_pull_request_files(full_name: str, pr_number: int, token: str | None) -> list[dict]:
    return await github_request(
        "GET",
        f"/repos/{full_name}/pulls/{pr_number}/files",
        token=token,
        params={"per_page": 50},
    )


async def fetch_commit_diff(full_name: str, commit_sha: str, token: str | None) -> dict:
    return await github_request("GET", f"/repos/{full_name}/commits/{commit_sha}", token=token)


async def fetch_branch_compare(full_name: str, base: str, head: str, token: str | None) -> dict:
    return await github_request("GET", f"/repos/{full_name}/compare/{base}...{head}", token=token)


async def publish_pr_review(
    full_name: str, pr_number: int, token: str, body: str, event: str = "COMMENT"
) -> dict:
    """Publish a review comment to a GitHub PR (only called after explicit user confirmation)."""
    return await github_request(
        "POST",
        f"/repos/{full_name}/pulls/{pr_number}/reviews",
        token=token,
        json_body={"body": body, "event": event},
    )


async def _fetch_github_user(token: str) -> tuple[dict, str | None]:
    settings = get_settings()
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "DevPilot-AI",
    }
    async with httpx.AsyncClient(base_url=settings.github_api_base_url, timeout=15.0) as client:
        resp = await client.get("/user", headers=headers)
    if resp.status_code == 401:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired GitHub access token.",
        )
    if resp.status_code >= 400:
        raise ExternalServiceError("github", f"GitHub returned status {resp.status_code} validating token.")
    return resp.json(), resp.headers.get("X-OAuth-Scopes")


async def github_request(
    method: str,
    endpoint: str,
    *,
    token: str | None = None,
    params: dict | None = None,
    json_body: dict | None = None,
) -> dict | list:
    """Centralized GitHub REST API wrapper with rate-limit and error handling."""
    settings = get_settings()
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "DevPilot-AI",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        async with httpx.AsyncClient(base_url=settings.github_api_base_url, timeout=20.0) as client:
            resp = await client.request(method, endpoint, headers=headers, params=params, json=json_body)
    except httpx.HTTPError as exc:
        raise ExternalServiceError("github", f"Network error reaching GitHub API: {exc}") from exc

    if resp.status_code == 401:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub credentials are invalid or expired. Please reconnect your GitHub account.",
        )
    if resp.status_code == 403:
        remaining = resp.headers.get("X-RateLimit-Remaining")
        if remaining == "0":
            reset_ts = resp.headers.get("X-RateLimit-Reset", "unknown")
            raise ExternalServiceError(
                "github",
                f"GitHub API rate limit exceeded (reset epoch: {reset_ts}). Connect a GitHub token for higher limits.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied by GitHub for this resource or insufficient token scope.",
        )
    if resp.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requested GitHub repository, branch, or resource was not found (or requires authentication).",
        )
    if resp.status_code >= 400:
        raise ExternalServiceError("github", f"GitHub API error ({resp.status_code}): {resp.text[:250]}")

    return resp.json()
