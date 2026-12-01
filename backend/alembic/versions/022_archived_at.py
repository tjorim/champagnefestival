"""Replace ``active`` with a nullable ``archived_at`` on entities kept for history (#1797, #1661).

Venues, rooms, table types, organizations, stamp card types and event order questions used ``active`` for
"kept for history but no longer offered". The flag said nothing about when, and its name meant something
different on other entities. ``archived_at`` is the one statement: ``NULL`` is offered, a timestamp is archived.

Upgrade, in one transaction per run:

* ``archived_at`` is added (``timestamptz``, nullable, no default);
* a row with ``active = false`` is archived now (``CURRENT_TIMESTAMP``): the real time of archiving was never
  stored, so the migration time is the best statement and keeps the row hidden exactly where it was hidden;
* a row whose ``active`` is ``NULL`` cannot be produced by the schema these columns shipped with (``NOT NULL``),
  but the old queries compared ``active`` with ``true``, which excludes ``NULL``, so such a row was already
  hidden; it is archived too rather than failing or resurfacing;
* ``active`` is dropped only after the backfill.

Code from before this revision selects ``active``, so run the upgrade with the previous release stopped (stop,
migrate, start the new release); an overlapping old instance fails every query on these tables until replaced.

Downgrade re-adds ``active`` (``NOT NULL``) and sets it to ``archived_at IS NULL``, so every archived row stays
hidden for the older code. The archive times are discarded, and nothing else is lost. Rows archived by the new
release come back as ``active = false``, which the older dashboard shows as archived or inactive.

Revision ID: 022
Revises: 021
"""

import sqlalchemy as sa

from alembic import op

revision = "022"
down_revision = "021"
branch_labels = None
depends_on = None

# (table, whether the original column had a server default of true)
_TABLES = (
    ("venues", True),
    ("rooms", True),
    ("table_types", True),
    ("organizations", True),
    ("stamp_card_types", False),
    ("event_order_questions", False),
)


def upgrade() -> None:
    for table, _ in _TABLES:
        op.add_column(table, sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        op.execute(f"UPDATE {table} SET archived_at = CURRENT_TIMESTAMP WHERE active IS NULL OR active = false")
        op.drop_column(table, "active")


def downgrade() -> None:
    for table, keeps_default in _TABLES:
        op.add_column(table, sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()))
        op.execute(f"UPDATE {table} SET active = false WHERE archived_at IS NOT NULL")
        if not keeps_default:
            op.alter_column(table, "active", server_default=None)
        op.drop_column(table, "archived_at")
