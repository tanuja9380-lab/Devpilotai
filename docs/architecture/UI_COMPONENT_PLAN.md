# DevPilot AI — UI Component & Navigation Plan

## 1. Visual System
- **Theme:** Dark-first developer SaaS aesthetic (`#09090B` canvas, `#111114` cards, `#18181B` elevated surfaces, `#27272A` 1px borders, `#3B82F6` primary accent, semantic severity badges) with clean Light Mode toggle.
- **Typography:** Inter / system sans for UI, JetBrains Mono / monospace for code, diffs, file paths, and metrics.

## 2. Navigation & Routes

| Sidebar Item | Route | Core Interactive Features |
| --- | --- | --- |
| **Overview** | `/` | KPI cards, GitHub connect CTA, recent repo activity, issue severity chart, recent reviews, agent status, quick actions |
| **Repositories** | `/repositories` & `/repositories/:id` | Connect GitHub, import public/private repos, branch selector, file tree, Monaco read-only code viewer, index/refresh triggers |
| **Code Intelligence** | `/intelligence` | Repo summary, semantic search with line citations, symbol/chunk inspector |
| **Bug Analysis** | `/bugs` | Trigger static/AI scan, severity & detection-method filters, issue drawer with suggested fix & status triage |
| **Code Review** | `/reviews` | Select PR, commit, branch diff, or raw diff; structured review findings; explicit confirmation modal to publish PR comment |
| **Test Generation** | `/tests` | Select file/symbol, generate Pytest cases, view explanation, download `.py`, trigger isolated execution & inspect coverage |
| **Architecture** | `/architecture` | Generate & switch Mermaid diagrams (High-Level, Component, Dependency, API, Database), verified vs inferred badges, export `.mmd`/`.svg` |
| **AI Assistant** | `/assistant` | Repo-scoped chat threads, streaming markdown + highlighted code blocks, copy button, clickable file+line citations |
| **Agent Monitor** | `/agents` | Launch Orchestrator goal, inspect bounded DAG step trace, tool calls, token usage, latency, and failures |
| **Analytics** | `/analytics` | Persisted Recharts visualizations (issues by severity, languages, test pass rate, agent latency, token usage & cost) |
| **Settings** | `/settings` | Profile edit, password update, AI provider & theme settings, GitHub connection status & PAT/OAuth management |
| *(Public Auth)* | `/login`, `/register`, `/forgot-password`, `/oauth/github/callback` | Validated forms, error states, protected route redirects |
