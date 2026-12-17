"""环境配置；服务不会在导入时连接外部依赖。"""
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "KnowBase"
    app_env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://knowbase:knowbase@localhost:5433/knowbase"
    redis_url: str = "redis://localhost:6379/0"
    api_token: str = ""
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = ""
    embedding_dim: Literal[1024] = 1024
    chunk_size: int = Field(800, ge=2, le=16000)
    chunk_overlap: int = Field(120, ge=0)
    top_k: int = Field(8, ge=1, le=30)
    retrieval_candidates: int = Field(40, ge=30, le=200)
    retrieval_min_score: float = Field(0.15, ge=0, le=1)
    model_timeout_sec: float = Field(30, gt=0, le=300)
    llm_max_tokens: int = Field(2000, ge=1, le=16000)
    agent_max_steps: int = Field(8, ge=1, le=50)
    agent_timeout_sec: float = Field(120, gt=0, le=1800)
    agent_max_model_calls: int = Field(8, ge=1, le=50)
    agent_max_tokens: int = Field(16000, ge=1, le=100000)
    job_timeout_sec: float = Field(180, gt=0, le=3600)
    max_upload_bytes: int = Field(1048576, ge=1, le=16777216)
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = Field(60, ge=1, le=10000)

    @model_validator(mode="after")
    def validate_chunking(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap 必须小于 chunk_size")
        return self


settings = Settings()
