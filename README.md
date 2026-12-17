# KnowBase

[English](README.md) | [简体中文](README.zh-CN.md)

**Local-First Personal Knowledge & Research Agent for Markdown / Obsidian Notes**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.146-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Agent_Orchestration-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

KnowBase is a FastAPI backend service designed for turning explicitly selected Markdown / Obsidian notes into a searchable, citation-grounded knowledge base with traceable multi-turn research capabilities. Users upload only the notes they choose—KnowBase never scans your local vault and never modifies original files.

---

## Architecture

```mermaid
flowchart LR
    Client["Client / Swagger UI"] --> API["FastAPI Gateway<br/>(Bearer Auth & Redis Rate Limit)"]
    API --> Ingest["Ingestion Pipeline<br/>(Markdown Chunking + SHA-256)"]
    Ingest --> PG[("PostgreSQL + pgvector<br/>(Documents, Chunks, Jobs)")]
    API --> QA["Grounded Q&A / SSE<br/>(Hybrid Search + RRF)"]
    QA --> PG
    API --> Agent["LangGraph Research Agent<br/>(Budget & Trace Guardrails)"]
    Agent -->|"search_knowledgebase<br/>query_structured"| PG
    QA --> LLM["OpenAI-Compatible<br/>LLM & Embedding API"]
    Agent --> LLM
```

---

## Key Engineering Highlights

- **Incremental Ingestion & Transactional Consistency**
  - Computes SHA-256 content fingerprints per logical `source` path; unchanged files are skipped automatically, while updated notes preserve document IDs, increment version numbers, and reuse embeddings when model/chunking fingerprints match.
  - Embeddings are generated before database replacement so failed jobs preserve the previous searchable index. Database-level locks and version checks prevent stale background tasks from overwriting newer versions.
- **Hybrid Retrieval (pgvector + FTS) & Citation Grounding**
  - Combines cosine vector similarity (`pgvector`), PostgreSQL full-text search, and bigram matching via **Reciprocal Rank Fusion (RRF)**, filtered by `RETRIEVAL_MIN_SCORE` and model/dimension fingerprints.
  - Grounded Q&A (`POST /api/qa/ask` and `GET /api/qa/stream` via SSE) strips hallucinated citation indices and returns an insufficient-evidence response when no valid supporting chunks exist.
- **LangGraph Research Agent with Budget Guardrails**
  - Executes multi-step research loops (`model decision -> tool call -> evidence synthesis`) using strictly **two read-only tools**: `search_knowledgebase(query, top_k)` and `query_structured()` (no arbitrary SQL, filesystem, or network access).
  - Enforces server-side caps on total steps (`AGENT_MAX_STEPS`), model calls (`AGENT_MAX_MODEL_CALLS`), token budget (`AGENT_MAX_TOKENS`), and wall-clock timeouts (`MODEL_TIMEOUT_SEC`, `AGENT_TIMEOUT_SEC`, `JOB_TIMEOUT_SEC`). Full execution traces are persisted even on timeout or cancellation.
- **Persistent Job State & Atomic Rate Limiting**
  - PostgreSQL `jobs` table tracks `pending -> processing -> done/failed` transitions using conditional `UPDATE` claims to prevent duplicate execution.
  - Redis enforces per-IP 1-minute atomic rate limiting (`RATE_LIMIT_ENABLED=true`), and error logs sanitize sensitive headers/credentials.

---

## Quick Start

### Prerequisites

- Python 3.11+ (3.12 recommended)
- Docker & Docker Compose (for PostgreSQL 16 + `pgvector` and Redis 7)
- An OpenAI-compatible LLM endpoint (with tool-calling support) and a 1024-dim Embedding endpoint

### Setup & Run

```bash
git clone https://github.com/LihaoxuanRicardo/knowbase.git
cd knowbase

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Fill in LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, EMBEDDING_BASE_URL, EMBEDDING_API_KEY, EMBEDDING_MODEL
```

Start local PostgreSQL (`5433`) and Redis (`6379`), apply Alembic migrations, and launch the API server:

```bash
docker compose up -d
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Interactive Swagger UI is available at `http://127.0.0.1:8000/docs` (requires `Authorization: Bearer <API_TOKEN>` if `API_TOKEN` is configured).

### Launch Web UI (Optional)

A lightweight React + TypeScript frontend (`frontend/`) provides Knowledge Base upload & chunk preview, streaming Q&A with a clickable citation drawer, and a LangGraph execution trace viewer:

```bash
cd frontend
npm install
npm run dev
# Open http://127.0.0.1:5173 (proxies /api and /healthz to 127.0.0.1:8000)
```

---

## API Overview

| Endpoint | Purpose |
| :--- | :--- |
| `GET /healthz` | Liveness probe (exempt from auth) |
| `POST /api/documents/upload` | Parse & chunk preview without database persistence |
| `POST /api/documents/ingest` | Upload `.md` file + logical `source` for async indexing (returns `202`) |
| `GET /api/documents` | Paginated document list (`offset`, `limit` 1–100) |
| `GET /api/documents/{id}/status` | Document status, version, chunk count, and latest job ID |
| `POST /api/documents/{id}/retry` | Retry interrupted/failed ingestion using last uploaded content |
| `DELETE /api/documents/{id}` | Delete document, chunks, and stored ingestion payload |
| `POST /api/qa/ask` | Citation-grounded Q&A returning `{answer, citations}` |
| `GET /api/qa/stream` | Token-by-token SSE streaming (`token`, `citations`, `done`, `error`) |
| `POST /api/agent/run` | Submit multi-turn LangGraph research task (returns `202` + `job_id`) |
| `GET /api/agent/jobs/{job_id}` | Poll research status, final report, citations, steps, and token accounting |

### Example Usage

```bash
# 1. Ingest a Markdown note
curl -sS -X POST http://127.0.0.1:8000/api/documents/ingest \
  -F 'file=@./examples/note.md' -F 'source=notes/note.md'

# 2. Ask a citation-grounded question
curl -sS http://127.0.0.1:8000/api/qa/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Compare the concurrency control approaches in the notes", "top_k":8}'

# 3. Run a multi-step research agent task
curl -sS http://127.0.0.1:8000/api/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"task":"Compare the three concurrency schemes and identify evidence gaps", "max_steps":8}'
```

---

## Testing & Evaluation

### Unit & Integration Tests

Unit tests use synthetic notes and test doubles so they run in CI without external services or API keys. Full PostgreSQL/`pgvector` and Redis integration tests can be run against the isolated test Compose stack (`55439` / `56389`):

```bash
# Unit tests (no external services required)
python -m pytest -q
python -m compileall -q app eval

# Full integration tests with real pgvector + Redis
docker compose -f docker-compose.test.yml up -d --wait
KNOWBASE_TEST_DATABASE_URL=postgresql+psycopg://knowbase:knowbase_test@127.0.0.1:55439/knowbase_test \
  python -m pytest -q
docker compose -f docker-compose.test.yml down
```

### Regression Evaluation

```bash
python -m eval.runner --dataset eval/datasets/sample_qa.json
```

---

## Known Limitations

- **Single-User Local Scope**: Designed as a single-user backend service without multi-tenant isolation; public deployment requires adding user isolation, HTTPS, and trusted reverse-proxy headers.
- **In-Process Background Tasks**: Uses FastAPI `BackgroundTasks` rather than a distributed durable queue; process crashes during execution leave jobs in `pending`/`processing` state (recoverable via `/retry` or resubmission).
- **Fixed Vector Dimension**: Configured for `1024`-dimensional embeddings (`vector(1024)` in Alembic migrations); changing dimensions requires a new migration and re-indexing.

---

## License

[MIT](LICENSE)
