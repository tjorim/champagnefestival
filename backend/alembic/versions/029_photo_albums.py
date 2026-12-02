"""Add ``photo_albums``, ``album_photos`` and ``album_photo_renditions`` (#1807, #1670).

An album belongs to an edition (a required Dutch ``title_nl`` with optional French and English titles, optional
translated descriptions) and holds photos in a manual order; the first photo is its cover. ``published`` is the single
visibility flag and defaults to ``false``, so nothing becomes public until an admin publishes it. A photo keeps its
alt text and caption per language, the dimensions of its largest rendition, the total size of its renditions (what
counts against the edition's storage budget) and the SHA-256 digest of the upload, which makes an upload retry-safe:
the same bytes in the same album are one photo (``uq_album_photos_source``). ``position`` is unique per album through
a deferrable constraint so a reorder can move several rows in one transaction (the same as ``faq_items``). Each
resized file is a row of ``album_photo_renditions`` (photo, width, height, the managed storage name, size): the files
are a **private** upload volume (``uploads/private/photo-albums``, see ``docs/photo-albums.md`` and
``docs/file-storage-contract.md``), their names are never URLs and the original upload is never kept.

Upgrade, in one transaction: each of the three tables is created unless it already exists. The application creates
missing tables at startup, so a database that started the new release before it migrated already has the (empty)
tables, and that is tolerated instead of failing. There is nothing to backfill: no album existed before this revision,
and the migration publishes nothing. Albums reference editions with ``ON DELETE CASCADE``; the application deletes an
edition's albums itself first so that their files are removed after the commit.

Older code does not know the tables, so an overlapping old instance is unaffected.

Downgrade drops the three tables. The albums, the photos' texts and their published state are lost, and so are the
references to the resized files (the older code has no such feature, so visitors see the same site as before this
revision); take a backup first if they should be kept. The files in ``uploads/private/photo-albums`` are not touched
by a migration: they stay behind unreferenced and can be removed with ``python -m app.services.album_photo_files``
once the downgrade is final.

Revision ID: 029
Revises: 028
"""

import sqlalchemy as sa

from alembic import op

revision = "029"
down_revision = "028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # Look in the schema this migration runs in (the first of the search path), not anywhere on it: a table of
    # the same name in another visible schema is not this one.
    schema = bind.dialect.default_schema_name
    inspector = sa.inspect(bind)
    if not inspector.has_table("photo_albums", schema=schema):
        op.create_table(
            "photo_albums",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("edition_id", sa.String(100), sa.ForeignKey("editions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title_nl", sa.String(200), nullable=False),
            sa.Column("title_fr", sa.String(200), nullable=True),
            sa.Column("title_en", sa.String(200), nullable=True),
            sa.Column("description_nl", sa.Text(), nullable=True),
            sa.Column("description_fr", sa.Text(), nullable=True),
            sa.Column("description_en", sa.Text(), nullable=True),
            sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_photo_albums_title_nl"),
        )
        op.create_index("ix_photo_albums_edition_id", "photo_albums", ["edition_id"])
    if not inspector.has_table("album_photos", schema=schema):
        op.create_table(
            "album_photos",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("album_id", sa.String(64), sa.ForeignKey("photo_albums.id", ondelete="CASCADE"), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("alt_nl", sa.String(300), nullable=True),
            sa.Column("alt_fr", sa.String(300), nullable=True),
            sa.Column("alt_en", sa.String(300), nullable=True),
            sa.Column("caption_nl", sa.String(500), nullable=True),
            sa.Column("caption_fr", sa.String(500), nullable=True),
            sa.Column("caption_en", sa.String(500), nullable=True),
            sa.Column("width", sa.Integer(), nullable=False),
            sa.Column("height", sa.Integer(), nullable=False),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.Column("source_sha256", sa.String(64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint(
                "album_id", "position", name="uq_album_photos_position", deferrable=True, initially="DEFERRED"
            ),
            sa.UniqueConstraint("album_id", "source_sha256", name="uq_album_photos_source"),
        )
        op.create_index("ix_album_photos_album_id", "album_photos", ["album_id"])
    if not inspector.has_table("album_photo_renditions", schema=schema):
        op.create_table(
            "album_photo_renditions",
            sa.Column(
                "photo_id", sa.String(64), sa.ForeignKey("album_photos.id", ondelete="CASCADE"), primary_key=True
            ),
            sa.Column("width", sa.Integer(), primary_key=True),
            sa.Column("height", sa.Integer(), nullable=False),
            sa.Column("file", sa.String(255), nullable=False),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.UniqueConstraint("file", name="uq_album_photo_renditions_file"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    schema = bind.dialect.default_schema_name
    inspector = sa.inspect(bind)
    for table in ("album_photo_renditions", "album_photos", "photo_albums"):
        if inspector.has_table(table, schema=schema):
            op.drop_table(table)
