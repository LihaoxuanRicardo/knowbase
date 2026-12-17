import asyncio

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core import access, clients
from app.core.config import Settings, settings
from app.core.errors import ServiceError
from app.main import app


@pytest.mark.parametrize("vectors", [[[0.0] * 1024], [[float("nan")] * 1024], [[1.0] * 3], []])
def test_invalid_embedding_responses_are_rejected(vectors):
    with pytest.raises(ServiceError) as exc:
        clients.validate_vectors(vectors, 1)
    assert exc.value.code == "invalid_embedding"


def test_settings_reject_incompatible_dimension_and_overlap():
    with pytest.raises(ValueError):
        Settings(_env_file=None, embedding_dim=512)
    with pytest.raises(ValueError):
        Settings(_env_file=None, chunk_size=20, chunk_overlap=20)


def test_unconfigured_model_fails_before_request():
    with pytest.raises(ServiceError) as exc:
        clients.get_chat_model()
    assert exc.value.code == "llm_not_configured"
    with pytest.raises(ServiceError) as exc:
        clients.get_embeddings()
    assert exc.value.code == "embedding_not_configured"


def test_rate_limit_and_unavailable_redis(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    class FakeRedis:
        count = 0
        fail = False
        @classmethod
        def from_url(cls, *args, **kwargs):
            return cls()
        async def eval(self, *args):
            if self.fail:
                raise RedisConnectionError("private-redis-connection")
            type(self).count += 1
            return self.count
        async def aclose(self):
            pass
    monkeypatch.setattr(access, "Redis", FakeRedis)
    with TestClient(app) as client:
        first = client.post("/api/qa/ask", json={"question": " "})
        assert first.status_code == 422
        limited = client.post("/api/qa/ask", json={"question": " "})
        assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
        FakeRedis.fail = True
        failed = client.post("/api/qa/ask", json={"question": " "})
        assert failed.status_code == 503
        assert "private-redis-connection" not in failed.text
