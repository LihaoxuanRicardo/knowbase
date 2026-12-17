"""PostgreSQL 持久任务状态 + FastAPI BackgroundTasks 执行器。

条件 UPDATE 只允许 pending 被领取一次。崩溃后状态仍可查询，显式重试会
创建新任务，不把可能仍在运行的旧任务重新领取。
"""
import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select, update

from app.core.config import settings
from app.core.database import SessionFactory
from app.core.errors import ServiceError
from app.models import Document, Job

logger = logging.getLogger(__name__)


def _serialize(job: Job) -> dict:
    return {"job_id": str(job.id), "kind": job.kind, "status": job.status,
            "result": job.result, "steps": job.steps, "error": job.error,
            "created_at": job.created_at.isoformat(),
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None}


async def create_job(kind: str, payload: dict) -> dict:
    if kind not in ("ingest", "agent"):
        raise ValueError("不支持的任务类型")
    async with SessionFactory() as session, session.begin():
        job = Job(id=uuid4(), kind=kind, status="pending", payload=payload, steps=[])
        session.add(job)
        await session.flush()
        return {"job_id": str(job.id), "kind": job.kind, "status": job.status}


async def get_job_status(job_id: str) -> dict | None:
    try:
        identifier = UUID(str(job_id))
    except (ValueError, TypeError, AttributeError):
        return None
    async with SessionFactory() as session:
        job = await session.get(Job, identifier)
        return _serialize(job) if job else None


async def execute_job(job_id: str) -> None:
    """ASGI 后台边界：禁止原始异常传播到服务器错误日志。"""
    try:
        identifier = UUID(str(job_id))
    except (ValueError, TypeError, AttributeError) as exc:
        logger.warning("Background job rejected (%s)", type(exc).__name__)
        return
    try:
        await _execute_job(identifier)
    except asyncio.CancelledError:
        # 取消属于调用方控制流，不能伪装成后台任务成功。
        raise
    except Exception as exc:
        # 包括领取任务时的连接失败；不使用 exc_info、异常原文或 SQL 参数。
        logger.warning("Job %s interrupted (%s)", identifier, type(exc).__name__)


async def _execute_job(identifier: UUID) -> None:
    async with SessionFactory() as session, session.begin():
        claimed = (await session.execute(update(Job).where(
            Job.id == identifier, Job.status == "pending",
        ).values(status="processing", started_at=datetime.now(timezone.utc)).returning(Job.kind, Job.payload))).first()
    if claimed is None:
        return
    kind, payload = claimed
    result = None
    steps = []
    error = None
    status = "done"
    try:
        async with asyncio.timeout(settings.job_timeout_sec):
            if kind == "ingest":
                async with SessionFactory() as session, session.begin():
                    await session.execute(update(Document).where(
                        Document.id == UUID(payload["document_id"]), Document.latest_job_id == identifier,
                    ).values(status="processing"))
                from app.services.ingest import process_ingest
                result = await process_ingest(payload, identifier)
            elif kind == "agent":
                from app.services.agent import run_agent
                # 与 Agent 共享轨迹列表，外层超时/取消时仍可保存已完成的步骤。
                result = await run_agent(**payload, trace=steps)
                steps = result.get("steps", steps)
                if result.get("status") == "failed":
                    status = "failed"
                    detail = result.get("error") or {}
                    error = detail.get("message", "研究任务失败") if isinstance(detail, dict) else "研究任务失败"
            else:
                raise ServiceError("不支持的任务类型", 400, "unknown_job")
    except TimeoutError:
        status, error = "failed", "任务超过执行时间预算"
    except ServiceError as exc:
        status, error = "failed", exc.message
    except Exception as exc:
        logger.warning("Job %s failed (%s)", identifier, type(exc).__name__)
        # 不把供应商/数据库异常字符串（可能含密钥、正文或连接串）持久化或返回。
        status, error = "failed", "任务执行失败，请检查服务配置与依赖"
    finally:
        # 即使调用方取消，也尽力保留可追踪的终态；服务强制退出仍须显式重试。
        if asyncio.current_task() and asyncio.current_task().cancelling():
            status, error = "failed", "任务执行被取消，请重试"
        try:
            async with SessionFactory() as session, session.begin():
                await session.execute(update(Job).where(Job.id == identifier).values(
                    status=status, result=result, steps=steps, error=error, finished_at=datetime.now(timezone.utc),
                ))
                if kind == "ingest" and status == "failed":
                    await session.execute(update(Document).where(
                        Document.id == UUID(payload["document_id"]), Document.latest_job_id == identifier,
                    ).values(status="failed", error=error, updated_at=datetime.now(timezone.utc)))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # 保存终态失败不能覆盖正在传播的取消异常，也不能泄露 result/steps。
            # 数据库恢复后通过显式重试处理遗留 pending/processing 状态。
            logger.warning("Job %s state persistence failed (%s)", identifier, type(exc).__name__)


async def enqueue_ingest(document_id: UUID, file_path: str) -> str:
    """可信本地兼容入口；仅读取调用方明确指定的 Markdown，不被 HTTP 暴露。"""
    from app.services.ingest import submit_document
    path = Path(file_path)
    if path.suffix.lower() != ".md":
        raise ValueError("仅支持 Markdown 文件")
    if path.stat().st_size > settings.max_upload_bytes:
        raise ValueError("文件超过上传大小限制")
    async with SessionFactory() as session:
        document = await session.get(Document, document_id)
        if document is None:
            raise ServiceError("文档不存在", 404, "document_not_found")
        source = document.source
    content = await asyncio.to_thread(path.read_text, encoding="utf-8-sig")
    receipt = await submit_document(source, content)
    return receipt["job_id"]
