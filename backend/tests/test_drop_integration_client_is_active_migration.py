"""Migration 021 folds ``integration_clients.is_active`` into ``revoked_at`` and can be reversed (#1796)."""

import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")

REVOKED_AT = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
# (id, is_active, revoked_at) as the old schema could hold them, including rows the application never wrote.
CLIENTS = (
    ("working", True, None),
    ("revoked", False, REVOKED_AT),
    ("flag-only", False, None),
    ("time-only", True, REVOKED_AT),
)


def test_revoked_state_moves_to_revoked_at_and_back(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_drop_ic_is_active_{uuid4().hex}"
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
        command.upgrade(config, "020")
        with database.begin() as connection:
            for client_id, is_active, revoked_at in CLIENTS:
                connection.execute(
                    text(
                        "INSERT INTO integration_clients "
                        "(id, name, key_hash, key_preview, allowed_role, created_by_actor, rate_limit_per_minute, "
                        "is_active, revoked_at, rate_limit_window_count) "
                        "VALUES (:id, :id, :id, 'preview', 'volunteer', 'admin', 120, :is_active, :revoked_at, 0)"
                    ),
                    {"id": client_id, "is_active": is_active, "revoked_at": revoked_at},
                )

        command.upgrade(config, "021")

        assert "is_active" not in {column["name"] for column in inspect(database).get_columns("integration_clients")}
        with database.begin() as connection:
            revoked_at = dict(connection.execute(text("SELECT id, revoked_at FROM integration_clients")).all())
        assert revoked_at["working"] is None
        assert revoked_at["revoked"] == REVOKED_AT  # an existing revocation time is kept
        assert revoked_at["flag-only"] is not None  # a client that was only switched off is now revoked
        assert revoked_at["time-only"] == REVOKED_AT

        command.downgrade(config, "020")

        columns = {column["name"]: column for column in inspect(database).get_columns("integration_clients")}
        assert not columns["is_active"]["nullable"]
        with database.begin() as connection:
            active = dict(connection.execute(text("SELECT id, is_active FROM integration_clients")).all())
        # Every revoked client stays rejected by the older code; only the working one is active.
        assert active == {"working": True, "revoked": False, "flag-only": False, "time-only": False}
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
