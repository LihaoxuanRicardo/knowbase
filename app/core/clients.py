"""统一创建 OpenAI 兼容模型，并验证向量与数据库维度一致。"""
import math

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from app.core.config import settings
from app.core.errors import ServiceError


def validate_vectors(vectors: list[list[float]], count: int) -> list[list[float]]:
    if len(vectors) != count or any(
        len(vector) != settings.embedding_dim
        or any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in vector)
        or not any(value != 0 for value in vector)
        for vector in vectors
    ):
        raise ServiceError("Embedding 返回了无效向量或维度不匹配", 502, "invalid_embedding")
    return vectors


class ValidatedEmbeddings(OpenAIEmbeddings):
    async def aembed_documents(self, texts: list[str], chunk_size: int | None = None, **kwargs) -> list[list[float]]:
        try:
            result = await super().aembed_documents(texts, chunk_size=chunk_size, **kwargs)
            return validate_vectors(result, len(texts))
        except ServiceError:
            raise
        except Exception:
            raise ServiceError("Embedding 服务调用失败", 502, "embedding_failed") from None

    async def aembed_query(self, text: str, **kwargs) -> list[float]:
        return (await self.aembed_documents([text], **kwargs))[0]


def get_embeddings() -> OpenAIEmbeddings:
    if not all((settings.embedding_api_key.strip(), settings.embedding_model.strip(), settings.embedding_base_url.strip())):
        raise ServiceError("请先配置 Embedding 服务", 503, "embedding_not_configured")
    return ValidatedEmbeddings(
        api_key=settings.embedding_api_key,
        base_url=settings.embedding_base_url,
        model=settings.embedding_model,
        dimensions=settings.embedding_dim,
        request_timeout=settings.model_timeout_sec,
        max_retries=0,
        check_embedding_ctx_length=False,
        chunk_size=64,
    )


def get_chat_model() -> ChatOpenAI:
    if not all((settings.llm_api_key.strip(), settings.llm_model.strip(), settings.llm_base_url.strip())):
        raise ServiceError("请先配置 LLM 服务", 503, "llm_not_configured")
    return ChatOpenAI(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout=settings.model_timeout_sec,
        max_retries=0,
        max_tokens=settings.llm_max_tokens,
        temperature=0,
    )
