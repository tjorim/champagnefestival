"""Migration 024 adds ``editions.published``; existing editions migrate unpublished (#1803)."""

import os
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")


def _columns(database, table: str) -> dict[str, dict]:
    return {column["name"]: column for column in inspect(database).get_columns(table)}


def test_existing_editions_migrate_unpublished_and_the_column_goes_on_downgrade(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_editions_published_{uuid4().hex}"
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
        command.upgrade(config, "023")
        assert "published" not in _columns(database, "editions")
        with database.begin() as connection:
            connection.execute(text("INSERT INTO venues (id, name) VALUES ('v', 'Venue')"))
            connection.execute(
                text(
                    "INSERT INTO editions (id, year, month, venue_id, edition_type, is_current, created_at, updated_at) "
                    "VALUES ('ed-now', 2026, 'march', 'v', 'festival', true, now(), now()), "
                    "('ed-old', 2024, 'march', 'v', 'festival', false, now(), now())"
                )
            )

        command.upgrade(config, "024")

        published = _columns(database, "editions")["published"]
        assert published["nullable"] is False
        with database.begin() as connection:
            # Nothing becomes public until an organiser opts in: every existing edition is unpublished.
            assert dict(connection.execute(text("SELECT id, published FROM editions")).all()) == {
                "ed-now": False,
                "ed-old": False,
            }
            # An insert that does not name the column (older code during a rolling deploy) is unpublished too.
            connection.execute(
                text(
                    "INSERT INTO editions (id, year, month, venue_id, edition_type, is_current, created_at, updated_at) "
                    "VALUES ('ed-new', 2025, 'march', 'v', 'bourse', false, now(), now())"
                )
            )
            assert connection.execute(text("SELECT published FROM editions WHERE id = 'ed-new'")).scalar_one() is False

        command.downgrade(config, "023")

        assert "published" not in _columns(database, "editions")
        with database.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM editions")).scalar_one() == 3
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
