"""Migration 029 creates the photo album tables (#1807).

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

TABLES = ("photo_albums", "album_photos", "album_photo_renditions")
_ALBUM = "INSERT INTO photo_albums (id, edition_id, title_nl) VALUES (:id, :edition, :title)"
_PHOTO = (
    "INSERT INTO album_photos (id, album_id, position, width, height, size_bytes, source_sha256) "
    "VALUES (:id, :album, :position, 100, 80, 10, :sha)"
)
_RENDITION = (
    "INSERT INTO album_photo_renditions (photo_id, width, height, file, size_bytes) "
    "VALUES (:photo, :width, 80, :file, 10)"
)


def test_the_migration_creates_the_tables_tolerantly_and_they_go_on_downgrade(monkeypatch):
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    schema = f"test_photo_albums_{uuid4().hex}"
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
        command.upgrade(config, "028")
        with admin.begin() as connection:
            connection.execute(
                text(f'CREATE TABLE "{decoy}".photo_albums (id varchar(64) PRIMARY KEY, title_nl varchar(200))')
            )
        assert not any(inspect(database).has_table(table, schema=schema) for table in TABLES)

        command.upgrade(config, "029")

        inspector = inspect(database)
        columns = {
            table: {column["name"]: column for column in inspector.get_columns(table, schema=schema)}
            for table in TABLES
        }
        assert set(columns["photo_albums"]) == {
            "id",
            "edition_id",
            "title_nl",
            "title_fr",
            "title_en",
            "description_nl",
            "description_fr",
            "description_en",
            "published",
            "created_at",
            "updated_at",
        }
        assert set(columns["album_photos"]) == {
            "id",
            "album_id",
            "position",
            "alt_nl",
            "alt_fr",
            "alt_en",
            "caption_nl",
            "caption_fr",
            "caption_en",
            "width",
            "height",
            "size_bytes",
            "source_sha256",
            "created_at",
        }
        assert set(columns["album_photo_renditions"]) == {"photo_id", "width", "height", "file", "size_bytes"}
        for required in ("edition_id", "title_nl", "published", "created_at", "updated_at"):
            assert columns["photo_albums"][required]["nullable"] is False, required
        for optional in ("title_fr", "title_en", "description_nl"):
            assert columns["photo_albums"][optional]["nullable"] is True, optional
        for required in ("album_id", "position", "width", "height", "size_bytes", "source_sha256"):
            assert columns["album_photos"][required]["nullable"] is False, required
        assert columns["album_photos"]["alt_nl"]["nullable"] is True
        photo_uniques = {u["name"] for u in inspector.get_unique_constraints("album_photos", schema=schema)}
        assert photo_uniques == {"uq_album_photos_position", "uq_album_photos_source"}
        assert [u["name"] for u in inspector.get_unique_constraints("album_photo_renditions", schema=schema)] == [
            "uq_album_photo_renditions_file"
        ]
        indexes = {index["name"] for table in TABLES for index in inspector.get_indexes(table, schema=schema)}
        assert {"ix_photo_albums_edition_id", "ix_album_photos_album_id"} <= indexes

        with database.begin() as connection:
            # Nothing existed before, so nothing is backfilled and nothing is public.
            for table in TABLES:
                assert connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table
            connection.execute(text("INSERT INTO venues (id, name) VALUES ('v', 'Venue')"))
            connection.execute(
                text(
                    "INSERT INTO editions (id, year, month, venue_id, edition_type, is_current, created_at, updated_at) "
                    "VALUES ('ed1', 2024, 'march', 'v', 'festival', false, now(), now())"
                )
            )
            # An album that does not name the flag is an unpublished draft, with timestamps from the database.
            connection.execute(text(_ALBUM), {"id": "a1", "edition": "ed1", "title": "Opening"})
            row = connection.execute(text("SELECT published, created_at, updated_at FROM photo_albums")).one()
            assert row.published is False and row.created_at is not None and row.updated_at is not None

        # The database itself refuses a blank Dutch title, an unknown edition, the same upload twice in one album,
        # two photos at one position (a reorder is only consistent at commit, hence DEFERRED), two renditions of
        # one width and one file under two references.
        with pytest.raises(IntegrityError, match="ck_photo_albums_title_nl"), database.begin() as connection:
            connection.execute(text(_ALBUM), {"id": "a2", "edition": "ed1", "title": "   "})
        with pytest.raises(IntegrityError, match="photo_albums_edition_id_fkey"), database.begin() as connection:
            connection.execute(text(_ALBUM), {"id": "a3", "edition": "nope", "title": "X"})
        with database.begin() as connection:
            connection.execute(text(_PHOTO), {"id": "p1", "album": "a1", "position": 0, "sha": "a" * 64})
            connection.execute(text(_PHOTO), {"id": "p2", "album": "a1", "position": 1, "sha": "b" * 64})
            connection.execute(text(_RENDITION), {"photo": "p1", "width": 100, "file": "f1.webp"})
            connection.execute(text(_RENDITION), {"photo": "p1", "width": 50, "file": "f2.webp"})
            # Positions may be swapped inside one transaction.
            connection.execute(text("UPDATE album_photos SET position = 1 WHERE id = 'p1'"))
            connection.execute(text("UPDATE album_photos SET position = 0 WHERE id = 'p2'"))
        with pytest.raises(IntegrityError, match="uq_album_photos_position"), database.begin() as connection:
            connection.execute(text("UPDATE album_photos SET position = 0 WHERE id = 'p1'"))
        with pytest.raises(IntegrityError, match="uq_album_photos_source"), database.begin() as connection:
            connection.execute(text(_PHOTO), {"id": "p3", "album": "a1", "position": 2, "sha": "a" * 64})
        with pytest.raises(IntegrityError, match="uq_album_photo_renditions_file"), database.begin() as connection:
            connection.execute(text(_RENDITION), {"photo": "p2", "width": 100, "file": "f1.webp"})
        with pytest.raises(IntegrityError, match="album_photo_renditions_pkey"), database.begin() as connection:
            connection.execute(text(_RENDITION), {"photo": "p1", "width": 100, "file": "f9.webp"})
        # The same bytes in another album are another photo.
        with database.begin() as connection:
            connection.execute(text(_ALBUM), {"id": "a4", "edition": "ed1", "title": "Tweede"})
            connection.execute(text(_PHOTO), {"id": "p4", "album": "a4", "position": 0, "sha": "a" * 64})

        # Deleting an album, or its edition, takes its photos and renditions with it.
        with database.begin() as connection:
            connection.execute(text("DELETE FROM photo_albums WHERE id = 'a4'"))
            assert connection.execute(text("SELECT count(*) FROM album_photos WHERE album_id = 'a4'")).scalar_one() == 0
            connection.execute(text("DELETE FROM editions WHERE id = 'ed1'"))
            for table in TABLES:
                assert connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table

        # Downgrade documents the loss: the three tables are gone; the decoy and the other tables are not touched.
        command.downgrade(config, "028")
        assert not any(inspect(database).has_table(table, schema=schema) for table in TABLES)
        assert inspect(database).has_table("photo_albums", schema=decoy)
        assert inspect(database).has_table("editions", schema=schema)
        command.upgrade(config, "029")
        with database.begin() as connection:
            for table in TABLES:
                assert connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table

        # A database whose application already created the album table at startup migrates without failing, and
        # keeps what is in it; the tables it was missing are created.
        command.downgrade(config, "028")
        with database.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE photo_albums (id varchar(64) PRIMARY KEY, edition_id varchar(100) NOT NULL, "
                    "title_nl varchar(200) NOT NULL, published boolean NOT NULL DEFAULT false, "
                    "created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO photo_albums (id, edition_id, title_nl, created_at, updated_at) "
                    "VALUES ('kept', 'x', 'Bestond al', now(), now())"
                )
            )
        command.upgrade(config, "029")
        with database.begin() as connection:
            kept = connection.execute(text("SELECT title_nl FROM photo_albums WHERE id = 'kept'")).scalar_one()
            assert kept == "Bestond al"
        assert all(inspect(database).has_table(table, schema=schema) for table in TABLES)

        # The downgrade also copes with tables that are already gone.
        with database.begin() as connection:
            connection.execute(text("DROP TABLE album_photo_renditions"))
        command.downgrade(config, "028")
        assert not any(inspect(database).has_table(table, schema=schema) for table in TABLES)
    finally:
        database.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            connection.execute(text(f'DROP SCHEMA "{decoy}" CASCADE'))
        admin.dispose()
