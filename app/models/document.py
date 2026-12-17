"""知识文档及最近一次摄取状态。正文只在索引成功时替换。"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("source", name="uq_documents_source"),)

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(512))
    source_type: Mapped[str] = mapped_column(String(64), default="upload")
    source: Mapped[str] = mapped_column(Text(), nullable=False)
    legacy_source: Mapped[str | None] = mapped_column(Text(), nullable=True)
    text: Mapped[str] = mapped_column(Text(), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", server_default="pending")
    error: Mapped[str | None] = mapped_column(Text(), nullable=True)
    revision: Mapped[int] = mapped_column(Integer(), default=0, server_default="0")
    pending_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latest_job_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    embedding_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
