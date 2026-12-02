"""Migration 025 creates ``content_pages`` and seeds two unpublished drafts (#1802)."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.services.content_page_defs import CONTENT_PAGE_DEFINITIONS
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")


def test_the_migration_seeds_unpublished_drafts_tolerantly_and_the_table_goes_on_downgrade(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_content_pages_{uuid4().hex}"
    # A table of the same name in another schema on the search path, as `create_all` leaves one in `public`. It
    # lives in a schema of its own: this test must never touch the shared `public` tables other tests clean up.
    decoy = f"{schema}_decoy"
    admin = create_engine(url)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'CREATE SCHEMA "{decoy}"'))
        connection.execute(text(f'CREATE TABLE "{schema}".alembic_version (version_num varchar(32) PRIMARY KEY)'))
    migration_url = url.update_query_dict({"options": f"-csearch_path={schema},{decoy},public"})
    monkeypatch.setenv("DATABASE_URL", migration_url.render_as_string(hide_password=False))
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    database = create_engine(migration_url)
    try:
        command.upgrade(config, "024")
        with admin.begin() as connection:
            connection.execute(
                text(
                    f'CREATE TABLE "{decoy}".content_pages (key varchar(64) PRIMARY KEY, title_nl varchar(200) NOT NULL, '
                    "created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL)"
                )
            )
        assert not inspect(database).has_table("content_pages", schema=schema)

        command.upgrade(config, "025")

        columns = {column["name"]: column for column in inspect(database).get_columns("content_pages", schema=schema)}
        assert columns["title_nl"]["nullable"] is False and columns["body_nl"]["nullable"] is False
        assert columns["published"]["nullable"] is False
        with database.begin() as connection:
            rows = connection.execute(
                text("SELECT key, title_nl, title_fr, title_en, body_nl, published FROM content_pages ORDER BY key")
            ).all()
            # Both pages start as unpublished drafts with the same titles the application seeds. The press kit's
            # introduction (#1806) is seeded by revision 028 and is not there yet.
            assert [(r.key, r.title_nl, r.title_fr, r.title_en) for r in rows] == sorted(
                (d.key, d.titles["nl"], d.titles["fr"], d.titles["en"])
                for d in CONTENT_PAGE_DEFINITIONS
                if d.key != "press"
            )
            assert all(r.body_nl == "" and r.published is False for r in rows)
            # An insert that does not name the flag or the body is an unpublished draft too.
            connection.execute(text("INSERT INTO content_pages (key, title_nl) VALUES ('press-kit', 'Persmap')"))
            assert (
                connection.execute(text("SELECT published FROM content_pages WHERE key='press-kit'")).scalar_one()
                is False
            )
            # The database refuses a published page without Dutch text.
            with pytest.raises(IntegrityError, match="ck_content_pages_published_body"), connection.begin_nested():
                connection.execute(text("UPDATE content_pages SET published = true WHERE key = 'press-kit'"))
            connection.execute(text("DELETE FROM content_pages WHERE key = 'press-kit'"))

        # Tolerant and idempotent: a page an admin already edited survives a re-run of the seed.
        with database.begin() as connection:
            connection.execute(
                text(
                    "UPDATE content_pages SET title_nl = 'Onze geschiedenis', body_nl = 'Tekst', published = true "
                    "WHERE key = 'history'"
                )
            )
            connection.execute(text("DELETE FROM content_pages WHERE key = 'practical-information'"))
        command.downgrade(config, "024")
        assert not inspect(database).has_table("content_pages", schema=schema)
        command.upgrade(config, "025")
        with database.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM content_pages")).scalar_one() == 2

        # A database whose application already created the (empty) table at startup migrates without failing.
        command.downgrade(config, "024")
        with database.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE content_pages (key varchar(64) PRIMARY KEY, title_nl varchar(200) NOT NULL, title_fr varchar(200), title_en varchar(200), body_nl text NOT NULL DEFAULT '', published boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO content_pages (key, title_nl, body_nl, published, created_at, updated_at) VALUES ('history', 'Eigen titel', 'Tekst', true, now(), now())"
                )
            )
        command.upgrade(config, "025")
        with database.begin() as connection:
            history = connection.execute(
                text("SELECT title_nl, published FROM content_pages WHERE key='history'")
            ).one()
            assert (history.title_nl, history.published) == ("Eigen titel", True)
            assert connection.execute(text("SELECT count(*) FROM content_pages")).scalar_one() == 2
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            connection.execute(text(f'DROP SCHEMA "{decoy}" CASCADE'))
        admin.dispose()
