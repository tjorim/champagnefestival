"""Migration 028 creates ``press_kit_items`` and seeds the press kit introduction (#1806).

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
from app.services.content_page_defs import PRESS
from tests.helpers import requires_postgres

pytestmark = requires_postgres("the Alembic migrations target PostgreSQL")

_INSERT = (
    "INSERT INTO press_kit_items (id, title_nl, position{extra_columns}) VALUES (:id, :title, :position{extra_values})"
)
_WITH_FILE = {"extra_columns": ", file, file_type, file_size", "extra_values": ", :file, :file_type, :file_size"}
_NO_EXTRA = {"extra_columns": "", "extra_values": ""}


def _row(id_: str = "p1", *, title: str = "Logo", position: int = 0, extra: dict | None = None) -> dict:
    return {"id": id_, "title": title, "position": position, **(extra or {})}


def test_the_migration_creates_the_table_and_seeds_the_intro_tolerantly_and_both_go_on_downgrade(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_press_kit_{uuid4().hex}"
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
        command.upgrade(config, "027")
        with admin.begin() as connection:
            connection.execute(
                text(
                    f'CREATE TABLE "{decoy}".press_kit_items (id varchar(64) PRIMARY KEY, title_nl varchar(200) NOT NULL)'
                )
            )
        assert not inspect(database).has_table("press_kit_items", schema=schema)

        command.upgrade(config, "028")

        columns = {column["name"]: column for column in inspect(database).get_columns("press_kit_items", schema=schema)}
        assert set(columns) == {
            "id",
            "title_nl",
            "title_fr",
            "title_en",
            "description_nl",
            "description_fr",
            "description_en",
            "file",
            "file_type",
            "file_size",
            "position",
            "published",
            "created_at",
            "updated_at",
        }
        for required in ("title_nl", "position", "published", "created_at", "updated_at"):
            assert columns[required]["nullable"] is False, required
        for optional in ("title_fr", "title_en", "description_nl", "file", "file_type", "file_size"):
            assert columns[optional]["nullable"] is True, optional
        uniques = inspect(database).get_unique_constraints("press_kit_items", schema=schema)
        assert [(u["name"], u["column_names"]) for u in uniques] == [("uq_press_kit_items_position", ["position"])]

        with database.begin() as connection:
            # Nothing existed before, so nothing is backfilled and nothing becomes public.
            assert connection.execute(text("SELECT count(*) FROM press_kit_items")).scalar_one() == 0
            # The introduction page is a draft with a title in every language and no text, like `history`.
            intro = connection.execute(
                text("SELECT title_nl, title_fr, title_en, body_nl, published FROM content_pages WHERE key = 'press'")
            ).one()
            assert (intro.title_nl, intro.title_fr, intro.title_en) == (
                PRESS.titles["nl"],
                PRESS.titles["fr"],
                PRESS.titles["en"],
            )
            assert intro.body_nl == "" and intro.published is False
            # An insert that does not name the flag is an unpublished draft, with timestamps from the database.
            connection.execute(text(_INSERT.format(**_NO_EXTRA)), _row())
            row = connection.execute(text("SELECT published, created_at, updated_at FROM press_kit_items")).one()
            assert row.published is False and row.created_at is not None and row.updated_at is not None
            connection.execute(text("DELETE FROM press_kit_items"))

        file = {"file": "a" * 32 + "-" + "b" * 64 + ".png", "file_type": "image/png", "file_size": 10}
        # The database itself refuses a blank title, a published item without a file, half-described files and
        # two items at the same position (a reorder is only consistent at commit, hence DEFERRED).
        for constraint, statement, values in (
            ("ck_press_kit_items_title_nl", _NO_EXTRA, _row(title="   ")),
            (
                "ck_press_kit_items_published_file",
                {"extra_columns": ", published", "extra_values": ", true"},
                _row(),
            ),
            ("ck_press_kit_items_file_details", _WITH_FILE, _row(extra={**file, "file_type": None})),
            ("ck_press_kit_items_file_details", _WITH_FILE, _row(extra={**file, "file_size": None})),
            ("ck_press_kit_items_file_details", _WITH_FILE, _row(extra={**file, "file": None})),
        ):
            with pytest.raises(IntegrityError, match=constraint), database.begin() as connection:
                connection.execute(text(_INSERT.format(**statement)), values)
        with database.begin() as connection:
            connection.execute(text(_INSERT.format(**_WITH_FILE)), _row("p1", extra=file))
            connection.execute(
                text(
                    _INSERT.format(
                        extra_columns=", published, file, file_type, file_size",
                        extra_values=", true, :file, :file_type, :file_size",
                    )
                ),
                _row("p2", position=1, extra=file),
            )
            assert connection.execute(text("SELECT count(*) FROM press_kit_items")).scalar_one() == 2
            # Positions may be swapped inside one transaction.
            connection.execute(text("UPDATE press_kit_items SET position = 1 WHERE id = 'p1'"))
            connection.execute(text("UPDATE press_kit_items SET position = 0 WHERE id = 'p2'"))
        with pytest.raises(IntegrityError, match="uq_press_kit_items_position"), database.begin() as connection:
            connection.execute(text("UPDATE press_kit_items SET position = 0 WHERE id = 'p1'"))

        # A page an admin already edited survives a re-run of the seed (ON CONFLICT DO NOTHING).
        with database.begin() as connection:
            connection.execute(
                text(
                    "UPDATE content_pages SET title_nl = 'Onze persmap', body_nl = 'Tekst', published = true WHERE key = 'press'"
                )
            )

        # Downgrade documents the loss: the table, and the items in it, and the intro page are gone; the decoy and
        # the other pages are not touched.
        command.downgrade(config, "027")
        assert not inspect(database).has_table("press_kit_items", schema=schema)
        assert inspect(database).has_table("press_kit_items", schema=decoy)
        with database.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM content_pages WHERE key = 'press'")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM content_pages")).scalar_one() == 2
        command.upgrade(config, "028")
        with database.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM press_kit_items")).scalar_one() == 0
            assert (
                connection.execute(text("SELECT title_nl FROM content_pages WHERE key = 'press'")).scalar_one()
                == PRESS.titles["nl"]
            )

        # A database whose application already created the table and the introduction at startup migrates without
        # failing, and keeps what is in them.
        command.downgrade(config, "027")
        with database.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE press_kit_items (id varchar(64) PRIMARY KEY, title_nl varchar(200) NOT NULL, "
                    "position integer NOT NULL, published boolean NOT NULL DEFAULT false, "
                    "created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO press_kit_items (id, title_nl, position, published, created_at, updated_at) "
                    "VALUES ('kept', 'Bestond al', 0, false, now(), now())"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO content_pages (key, title_nl, body_nl, published, created_at, updated_at) "
                    "VALUES ('press', 'Eigen titel', 'Tekst', true, now(), now())"
                )
            )
        command.upgrade(config, "028")
        with database.begin() as connection:
            kept = connection.execute(text("SELECT title_nl FROM press_kit_items WHERE id = 'kept'")).scalar_one()
            assert kept == "Bestond al"
            intro = connection.execute(text("SELECT title_nl, published FROM content_pages WHERE key = 'press'")).one()
            assert (intro.title_nl, intro.published) == ("Eigen titel", True)
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            connection.execute(text(f'DROP SCHEMA "{decoy}" CASCADE'))
        admin.dispose()
