# DevPilot AI — REST API Design (`/api/v1`)

All endpoints return JSON, validate inputs with Pydantic v2, attach `X-Correlation-ID` response headers, and enforce Bearer JWT authentication unless marked public.

## 1. Standard Error Envelope

```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable description",
    "correlation_id": "uuid",
    "details": []
  }
}
```

## 2. Endpoint Groups

### Health & Observability
- `GET /api/v1/health` — Liveness & dependency status (DB, Redis, AI provider config, Docker isolation availability).

### Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Create user account (rate limited).
- `POST /api/v1/auth/login` — Issue access + refresh tokens (rate limited).
- `POST /api/v1/auth/refresh` — Rotate refresh token via `user_sessions`.
- `POST /api/v1/auth/logout` — Revoke current session.
- `POST /api/v1/auth/password-reset/request` — Generate time-limited reset token.
- `POST /api/v1/auth/password-reset/confirm` — Reset password using token.
- `GET /api/v1/auth/me` — Current authenticated user profile.
- `PATCH /api/v1/auth/me` — Update profile.

### Settings (`/api/v1/settings`)
- `GET /api/v1/settings` — Read user settings + configured integration statuses (never exposes raw secrets).
- `PATCH /api/v1/settings` — Update theme, AI provider preference, model, and preferences.

### GitHub Integration (`/api/v1/github`)
- `GET /api/v1/github/oauth/url` — Generate GitHub OAuth authorization URL with CSRF `state`.
- `POST /api/v1/github/oauth/callback` — Exchange OAuth `code` for encrypted access token.
- `POST /api/v1/github/connect` — Connect via GitHub Personal Access Token (validated live against GitHub `/user`, encrypted at rest).
- `GET /api/v1/github/status` — Connected GitHub account metadata (never returns token).
- `GET /api/v1/github/repositories` — List authorized repositories (paginated).
- `DELETE /api/v1/github/disconnect` — Remove GitHub connection.

### Repositories (`/api/v1/repositories`)
- `GET /api/v1/repositories` — List user's imported repositories.
- `POST /api/v1/repositories/import` — Import authorized or public GitHub repository by `owner/repo` + branch.
- `GET /api/v1/repositories/{id}` — Repository details & latest analysis stats.
- `GET /api/v1/repositories/{id}/branches` — List branches.
- `GET /api/v1/repositories/{id}/commits` — Live recent commits from GitHub for selected branch.
- `GET /api/v1/repositories/{id}/files` — Indexed file tree with classification & language.
- `GET /api/v1/repositories/{id}/files/content` — Fetch file content safely via GitHub API / chunk reconstruction.
- `POST /api/v1/repositories/{id}/analyse` — Trigger incremental parse, chunk, embed, and optional background job.
- `POST /api/v1/repositories/{id}/refresh` — Sync latest branch/commit SHA and re-index changed files.
- `DELETE /api/v1/repositories/{id}` — Disconnect and cascade-delete repository data.

### Code Intelligence & Chat (`/api/v1/intelligence`)
- `POST /api/v1/intelligence/search` — Semantic vector + keyword hybrid search over `code_chunks`.
- `GET /api/v1/intelligence/{repository_id}/summary` — Repository structural & AI summary.
- `GET /api/v1/intelligence/conversations` — List user chat conversations.
- `POST /api/v1/intelligence/conversations` — Create conversation.
- `GET /api/v1/intelligence/conversations/{id}` — Load conversation & messages.
- `DELETE /api/v1/intelligence/conversations/{id}` — Delete conversation.
- `POST /api/v1/intelligence/chat` — RAG-grounded assistant response (supports SSE streaming via `/intelligence/chat/stream`).

### Bug & Security Analysis (`/api/v1/analysis`)
- `POST /api/v1/analysis/bugs` — Run static (Ruff + Bandit + AST) + optional AI bug/security scan.
- `GET /api/v1/analysis/bugs/repository/{repository_id}` — List analyses for a repository.
- `GET /api/v1/analysis/bugs/{analysis_id}` — Get analysis run details.
- `GET /api/v1/analysis/bugs/{analysis_id}/issues` — Paginated/filtered issues (`severity`, `detection_method`, `search`).
- `PATCH /api/v1/analysis/issues/{issue_id}` — Update issue review status (`open`, `acknowledged`, `resolved`, `false_positive`).

### Code Review (`/api/v1/reviews`)
- `GET /api/v1/reviews/repository/{repository_id}/prs` — List GitHub pull requests.
- `POST /api/v1/reviews` — Analyze a PR, commit SHA, branch comparison, or pasted diff.
- `GET /api/v1/reviews` — List past code reviews.
- `GET /api/v1/reviews/{review_id}` — Get review details.
- `POST /api/v1/reviews/{review_id}/publish` — Publish review to GitHub PR **only with explicit `approved: true` confirmation**.

### Testing (`/api/v1/tests`)
- `POST /api/v1/tests/generate` — Generate Pytest tests for selected repository file/symbol.
- `POST /api/v1/tests/execute` — Execute generated tests in isolated Docker sandbox (never on host).
- `GET /api/v1/tests/repository/{repository_id}` — List generated tests & executions.
- `GET /api/v1/tests/{test_id}` — Get test details & execution history.

### Architecture (`/api/v1/architecture`)
- `POST /api/v1/architecture/analyse` — Extract components, dependencies, routes, DB models, and generate Mermaid diagrams.
- `GET /api/v1/architecture/{repository_id}` — Get latest architecture analysis & Mermaid diagrams.

### Multi-Agent Orchestrator (`/api/v1/agents`)
- `POST /api/v1/agents/run` — Execute orchestrator workflow (`auto`, `full_audit`, `security_audit`, `review_and_test`, `documentation`).
- `GET /api/v1/agents/executions` — List traceable agent execution runs.
- `GET /api/v1/agents/executions/{execution_id}` — Detailed step-by-step agent trace, tool calls, tokens, and outputs.

### Analytics (`/api/v1/analytics`)
- `GET /api/v1/analytics/overview` — Real aggregated KPIs, severity counts, language breakdown.
- `GET /api/v1/analytics/repositories` — Per-repository health, issue, and test metrics.
- `GET /api/v1/analytics/usage` — Token consumption, latency, and estimated AI cost over time.
