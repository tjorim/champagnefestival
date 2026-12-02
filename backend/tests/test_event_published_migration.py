"""Migration 026 renames ``events.active`` to ``events.published`` without changing what visitors see (#1816)."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")


def _columns(database) -> dict[str, dict]:
    return {column["name"]: column for column in inspect(database).get_columns("events")}


def _index_names(database) -> set[str]:
    return {index["name"] for index in inspect(database).get_indexes("events")}


@pytest.fixture
def migration(monkeypatch):
    """A scratch schema (never ``public``, whose tables other tests share) with alembic pointed at it."""
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_event_published_{uuid4().hex}"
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
        yield config, database
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def _insert_edition_and_events(connection, flags: dict[str, bool | None]) -> None:
    connection.execute(text("INSERT INTO venues (id, name) VALUES ('v', 'Venue')"))
    connection.execute(
        text(
            "INSERT INTO editions (id, year, month, venue_id, edition_type, is_current, published, scratchpad, "
            "created_at, updated_at) VALUES ('ed', 2026, 'march', 'v', 'festival', true, true, '', now(), now())"
        )
    )
    for event_id, active in flags.items():
        connection.execute(
            text(
                "INSERT INTO events (id, edition_id, title_nl, date, start_time, category, active, created_at, "
                "updated_at) VALUES (:id, 'ed', 'Titel', '2099-03-21', '18:00', 'general', :active, now(), now())"
            ),
            {"id": event_id, "active": active},
        )


def test_active_becomes_published_and_back(migration):
    config, database = migration
    command.upgrade(config, "025")
    with database.begin() as connection:
        _insert_edition_and_events(connection, {"ev-on": True, "ev-off": False})
    assert "ix_events_active" in _index_names(database)

    command.upgrade(config, "026")

    columns = _columns(database)
    assert "active" not in columns
    assert columns["published"]["nullable"] is False
    assert "ix_events_active" not in _index_names(database)
    assert "ix_events_published" in _index_names(database)
    with database.begin() as connection:
        # The same events are visible and the same ones hidden as before.
        assert dict(connection.execute(text("SELECT id, published FROM events")).all()) == {
            "ev-on": True,
            "ev-off": False,
        }

    command.downgrade(config, "025")

    columns = _columns(database)
    assert "published" not in columns
    assert columns["active"]["nullable"] is False
    assert "ix_events_active" in _index_names(database)
    assert "ix_events_published" not in _index_names(database)
    with database.begin() as connection:
        assert dict(connection.execute(text("SELECT id, active FROM events")).all()) == {
            "ev-on": True,
            "ev-off": False,
        }


def test_a_null_flag_stays_hidden(migration):
    """The old queries compared the flag with true, which excludes NULL: such an event was hidden and still is."""
    config, database = migration
    command.upgrade(config, "025")
    with database.begin() as connection:
        connection.execute(text("ALTER TABLE events ALTER COLUMN active DROP NOT NULL"))
        _insert_edition_and_events(connection, {"ev-null": None, "ev-on": True})

    command.upgrade(config, "026")

    with database.begin() as connection:
        assert dict(connection.execute(text("SELECT id, published FROM events")).all()) == {
            "ev-null": False,
            "ev-on": True,
        }
    assert _columns(database)["published"]["nullable"] is False
