"""Migration 022 folds ``active`` into ``archived_at`` on six entities and can be reversed (#1797)."""

import os
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")

TABLES = ("venues", "rooms", "table_types", "organizations", "stamp_card_types", "event_order_questions")


def _columns(database, table: str) -> set[str]:
    return {column["name"] for column in inspect(database).get_columns(table)}


def test_inactive_rows_become_archived_and_back(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_archived_at_{uuid4().hex}"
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
        command.upgrade(config, "021")
        with database.begin() as connection:
            connection.execute(
                text("INSERT INTO venues (id, name, active) VALUES ('v-on', 'On', true), ('v-off', 'Off', false)")
            )
            connection.execute(
                text(
                    "INSERT INTO rooms (id, name, venue_id, width_m, length_m, color, active, dimensions_placeholder) "
                    "VALUES ('r-on', 'On', 'v-on', 1, 1, '#000000', true, false), "
                    "('r-off', 'Off', 'v-on', 1, 1, '#000000', false, false)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO table_types (id, name, venue_id, shape, width_m, length_m, height_type, capacity, active) "
                    "VALUES ('t-on', 'On', 'v-on', 'round', 1, 1, 'low', 4, true), "
                    "('t-off', 'Off', 'v-on', 'round', 1, 1, 'low', 4, false)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO organizations (name, type, active, image, website) "
                    "VALUES ('On', 'vendor', true, '', ''), ('Off', 'vendor', false, '', '')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO stamp_card_types (id, name_nl, box_count, reward_label_nl, active, created_at, updated_at) "
                    "VALUES ('s-on', 'On', 2, 'Fles', true, now(), now()), ('s-off', 'Off', 2, 'Fles', false, now(), now())"
                )
            )

            connection.execute(
                text(
                    "INSERT INTO editions (id, year, month, venue_id, edition_type, active, created_at, updated_at) "
                    "VALUES ('ed', 2026, 'march', 'v-on', 'festival', false, now(), now())"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO events (id, edition_id, title_nl, date, start_time, category, active, created_at, updated_at) "
                    "VALUES ('ev', 'ed', 'Feest', '2026-03-01', '12:00', 'general', true, now(), now())"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO event_order_questions (id, event_id, kind, title_nl, active, sort_order) "
                    "VALUES ('q-on', 'ev', 'free_text', 'On', true, 0), ('q-off', 'ev', 'free_text', 'Off', false, 1)"
                )
            )

        command.upgrade(config, "022")

        for table in TABLES:
            columns = _columns(database, table)
            assert "active" not in columns, table
            assert "archived_at" in columns, table
        with database.begin() as connection:
            for table, key in (
                ("venues", "id"),
                ("rooms", "id"),
                ("table_types", "id"),
                ("stamp_card_types", "id"),
                ("event_order_questions", "id"),
            ):
                rows = dict(connection.execute(text(f"SELECT {key}, archived_at IS NOT NULL FROM {table}")).all())
                assert len(rows) == 2 and rows == {k: k.endswith("-off") for k in rows}, table
            organizations = dict(
                connection.execute(text("SELECT name, archived_at IS NOT NULL FROM organizations")).all()
            )
            assert organizations == {"On": False, "Off": True}

        command.downgrade(config, "021")

        for table in TABLES:
            columns = {column["name"]: column for column in inspect(database).get_columns(table)}
            assert "archived_at" not in columns, table
            assert not columns["active"]["nullable"], table
        with database.begin() as connection:
            active = dict(connection.execute(text("SELECT id, active FROM venues")).all())
            assert active == {"v-on": True, "v-off": False}
            organizations = dict(connection.execute(text("SELECT name, active FROM organizations")).all())
            assert organizations == {"On": True, "Off": False}
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
