# DevPilot AI — System Architecture

## 1. Architectural Style

DevPilot AI uses a **modular monolith backend (FastAPI)** paired with **asynchronous background workers (Celery + Redis)**, a **PostgreSQL + pgvector** primary datastore, and a **React + TypeScript + Vite SPA** frontend. This avoids premature microservice overhead while cleanly separating interactive HTTP requests from CPU/network-intensive indexing, static analysis, and multi-agent workflows.

## 2. High-Level System Diagram

```mermaid
flowchart TB
    User["Developer Browser (React + TypeScript + Monaco + Recharts)"]
    API["FastAPI REST API (/api/v1)"]
    Auth["Auth & RBAC Layer (JWT / Refresh / Rate Limiter)"]
    Orch["Multi-Agent Orchestrator (Bounded Workflow + Tracing)"]
    Agents["6 Specialist Agents (Analyst, Bug, Security, Review, Test, Docs)"]
    Static["Deterministic Analysis (Tree-sitter, AST, Ruff, Bandit)"]
    RAG["Codebase Intelligence (Chunker, Embeddings, pgvector Search)"]
    Worker["Celery Background Workers"]
    Sandbox["Isolated Docker Test Runner (--network none, read-only)"]
    PG[("PostgreSQL 16 + pgvector")]
    Redis[("Redis (Broker, Cache, Rate Limits)")]
    GH["GitHub REST API (OAuth & Repo Read/PR Review)"]
    LLM["AI Provider Abstraction (Gemini / OpenAI)"]

    User -->|HTTPS / SSE| API
    API --> Auth
    API --> RAG
    API --> Orch
    API -->|Enqueue async jobs| Redis
    Redis --> Worker
    Worker --> Static
    Worker --> RAG
    Worker --> Orch
    Worker --> Sandbox
    Orch --> Agents
    Agents --> Static
    Agents --> RAG
    Agents --> LLM
    API --> PG
    Worker --> PG
    API --> GH
    Worker --> GH
```

## 3. Backend Module Boundaries

- `app/core/`: Settings validation, structured logging, OpenTelemetry setup, security primitives (hashing, JWT, Fernet encryption, rate limiting).
- `app/database/`: SQLAlchemy engine/session management, base models, Alembic migrations.
- `app/models/`: Normalized ORM entities with ownership & cascade constraints.
- `app/schemas/`: Strict Pydantic v2 request/response DTOs.
- `app/services/`: Business logic for Auth, GitHub API integration, Repositories, Analytics, Audit logging.
- `app/intelligence/`: Tree-sitter / Python AST structural parser, secret-file filter, incremental chunker, embedding pipeline, pgvector RAG retriever, LLM provider abstraction.
- `app/analysis/`: Ruff, Bandit, AST bug detector, PR/diff code reviewer, Pytest generator, isolated Docker test runner, architecture & Mermaid generator.
- `app/agents/`: Orchestrator and 6 specialist agents with deterministic tool registries, bounded turns, timeouts, retries, and execution tracing.
- `app/workers/`: Celery tasks for indexing, bug scans, test generation/execution, and multi-agent runs.
- `app/api/v1/`: Versioned REST routers with dependency-injected auth, RBAC, and repository ownership guards.

## 4. Key Engineering Guarantees

1. **No Fabricated AI or GitHub Data:** Missing `GEMINI_API_KEY`/`OPENAI_API_KEY` or GitHub OAuth credentials surface explicit `503 Integration Not Configured` / setup-required states.
2. **Untrusted Code Isolation:** Repository source files are retrieved via GitHub APIs, parsed syntactically without execution, and optional test execution runs strictly inside ephemeral, network-disabled Docker containers with CPU/memory caps.
3. **Secret Exclusion:** Indexing skips `.env*`, `*.pem`, `*.key`, `*.p12`, `id_rsa*`, `.git/`, `node_modules/`, lockfiles, and binary artifacts.
4. **Incremental Indexing:** File SHA / commit SHA comparisons skip unchanged files to minimize LLM/embedding cost and latency.
