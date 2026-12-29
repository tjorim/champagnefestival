"""Admin tools for content: FAQ, press mentions, press kit downloads, announcements, composed messages and policies.

See ``app.mcp.admin`` and the tier modules for the implementations; ``app.mcp.server`` registers these."""

from __future__ import annotations

from datetime import date, datetime

from app.mcp.admin import announcements as mcp_admin_announcements
from app.mcp.admin import composer as mcp_admin_composer
from app.mcp.admin import faq as mcp_admin_faq
from app.mcp.admin import news as mcp_admin_news
from app.mcp.admin import photo_albums as mcp_admin_photo_albums
from app.mcp.admin import policies as mcp_admin_policies
from app.mcp.admin import press_kit as mcp_admin_press_kit
from app.mcp.tools.base import McpBackendBase
from app.schemas import (
    AnnouncementLevel,
    ComposedMessageToolChannel,
)


class ContentTools(McpBackendBase):
    """Admin tools for content: FAQ, press mentions, announcements, composed messages and policies."""

    async def create_faq_item(
        self,
        question_nl: str | None = None,
        question_fr: str | None = None,
        question_en: str | None = None,
        answer_nl: str | None = None,
        answer_fr: str | None = None,
        answer_en: str | None = None,
        published: bool = True,
    ) -> dict:
        """Create an FAQ item, appended after the current last one. Requires the ``admin`` role.

        Fill the question and the answer in Dutch and
        optionally in the other languages; a language is shown only when both its
        question and answer are filled, otherwise visitors see Dutch.
        Display position isn't settable here — use ``reorder_faq_items`` to change it.
        ``published`` (default true) says whether visitors see the item; ``update_faq_item`` with
        ``published=false`` unpublishes it without deleting it.
        """
        self._require_admin()
        return await mcp_admin_faq.create_faq_item(
            self.session_factory,
            self._actor(),
            question_nl=question_nl,
            question_fr=question_fr,
            question_en=question_en,
            answer_nl=answer_nl,
            answer_fr=answer_fr,
            answer_en=answer_en,
            published=published,
        )

    async def list_faq_items(self) -> dict:
        """List every FAQ item and locale, published or not (admin shape). Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_faq.list_faq_items(self.session_factory)

    async def update_faq_item(
        self,
        faq_item_id: str,
        expected_revision: str,
        question_nl: str | None = None,
        question_fr: str | None = None,
        question_en: str | None = None,
        answer_nl: str | None = None,
        answer_fr: str | None = None,
        answer_en: str | None = None,
        published: bool | None = None,
    ) -> dict:
        """Partially update an FAQ item; omitted fields are left unchanged.

        An explicit empty string clears a translation; the Dutch question
        and answer must be kept. Display position isn't
        settable here — use ``reorder_faq_items`` to change it. ``published`` publishes or
        unpublishes the item. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_faq_items`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_faq.update_faq_item(
            self.session_factory,
            self._actor(),
            faq_item_id,
            question_nl=question_nl,
            question_fr=question_fr,
            question_en=question_en,
            answer_nl=answer_nl,
            answer_fr=answer_fr,
            answer_en=answer_en,
            published=published,
            expected_revision=expected_revision,
        )

    async def delete_faq_item(self, faq_item_id: str, expected_revision: str) -> dict:
        """Delete an FAQ item. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_faq_items`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_faq.delete_faq_item(
            self.session_factory, self._actor(), faq_item_id, expected_revision=expected_revision
        )

    async def reorder_faq_items(self, ordered_ids: list[str]) -> dict:
        """Reassign every FAQ item's display position to match ``ordered_ids``.

        ``ordered_ids`` must name every existing FAQ item exactly once — the
        same all-at-once semantics the admin UI's reorder control uses, so a
        reorder can't be partial, stale, or racing another admin's reorder.
        Requires the ``admin`` role.
        """
        self._require_admin()
        return await mcp_admin_faq.reorder_faq_items(self.session_factory, self._actor(), ordered_ids=ordered_ids)

    async def list_news_items(self) -> dict:
        """List every press mention ("In the news") and language, published or not, newest article first
        (admin shape). Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_news.list_news_items(self.session_factory)

    async def create_news_item(
        self,
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        outlet: str | None = None,
        published_on: date | None = None,
        url: str | None = None,
        excerpt_nl: str | None = None,
        excerpt_fr: str | None = None,
        excerpt_en: str | None = None,
        published: bool = False,
    ) -> dict:
        """Add a press mention. Requires the ``admin`` role.

        Required: the Dutch title, the ``outlet`` (newspaper or site), ``published_on`` (the article's
        date) and ``url`` (an ``http://`` or ``https://`` address; any other scheme is refused). French and
        English titles and the excerpts are optional and fall back to Dutch. It starts unpublished: pass
        ``published=true`` or call ``update_news_item`` to publish it. Images are uploaded in the admin UI.
        """
        self._require_admin()
        return await mcp_admin_news.create_news_item(
            self.session_factory,
            self._actor(),
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            outlet=outlet,
            published_on=published_on,
            url=url,
            excerpt_nl=excerpt_nl,
            excerpt_fr=excerpt_fr,
            excerpt_en=excerpt_en,
            published=published,
        )

    async def update_news_item(
        self,
        item_id: str,
        expected_revision: str,
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        outlet: str | None = None,
        published_on: date | None = None,
        url: str | None = None,
        excerpt_nl: str | None = None,
        excerpt_fr: str | None = None,
        excerpt_en: str | None = None,
        published: bool | None = None,
    ) -> dict:
        """Partially update a press mention; omitted fields are left unchanged.

        An explicit empty string clears a translation or an excerpt; the Dutch title, the outlet, the date
        and the address must be kept. ``published`` publishes or unpublishes the item (an unpublished item is
        in no public page, endpoint or sitemap). Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_news_items`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_news.update_news_item(
            self.session_factory,
            self._actor(),
            item_id,
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            outlet=outlet,
            published_on=published_on,
            url=url,
            excerpt_nl=excerpt_nl,
            excerpt_fr=excerpt_fr,
            excerpt_en=excerpt_en,
            published=published,
            expected_revision=expected_revision,
        )

    async def delete_news_item(self, item_id: str, expected_revision: str) -> dict:
        """Delete a press mention and its image file. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_news_items`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_news.delete_news_item(
            self.session_factory, self._actor(), item_id, expected_revision=expected_revision
        )

    async def list_press_kit_items(self) -> dict:
        """List every press kit download and language, published or not, in display order (admin shape).
        Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_press_kit.list_press_kit_items(self.session_factory)

    async def create_press_kit_item(
        self,
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        description_nl: str | None = None,
        description_fr: str | None = None,
        description_en: str | None = None,
    ) -> dict:
        """Add a press kit download as an unpublished draft. Requires the ``admin`` role.

        Required: the Dutch title. French and English titles and the descriptions are optional and fall back to
        Dutch. The file (an image, a PDF or a ZIP) is uploaded in the admin UI; an item cannot be published
        until it has one.
        """
        self._require_admin()
        return await mcp_admin_press_kit.create_press_kit_item(
            self.session_factory,
            self._actor(),
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            description_nl=description_nl,
            description_fr=description_fr,
            description_en=description_en,
        )

    async def update_press_kit_item(
        self,
        item_id: str,
        expected_revision: str,
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        description_nl: str | None = None,
        description_fr: str | None = None,
        description_en: str | None = None,
        published: bool | None = None,
    ) -> dict:
        """Partially update a press kit download; omitted fields are left unchanged.

        An explicit empty string clears a translation or a description; the Dutch title must be kept.
        ``published`` publishes or unpublishes the item (an unpublished item is in no public page, endpoint or
        sitemap and its file cannot be downloaded); publishing needs an uploaded file. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_press_kit_items`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_press_kit.update_press_kit_item(
            self.session_factory,
            self._actor(),
            item_id,
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            description_nl=description_nl,
            description_fr=description_fr,
            description_en=description_en,
            published=published,
            expected_revision=expected_revision,
        )

    async def delete_press_kit_item(self, item_id: str, expected_revision: str) -> dict:
        """Delete a press kit download and its file. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_press_kit_items`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_press_kit.delete_press_kit_item(
            self.session_factory, self._actor(), item_id, expected_revision=expected_revision
        )

    async def reorder_press_kit_items(self, ordered_ids: list[str]) -> dict:
        """Reassign every press kit download's position to match ``ordered_ids``.

        ``ordered_ids`` must name every existing download exactly once, the same all-at-once semantics the admin
        UI's reorder control uses. Requires the ``admin`` role.
        """
        self._require_admin()
        return await mcp_admin_press_kit.reorder_press_kit_items(
            self.session_factory, self._actor(), ordered_ids=ordered_ids
        )

    async def list_photo_albums(self, edition_id: str | None = None) -> dict:
        """List every photo album, published or not, newest edition first, without its photos (admin shape).
        `edition_id` narrows it to one edition. Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_photo_albums.list_photo_albums(self.session_factory, edition_id=edition_id)

    async def get_photo_album(self, album_id: str) -> dict:
        """Get one photo album with its photos in display order (every language, admin shape). Requires the
        ``admin`` role."""
        self._require_admin()
        return await mcp_admin_photo_albums.get_photo_album(self.session_factory, album_id)

    async def create_photo_album(
        self,
        edition_id: str | None = None,
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        description_nl: str | None = None,
        description_fr: str | None = None,
        description_en: str | None = None,
    ) -> dict:
        """Add a photo album to an edition as an unpublished draft without photos. Requires the ``admin`` role.

        Required: the edition and the Dutch title. French and English titles and the descriptions are optional and
        fall back to Dutch. Photos (PNG, JPEG or WebP) are uploaded in the admin UI; an album cannot be published
        until it has one.
        """
        self._require_admin()
        return await mcp_admin_photo_albums.create_photo_album(
            self.session_factory,
            self._actor(),
            edition_id=edition_id,
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            description_nl=description_nl,
            description_fr=description_fr,
            description_en=description_en,
        )

    async def update_photo_album(
        self,
        album_id: str,
        expected_revision: str,
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        description_nl: str | None = None,
        description_fr: str | None = None,
        description_en: str | None = None,
        published: bool | None = None,
    ) -> dict:
        """Partially update a photo album; omitted fields are left unchanged.

        An empty string clears a translation or a description (the Dutch title cannot be cleared). `published`
        publishes or unpublishes the album; publishing needs at least one photo, and the album is public only when
        its edition is published too. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``get_photo_album`` or ``list_photo_albums`` returned; it covers the album's photos.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_photo_albums.update_photo_album(
            self.session_factory,
            self._actor(),
            album_id,
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            description_nl=description_nl,
            description_fr=description_fr,
            description_en=description_en,
            published=published,
            expected_revision=expected_revision,
        )

    async def delete_photo_album(self, album_id: str, expected_revision: str) -> dict:
        """Delete a photo album and every photo in it, files included. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``get_photo_album`` or ``list_photo_albums`` returned; it covers the album's photos.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_photo_albums.delete_photo_album(
            self.session_factory, self._actor(), album_id, expected_revision=expected_revision
        )

    async def update_album_photo(
        self,
        album_id: str,
        photo_id: str,
        expected_revision: str,
        alt_nl: str | None = None,
        alt_fr: str | None = None,
        alt_en: str | None = None,
        caption_nl: str | None = None,
        caption_fr: str | None = None,
        caption_en: str | None = None,
    ) -> dict:
        """Edit a photo's alt texts and captions; omitted fields are left unchanged and an empty string clears a
        text. Requires the ``admin`` role.

        ``expected_revision`` is the photo's own ``revision`` that ``get_photo_album`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_photo_albums.update_album_photo(
            self.session_factory,
            self._actor(),
            album_id,
            photo_id,
            alt_nl=alt_nl,
            alt_fr=alt_fr,
            alt_en=alt_en,
            caption_nl=caption_nl,
            caption_fr=caption_fr,
            caption_en=caption_en,
            expected_revision=expected_revision,
        )

    async def delete_album_photo(self, album_id: str, photo_id: str, expected_revision: str) -> dict:
        """Delete one photo of an album and its files. Requires the ``admin`` role.

        ``expected_revision`` is the photo's own ``revision`` that ``get_photo_album`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_photo_albums.delete_album_photo(
            self.session_factory, self._actor(), album_id, photo_id, expected_revision=expected_revision
        )

    async def reorder_album_photos(self, album_id: str, ordered_ids: list[str]) -> dict:
        """Reassign every photo's position in an album to match ``ordered_ids``.

        ``ordered_ids`` must name every photo of the album exactly once, the same all-at-once semantics the admin
        UI's reorder control uses. The first photo is the album's cover. Requires the ``admin`` role.
        """
        self._require_admin()
        return await mcp_admin_photo_albums.reorder_album_photos(
            self.session_factory, self._actor(), album_id, ordered_ids=ordered_ids
        )

    async def list_announcements(self) -> dict:
        """List every site announcement, published or not, in display order (admin shape).
        Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_announcements.list_announcements(self.session_factory)

    async def create_announcement(
        self,
        text_nl: str | None = None,
        text_fr: str | None = None,
        text_en: str | None = None,
        level: AnnouncementLevel = "info",
        published: bool = False,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
        link_url: str | None = None,
        link_label_nl: str | None = None,
        link_label_fr: str | None = None,
        link_label_en: str | None = None,
    ) -> dict:
        """Create a site announcement, appended after the current last one. Requires the ``admin`` role.

        The Dutch text is required; other languages are
        optional and visitors fall back to Dutch. A ``link_url`` needs a Dutch link label. It is shown to visitors only while ``published`` (default false) and inside
        the ``starts_at``/``ends_at`` window, which only schedules a published announcement
        (timestamps must carry a timezone).
        """
        self._require_admin()
        return await mcp_admin_announcements.create_announcement(
            self.session_factory,
            self._actor(),
            text_nl=text_nl,
            text_fr=text_fr,
            text_en=text_en,
            level=level,
            published=published,
            starts_at=starts_at,
            ends_at=ends_at,
            link_url=link_url,
            link_label_nl=link_label_nl,
            link_label_fr=link_label_fr,
            link_label_en=link_label_en,
        )

    async def update_announcement(
        self,
        announcement_id: str,
        expected_revision: str,
        text_nl: str | None = None,
        text_fr: str | None = None,
        text_en: str | None = None,
        level: AnnouncementLevel | None = None,
        published: bool | None = None,
        starts_at: datetime | None = None,
        clear_starts_at: bool = False,
        ends_at: datetime | None = None,
        clear_ends_at: bool = False,
        link_url: str | None = None,
        clear_link_url: bool = False,
        link_label_nl: str | None = None,
        link_label_fr: str | None = None,
        link_label_en: str | None = None,
    ) -> dict:
        """Partially update an announcement; omitted fields are left unchanged.

        An explicit empty string clears a translation or a link label; ``clear_starts_at``,
        ``clear_ends_at`` and ``clear_link_url`` remove the window ends and the link. The
        Dutch text must be kept. Setting ``published`` publishes or unpublishes it.
        Display position isn't settable here — use ``reorder_announcements``. Requires the
        ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_announcements`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_announcements.update_announcement(
            self.session_factory,
            self._actor(),
            announcement_id,
            text_nl=text_nl,
            text_fr=text_fr,
            text_en=text_en,
            level=level,
            published=published,
            starts_at=starts_at,
            clear_starts_at=clear_starts_at,
            ends_at=ends_at,
            clear_ends_at=clear_ends_at,
            link_url=link_url,
            clear_link_url=clear_link_url,
            link_label_nl=link_label_nl,
            link_label_fr=link_label_fr,
            link_label_en=link_label_en,
            expected_revision=expected_revision,
        )

    async def reorder_announcements(self, ordered_ids: list[str]) -> dict:
        """Reassign every announcement's display position to match ``ordered_ids``, which must
        name every existing announcement exactly once. Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_announcements.reorder_announcements(
            self.session_factory, self._actor(), ordered_ids=ordered_ids
        )

    async def delete_announcement(self, announcement_id: str, expected_revision: str) -> dict:
        """Delete an announcement. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``list_announcements`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_announcements.delete_announcement(
            self.session_factory, self._actor(), announcement_id, expected_revision=expected_revision
        )

    async def list_composed_messages(self) -> dict:
        """List every composed message (announcement and/or push), newest first, with its state
        and push delivery counts. Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_composer.list_composed_messages(self.session_factory)

    async def get_composed_message(self, message_id: str) -> dict:
        """Get one composed message with its state and push delivery counts. Requires the
        ``admin`` role."""
        self._require_admin()
        return await mcp_admin_composer.get_composed_message(self.session_factory, message_id)

    async def create_composed_message(
        self,
        channels: list[ComposedMessageToolChannel],
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        body_nl: str | None = None,
        body_fr: str | None = None,
        body_en: str | None = None,
        level: AnnouncementLevel = "info",
        link_url: str | None = None,
    ) -> dict:
        """Create a composed message as a draft; nothing is delivered until
        ``schedule_composed_message``. Requires the ``admin`` role.

        ``channels`` is ``announcement`` (site banner), ``push`` (notification to opted-in
        subscribers) or both. A Dutch title and body are required; a language is used only when both its title and body are filled.
        """
        self._require_admin()
        return await mcp_admin_composer.create_composed_message(
            self.session_factory,
            self._actor(),
            channels=channels,
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            body_nl=body_nl,
            body_fr=body_fr,
            body_en=body_en,
            level=level,
            link_url=link_url,
        )

    async def update_composed_message(
        self,
        message_id: str,
        expected_revision: str,
        channels: list[ComposedMessageToolChannel] | None = None,
        title_nl: str | None = None,
        title_fr: str | None = None,
        title_en: str | None = None,
        body_nl: str | None = None,
        body_fr: str | None = None,
        body_en: str | None = None,
        level: AnnouncementLevel | None = None,
        link_url: str | None = None,
        clear_link_url: bool = False,
    ) -> dict:
        """Partially update a composed message that is still a draft; omitted fields are left
        unchanged, an explicit empty string clears a translation and ``clear_link_url`` removes the
        link. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``get_composed_message`` or ``list_composed_messages`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_composer.update_composed_message(
            self.session_factory,
            self._actor(),
            message_id,
            channels=channels,
            title_nl=title_nl,
            title_fr=title_fr,
            title_en=title_en,
            body_nl=body_nl,
            body_fr=body_fr,
            body_en=body_en,
            level=level,
            link_url=link_url,
            clear_link_url=clear_link_url,
            expected_revision=expected_revision,
        )

    async def schedule_composed_message(
        self, message_id: str, expected_revision: str, scheduled_at: datetime | None = None
    ) -> dict:
        """Send a draft composed message to its channels, which is visible to visitors and cannot
        be undone. Omit ``scheduled_at`` to send as soon as the worker next polls; otherwise give
        a timestamp with a timezone. A message that is no longer a draft is rejected. Requires the
        ``admin`` role.

        ``expected_revision`` is the ``revision`` that ``get_composed_message`` or ``list_composed_messages`` returned.
        When the record changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_composer.schedule_composed_message(
            self.session_factory,
            self._actor(),
            message_id,
            scheduled_at=scheduled_at,
            expected_revision=expected_revision,
        )

    async def list_policies(self) -> dict:
        """List every legal/policy document with its full version history (Markdown source per
        language, newest version first). Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_policies.list_policies(self.session_factory)

    async def get_policy(self, policy_key: str) -> dict:
        """Get one policy with its full version history. Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_policies.get_policy(self.session_factory, policy_key)

    async def preview_policy_markdown(self, markdown: str) -> dict:
        """Render unsaved Markdown to the sanitized HTML visitors would get. Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_policies.preview_policy_markdown(markdown)

    async def create_policy_draft(self, policy_key: str, source_version_number: int | None = None) -> dict:
        """Open a draft of a policy, seeded from the published version or, with
        ``source_version_number``, from an older version (publishing that draft is the rollback).
        A policy can have only one open draft. Requires the ``admin`` role."""
        self._require_admin()
        return await mcp_admin_policies.create_policy_draft(
            self.session_factory, self._actor(), policy_key, source_version_number=source_version_number
        )

    async def update_policy_draft(
        self,
        policy_key: str,
        expected_revision: str,
        content_nl: str | None = None,
        content_fr: str | None = None,
        content_en: str | None = None,
        change_summary: str | None = None,
    ) -> dict:
        """Edit the open draft of a policy; omitted fields are left unchanged and an explicit empty
        string clears a translation. Publishing needs Dutch text. Requires the
        ``admin`` role.

        ``expected_revision`` is the ``revision`` of the draft in the ``versions`` that ``get_policy`` or ``list_policies`` returned.
        When the draft changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_policies.update_policy_draft(
            self.session_factory,
            self._actor(),
            policy_key,
            content_nl=content_nl,
            content_fr=content_fr,
            content_en=content_en,
            change_summary=change_summary,
            expected_revision=expected_revision,
        )

    async def discard_policy_draft(self, policy_key: str, expected_revision: str) -> dict:
        """Delete the open draft of a policy, leaving the published version as it is. Requires the
        ``admin`` role.

        ``expected_revision`` is the ``revision`` of the draft in the ``versions`` that ``get_policy`` or ``list_policies`` returned.
        When the draft changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_policies.discard_policy_draft(
            self.session_factory, self._actor(), policy_key, expected_revision=expected_revision
        )

    async def publish_policy_draft(self, policy_key: str, expected_revision: str) -> dict:
        """Publish the open draft of a policy, which is visible to visitors immediately; the
        previously published version becomes superseded. Requires the ``admin`` role.

        ``expected_revision`` is the ``revision`` of the draft in the ``versions`` that ``get_policy`` or ``list_policies`` returned.
        When the draft changed since, nothing is written and the answer is ``outcome: "revision_conflict"`` with the ``current`` record.
        """
        self._require_admin()
        return await mcp_admin_policies.publish_policy_draft(
            self.session_factory, self._actor(), policy_key, expected_revision=expected_revision
        )
