import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk

from app.core.config import settings
from app.core.errors import ServiceError
from app.main import app
from app.services import agent, rag

EVIDENCE = [{"document_id": "doc-1", "chunk_index": 0, "source": "notes/a.md",
             "content": "PostgreSQL uses MVCC.", "citation_id": 1}]


class Chat:
    def __init__(self, responses, delay=0):
        self.responses = iter(responses)
        self.calls = 0
        self.delay = delay

    def bind_tools(self, tools):
        assert {x["function"]["name"] for x in tools} == {"search_knowledgebase", "query_structured"}
        return self

    async def ainvoke(self, messages, **kwargs):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        return next(self.responses)


def tool_message(name="search_knowledgebase", args=None, identifier="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args if args is not None else {"query": "MVCC"},
                                              "id": identifier, "type": "tool_call"}])


def test_no_evidence_does_not_call_model(monkeypatch):
    async def empty(*args, **kwargs):
        return []
    monkeypatch.setattr(rag, "search_knowledgebase", empty)
    monkeypatch.setattr(rag, "get_chat_model", lambda: pytest.fail("empty evidence must not call LLM"))
    assert asyncio.run(rag.answer("MVCC?")) == {"answer": rag.INSUFFICIENT_EVIDENCE, "citations": []}


def test_qa_only_returns_real_cited_evidence(monkeypatch):
    async def search(*args, **kwargs):
        return EVIDENCE
    monkeypatch.setattr(rag, "search_knowledgebase", search)
    monkeypatch.setattr(rag, "get_chat_model", lambda: Chat([AIMessage(content="MVCC [1]. invented [99].")]))
    result = asyncio.run(rag.answer("MVCC?"))
    assert result["citations"] == EVIDENCE
    assert "[99]" not in result["answer"]
    assert "[1]" in result["answer"]
    assert rag.cited_answer("unsupported [99]", EVIDENCE) == (rag.INSUFFICIENT_EVIDENCE, [])


def test_qa_model_errors_do_not_expose_upstream_data(monkeypatch):
    async def search(*args, **kwargs):
        return EVIDENCE
    class Broken:
        async def ainvoke(self, *args):
            raise RuntimeError("secret-provider-key")
    monkeypatch.setattr(rag, "search_knowledgebase", search)
    monkeypatch.setattr(rag, "get_chat_model", Broken)
    with pytest.raises(ServiceError) as raised:
        asyncio.run(rag.answer("MVCC?"))
    assert raised.value.status_code == 502
    assert "secret-provider-key" not in str(raised.value)


def test_sse_streams_deltas_and_validates_split_references(monkeypatch):
    async def search(*args, **kwargs):
        return EVIDENCE
    class StreamingChat:
        async def astream(self, *args):
            for delta in ["PostgreSQL ", "MVCC [", "1]", ". [9", "9]"]:
                yield AIMessageChunk(content=delta)
    monkeypatch.setattr(rag, "search_knowledgebase", search)
    monkeypatch.setattr(rag, "get_chat_model", StreamingChat)
    async def collect():
        return [frame async for frame in rag.stream_answer("MVCC?")]
    frames = asyncio.run(collect())
    tokens = [json.loads(frame.split("data: ")[1]) for frame in frames if frame.startswith("event: token")]
    assert len(tokens) >= 2
    text = "".join(token["text"] for token in tokens)
    assert "[1]" in text and "[99]" not in text
    assert frames[-2].startswith("event: citations")
    assert frames[-1].startswith("event: done")


def test_sse_errors_are_events_without_secret(monkeypatch):
    async def broken(*args):
        raise RuntimeError("upstream-secret")
    monkeypatch.setattr(rag, "search_knowledgebase", broken)
    async def collect():
        return [frame async for frame in rag.stream_answer("MVCC?")]
    frames = asyncio.run(collect())
    assert len(frames) == 1 and frames[0].startswith("event: error")
    assert "upstream-secret" not in frames[0]


def test_agent_actual_graph_multiple_tools_and_evidence(monkeypatch):
    monkeypatch.setattr(settings, "agent_max_tokens", 100000)
    chat = Chat([tool_message(), tool_message("query_structured", {}, "call-2"), AIMessage(content="Uses MVCC [1]")])
    async def search(**kwargs):
        return EVIDENCE
    async def stats():
        return {"documents": 1, "chunks": 1}
    monkeypatch.setattr(agent, "get_chat_model", lambda: chat)
    monkeypatch.setattr(agent, "search_knowledgebase", search)
    monkeypatch.setattr(agent, "query_structured", stats)
    result = asyncio.run(agent.run_agent("研究 MVCC", 8))
    assert result["status"] == "done"
    assert result["citations"] == EVIDENCE
    assert [step["tool"] for step in result["steps"]] == ["model", "search_knowledgebase", "model", "query_structured", "model"]
    assert all(step["duration_ms"] >= 0 for step in result["steps"])
    assert chat.calls == 3


@pytest.mark.parametrize("budget_type,expected", [("steps", "step_budget_exceeded"), ("calls", "model_budget_exceeded"), ("tokens", "token_budget_exceeded")])
def test_agent_budget_failure_keeps_trace(monkeypatch, budget_type, expected):
    chat = Chat([tool_message(), AIMessage(content="MVCC [1]")])
    async def search(**kwargs):
        return EVIDENCE
    monkeypatch.setattr(agent, "get_chat_model", lambda: chat)
    monkeypatch.setattr(agent, "search_knowledgebase", search)
    if budget_type == "calls":
        monkeypatch.setattr(settings, "agent_max_model_calls", 1)
    if budget_type == "tokens":
        monkeypatch.setattr(settings, "agent_max_tokens", 1)
    result = asyncio.run(agent.run_agent("MVCC", 1 if budget_type == "steps" else 8))
    assert result["status"] == "failed" and result["error"]["code"] == expected
    assert result["citations"] == []
    if budget_type != "tokens":
        assert result["steps"]


def test_agent_timeout_keeps_failed_step(monkeypatch):
    monkeypatch.setattr(settings, "agent_timeout_sec", 0.01)
    monkeypatch.setattr(agent, "get_chat_model", lambda: Chat([AIMessage(content="x")], delay=0.1))
    result = asyncio.run(agent.run_agent("MVCC"))
    assert result["status"] == "failed"
    assert result["error"]["code"] == "agent_timeout"
    assert result["steps"][0]["error"]


def test_invalid_sql_tool_arguments_never_execute(monkeypatch):
    chat = Chat([tool_message("query_structured", {"sql": "DROP TABLE documents"}), AIMessage(content="no evidence")])
    monkeypatch.setattr(agent, "get_chat_model", lambda: chat)
    monkeypatch.setattr(agent, "query_structured", lambda: pytest.fail("unvalidated SQL must never execute"))
    result = asyncio.run(agent.run_agent("统计"))
    assert result["steps"][1]["error"] == "invalid_tool_arguments"
    assert result["citations"] == []


@pytest.mark.parametrize("path,body", [
    ("/api/qa/ask", {"question": "   "}),
    ("/api/qa/ask", {"question": "q", "top_k": True}),
    ("/api/qa/ask", {"question": "q", "top_k": 31}),
    ("/api/agent/run", {"task": "   "}),
    ("/api/agent/run", {"task": "q", "max_steps": True}),
    ("/api/agent/run", {"task": "q", "max_steps": 100}),
])
def test_public_request_boundaries(path, body):
    with TestClient(app) as client:
        assert client.post(path, json=body).status_code == 422


def test_api_auth_and_health_exemption(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "test-only-token")
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/documents").status_code == 401
        response = client.post("/api/qa/ask", json={"question": " "}, headers={"Authorization": "Bearer test-only-token"})
        assert response.status_code == 422
