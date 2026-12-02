"""Add ``news_items``: press mentions for the "In the news" page (#1805, #1670).

One row per mention of the festival in the press: a required Dutch ``title_nl`` with optional French and
English titles, the ``outlet`` that published it, ``published_on`` (the date of the article) and an external
``url``, an optional translated excerpt and an optional ``image`` (a managed ``/uploads/news/<name>.jpg``
path, see ``docs/file-storage-contract.md``). ``published`` is the single visibility flag and defaults to
``false``, so nothing becomes public until an admin publishes it. Check constraints keep the Dutch title and the
outlet from being blank and keep any scheme but ``http``/``https`` out of ``url`` (``javascript:`` and ``data:``
included); the request schema validates the same.

Upgrade, in one transaction: the table is created unless it already exists. The application creates missing
tables at startup, so a database that started the new release before it migrated already has the (empty)
table, and that is tolerated instead of failing. There is nothing to backfill: no press mention existed before
this revision, so the table starts empty. Older code does not know the table, so an overlapping old instance is
unaffected.

Downgrade drops the table. The mentions and their published state are lost (the older code has no such page, so
visitors see the same site as before this revision); take a backup first if they should be kept. Image files
are not touched by a migration: the files in ``uploads/public/news`` stay behind unreferenced and can be
deleted by hand once the downgrade is final.

Revision ID: 027
Revises: 026
"""

import sqlalchemy as sa

from alembic import op

revision = "027"
down_revision = "026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # Look in the schema this migration runs in (the first of the search path), not anywhere on it: a table of
    # the same name in another visible schema is not this one.
    if sa.inspect(bind).has_table("news_items", schema=bind.dialect.default_schema_name):
        return
    op.create_table(
        "news_items",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("title_nl", sa.String(300), nullable=False),
        sa.Column("title_fr", sa.String(300), nullable=True),
        sa.Column("title_en", sa.String(300), nullable=True),
        sa.Column("outlet", sa.String(200), nullable=False),
        sa.Column("published_on", sa.Date(), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("excerpt_nl", sa.Text(), nullable=True),
        sa.Column("excerpt_fr", sa.Text(), nullable=True),
        sa.Column("excerpt_en", sa.Text(), nullable=True),
        sa.Column("image", sa.String(255), nullable=True),
        sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_news_items_title_nl"),
        sa.CheckConstraint("(length(trim(outlet)) > 0) IS TRUE", name="ck_news_items_outlet"),
        sa.CheckConstraint(
            "(substr(lower(url), 1, 7) = 'http://' OR substr(lower(url), 1, 8) = 'https://') IS TRUE",
            name="ck_news_items_url_scheme",
        ),
    )
    # The public list and the page are read newest article first.
    op.create_index("ix_news_items_published_on", "news_items", ["published_on"])


def downgrade() -> None:
    op.drop_table("news_items")
