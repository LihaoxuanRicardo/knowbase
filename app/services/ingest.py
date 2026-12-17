"""Markdown 摄取：同源串行提交、版本检查、成功后原子替换索引。"""
import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import PurePosixPath, PureWindowsPath
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text as sql_text

from app.core.clients import get_embeddings, validate_vectors
from app.core.config import settings
from app.core.database import SessionFactory
from app.core.errors import ServiceError
from app.models import Chunk, Document, Job
from app.services.chunking import split_markdown
from app.services.markdown import parse_markdown


def calculate_content_hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def embedding_fingerprint() -> str:
    """API key 不影响语义且永不加入持久化指纹。"""
    values = [settings.embedding_base_url.rstrip("/"), settings.embedding_model, settings.embedding_dim]
    return calculate_content_hash(json.dumps(values, ensure_ascii=False))


def normalize_source(source: str) -> str:
    source = source.strip().replace("\\", "/")
    path = PurePosixPath(source)
    if (not source or len(source) > 2048 or source.endswith("/")
            or path.is_absolute() or PureWindowsPath(source).drive
            or any(part in ("", ".", "..") for part in source.split("/"))
            or any(ord(char) < 32 for char in source)
            or path.suffix.lower() != ".md"):
        raise ValueError("source 必须是以 .md 结尾的相对笔记路径，且不能包含 ..")
    return str(path)


def _receipt(document: Document, unchanged: bool) -> dict:
    return {"document_id": str(document.id),
            "job_id": str(document.latest_job_id) if document.latest_job_id else None,
            "status": document.status, "unchanged": unchanged}


async def submit_document(source: str, text: str) -> dict:
    source = normalize_source(source)
    text = parse_markdown(source, text)["text"]
    content_hash = calculate_content_hash(text)
    async with SessionFactory() as session, session.begin():
        # 事务级锁保护首次创建时尚不存在的行；值只用于锁，不含笔记正文。
        await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtextextended(:source, 0))"), {"source": source})
        document = await session.scalar(select(Document).where(Document.source == source).with_for_update())
        if document is not None:
            if (document.status == "done" and document.content_hash == content_hash
                    and document.embedding_fingerprint == embedding_fingerprint()):
                return _receipt(document, True)
            if document.pending_hash == content_hash and document.status in ("pending", "processing"):
                return _receipt(document, True)
        else:
            document = Document(id=uuid4(), title=PurePosixPath(source).stem[:512], source=source,
                                source_type="upload", text="", content_hash="", revision=0)
            session.add(document)
            await session.flush()
        document.revision += 1
        document.status = "pending"
        document.error = None
        document.pending_hash = content_hash
        document.updated_at = datetime.now(timezone.utc)
        job = Job(id=uuid4(), kind="ingest", status="pending", steps=[],
                  payload={"document_id": str(document.id), "revision": document.revision,
                           "source": source, "text": text, "content_hash": content_hash})
        session.add(job)
        document.latest_job_id = job.id
        return _receipt(document, False)


async def retry_document(document_id: UUID) -> dict | None:
    async with SessionFactory() as session, session.begin():
        document = await session.scalar(select(Document).where(Document.id == document_id).with_for_update())
        if document is None:
            return None
        previous = await session.get(Job, document.latest_job_id) if document.latest_job_id else None
        if previous is None or previous.kind != "ingest":
            raise ServiceError("没有可重试的上传记录，请重新上传笔记", 409, "no_ingest_job")
        document.revision += 1
        payload = dict(previous.payload, revision=document.revision)
        job = Job(id=uuid4(), kind="ingest", status="pending", payload=payload, steps=[])
        session.add(job)
        document.latest_job_id = job.id
        document.pending_hash = payload["content_hash"]
        document.status = "pending"
        document.error = None
        document.updated_at = datetime.now(timezone.utc)
        return _receipt(document, False)


async def process_ingest(payload: dict, job_id: UUID) -> dict:
    """网络计算期间不持行锁，最终在一个事务内核对版本并替换。"""
    document_id = UUID(payload["document_id"])
    revision = payload["revision"]
    async with SessionFactory() as session:
        document = await session.get(Document, document_id)
        if document is None or document.revision != revision or document.latest_job_id != job_id:
            return {"superseded": True, "document_id": str(document_id)}
    chunks = split_markdown(payload["source"], payload["text"], settings.chunk_size, settings.chunk_overlap)
    fingerprint = embedding_fingerprint()
    # 相同正文跨来源保留独立文档，同时复用同模型、同切分结果的向量。
    vectors = None
    async with SessionFactory() as session:
        duplicate = await session.scalar(select(Document.id).where(
            Document.content_hash == payload["content_hash"], Document.indexed_at.is_not(None),
            Document.embedding_fingerprint == fingerprint,
        ).order_by(Document.created_at).limit(1))
        if duplicate:
            existing = list((await session.scalars(select(Chunk).where(Chunk.document_id == duplicate).order_by(Chunk.chunk_index))).all())
            if (len(existing) == len(chunks)
                    and all(old.content == new.content and old.embedding is not None for old, new in zip(existing, chunks))):
                vectors = [old.embedding.tolist() if hasattr(old.embedding, "tolist") else list(old.embedding) for old in existing]
    if vectors is None:
        vectors = await get_embeddings().aembed_documents([chunk.content for chunk in chunks])
    vectors = validate_vectors(vectors, len(chunks))
    async with SessionFactory() as session, session.begin():
        document = await session.scalar(select(Document).where(Document.id == document_id).with_for_update())
        if document is None or document.revision != revision or document.latest_job_id != job_id:
            return {"superseded": True, "document_id": str(document_id)}
        await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        session.add_all([
            Chunk(document_id=document_id, chunk_index=chunk.chunk_index, content=chunk.content,
                  start_offset=chunk.start_offset, end_offset=chunk.end_offset,
                  embedding=vector, token_count=None)
            for chunk, vector in zip(chunks, vectors)
        ])
        document.text = payload["text"]
        document.content_hash = payload["content_hash"]
        document.embedding_fingerprint = fingerprint
        document.status = "done"
        document.error = None
        document.pending_hash = None
        document.indexed_at = document.updated_at = datetime.now(timezone.utc)
    return {"document_id": str(document_id), "chunk_count": len(chunks), "superseded": False}


async def ingest_document(document_id: UUID, file_path: str) -> None:
    """仅供可信本地调用者使用；HTTP 不暴露路径读取。"""
    from app.tasks.jobs import enqueue_ingest, execute_job
    job_id = await enqueue_ingest(document_id, file_path)
    await execute_job(job_id)


async def delete_document_chunks(document_id: UUID) -> int:
    async with SessionFactory() as session, session.begin():
        document = await session.scalar(select(Document).where(Document.id == document_id).with_for_update())
        if document is None:
            raise ServiceError("文档不存在", 404, "document_not_found")
        count = await session.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id == document_id))
        # 显式删除也支持测试用数据库；生产数据库同时有 ON DELETE CASCADE。
        await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        await session.execute(delete(Job).where(Job.kind == "ingest", Job.payload["document_id"].as_string() == str(document_id)))
        await session.delete(document)
        return count or 0
