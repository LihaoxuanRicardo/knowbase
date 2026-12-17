# KnowBase

[English](README.md) | [简体中文](README.zh-CN.md)

**面向 Markdown / Obsidian 笔记的本地优先个人知识研究 Agent**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.146-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Agent_Orchestration-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

KnowBase 是一个基于 FastAPI 构建的后端服务，用于将用户明确选定的 Markdown / Obsidian 笔记转化为支持语义检索、原文引用校验以及可追踪多轮研究的个人知识库。用户仅上传自己选择的文件——KnowBase 不会扫描本地 Vault，也不会改写原始笔记。

---

## 系统架构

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

## 核心工程亮点

- **增量摄取与事务一致性**
  - 按逻辑 `source` 路径计算正文 SHA-256 指纹：内容未变化时自动跳过；笔记更新时保留原 `document_id`、递增版本号，并在 Embedding 模型与切分参数指纹一致时复用向量。
  - 先生成全部向量再在一个数据库事务中替换正文与片段，失败时保留旧索引；通过数据库锁与版本校验防止旧任务覆盖新版本。
- **混合检索（pgvector + 全文）与引用校验**
  - 融合向量余弦相似度（`pgvector`）、PostgreSQL 全文检索以及中文双字子串匹配，通过 **倒数排序融合（RRF）** 重排，并按 `RETRIEVAL_MIN_SCORE` 与模型/维度指纹过滤。
  - 带引用问答（`POST /api/qa/ask` 与 SSE 流式接口 `GET /api/qa/stream`）会自动剔除模型编造的无效引用编号；无有效证据时直接拒答。
- **LangGraph 研究 Agent 与执行预算护栏**
  - 执行真实多轮研究循环（模型决策 → 调用工具 → 补充检索或结束），严格限定仅暴露**两个只读工具**：`search_knowledgebase(query, top_k)` 与 `query_structured()`（无任意 SQL、文件系统或网络访问权限）。
  - 服务端强制限制最大步数（`AGENT_MAX_STEPS`）、模型调用次数（`AGENT_MAX_MODEL_CALLS`）、Token 预算（`AGENT_MAX_TOKENS`）以及单次/整体超时（`MODEL_TIMEOUT_SEC`、`AGENT_TIMEOUT_SEC`、`JOB_TIMEOUT_SEC`），即使外层超时或取消也会保留已执行轨迹。
- **持久化任务状态与原子限流**
  - PostgreSQL `jobs` 表维护 `pending → processing → done/failed` 状态流转，通过条件 `UPDATE` 领取任务防止重复执行。
  - Redis 实现按客户端 IP 的 1 分钟原子限流（`RATE_LIMIT_ENABLED=true`），错误日志对敏感头与凭据进行脱敏。

---

## 快速开始

### 环境要求

- Python 3.11+（推荐 3.12）
- Docker 与 Docker Compose（用于运行 PostgreSQL 16 + `pgvector` 与 Redis 7）
- OpenAI 协议兼容的对话模型端点（需支持 tool calling）与 1024 维 Embedding 模型端点

### 安装与启动

```bash
git clone https://github.com/LihaoxuanRicardo/knowbase.git
cd knowbase

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# 在 .env 中填入 LLM_BASE_URL、LLM_API_KEY、LLM_MODEL、EMBEDDING_BASE_URL、EMBEDDING_API_KEY、EMBEDDING_MODEL
```

启动本地 PostgreSQL（`5433`）与 Redis（`6379`），执行数据库迁移并启动服务：

```bash
docker compose up -d
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

交互式 Swagger UI 位于 `http://127.0.0.1:8000/docs`（若配置了 `API_TOKEN`，请求需携带 `Authorization: Bearer <API_TOKEN>`）。

### 启动前端工作台（可选）

项目内置轻量级 React + TypeScript 前端（`frontend/`），默认英文界面并支持一键切换中文，提供知识库上传与切分预览、带可点击引用抽屉的 SSE 流式问答以及 LangGraph 研究轨迹面板：

```bash
cd frontend
npm install
npm run dev
# 浏览器打开 http://127.0.0.1:5173（自动将 /api 与 /healthz 代理到 127.0.0.1:8000）
```

---

## 接口概览

| 接口 | 用途 |
| :--- | :--- |
| `GET /healthz` | 进程存活检查（免鉴权） |
| `POST /api/documents/upload` | 解析与切分预览（不写入数据库） |
| `POST /api/documents/ingest` | 上传 `.md` 文件及逻辑 `source` 进行异步摄取（返回 `202`） |
| `GET /api/documents` | 分页获取文档列表（`offset`、`limit` 1–100） |
| `GET /api/documents/{id}/status` | 查询文档状态、版本、片段数及最近任务 ID |
| `POST /api/documents/{id}/retry` | 使用最近一次上传内容重试中断或失败的摄取 |
| `DELETE /api/documents/{id}` | 删除文档正文、片段及关联摄取载荷 |
| `POST /api/qa/ask` | 带原文引用的问答，返回 `{answer, citations}` |
| `GET /api/qa/stream` | 逐 Token 的 SSE 流式输出（`token`、`citations`、`done`、`error`） |
| `POST /api/agent/run` | 提交多轮 LangGraph 研究任务（返回 `202` + `job_id`） |
| `GET /api/agent/jobs/{job_id}` | 轮询研究状态、报告正文、引用、执行步骤与 Token 消耗 |

### 调用示例

```bash
# 1. 摄取一篇 Markdown 笔记
curl -sS -X POST http://127.0.0.1:8000/api/documents/ingest \
  -F 'file=@./examples/note.md' -F 'source=notes/note.md'

# 2. 发起带引用的问答
curl -sS http://127.0.0.1:8000/api/qa/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"比较笔记中的并发控制方案", "top_k":8}'

# 3. 提交多轮研究 Agent 任务
curl -sS http://127.0.0.1:8000/api/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"task":"比较笔记中的三种并发控制方案，说明证据不足之处", "max_steps":8}'
```

---

## 测试与评测

### 单元测试与集成测试

单元测试使用合成笔记与测试替身，无需外部服务或 API Key 即可在 CI 中运行；完整集成测试可针对独立测试 Compose 实例（`55439` / `56389`）验证真实 `pgvector` 与 Redis 行为：

```bash
# 单元测试（无需外部服务）
python -m pytest -q
python -m compileall -q app eval

# 完整集成测试（连接隔离测试库）
docker compose -f docker-compose.test.yml up -d --wait
KNOWBASE_TEST_DATABASE_URL=postgresql+psycopg://knowbase:knowbase_test@127.0.0.1:55439/knowbase_test \
  python -m pytest -q
docker compose -f docker-compose.test.yml down
```

### 回归评测

```bash
python -m eval.runner --dataset eval/datasets/sample_qa.json
```

---

## 已知限制

- **单用户本机定位**：面向个人本机单用户设计，未实现多租户隔离；若部署至公网，需自行补充用户隔离、HTTPS 与可信反向代理配置。
- **进程内后台任务**：采用 FastAPI `BackgroundTasks` 而非分布式持久队列；进程崩溃可能遗留 `pending`/`processing` 状态任务（文档可通过 `/retry` 恢复，研究任务需重新提交）。
- **固定向量维度**：Alembic 迁移中固定为 `1024` 维向量（`vector(1024)`）；更换维度需新建迁移并重建索引。

---

## 开源协议

[MIT](LICENSE)
