"""Opt-in PostgreSQL/pgvector tests; never connect to a developer's configured database."""
import asyncio
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api import documents as documents_api
from app.core.config import settings
from app.main import app
from app.models import Chunk, Document, Job
from app.services import agent, ingest, rag
from app.tasks import jobs

ROOT = Path(__file__).resolve().parents[1]
TEST_URL = os.environ.get("KNOWBASE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="set KNOWBASE_TEST_DATABASE_URL to enable isolated PostgreSQL integration")


def checked_url():
    url = make_url(TEST_URL)
    if url.host != "127.0.0.1" or url.port != 55439 or not (url.database or "").startswith("knowbase_test"):
        pytest.fail("integration tests only support the task-owned 127.0.0.1:55439/knowbase_test* instance")
    return url


def dsn(url):
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def migrate(url, *arguments):
    env = dict(os.environ, DATABASE_URL=url.render_as_string(hide_password=False))
    result = subprocess.run([sys.executable, "-m", "alembic", *arguments], cwd=ROOT, env=env,
                            text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout + result.stderr


def create_database(suffix):
    base = checked_url()
    name = "knowbase_test_" + suffix + "_" + uuid4().hex[:8]
    with psycopg.connect(dsn(base.set(database="postgres")), autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {} ").format(sql.Identifier(name)))
    return base.set(database=name)


def drop_database(url):
    with psycopg.connect(dsn(url.set(database="postgres")), autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(url.database)))


@pytest.fixture(scope="module")
def migrated_url():
    url = create_database("suite")
    try:
        migrate(url, "upgrade", "head")
        migrate(url, "check")
        yield url
    finally:
        drop_database(url)


@pytest.fixture
def database(monkeypatch, migrated_url):
    with psycopg.connect(dsn(migrated_url), autocommit=True) as conn:
        conn.execute("TRUNCATE chunks, documents, jobs CASCADE")
    engine = create_async_engine(migrated_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    for module in (ingest, rag, jobs, agent, documents_api):
        monkeypatch.setattr(module, "SessionFactory", factory)
    yield factory
    asyncio.run(engine.dispose())


class Embeddings:
    def __init__(self):
        self.document_calls = 0
        self.query_calls = 0
        self.fail = False

    async def aembed_documents(self, texts):
        self.document_calls += 1
        if self.fail:
            raise RuntimeError("private-provider-secret")
        return [[1.0, 0.0] + [0.0] * 1022 for _ in texts]

    async def aembed_query(self, query):
        self.query_calls += 1
        return ([0.0, 1.0] if query == "unrelated" else [1.0, 0.0]) + [0.0] * 1022


@pytest.fixture
def embedding(monkeypatch):
    model = Embeddings()
    monkeypatch.setattr(ingest, "get_embeddings", lambda: model)
    monkeypatch.setattr(rag, "get_embeddings", lambda: model)
    return model


def test_document_http_persistence_pagination_and_delete(database, embedding):
    with TestClient(app) as client:
        created = client.post("/api/documents/ingest", data={"source": "notes/mvcc.md"},
                              files={"file": ("mvcc.md", b"PostgreSQL uses MVCC.", "text/markdown")})
        assert created.status_code == 202, created.text
        receipt = created.json()
        identifier = receipt["document_id"]
        status = client.get(f"/api/documents/{identifier}/status")
        assert status.json()["status"] == "done" and status.json()["chunk_count"] == 1
        listed = client.get("/api/documents?limit=1&offset=0").json()
        assert listed["total"] == 1 and listed["items"][0]["source"] == "notes/mvcc.md"
        duplicate = client.post("/api/documents/ingest", data={"source": "notes/mvcc.md"},
                                files={"file": ("mvcc.md", b"PostgreSQL uses MVCC.", "text/markdown")}).json()
        assert duplicate["unchanged"] is True and duplicate["document_id"] == identifier
        for source in ("../private.md", "/absolute.md", "C:/private.md"):
            invalid = client.post("/api/documents/ingest", data={"source": source},
                                  files={"file": ("n.md", b"text", "text/markdown")})
            assert invalid.status_code == 400
        removed = client.delete(f"/api/documents/{identifier}")
        assert removed.status_code == 200 and removed.json()["deleted_chunks"] == 1
        assert client.get(f"/api/documents/{identifier}/status").status_code == 404
        assert client.get("/api/documents").json()["total"] == 0
    async def check_removed():
        async with database() as session:
            assert await session.scalar(select(func.count()).select_from(Chunk)) == 0
            assert await session.scalar(select(func.count()).select_from(Job)) == 0
    asyncio.run(check_removed())
    assert embedding.document_calls == 1


def test_incremental_failure_preserves_index_and_retry_recovers(database, embedding):
    async def scenario():
        first = await ingest.submit_document("mvcc.md", "old MVCC content")
        await jobs.execute_job(first["job_id"])
        duplicate = await ingest.submit_document("copy.md", "old MVCC content")
        await jobs.execute_job(duplicate["job_id"])
        assert embedding.document_calls == 1  # identical chunks reuse the same-model vectors
        embedding.fail = True
        update = await ingest.submit_document("mvcc.md", "new MVCC content")
        await jobs.execute_job(update["job_id"])
        failed = await jobs.get_job_status(update["job_id"])
        assert failed["status"] == "failed" and "private-provider-secret" not in str(failed)
        async with database() as session:
            document = await session.get(Document, UUID(first["document_id"]))
            assert document.text == "old MVCC content" and document.indexed_at is not None
            assert document.status == "failed"
        found = await rag.search_knowledgebase("MVCC")
        assert any(item["document_id"] == first["document_id"] for item in found)
        embedding.fail = False
        retry = await ingest.retry_document(UUID(first["document_id"]))
        await jobs.execute_job(retry["job_id"])
        async with database() as session:
            document = await session.get(Document, UUID(first["document_id"]))
            assert document.text == "new MVCC content" and document.status == "done"
            chunks = list((await session.scalars(select(Chunk).where(Chunk.document_id == document.id))).all())
            assert [chunk.content for chunk in chunks] == ["new MVCC content"]
        before = embedding.document_calls
        await jobs.execute_job(retry["job_id"])
        assert embedding.document_calls == before
    asyncio.run(scenario())


def test_concurrent_old_job_cannot_overwrite_new_revision(database, monkeypatch):
    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()
        class Delayed(Embeddings):
            async def aembed_documents(self, texts):
                if texts == ["old content"]:
                    entered.set()
                    await release.wait()
                return await super().aembed_documents(texts)
        embedding = Delayed()
        monkeypatch.setattr(ingest, "get_embeddings", lambda: embedding)
        first = await ingest.submit_document("race.md", "old content")
        older = asyncio.create_task(jobs.execute_job(first["job_id"]))
        await asyncio.wait_for(entered.wait(), timeout=2)
        newer = await ingest.submit_document("race.md", "new content")
        await jobs.execute_job(newer["job_id"])
        release.set()
        await older
        async with database() as session:
            document = await session.get(Document, UUID(first["document_id"]))
            assert document.text == "new content" and document.latest_job_id == UUID(newer["job_id"])
        old_status = await jobs.get_job_status(first["job_id"])
        assert old_status["result"]["superseded"] is True
    asyncio.run(scenario())


def test_real_vector_lexical_search_and_model_fingerprint_filter(database, embedding, monkeypatch):
    async def scenario():
        receipt = await ingest.submit_document("mvcc.md", "PostgreSQL MVCC 多版本并发控制")
        await jobs.execute_job(receipt["job_id"])
        found = await rag.search_knowledgebase("多版本并发控制")
        assert found and found[0]["source"] == "mvcc.md"
        assert found[0]["content"] == "PostgreSQL MVCC 多版本并发控制"
        assert await rag.search_knowledgebase("unrelated") == []
        monkeypatch.setattr(settings, "embedding_model", "different-model")
        assert await rag.search_knowledgebase("MVCC") == []
    asyncio.run(scenario())


def test_existing_data_migration_and_reversible_duplicate_sources():
    url = create_database("migration")
    try:
        migrate(url, "upgrade", "0001")
        identifier = uuid4()
        with psycopg.connect(dsn(url), autocommit=True) as conn:
            conn.execute("INSERT INTO documents(id,title,source_type) VALUES (%s,'old','upload')", (identifier,))
            conn.execute("INSERT INTO chunks(id,document_id,chunk_index,content) VALUES (%s,%s,0,'retained')", (uuid4(), identifier))
        migrate(url, "upgrade", "b82eb4e8cbde")
        with psycopg.connect(dsn(url), autocommit=True) as conn:
            conn.execute("INSERT INTO documents(id,title,source_type,source,text,content_hash) VALUES (%s,'duplicate','upload',%s,'','x')", (uuid4(), "legacy:" + str(identifier)))
        migrate(url, "upgrade", "head")
        with psycopg.connect(dsn(url)) as conn:
            assert conn.execute("SELECT count(*), count(DISTINCT source) FROM documents").fetchone() == (2, 2)
            assert conn.execute("SELECT content FROM chunks WHERE document_id=%s", (identifier,)).fetchone() == ("retained",)
        migrate(url, "downgrade", "b82eb4e8cbde")
        with psycopg.connect(dsn(url)) as conn:
            assert conn.execute("SELECT count(*), count(DISTINCT source) FROM documents").fetchone() == (2, 1)
        migrate(url, "upgrade", "head")
        migrate(url, "check")
    finally:
        drop_database(url)


def test_real_redis_atomic_rate_limit_and_expiry(monkeypatch):
    import hashlib
    import time
    from redis.asyncio import Redis
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:56389/0")
    host = "knowbase-test-" + uuid4().hex
    with TestClient(app, client=(host, 50000)) as client:
        assert client.post("/api/qa/ask", json={"question": " "}).status_code == 422
        assert client.post("/api/qa/ask", json={"question": " "}).status_code == 429
    async def inspect_window():
        client = Redis.from_url(settings.redis_url)
        key = f"knowbase:rate:{hashlib.sha256(host.encode()).hexdigest()}:{int(time.time()) // 60}"
        try:
            assert await client.get(key) == b"2"
            assert 0 < await client.ttl(key) <= 120
        finally:
            await client.delete(key)
            await client.aclose()
    asyncio.run(inspect_window())


def test_duplicate_job_claim_and_delete_during_ingestion(database, monkeypatch):
    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()
        class Delayed(Embeddings):
            async def aembed_documents(self, texts):
                if texts == ["delete in flight"]:
                    entered.set()
                    await release.wait()
                return await super().aembed_documents(texts)
        model = Delayed()
        monkeypatch.setattr(ingest, "get_embeddings", lambda: model)
        receipt = await ingest.submit_document("delete.md", "initial content")
        await asyncio.gather(jobs.execute_job(receipt["job_id"]), jobs.execute_job(receipt["job_id"]))
        assert model.document_calls == 1
        update = await ingest.submit_document("delete.md", "delete in flight")
        running = asyncio.create_task(jobs.execute_job(update["job_id"]))
        await asyncio.wait_for(entered.wait(), timeout=2)
        assert await ingest.delete_document_chunks(UUID(receipt["document_id"])) == 1
        release.set()
        await running
        async with database() as session:
            assert await session.get(Document, UUID(receipt["document_id"])) is None
            assert await session.scalar(select(func.count()).select_from(Chunk)) == 0
            assert await session.scalar(select(func.count()).select_from(Job)) == 0
    asyncio.run(scenario())


def test_failed_agent_trace_is_persisted_and_other_job_kinds_are_hidden(database, monkeypatch):
    async def failed_agent(**kwargs):
        return {"status": "failed", "result": "预算耗尽", "citations": [],
                "steps": [{"step": 1, "tool": "model", "error": "step_budget_exceeded"}],
                "error": {"code": "step_budget_exceeded", "message": "预算耗尽"}}
    monkeypatch.setattr(agent, "run_agent", failed_agent)
    async def scenario():
        receipt = await jobs.create_job("agent", {"task": "synthetic", "max_steps": 1})
        await jobs.execute_job(receipt["job_id"])
        status = await jobs.get_job_status(receipt["job_id"])
        assert status["status"] == "failed" and status["error"] == "预算耗尽"
        assert status["steps"] == status["result"]["steps"]
        assert status["finished_at"] is not None
        other = await jobs.create_job("ingest", {"synthetic": True})
        return receipt["job_id"], other["job_id"]
    identifier, other = asyncio.run(scenario())
    with TestClient(app) as client:
        assert client.get(f"/api/agent/jobs/{identifier}").json()["status"] == "failed"
        assert client.get(f"/api/agent/jobs/{other}").status_code == 404


def test_cancelled_agent_job_keeps_cancellation_and_failed_status(database, monkeypatch):
    async def scenario():
        entered = asyncio.Event()
        async def waiting(**kwargs):
            entered.set()
            await asyncio.sleep(30)
        monkeypatch.setattr(agent, "run_agent", waiting)
        receipt = await jobs.create_job("agent", {"task": "synthetic"})
        running = asyncio.create_task(jobs.execute_job(receipt["job_id"]))
        await asyncio.wait_for(entered.wait(), timeout=2)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        status = await jobs.get_job_status(receipt["job_id"])
        assert status["status"] == "failed"
        assert status["finished_at"] is not None
        assert "取消" in status["error"]
    asyncio.run(scenario())


@pytest.mark.parametrize("stop_reason", ["timeout", "cancel"])
def test_outer_job_timeout_preserves_live_langgraph_trace(database, monkeypatch, stop_reason):
    from langchain_core.messages import AIMessage
    monkeypatch.setattr(settings, "job_timeout_sec", 0.05 if stop_reason == "timeout" else 1)
    monkeypatch.setattr(settings, "agent_timeout_sec", 1)
    monkeypatch.setattr(settings, "model_timeout_sec", 2)
    monkeypatch.setattr(settings, "agent_max_tokens", 100000)
    class ResearchChat:
        def __init__(self):
            self.calls = 0
            self.entered = None
        def bind_tools(self, tools):
            return self
        async def ainvoke(self, messages, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return AIMessage(content="", tool_calls=[{
                    "name": "search_knowledgebase", "args": {"query": "synthetic MVCC"},
                    "id": "outer-timeout-search", "type": "tool_call",
                }])
            if self.entered is not None:
                self.entered.set()
            await asyncio.sleep(30)
    chat = ResearchChat()
    async def search(**kwargs):
        return [{"document_id": "synthetic", "chunk_index": 0, "citation_id": 1,
                 "source": "synthetic.md", "content": "MVCC synthetic evidence"}]
    monkeypatch.setattr(agent, "get_chat_model", lambda: chat)
    monkeypatch.setattr(agent, "search_knowledgebase", search)
    async def scenario():
        receipt = await jobs.create_job("agent", {"task": "研究 MVCC", "max_steps": 8})
        if stop_reason == "timeout":
            await jobs.execute_job(receipt["job_id"])
        else:
            chat.entered = asyncio.Event()
            running = asyncio.create_task(jobs.execute_job(receipt["job_id"]))
            await asyncio.wait_for(chat.entered.wait(), timeout=0.5)
            running.cancel()
            with pytest.raises(asyncio.CancelledError):
                await running
        status = await jobs.get_job_status(receipt["job_id"])
        assert status["status"] == "failed"
        assert ("时间预算" if stop_reason == "timeout" else "取消") in status["error"]
        assert status["finished_at"] is not None
        trace = status["steps"]
        assert [step["tool"] for step in trace] == ["model", "search_knowledgebase", "model"]
        assert "MVCC synthetic evidence" in trace[1]["output"]
        assert "取消" in trace[-1]["error"] or "超时" in trace[-1]["error"]
        assert all(step["duration_ms"] >= 0 for step in trace)
        assert trace[-1]["duration_ms"] > 0
        assert chat.calls == 2
    asyncio.run(scenario())
