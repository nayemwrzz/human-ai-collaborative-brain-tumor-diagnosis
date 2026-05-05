"""initial schema

Revision ID: 202605020001
Revises:
Create Date: 2026-05-02
"""

from collections.abc import Sequence

from alembic import op

from app.db.base import Base
from app.models import ai, annotation, assignment, audit, case, diagnostic, lookup, metrics, segmentation, storage, user  # noqa: F401,E501

revision: str = "202605020001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    for table in Base.metadata.sorted_tables:
        table.create(bind, checkfirst=False)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(Base.metadata.sorted_tables):
        table.drop(bind, checkfirst=False)
