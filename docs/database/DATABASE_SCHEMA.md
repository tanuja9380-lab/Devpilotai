# DevPilot AI — Database Schema & ER Design

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ user_sessions : has
    users ||--o| user_settings : has
    users ||--o{ github_accounts : connects
    users ||--o{ repositories : owns
    users ||--o{ conversations : starts
    users ||--o{ audit_logs : generates

    repositories ||--o{ repository_branches : has
    repositories ||--o{ repository_files : contains
    repositories ||--o{ repository_analyses : undergoes
    repositories ||--o{ pull_requests : tracks
    repositories ||--o{ code_reviews : receives
    repositories ||--o{ generated_tests : owns
    repositories ||--o{ agent_executions : runs
    repositories ||--o{ conversations : scopes

    repository_files ||--o{ code_chunks : splits_into
    code_chunks ||--o| code_embeddings : embeds_as

    repository_analyses ||--o{ detected_issues : finds
    generated_tests ||--o{ test_executions : executes
    conversations ||--o{ messages : contains
```

## 2. Core Tables

| Table | Purpose | Key Constraints & Indexes |
| --- | --- | --- |
| `users` | Registered accounts, Argon2/bcrypt hashes, role (`admin`, `developer`, `viewer`), active/verified flags | `UNIQUE(email)`, `UNIQUE(username)` |
| `user_sessions` | Refresh token hashes, expiry, revocation flag, user-agent/IP metadata | `FK(user_id) ON DELETE CASCADE`, `INDEX(token_hash)` |
| `user_settings` | Theme, default AI provider/model, preferred language, notification toggles | `UNIQUE(user_id)`, `FK(user_id) ON DELETE CASCADE` |
| `github_accounts` | GitHub user ID/login, Fernet-encrypted access token, scopes, token expiry | `FK(user_id) ON DELETE CASCADE`, `UNIQUE(user_id, github_user_id)` |
| `repositories` | Imported GitHub repo metadata, owner/full_name, visibility, default branch, last indexed commit SHA, architecture cache JSON | `FK(user_id) ON DELETE CASCADE`, `UNIQUE(user_id, full_name)` |
| `repository_branches` | Branch names, head commit SHA, is_default flag | `FK(repository_id) ON DELETE CASCADE`, `UNIQUE(repository_id, name)` |
| `repository_files` | Tracked file paths, language, classification, SHA-256/blob SHA, size, line count, parsed AST summary JSON (avoids duplicating full raw repo archives) | `FK(repository_id) ON DELETE CASCADE`, `UNIQUE(repository_id, path)` |
| `code_chunks` | Function/class/module slices with `start_line`, `end_line`, symbol name, content hash, chunk text | `FK(file_id) ON DELETE CASCADE`, `FK(repository_id) ON DELETE CASCADE` |
| `code_embeddings` | `pgvector` embedding vector (`VECTOR(768)` / JSON fallback in SQLite tests), embedding model name | `UNIQUE(chunk_id)`, `FK(chunk_id) ON DELETE CASCADE`, IVFFlat/HNSW index on Postgres |
| `repository_analyses` | Indexing, bug scan, architecture, or full pipeline run status, summary, latency_ms, token counts | `FK(repository_id) ON DELETE CASCADE`, `INDEX(repository_id, analysis_type)` |
| `detected_issues` | Static (`ruff`, `bandit`, `ast`) & AI issues: title, severity, confidence, file_path, lines, explanation, suggested_fix | `FK(analysis_id) ON DELETE CASCADE`, `FK(repository_id) ON DELETE CASCADE`, `INDEX(repository_id, severity)` |
| `pull_requests` | Synced GitHub PRs: number, title, state, base/head branch, author, diff metadata | `FK(repository_id) ON DELETE CASCADE`, `UNIQUE(repository_id, pr_number)` |
| `code_reviews` | AI review of PR, commit, branch diff, or raw diff; summary, findings JSON, published_to_github flag | `FK(repository_id) ON DELETE CASCADE`, `FK(user_id) ON DELETE CASCADE` |
| `generated_tests` | Target file/symbol, framework (`pytest`), generated test code, explanation, expected outcomes | `FK(repository_id) ON DELETE CASCADE`, `FK(user_id) ON DELETE CASCADE` |
| `test_executions` | Isolated execution status (`passed`, `failed`, `error`, `unavailable`), stdout/stderr, coverage %, failure analysis | `FK(generated_test_id) ON DELETE CASCADE` |
| `agent_executions` | Orchestrator/specialist run: goal, agent_name, status, step trace JSON, token usage, estimated cost, latency_ms, error | `FK(user_id) ON DELETE CASCADE`, `FK(repository_id) ON DELETE SET NULL` |
| `conversations` | Developer chat threads optionally scoped to a repository | `FK(user_id) ON DELETE CASCADE`, `FK(repository_id) ON DELETE SET NULL` |
| `messages` | User/assistant messages, grounded source citations JSON, token count | `FK(conversation_id) ON DELETE CASCADE` |
| `audit_logs` | Security & mutating action audit trail (login, repo import, PR review publish, test execution, deletion) | `FK(user_id) ON DELETE SET NULL`, `INDEX(created_at)` |

## 3. Data Retention & Code Storage Policy

- DevPilot AI stores structural file metadata, AST summaries, and chunk slices needed for RAG rather than mirroring full git object stores or binaries.
- Deleting a repository cascades cleanly across branches, files, chunks, embeddings, analyses, issues, reviews, and tests.
- Password reset tokens and revoked `user_sessions` are time-bounded and purgeable via retention cleanup tasks.
