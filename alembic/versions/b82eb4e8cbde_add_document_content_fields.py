"""add document content fields

Revision ID: b82eb4e8cbde
Revises: 0001
Create Date: 2026-10-23 18:22:46.293322

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b82eb4e8cbde'
down_revision: str | Sequence[str] | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("source", sa.Text(), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("text", sa.Text(), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("content_hash", sa.String(64), nullable=True),
    )

    # 历史记录没有正文，保留片段并赋可重新摄取的来源；不伪造其正文。
    op.execute("UPDATE documents SET source = 'legacy:' || id::text, text = '', "
               "content_hash = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'")
    for name in ("source", "text", "content_hash"):
        op.alter_column("documents", name, nullable=False)


def downgrade() -> None:
    op.drop_column("documents", "content_hash")
    op.drop_column("documents", "text")
    op.drop_column("documents", "source")
