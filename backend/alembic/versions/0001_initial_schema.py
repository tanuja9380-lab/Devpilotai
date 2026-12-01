"""Initial DevPilot AI schema with pgvector support.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-11-26
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    if is_postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    from app.database.base import Base
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=bind)

    if is_postgres:
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_code_embeddings_vector "
            "ON code_embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 50)"
        )


def downgrade() -> None:
    bind = op.get_bind()
    from app.database.base import Base
    import app.models  # noqa: F401

    Base.metadata.drop_all(bind=bind)
