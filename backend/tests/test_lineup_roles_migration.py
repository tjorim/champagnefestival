"""Migration 020 gives every lineup entry the role its organization's type implied, and can be reversed (#1654)."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, insert, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.models import Edition, Organization, Venue
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")

ORGANIZATIONS = (
    (1, "Bollinger", "producer"),
    (2, "Acme", "sponsor"),
    (3, "Cheese Vendor", "vendor"),
    (4, "Krug", "producer"),
)
# (organization id, position, sponsor tier) in the order the lineup was stored.
LINEUP = ((2, 0, "main"), (1, 1, None), (3, 2, None), (4, 3, "partner"))


def test_lineup_rows_get_the_role_of_their_organization_type_and_back(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_lineup_roles_{uuid4().hex}"
    admin = create_engine(url)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'CREATE TABLE "{schema}".alembic_version (version_num varchar(32) PRIMARY KEY)'))
    migration_url = url.update_query_dict({"options": f"-csearch_path={schema},public"})
    monkeypatch.setenv("DATABASE_URL", migration_url.render_as_string(hide_password=False))
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    database = create_engine(migration_url)
    try:
        command.upgrade(config, "019")
        with database.begin() as connection:
            connection.execute(insert(Venue).values(id="venue", name="Venue"))
            connection.execute(insert(Edition).values(id="edition", year=2026, month="october", venue_id="venue"))
            for organization_id, name, kind in ORGANIZATIONS:
                connection.execute(insert(Organization).values(id=organization_id, name=name, type=kind))
            for organization_id, position, tier in LINEUP:
                connection.execute(
                    text(
                        "INSERT INTO edition_organizations (edition_id, organization_id, position, sponsor_tier) "
                        "VALUES ('edition', :organization_id, :position, :tier)"
                    ),
                    {"organization_id": organization_id, "position": position, "tier": tier},
                )

        command.upgrade(config, "020")

        with database.begin() as connection:
            rows = connection.execute(
                text(
                    "SELECT organization_id, position, role, sponsor_tier FROM edition_organizations ORDER BY position"
                )
            ).all()
        # Roles follow the current type; order and tiers (even the one on a non-sponsor row) are untouched.
        assert rows == [
            (2, 0, "sponsor", "main"),
            (1, 1, "producer", None),
            (3, 2, "vendor", None),
            (4, 3, "producer", "partner"),
        ]
        columns = {column["name"]: column for column in inspect(database).get_columns("edition_organizations")}
        assert not columns["role"]["nullable"]
        with pytest.raises(IntegrityError), database.begin() as connection:
            connection.execute(text("UPDATE edition_organizations SET role = 'co_organizer' WHERE organization_id = 1"))
        with pytest.raises(IntegrityError), database.begin() as connection:
            connection.execute(text("UPDATE edition_organizations SET role = NULL WHERE organization_id = 1"))

        # A role changed per edition is a lineup-only fact: the organization keeps its type.
        with database.begin() as connection:
            connection.execute(text("UPDATE edition_organizations SET role = 'sponsor' WHERE organization_id = 1"))

        command.downgrade(config, "019")
        with database.begin() as connection:
            rows = connection.execute(
                text("SELECT organization_id, position, sponsor_tier FROM edition_organizations ORDER BY position")
            ).all()
            types = dict(connection.execute(text("SELECT id, type FROM organizations")).all())
        assert rows == [(organization_id, position, tier) for organization_id, position, tier in LINEUP]
        assert types == {organization_id: kind for organization_id, _name, kind in ORGANIZATIONS}
        assert "role" not in {column["name"] for column in inspect(database).get_columns("edition_organizations")}

        command.upgrade(config, "020")
        with database.begin() as connection:
            roles = dict(connection.execute(text("SELECT organization_id, role FROM edition_organizations")).all())
        assert roles == {1: "producer", 2: "sponsor", 3: "vendor", 4: "producer"}
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
