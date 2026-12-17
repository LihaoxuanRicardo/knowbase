"""Atomic ingestion state and durable job tracking.

Revision ID: 0003_ingestion_jobs
Revises: b82eb4e8cbde
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_ingestion_jobs"
down_revision = "b82eb4e8cbde"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("legacy_source", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("status", sa.String(32), nullable=False, server_default="pending"))
    op.add_column("documents", sa.Column("error", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("revision", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("documents", sa.Column("pending_hash", sa.String(64), nullable=True))
    op.add_column("documents", sa.Column("latest_job_id", sa.UUID(), nullable=True))
    op.add_column("documents", sa.Column("embedding_fingerprint", sa.String(64), nullable=True))
    op.add_column("documents", sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    # 保留全部同源旧文档，并备份来源以便 downgrade 无损恢复。
    op.execute("""
    DO $$
    DECLARE r RECORD; candidate TEXT;
    BEGIN
      FOR r IN SELECT id, source FROM (
        SELECT id, source, row_number() OVER (PARTITION BY source ORDER BY created_at, id) AS n
        FROM documents
      ) d WHERE n > 1
      LOOP
        candidate := 'legacy:' || r.id::text || ':' || r.source;
        WHILE EXISTS (SELECT 1 FROM documents WHERE source = candidate) LOOP
          candidate := concat(candidate, chr(58), 'duplicate');
        END LOOP;
        UPDATE documents SET legacy_source = source, source = candidate WHERE id = r.id;
      END LOOP;
    END $$;
    """)
    op.create_unique_constraint("uq_documents_source", "documents", ["source"])
    op.create_index("ix_documents_content_hash", "documents", ["content_hash"])
    op.add_column("chunks", sa.Column("start_offset", sa.Integer(), nullable=True))
    op.add_column("chunks", sa.Column("end_offset", sa.Integer(), nullable=True))
    op.create_table(
        "jobs",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_jobs_status", "jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_jobs_status", table_name="jobs")
    op.drop_table("jobs")
    op.drop_column("chunks", "end_offset")
    op.drop_column("chunks", "start_offset")
    op.drop_index("ix_documents_content_hash", table_name="documents")
    op.drop_constraint("uq_documents_source", "documents", type_="unique")
    op.execute("UPDATE documents SET source = legacy_source WHERE legacy_source IS NOT NULL")
    for name in ("updated_at", "indexed_at", "embedding_fingerprint", "latest_job_id", "pending_hash", "revision", "error", "status", "legacy_source"):
        op.drop_column("documents", name)
