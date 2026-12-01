"""Migration 023 renames ``active`` to ``published`` / ``is_current`` without changing what visitors see (#1798)."""

import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from alembic import command
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")

PUBLISHED_TABLES = ("faq_items", "announcements", "signage_channels", "signage_slides")


def _columns(database, table: str) -> dict[str, dict]:
    return {column["name"]: column for column in inspect(database).get_columns(table)}


def _index_names(database, table: str) -> set[str]:
    return {index["name"] for index in inspect(database).get_indexes(table)}


def test_active_becomes_published_and_is_current_and_back(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_published_current_{uuid4().hex}"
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
        command.upgrade(config, "022")
        with database.begin() as connection:
            connection.execute(text("INSERT INTO venues (id, name) VALUES ('v', 'Venue')"))
            connection.execute(
                text(
                    "INSERT INTO editions (id, year, month, venue_id, edition_type, active, created_at, updated_at) "
                    "VALUES ('ed-now', 2026, 'march', 'v', 'festival', true, now(), now()), "
                    "('ed-old', 2025, 'march', 'v', 'festival', false, now(), now()), "
                    "('ed-bourse', 2026, 'march', 'v', 'bourse', true, now(), now())"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO faq_items (id, question_nl, answer_nl, sort_order, active) "
                    "VALUES ('faq-on', 'Vraag', 'Antwoord', 0, true), ('faq-off', 'Vraag', 'Antwoord', 1, false)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO announcements (id, text_nl, sort_order, active, published_at, published_by, "
                    "created_at, updated_at) VALUES "
                    # Published through the API: stamped.
                    "('a-on', 'Aan', 0, true, '2026-02-01T10:00:00+00', 'admin', now(), now()), "
                    # Switched on by hand in the database: never stamped.
                    "('a-hand', 'Hand', 1, true, NULL, NULL, '2026-01-01T10:00:00+00', '2026-01-05T10:00:00+00'), "
                    # Published once, unpublished since: the record of the last publication stays.
                    "('a-off', 'Uit', 2, false, '2026-02-02T10:00:00+00', 'admin', now(), now()), "
                    "('a-draft', 'Concept', 3, false, NULL, NULL, now(), now())"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO signage_channels (id, slug, name, edition_id, active, epoch, revision, "
                    "created_at, updated_at) VALUES "
                    "('c-on', 'on', 'On', 'ed-now', true, now(), 1, now(), now()), "
                    "('c-off', 'off', 'Off', 'ed-now', false, now(), 1, now(), now())"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO signage_templates (id, name, background, layers, created_at, updated_at) "
                    "VALUES ('t', 'Template', '{}', '[]', now(), now())"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO signage_slides (id, channel_id, template_id, sort_order, kind, duration, active, "
                    "content, created_at, updated_at) VALUES "
                    "('s-on', 'c-on', 't', 0, 'notice', 10, true, '{}', now(), now()), "
                    "('s-off', 'c-on', 't', 1, 'notice', 10, false, '{}', now(), now())"
                )
            )

        command.upgrade(config, "023")

        for table in PUBLISHED_TABLES:
            columns = _columns(database, table)
            assert "active" not in columns, table
            assert columns["published"]["nullable"] is False, table
        editions = _columns(database, "editions")
        assert "active" not in editions and editions["is_current"]["nullable"] is False
        assert "uq_editions_active_type" not in _index_names(database, "editions")
        assert "uq_editions_current_type" in _index_names(database, "editions")

        with database.begin() as connection:
            for table, on, off in (
                ("faq_items", "faq-on", "faq-off"),
                ("announcements", "a-on", "a-off"),
                ("signage_channels", "c-on", "c-off"),
                ("signage_slides", "s-on", "s-off"),
            ):
                rows = dict(connection.execute(text(f"SELECT id, published FROM {table}")).all())
                assert rows[on] is True and rows[off] is False, table
            assert dict(connection.execute(text("SELECT id, is_current FROM editions")).all()) == {
                "ed-now": True,
                "ed-old": False,
                "ed-bourse": True,
            }
            published_at = dict(connection.execute(text("SELECT id, published_at FROM announcements")).all())
            # A published announcement always says since when; the hand-made one gets its last update.
            assert published_at["a-on"] == datetime(2026, 2, 1, 10, tzinfo=UTC)
            assert published_at["a-hand"] == datetime(2026, 1, 5, 10, tzinfo=UTC)
            # An unpublished one keeps whatever record it had.
            assert published_at["a-off"] == datetime(2026, 2, 2, 10, tzinfo=UTC)
            assert published_at["a-draft"] is None

        # The partial unique index follows the renamed column: one current edition per type.
        with pytest.raises(IntegrityError), database.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO editions (id, year, month, venue_id, edition_type, is_current, created_at, "
                    "updated_at) VALUES ('ed-dup', 2027, 'march', 'v', 'festival', true, now(), now())"
                )
            )

        command.downgrade(config, "022")

        for table in PUBLISHED_TABLES:
            columns = _columns(database, table)
            assert "published" not in columns, table
            assert columns["active"]["nullable"] is False, table
        editions = _columns(database, "editions")
        assert "is_current" not in editions and editions["active"]["nullable"] is False
        assert "uq_editions_active_type" in _index_names(database, "editions")
        assert "uq_editions_current_type" not in _index_names(database, "editions")
        with database.begin() as connection:
            assert dict(connection.execute(text("SELECT id, active FROM faq_items")).all()) == {
                "faq-on": True,
                "faq-off": False,
            }
            assert dict(connection.execute(text("SELECT id, active FROM editions")).all()) == {
                "ed-now": True,
                "ed-old": False,
                "ed-bourse": True,
            }
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def test_a_null_flag_stays_hidden(monkeypatch):
    """The old queries compared the flag with true, which excludes NULL: such a row was hidden and still is."""
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_published_current_null_{uuid4().hex}"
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
        command.upgrade(config, "022")
        with database.begin() as connection:
            connection.execute(text("INSERT INTO venues (id, name) VALUES ('v', 'Venue')"))
            connection.execute(text("ALTER TABLE faq_items ALTER COLUMN active DROP NOT NULL"))
            connection.execute(text("ALTER TABLE editions ALTER COLUMN active DROP NOT NULL"))
            connection.execute(
                text(
                    "INSERT INTO faq_items (id, question_nl, answer_nl, sort_order, active) "
                    "VALUES ('faq-null', 'Vraag', 'Antwoord', 0, NULL)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO editions (id, year, month, venue_id, edition_type, active, created_at, updated_at) "
                    "VALUES ('ed-null', 2026, 'march', 'v', 'festival', NULL, now(), now())"
                )
            )

        command.upgrade(config, "023")

        with database.begin() as connection:
            assert connection.execute(text("SELECT published FROM faq_items")).scalar_one() is False
            assert connection.execute(text("SELECT is_current FROM editions")).scalar_one() is False
        assert _columns(database, "faq_items")["published"]["nullable"] is False
        assert _columns(database, "editions")["is_current"]["nullable"] is False
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
