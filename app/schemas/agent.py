"""Validated public research task parameters."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings


class RunRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    task: str = Field(min_length=1, max_length=8000)
    max_steps: int | None = Field(default=None, ge=1, strict=True)

    @field_validator("max_steps")
    @classmethod
    def server_budget(cls, value: int | None) -> int | None:
        if value is not None and value > settings.agent_max_steps:
            raise ValueError("max_steps 超过服务端预算")
        return value
