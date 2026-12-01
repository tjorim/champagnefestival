"""Name event publication: ``events.active`` becomes ``events.published`` (#1816, #1661).

Events used ``active`` for "visitors can see this event and book it" while every other piece of visitor content
already says ``published`` (migration 023). The column now says what it means and its index follows
(``ix_events_active`` becomes ``ix_events_published``).

It is a rename, so no row changes meaning and visitors see exactly the same events, and bookable events, before
and after. One tolerant step keeps that true for a row the schema should not be able to hold: a ``NULL`` flag is
set to ``false`` before ``NOT NULL`` is (re)asserted. The old queries compared the flag with ``true``, which
excludes ``NULL``, so such an event was already hidden and stays so.

Renaming a column in PostgreSQL keeps its default and its index definition; only the index name needs renaming.

Code from before this revision selects ``active``, so run the upgrade with the previous release stopped (stop,
migrate, start the new release); an overlapping old instance fails every query on ``events`` until replaced.
The installed Android app decodes ``published`` instead of ``active`` from the public edition payloads, so ship
the new APK before or together with the deploy (see ``RELEASE-RUNBOOK.md``).

Downgrade renames the column and the index back. Nothing is lost.

Revision ID: 026
Revises: 025
"""

from alembic import op

revision = "026"
down_revision = "025"
branch_labels = None
depends_on = None


def _rename(old: str, new: str) -> None:
    op.alter_column("events", old, new_column_name=new)
    # Tolerant: the shipped schema is NOT NULL, but a NULL flag was already hidden, so it becomes false.
    op.execute(f"UPDATE events SET {new} = false WHERE {new} IS NULL")
    op.alter_column("events", new, nullable=False)


def upgrade() -> None:
    _rename("active", "published")
    op.execute("ALTER INDEX IF EXISTS ix_events_active RENAME TO ix_events_published")


def downgrade() -> None:
    op.execute("ALTER INDEX IF EXISTS ix_events_published RENAME TO ix_events_active")
    _rename("published", "active")
