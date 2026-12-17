from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncSession,       # 执行异步数据库操作的会话
    async_sessionmaker, # 创建会话的工厂
    create_async_engine,# 创建数据库引擎
)

from app.core.config import settings

# 创建引擎
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=True,
)

SessionFactory = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
)

async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        yield session

