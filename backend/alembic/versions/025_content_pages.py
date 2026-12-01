"""Add ``content_pages``: managed text pages, History and Practical information (#1802, #1670).

One row per page, named by a stable ``key``; the page's translated URL slugs belong to the key and live in
code (``app.services.content_page_defs``). ``title_nl`` is required and the French/English titles are optional
translations; the Markdown body is stored per language the same way (``body_nl`` is ``NOT NULL`` and may be empty
while the page is a draft, ``body_fr``/``body_en`` are optional). ``published`` is the single visibility flag
(default ``false``) and a check constraint keeps a published page from having an empty Dutch body.

Upgrade, in one transaction:

* the table is created unless it already exists. The application creates missing tables at startup, so a
  database that started the new release before it migrated already has the (empty) table; that is tolerated
  instead of failing, and the seed below still runs (the table the application creates has no database-side
  timestamp default, so the seed sets ``created_at`` and ``updated_at`` itself);
* ``history`` and ``practical-information`` are inserted as **unpublished drafts** with only a title in each
  language and an empty Dutch body, so the owner can fill them in. ``ON CONFLICT DO NOTHING`` makes the seed
  idempotent: a row an admin already created or edited (a re-run, a started-early release) is never overwritten.
  Nothing becomes public: unpublished pages answer 404 and are in neither the navigation nor the sitemap.

Older code does not know the table, so an overlapping old instance is unaffected.

Downgrade drops the table. The text and the published state of both pages are lost (the older code has no such
pages, so visitors see the same site as before this revision); take a backup first if the text should be kept.

Revision ID: 025
Revises: 024
"""

import sqlalchemy as sa

from alembic import op

revision = "025"
down_revision = "024"
branch_labels = None
depends_on = None

# The starting titles. A migration must not import application code; a test keeps them in step with
# ``app.services.content_page_defs``.
_SEED = (
    ("history", "Geschiedenis", "Histoire", "History"),
    ("practical-information", "Praktische informatie", "Informations pratiques", "Practical information"),
)


def upgrade() -> None:
    bind = op.get_bind()
    # Look in the schema this migration runs in (the first of the search path), not anywhere on it: a table of
    # the same name in another visible schema is not this one.
    if not sa.inspect(bind).has_table("content_pages", schema=bind.dialect.default_schema_name):
        op.create_table(
            "content_pages",
            sa.Column("key", sa.String(64), primary_key=True),
            sa.Column("title_nl", sa.String(200), nullable=False),
            sa.Column("title_fr", sa.String(200), nullable=True),
            sa.Column("title_en", sa.String(200), nullable=True),
            sa.Column("body_nl", sa.Text(), nullable=False, server_default=""),
            sa.Column("body_fr", sa.Text(), nullable=True),
            sa.Column("body_en", sa.Text(), nullable=True),
            sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_content_pages_title_nl"),
            sa.CheckConstraint(
                "(NOT published OR length(trim(body_nl)) > 0) IS TRUE", name="ck_content_pages_published_body"
            ),
        )
    insert = sa.text(
        "INSERT INTO content_pages (key, title_nl, title_fr, title_en, body_nl, published, created_at, updated_at) "
        "VALUES (:key, :title_nl, :title_fr, :title_en, '', false, now(), now()) ON CONFLICT (key) DO NOTHING"
    )
    for key, title_nl, title_fr, title_en in _SEED:
        bind.execute(insert, {"key": key, "title_nl": title_nl, "title_fr": title_fr, "title_en": title_en})


def downgrade() -> None:
    op.drop_table("content_pages")
