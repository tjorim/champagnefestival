"""Migration 027 creates ``news_items`` (#1805).

Runs entirely in schemas of its own: the shared ``public`` tables are cleaned up after every test by the
database fixtures, so this test never creates, drops or alters anything in ``public``.
"""

import os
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

_INSERT = (
    "INSERT INTO news_items (id, title_nl, outlet, published_on, url{extra_columns}) "
    "VALUES (:id, :title, :outlet, '2025-03-10', :url{extra_values})"
)


def _row(id_: str = "n1", *, title: str = "Titel", outlet: str = "Krant", url: str = "https://example.com/a") -> dict:
    return {"id": id_, "title": title, "outlet": outlet, "url": url}


def test_the_migration_creates_the_table_tolerantly_and_the_table_goes_on_downgrade(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_news_items_{uuid4().hex}"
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
        command.upgrade(config, "026")
        with admin.begin() as connection:
            connection.execute(
                text(f'CREATE TABLE "{decoy}".news_items (id varchar(64) PRIMARY KEY, title_nl varchar(300) NOT NULL)')
            )
        assert not inspect(database).has_table("news_items", schema=schema)

        command.upgrade(config, "027")

        columns = {column["name"]: column for column in inspect(database).get_columns("news_items", schema=schema)}
        assert set(columns) == {
            "id",
            "title_nl",
            "title_fr",
            "title_en",
            "outlet",
            "published_on",
            "url",
            "excerpt_nl",
            "excerpt_fr",
            "excerpt_en",
            "image",
            "published",
            "created_at",
            "updated_at",
        }
        for required in ("title_nl", "outlet", "published_on", "url", "published", "created_at", "updated_at"):
            assert columns[required]["nullable"] is False, required
        for optional in ("title_fr", "title_en", "excerpt_nl", "excerpt_fr", "excerpt_en", "image"):
            assert columns[optional]["nullable"] is True, optional
        assert "ix_news_items_published_on" in {
            index["name"] for index in inspect(database).get_indexes("news_items", schema=schema)
        }

        with database.begin() as connection:
            # Nothing existed before, so nothing is backfilled and nothing becomes public.
            assert connection.execute(text("SELECT count(*) FROM news_items")).scalar_one() == 0
            # An insert that does not name the flag is an unpublished draft, with timestamps from the database.
            connection.execute(text(_INSERT.format(extra_columns="", extra_values="")), _row())
            row = connection.execute(text("SELECT published, created_at, updated_at FROM news_items")).one()
            assert row.published is False and row.created_at is not None and row.updated_at is not None
            connection.execute(text("DELETE FROM news_items"))

        # The database itself refuses a blank title or outlet and any address that is not http(s).
        for constraint, values in (
            ("ck_news_items_title_nl", _row(title="   ")),
            ("ck_news_items_outlet", _row(outlet="")),
            ("ck_news_items_url_scheme", _row(url="javascript:alert(1)")),
            ("ck_news_items_url_scheme", _row(url="data:text/html,x")),
            ("ck_news_items_url_scheme", _row(url="ftp://example.com/")),
            ("ck_news_items_url_scheme", _row(url="//example.com/")),
        ):
            with pytest.raises(IntegrityError, match=constraint), database.begin() as connection:
                connection.execute(text(_INSERT.format(extra_columns="", extra_values="")), values)
        with database.begin() as connection:
            for address in ("http://example.com", "HTTPS://Example.com/x"):
                connection.execute(text(_INSERT.format(extra_columns="", extra_values="")), _row(address, url=address))
            assert connection.execute(text("SELECT count(*) FROM news_items")).scalar_one() == 2

        # Downgrade documents the loss: the table, and the mentions in it, are gone; the decoy is not ours.
        command.downgrade(config, "026")
        assert not inspect(database).has_table("news_items", schema=schema)
        assert inspect(database).has_table("news_items", schema=decoy)
        command.upgrade(config, "027")
        with database.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM news_items")).scalar_one() == 0

        # A database whose application already created the table at startup migrates without failing, and
        # keeps what is in it.
        command.downgrade(config, "026")
        with database.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE news_items (id varchar(64) PRIMARY KEY, title_nl varchar(300) NOT NULL, "
                    "outlet varchar(200) NOT NULL, published_on date NOT NULL, url varchar(2048) NOT NULL, "
                    "published boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL, "
                    "updated_at timestamptz NOT NULL)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO news_items (id, title_nl, outlet, published_on, url, published, created_at, updated_at) "
                    "VALUES ('kept', 'Bestond al', 'Krant', '2025-03-10', 'https://example.com/', true, now(), now())"
                )
            )
        command.upgrade(config, "027")
        with database.begin() as connection:
            kept = connection.execute(text("SELECT title_nl, published FROM news_items WHERE id = 'kept'")).one()
            assert (kept.title_nl, kept.published) == ("Bestond al", True)
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            connection.execute(text(f'DROP SCHEMA "{decoy}" CASCADE'))
        admin.dispose()
