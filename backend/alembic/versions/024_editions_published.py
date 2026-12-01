"""Add ``editions.published``: an organiser opts a past edition into the public archive (#1803, #1670).

A past edition is public only when it has ended, is not the current edition and an admin has published it
(see ``docs/decisions/992-live-public-render.md``). ``published`` is that switch: one boolean, ``NOT NULL``,
``false`` by default. Existing editions migrate unpublished, so nothing becomes public until an organiser
opts in; visitors see exactly what they saw before this revision.

The column keeps a server default of ``false``, so a release that predates this revision (and does not
know the column) can still insert editions while it overlaps the upgrade.

Downgrade drops the column. Which editions were published is lost (they become private again, which is also
what the older code does: it has no public archive).

Revision ID: 024
Revises: 023
"""

import sqlalchemy as sa

from alembic import op

revision = "024"
down_revision = "023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("editions", sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("editions", "published")
