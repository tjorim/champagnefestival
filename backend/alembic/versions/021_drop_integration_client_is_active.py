"""Drop ``integration_clients.is_active``; ``revoked_at`` is the one statement of revocation (#1796, #1661).

A client stated the same thing twice: ``is_active = false`` and ``revoked_at`` set. Only revoking ever cleared
``is_active``, so the two always agreed, but nothing enforced it. Authentication now rejects a client when
``revoked_at`` is set.

The upgrade is written so that odd legacy data cannot fail it or let a credential back in:

* a row with ``is_active = false`` and no ``revoked_at`` becomes revoked now (``CURRENT_TIMESTAMP``), so it is
  still rejected; the real time of revocation is unknown, so the migration time is the best statement;
* a row with ``is_active = true`` and a ``revoked_at`` cannot be produced by the application. The old code
  accepted it; the new code rejects it, which is the safe reading of "revoked". Nothing is changed for it.

The column is dropped only after the backfill, in the same transaction. Code from before this revision selects
``is_active``, so run the upgrade with the previous release stopped (stop, migrate, start the new release);
an overlapping old instance fails every integration-client authentication until it is replaced.

Downgrade re-adds ``is_active`` (``NOT NULL``, default true) and sets it to ``revoked_at IS NULL``, so every
revoked client stays rejected by the older code. Revocation times are untouched and nothing else is lost.

Revision ID: 021
Revises: 020
"""

import sqlalchemy as sa

from alembic import op

revision = "021"
down_revision = "020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE integration_clients SET revoked_at = CURRENT_TIMESTAMP WHERE is_active = false AND revoked_at IS NULL"
    )
    op.drop_column("integration_clients", "is_active")


def downgrade() -> None:
    op.add_column("integration_clients", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.execute("UPDATE integration_clients SET is_active = false WHERE revoked_at IS NOT NULL")
