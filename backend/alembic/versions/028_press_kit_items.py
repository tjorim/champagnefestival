"""Add ``press_kit_items`` and seed the press kit introduction page (#1806, #1670).

One row per downloadable press asset (a logo, edition artwork, a press text): a required Dutch ``title_nl`` with
optional French and English titles, optional translated descriptions and the file. The file is a **private** upload
(``uploads/private/press-kit``, see ``docs/press-kit.md`` and ``docs/file-storage-contract.md``): ``file`` is its
managed storage name (never a URL; there is none), ``file_type`` the media type found by sniffing the bytes and
``file_size`` their length. ``position`` is the manual order, unique through a deferrable constraint so a reorder
can move several rows in one transaction (the same as ``faq_items``). ``published`` is the single visibility flag and
defaults to ``false``, so nothing becomes public until an admin publishes it. Check constraints keep the Dutch title
from being blank, keep ``published`` from being true without a file, and keep the three file columns all set or all
empty.

Upgrade, in one transaction:

* the table is created unless it already exists. The application creates missing tables at startup, so a database
  that started the new release before it migrated already has the (empty) table, and that is tolerated instead of
  failing. There is nothing to backfill: no press kit item existed before this revision;
* the ``press`` content page (the introduction text above the downloads) is inserted as an **unpublished draft**
  with only a title in each language, like ``history`` in revision 025, when ``content_pages`` exists.
  ``ON CONFLICT DO NOTHING`` makes it idempotent: a row an admin already created or edited (a re-run, a release that
  started first and created it) is never overwritten. Nothing becomes public: the page answers 404 until an intro
  or a download is published.

Older code does not know the table or the page, so an overlapping old instance is unaffected.

Downgrade drops the table and deletes the ``press`` content page. The items and their published state, and the
introduction text, are lost (the older code has no such page, so visitors see the same site as before this revision);
take a backup first if they should be kept. The files in ``uploads/private/press-kit`` are not touched by a migration:
they stay behind unreferenced and can be deleted by hand once the downgrade is final.

Revision ID: 028
Revises: 027
"""

import sqlalchemy as sa

from alembic import op

revision = "028"
down_revision = "027"
branch_labels = None
depends_on = None

# The starting titles. A migration must not import application code; a test keeps them in step with
# ``app.services.content_page_defs.PRESS``.
_PRESS_TITLES = {"title_nl": "Persmap", "title_fr": "Dossier de presse", "title_en": "Press kit"}


def upgrade() -> None:
    bind = op.get_bind()
    # Look in the schema this migration runs in (the first of the search path), not anywhere on it: a table of
    # the same name in another visible schema is not this one.
    schema = bind.dialect.default_schema_name
    inspector = sa.inspect(bind)
    if not inspector.has_table("press_kit_items", schema=schema):
        op.create_table(
            "press_kit_items",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("title_nl", sa.String(200), nullable=False),
            sa.Column("title_fr", sa.String(200), nullable=True),
            sa.Column("title_en", sa.String(200), nullable=True),
            sa.Column("description_nl", sa.Text(), nullable=True),
            sa.Column("description_fr", sa.Text(), nullable=True),
            sa.Column("description_en", sa.Text(), nullable=True),
            sa.Column("file", sa.String(255), nullable=True),
            sa.Column("file_type", sa.String(100), nullable=True),
            sa.Column("file_size", sa.Integer(), nullable=True),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("position", name="uq_press_kit_items_position", deferrable=True, initially="DEFERRED"),
            sa.CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_press_kit_items_title_nl"),
            sa.CheckConstraint("(NOT published OR file IS NOT NULL) IS TRUE", name="ck_press_kit_items_published_file"),
            sa.CheckConstraint(
                "((file IS NULL) = (file_type IS NULL) AND (file IS NULL) = (file_size IS NULL)) IS TRUE",
                name="ck_press_kit_items_file_details",
            ),
        )
    if inspector.has_table("content_pages", schema=schema):
        bind.execute(
            sa.text(
                "INSERT INTO content_pages (key, title_nl, title_fr, title_en, body_nl, published, created_at, updated_at) "
                "VALUES ('press', :title_nl, :title_fr, :title_en, '', false, now(), now()) ON CONFLICT (key) DO NOTHING"
            ),
            _PRESS_TITLES,
        )


def downgrade() -> None:
    bind = op.get_bind()
    schema = bind.dialect.default_schema_name
    inspector = sa.inspect(bind)
    if inspector.has_table("content_pages", schema=schema):
        bind.execute(sa.text("DELETE FROM content_pages WHERE key = 'press'"))
    op.drop_table("press_kit_items")
