"""Markdown 预览与持久摄取接口；source 是逻辑来源，不是服务器文件路径。"""
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import SessionFactory
from app.models import Chunk, Document
from app.schemas.document import DocumentPage, DocumentSummary, IngestResponse, MarkdownUploadResponse
from app.services.chunking import split_markdown
from app.services.ingest import calculate_content_hash, delete_document_chunks, retry_document, submit_document
from app.services.markdown import parse_markdown
from app.tasks.jobs import execute_job

router = APIRouter(prefix="/api/documents", tags=["documents"])
MAX_MARKDOWN_BYTES = 1024 * 1024


async def _read_markdown(file: UploadFile) -> dict:
    try:
        filename = file.filename or ""
        if not filename.lower().endswith(".md"):
            raise HTTPException(status_code=415, detail="仅支持 Markdown 文件")
        content = await file.read(settings.max_upload_bytes + 1)
        if len(content) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="文件超过上传大小限制")
        return parse_markdown(filename, content.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="文件必须使用 UTF-8 编码") from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    finally:
        await file.close()


@router.post("/upload", response_model=MarkdownUploadResponse)
async def upload_document(file: UploadFile):
    """兼容旧接口：只预览解析，不入库。"""
    note = await _read_markdown(file)
    return MarkdownUploadResponse(
        source=note["source"], text=note["text"], content_hash=calculate_content_hash(note["text"]),
        chunks=split_markdown(note["source"], note["text"], settings.chunk_size, settings.chunk_overlap),
    )


@router.post("/ingest", response_model=IngestResponse, status_code=202)
async def ingest_upload(file: UploadFile, background_tasks: BackgroundTasks, source: str | None = Form(None)):
    """上传选定 Markdown；相同 source 内容变化时原子更新索引。"""
    note = await _read_markdown(file)
    try:
        receipt = await submit_document(source if source is not None else note["source"], note["text"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    if not receipt["unchanged"]:
        background_tasks.add_task(execute_job, receipt["job_id"])
    return receipt


@router.get("", response_model=DocumentPage)
async def list_documents(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    async with SessionFactory() as session:
        total = await session.scalar(select(func.count()).select_from(Document))
        documents = (await session.scalars(select(Document).order_by(
            Document.created_at.desc(), Document.id,
        ).offset(offset).limit(limit))).all()
        return DocumentPage(items=[DocumentSummary.model_validate(document) for document in documents],
                            total=total or 0, offset=offset, limit=limit)


@router.get("/{document_id}/status")
async def document_status(document_id: UUID):
    async with SessionFactory() as session:
        document = await session.get(Document, document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="文档不存在")
        chunk_count = await session.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id == document_id))
        return {"document_id": str(document.id), "status": document.status, "error": document.error,
                "job_id": str(document.latest_job_id) if document.latest_job_id else None,
                "revision": document.revision, "chunk_count": chunk_count or 0,
                "indexed_at": document.indexed_at, "updated_at": document.updated_at}


@router.post("/{document_id}/retry", response_model=IngestResponse, status_code=202)
async def retry_ingest(document_id: UUID, background_tasks: BackgroundTasks):
    receipt = await retry_document(document_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    background_tasks.add_task(execute_job, receipt["job_id"])
    return receipt


@router.delete("/{document_id}")
async def remove_document(document_id: UUID):
    count = await delete_document_chunks(document_id)
    return {"document_id": str(document_id), "deleted_chunks": count}
