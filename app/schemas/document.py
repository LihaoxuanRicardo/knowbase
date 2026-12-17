from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TextChunk(BaseModel):
    source: str
    chunk_index: int
    content: str
    start_offset: int
    end_offset: int


class MarkdownUploadResponse(BaseModel):
    source: str
    text: str
    content_hash: str
    chunks: list[TextChunk]


class IngestResponse(BaseModel):
    document_id: UUID
    job_id: UUID | None
    status: str
    unchanged: bool


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    source: str
    source_type: str
    content_hash: str
    status: str
    error: str | None
    revision: int
    latest_job_id: UUID | None
    created_at: datetime
    updated_at: datetime
    indexed_at: datetime | None


class DocumentPage(BaseModel):
    items: list[DocumentSummary]
    total: int
    offset: int
    limit: int
