"""Alembic 迁移环境。

说明：迁移使用同步引擎执行（即使应用层用 async SQLAlchemy），这是常见做法，
可避免在迁移脚本里处理事件循环。
数据库 URL 优先从 app.core.config.settings 读取，读不到时回退到环境变量。
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

# 让 `alembic` 命令能 import 到 app 包（以 python/ 目录为根运行）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from app.core.config import settings

    DATABASE_URL = settings.database_url
except Exception:
    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://knowbase:knowbase@localhost:5433/knowbase",
    )

# 统一用 psycopg v3 的 dialect（requirements 里只装 psycopg[binary]，没有 psycopg2）
if DATABASE_URL.startswith("postgresql://"):
    SYNC_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
else:
    SYNC_URL = DATABASE_URL

# noqa: E402 -- 上面的 sys.path 调整必须在 import app 之前
from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """离线模式：只生成 SQL，不连接数据库。"""
    context.configure(
        url=SYNC_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """在线模式：连接数据库执行迁移。"""
    engine = create_engine(SYNC_URL)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
