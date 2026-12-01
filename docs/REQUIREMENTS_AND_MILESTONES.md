# DevPilot AI — Product Requirements & Implementation Milestones

**Tagline:** Understand Code. Detect Problems. Build Better Software.

## 1. Product Overview

DevPilot AI is an autonomous AI-powered software engineering platform that connects to GitHub repositories, builds structural and semantic codebase intelligence, detects bugs and security vulnerabilities using deterministic static analysis + AI reasoning, reviews code changes, generates and safely executes tests in isolation, generates software architecture diagrams, and orchestrates specialized AI agents with full traceability.

## 2. Core Functional Modules

| Module | Scope | Verification Criteria |
| --- | --- | --- |
| **A. Authentication & User Management** | Register, login, logout, refresh tokens, password reset, profile, settings, GitHub OAuth, RBAC, rate limiting | Users register/login securely; passwords hashed; protected routes enforced; rate limits active |
| **B. GitHub Repository Integration** | Connect GitHub, list authorized & public repos, import repo metadata, branches, commits, file tree, refresh, disconnect | Encrypted OAuth token storage; secret files excluded; rate limits & expired tokens handled |
| **C. AI Codebase Intelligence** | Tree-sitter/AST parsing, file classification, symbol & import extraction, chunking, pgvector embeddings, RAG search & Q&A | Grounded answers cite actual files & line ranges; insufficient context stated explicitly |
| **D. Intelligent Bug Detection** | Ruff linting, Bandit security scan, AST/syntax checks, AI-assisted defect reasoning | Verified static findings clearly separated from AI-inferred findings; filter/search UI |
| **E. AI Code Review** | PR, commit, branch comparison, raw diff analysis; structured comments; explicit approval before GitHub publish | Never auto-merges or auto-publishes; displays file/line refs & suggested diffs |
| **F. Automated Test Generation** | Pytest unit/edge/boundary/negative test generation, coverage analysis, isolated Docker execution | Untrusted code never runs on host; clearly distinguishes generated vs executed tests |
| **G. Software Architecture Intelligence** | Component, dependency, API route, DB model extraction; Mermaid diagrams; exportable SVG/MMD | Inferred architecture explicitly labeled vs statically verified relationships |
| **H. Multi-Agent AI System** | Orchestrator + 6 specialist agents (Analyst, Bug, Security, Review, Testing, Docs) | Bounded DAG execution, timeouts, retries, token tracking, persisted step traces |
| **I. Developer Chat Assistant** | Repo-grounded conversational assistant, streaming responses, history, code copy, citations | Never fabricates unretrieved files/lines; supports multi-turn conversations |
| **J. Analytics & Insights** | Real persisted metrics for repos, files, languages, issues, reviews, tests, agents, latency, tokens/cost | Zero fabricated metrics; clean empty states when no data exists |

## 3. Implementation Milestones

1. **Milestone 1 (Phase 1):** Architecture docs, repo structure, Docker Compose (Postgres+pgvector, Redis, Backend, Worker, Frontend), FastAPI & React scaffolds.
2. **Milestone 2 (Phase 2):** Auth (JWT + refresh + sessions + password reset + RBAC) and GitHub OAuth + repository import/explorer APIs.
3. **Milestone 3 (Phase 3):** Tree-sitter/AST parser, incremental file indexer, chunker, pgvector embeddings, RAG search & grounded chat.
4. **Milestone 4 (Phase 4):** Ruff + Bandit + AST static analyzer, AI defect analyzer, Code Review engine + GitHub PR integration.
5. **Milestone 5 (Phase 5):** Pytest generator, isolated Docker test runner, coverage parser, Mermaid architecture generator.
6. **Milestone 6 (Phase 6):** Multi-agent orchestrator + 6 specialist agents + traceable `agent_executions`.
7. **Milestone 7 (Phase 7):** Complete dark-first React + TypeScript + Tailwind + Monaco + Recharts + Mermaid SaaS UI.
8. **Milestone 8 (Phase 8):** Celery + Redis background workers, caching, OpenTelemetry, structured JSON logging, security hardening.
9. **Milestone 9 (Phase 9):** Backend unit/integration/e2e tests, frontend component/integration tests, AI evaluation benchmark & report.
10. **Milestone 10 (Phase 10):** Production Dockerfiles, GitHub Actions CI/CD, AWS deployment guide, final README & verification.
