import pytest

from app.core.config import settings


@pytest.fixture(autouse=True)
def isolated_service_config(monkeypatch):
    """Default tests never need Redis or credentials from the developer environment."""
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "api_token", "")
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "embedding_api_key", "")
