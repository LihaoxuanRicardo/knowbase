"""KnowBase HTTP 入口，外部依赖错误统一脱敏。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api import agent, documents, qa
from app.core.access import check_access
from app.core.database import engine
from app.core.errors import ServiceError


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(
    title="KnowBase", version="1.0.0",
    description="个人笔记摄取、带引用问答和可追踪研究任务",
    lifespan=lifespan,
)


@app.middleware("http")
async def access_control(request: Request, call_next):
    try:
        await check_access(request)
    except ServiceError as error:
        headers = {"Retry-After": "60"} if error.status_code == 429 else None
        return JSONResponse(status_code=error.status_code,
                            content={"detail": error.message, "code": error.code}, headers=headers)
    return await call_next(request)


@app.exception_handler(ServiceError)
async def service_error_handler(request: Request, error: ServiceError):
    return JSONResponse(status_code=error.status_code,
                        content={"detail": error.message, "code": error.code})


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, error: SQLAlchemyError):
    return JSONResponse(status_code=503, content={"detail": "数据库暂不可用", "code": "database_unavailable"})


@app.get("/healthz", tags=["ops"])
def healthz() -> dict:
    """进程存活检查；不代表数据库、Redis 或模型已就绪。"""
    return {"status": "ok", "service": "KnowBase"}


app.include_router(documents.router)
app.include_router(qa.router)
app.include_router(agent.router)
