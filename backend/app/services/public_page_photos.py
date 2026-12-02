"""The photo gallery as public pages (#1807, step 7 of #1670).

`PHOTOS` (`/fotos`, `/en/photos`, `/fr/photos`) lists the public albums and `ALBUM` (`/fotos/{id}` and the same under
the other slugs) shows one. The album's id is its address: it is stable (it never changes when the title does),
unique, and unguessable enough that a draft cannot be found by guessing a name. Which albums are public is decided
once, by `app.services.photo_albums_service.is_public` (published, edition published, at least one photo); both
pages answer 404 and drop out of the sitemap for anything else, so an unpublished album is never listed or
rendered, and the list page itself 404s while there is nothing to show. The slugs equal the `photosPageItem` in
`frontend/src/config/navigation.ts`.

Every album page carries the privacy note and the request-removal link (the contact section of the landing page),
which is part of the takedown path in `docs/photo-albums.md`.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.vocabularies import Locale
from app.schemas.photo_albums import PhotoAlbumPublicOut, PhotoRenditionPublicOut
from app.services import photo_albums_service
from app.services.errors import NotFoundError
from app.services.frontend_i18n_snippets import (
    FESTIVAL_NAME,
    PHOTOS_ALL_ALBUMS,
    PHOTOS_EDITION_LINK,
    PHOTOS_LEAD,
    PHOTOS_PRIVACY_LINK,
    PHOTOS_PRIVACY_NOTE,
    PHOTOS_REMOVAL,
    PHOTOS_TITLE,
    past_edition_name,
    photo_alt_text,
    photo_count_text,
)
from app.services.public_page_editions import EDITION
from app.services.public_page_registry import (
    LOCALE_PREFIX,
    PageContext,
    PageInstance,
    PublicPage,
    RenderedPage,
    page_path,
    public_url,
)
from app.services.public_render import render_album_content, render_photos_content

_LIST_WIDTH = 480
_PAGE_WIDTH = 960


def _pick(renditions: list[PhotoRenditionPublicOut], width: int) -> PhotoRenditionPublicOut:
    """The narrowest rendition of at least *width*, else the largest there is."""
    return next((rendition for rendition in renditions if rendition.width >= width), renditions[-1])


def _edition_name(album: PhotoAlbumPublicOut, locale: Locale) -> str:
    return past_edition_name(
        edition_type=album.edition_type, month=album.edition_month, year=album.edition_year, locale=locale
    )


async def _render_photos(ctx: PageContext) -> RenderedPage:
    albums = await photo_albums_service.list_public(ctx.db, ctx.locale)
    if not albums:
        raise NotFoundError("There are no photo albums to show.", code="photo_albums_page_not_found")
    rows = []
    for album in albums:
        cover = _pick(album.cover.renditions, _LIST_WIDTH)
        rows.append(
            {
                "title": album.title,
                "href": page_path(ALBUM, ctx.locale, {"id": album.id}),
                "edition": _edition_name(album, ctx.locale),
                "count": photo_count_text(album.photo_count, ctx.locale),
                "cover_src": cover.url,
                "cover_alt": photo_alt_text(album.cover.alt, album.title, 1, ctx.locale),
                "width": cover.width,
                "height": cover.height,
            }
        )
    return RenderedPage(
        title=f"{PHOTOS_TITLE[ctx.locale]} — {FESTIVAL_NAME}",
        description=PHOTOS_LEAD[ctx.locale],
        content=render_photos_content(title=PHOTOS_TITLE[ctx.locale], lead=PHOTOS_LEAD[ctx.locale], albums=rows),
        content_locale=ctx.locale,
    )


async def _list_photos(db: AsyncSession) -> list[PageInstance]:
    lastmod = await photo_albums_service.last_modified(db)
    return [PageInstance(lastmod=lastmod.date())] if lastmod is not None else []


async def _render_album(ctx: PageContext) -> RenderedPage:
    album = await photo_albums_service.get_public(ctx.db, ctx.params["id"], ctx.locale)
    locale = ctx.locale
    edition = _edition_name(album, locale)
    count = photo_count_text(album.photo_count, locale)
    prefix = LOCALE_PREFIX[locale]
    photos = []
    for number, photo in enumerate(album.photos, start=1):
        shown = _pick(photo.renditions, _PAGE_WIDTH)
        photos.append(
            {
                "src": shown.url,
                "alt": photo_alt_text(photo.alt, album.title, number, locale),
                "width": shown.width,
                "height": shown.height,
                "caption": photo.caption,
            }
        )
    largest = album.cover.renditions[-1]
    return RenderedPage(
        title=f"{album.title} — {FESTIVAL_NAME}",
        description=album.description or f"{album.title}: {edition}, {count}.",
        content=render_album_content(
            title=album.title,
            description=album.description,
            edition=edition,
            count=count,
            photos=photos,
            back_label=PHOTOS_ALL_ALBUMS[locale],
            back_href=page_path(PHOTOS, locale),
            edition_label=PHOTOS_EDITION_LINK[locale],
            edition_href=page_path(EDITION, locale, {"id": album.edition_id}) if album.edition_archived else None,
            privacy_note=PHOTOS_PRIVACY_NOTE[locale],
            privacy_label=PHOTOS_PRIVACY_LINK[locale],
            privacy_href=f"{prefix}/privacy",
            removal_label=PHOTOS_REMOVAL[locale],
            removal_href=f"{prefix or '/'}#contact",
        ),
        content_locale=locale,
        image=public_url(largest.url),
    )


async def _list_albums(db: AsyncSession) -> list[PageInstance]:
    return [
        PageInstance(params={"id": album.id}, lastmod=album.updated_at.date())
        for album in await photo_albums_service.list_public(db, None)
    ]


PHOTOS = PublicPage(
    key="photos",
    slugs={"nl": "fotos", "en": "photos", "fr": "photos"},
    render=_render_photos,
    list_instances=_list_photos,
    changefreq="monthly",
    priority=0.6,
)

ALBUM = PublicPage(
    key="photo-album",
    slugs={"nl": "fotos/{id}", "en": "photos/{id}", "fr": "photos/{id}"},
    render=_render_album,
    list_instances=_list_albums,
    changefreq="yearly",
    priority=0.5,
)
