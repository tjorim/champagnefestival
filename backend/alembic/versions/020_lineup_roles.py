"""State an organization's part in an edition on its lineup entry (#1654).

``edition_organizations`` gains ``role`` (``producer``, ``sponsor`` or ``vendor``), the single statement of what
an organization does in that edition. Until now the public site, signage and exports decided that from the global
``organizations.type``, which stays only as a default suggestion for the role when an organization is added to a
lineup (and as a list filter).

The upgrade is written so that odd legacy data cannot fail it. Every existing lineup row gets the role matching
its organization's current type, so what the public site, signage and exports show does not change:

* ``sponsor`` becomes ``sponsor``, ``vendor`` becomes ``vendor`` and everything else (``producer``, and any
  value ``ck_organizations_type`` should have prevented) becomes ``producer``;
* ``sponsor_tier`` is left untouched. A tier on a row whose role is not ``sponsor`` was never shown before and
  still is not: the API exposes a tier only for sponsors.

The column is added nullable, filled and only then made ``NOT NULL`` with its CHECK, so a row never exists
without a role. Adding the CHECK validates the existing rows under a brief table lock, which is acceptable for
this tiny table.

Downgrade drops the column and its CHECK. The role itself is not kept: older code derives it again from
``organizations.type``, so a role that was changed away from the organization's type reverts to that type.
Lineup order and sponsor tiers are untouched. Before rolling back, retype or remove any organization that the
lineup now holds with a role that differs from its type and whose type is ``vendor``: older code rejects a
vendor-type organization in a lineup, so that edition could not be saved until it is removed.

Revision ID: 020
Revises: 019
"""

import sqlalchemy as sa

from alembic import op

revision = "020"
down_revision = "019"
branch_labels = None
depends_on = None

_BACKFILL = """
UPDATE edition_organizations AS entry
SET role = CASE organization.type
    WHEN 'sponsor' THEN 'sponsor'
    WHEN 'vendor' THEN 'vendor'
    ELSE 'producer'
END
FROM organizations AS organization
WHERE organization.id = entry.organization_id
"""


def upgrade() -> None:
    op.add_column("edition_organizations", sa.Column("role", sa.String(20), nullable=True))
    op.execute(_BACKFILL)
    # Unreachable while the foreign key holds; keeps the NOT NULL below from ever failing the upgrade.
    op.execute("UPDATE edition_organizations SET role = 'producer' WHERE role IS NULL")
    op.alter_column("edition_organizations", "role", nullable=False)
    op.create_check_constraint(
        "ck_edition_organizations_role", "edition_organizations", "role IN ('producer', 'sponsor', 'vendor')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_edition_organizations_role", "edition_organizations", type_="check")
    op.drop_column("edition_organizations", "role")
