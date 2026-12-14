"""Create the V2 browser-first application tables.

Revision ID: 20261214_0001
Revises:
Create Date: 2026-12-14
"""
from __future__ import annotations

from alembic import op

from wifiscope_x.v2.models import Base

revision = "20261214_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
