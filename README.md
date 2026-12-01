# DevPilot AI

**Understand Code. Detect Problems. Build Better Software.**

DevPilot AI is a full-stack, production-grade AI-powered software engineering platform that connects to GitHub repositories, understands entire codebases, detects bugs and security vulnerabilities, reviews code changes, generates unit tests, and produces technical documentation.

---

## Architecture

```mermaid
flowchart LR
  Browser["Browser (React + Vite)"]
  Nginx["Nginx reverse proxy"]
  API["FastAPI backend"]
  DB[(PostgreSQL + pgvector)]
  Cache[(Redis)]
  GitHub["GitHub REST API v3"]
  AI["Gemini / OpenAI API"]
  Worker["Celery worker"]

  Browser --> Nginx --> API
  API --> DB
  API --> Cache
  API --> GitHub
  API --> AI
  API --> Worker
  Worker --> DB
  Worker --> AI
  Worker --> GitHub
```

---

## Features

| Module | Description |
|---|---|
| **Authentication** | Register, login, JWT access + refresh tokens, password reset, GitHub OAuth |
| **Repository Integration** | Import public/private GitHub repos, file tree, branch browsing, file viewer |
| **Code Intelligence** | RAG-powered semantic search with file + line citations, codebase Q&A |
| **Bug Detection** | Multi-layer static analysis (Ruff, Bandit) + AI-assisted bug detection |
| **Code Review** | AI review of PRs, commits, and diffs with optional GitHub publishing |
| **Test Generation** | AI-generated Pytest unit, edge-case, and boundary tests with download |
| **Architecture Analysis** | Mermaid diagrams: high-level, component, dependency, API, DB ER |
| **AI Assistant** | SSE-streamed conversational assistant with codebase context |
| **Agent Monitor** | Orchestrated multi-agent workflow execution and trace viewer |
| **Analytics** | Recharts dashboards: severity distribution, language breakdown, token usage |

---

## Tech Stack

**Frontend:** React 18 + TypeScript + Vite + Tailwind CSS + TanStack Query + Zustand + Recharts + Mermaid

**Backend:** Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy (async) + Alembic

**Database:** PostgreSQL + pgvector (SQLite in dev mode)

**AI:** Gemini API (primary) / OpenAI (secondary), LangGraph agent orchestration, RAG with embeddings

**Code Analysis:** Tree-sitter, Ruff, Bandit

**Background:** Celery + Redis

**DevOps:** Docker Compose, GitHub Actions CI

---

## Prerequisites

- Python 3.12+
- Node.js 22+
- Docker + Docker Compose (optional — PostgreSQL + Redis)

---

## Local Development

### 1. Clone and configure

```bash
git clone https://github.com/your-org/devpilot-ai.git
cd devpilot-ai
cp backend/.env.example backend/.env
# Edit backend/.env — add GEMINI_API_KEY at minimum
```

### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -e ".[dev]"
# DB starts automatically on first run (SQLite in dev)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs available at http://localhost:8000/api/docs

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

App available at http://localhost:5173

---

## Docker Compose (full stack)

```bash
cp .env.example .env
# Set GEMINI_API_KEY (or OPENAI_API_KEY) in .env
docker compose up --build
```

Services:
- Frontend: http://localhost:5173
- Backend API: http://localhost:8000/api/docs
- PostgreSQL: port 5432
- Redis: port 6379

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///./devpilot.db` | SQLAlchemy async DSN |
| `SECRET_KEY` | (required) | JWT signing secret — min 32 chars |
| `AI_PROVIDER` | `gemini` | `gemini` or `openai` |
| `GEMINI_API_KEY` | | Google Gemini API key |
| `OPENAI_API_KEY` | | OpenAI API key |
| `GITHUB_CLIENT_ID` | | GitHub OAuth app client ID |
| `GITHUB_CLIENT_SECRET` | | GitHub OAuth app client secret |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `ENVIRONMENT` | `development` | `development`, `staging`, `production` |

---

## Running Tests

```bash
cd backend
pytest tests/ -v --asyncio-mode=auto
```

---

## Security Notes

- Passwords hashed with bcrypt (never stored in plaintext)
- GitHub access tokens encrypted at rest with Fernet
- API keys set server-side only — never exposed to the browser
- Rate limiting on auth and AI endpoints
- Ownership isolation enforced at every data query
- Never auto-publishes GitHub reviews without explicit user confirmation
- Never executes repository code on the host (isolated Docker only)

---

## License

MIT
