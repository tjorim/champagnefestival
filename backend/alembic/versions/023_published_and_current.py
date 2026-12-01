"""Name publication and the current edition: ``active`` becomes ``published`` or ``is_current`` (#1798, #1661).

FAQ items, announcements, signage channels and signage slides used ``active`` for "visitors can see it"
(dashboard: Hide, Disable, an eye icon). Editions used the same word for "the current edition of its type",
which is a different meaning. The columns now say what they mean:

* ``faq_items.active``, ``announcements.active``, ``signage_channels.active`` and ``signage_slides.active``
  become ``published``;
* ``editions.active`` becomes ``is_current`` and the partial unique index ``uq_editions_active_type`` becomes
  ``uq_editions_current_type`` (still unique per ``edition_type`` among current rows). ``events.active`` is
  untouched: it is a separate flag with its own public contract, see ``docs/frontend-ui.md``.

Everything is a rename, so no row changes meaning and visitors see exactly the same FAQ items, announcements,
signage and current edition before and after. Two tolerant steps keep that true for rows the schema should not
be able to hold:

* a ``NULL`` flag is set to ``false`` before ``NOT NULL`` is (re)asserted. The old queries compared the flag with
  ``true``, which excludes ``NULL``, so such a row was already hidden (or not current) and stays so;
* a published announcement without ``published_at`` (it was switched on by hand in the database, not through the
  API, which stamps it) gets its last update time, so a published announcement always says since when. Unpublished
  announcements keep whatever ``published_at`` they have: it is the record of the last publication, not a flag.

Renaming a column in PostgreSQL keeps its default, constraints and the index predicate: the partial index is
stored against the column, not its name, so only the index name needs renaming.

Code from before this revision selects ``active``, so run the upgrade with the previous release stopped (stop,
migrate, start the new release); an overlapping old instance fails every query on these tables until replaced.

Downgrade renames the columns and the index back. ``published_at`` backfilled on upgrade is kept (it is a
nullable column the older code also has). Nothing else is lost.

Revision ID: 023
Revises: 022
"""

from alembic import op

revision = "023"
down_revision = "022"
branch_labels = None
depends_on = None

_PUBLISHED_TABLES = ("faq_items", "announcements", "signage_channels", "signage_slides")


def _rename(table: str, old: str, new: str) -> None:
    op.alter_column(table, old, new_column_name=new)
    # Tolerant: the shipped schema is NOT NULL, but a NULL flag was already hidden, so it becomes false.
    op.execute(f"UPDATE {table} SET {new} = false WHERE {new} IS NULL")
    op.alter_column(table, new, nullable=False)


def upgrade() -> None:
    for table in _PUBLISHED_TABLES:
        _rename(table, "active", "published")
    op.execute(
        "UPDATE announcements SET published_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP) "
        "WHERE published AND published_at IS NULL"
    )

    _rename("editions", "active", "is_current")
    op.execute("ALTER INDEX IF EXISTS uq_editions_active_type RENAME TO uq_editions_current_type")


def downgrade() -> None:
    op.execute("ALTER INDEX IF EXISTS uq_editions_current_type RENAME TO uq_editions_active_type")
    _rename("editions", "is_current", "active")
    for table in _PUBLISHED_TABLES:
        _rename(table, "published", "active")
