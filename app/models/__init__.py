"""ORM 模型注册入口，确保迁移与应用看到相同 metadata。"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from app.models.document import Document  # noqa: E402,F401
from app.models.chunk import Chunk  # noqa: E402,F401
from app.models.job import Job  # noqa: E402,F401
from app.models.evaluation import QAEvaluation  # noqa: E402,F401
