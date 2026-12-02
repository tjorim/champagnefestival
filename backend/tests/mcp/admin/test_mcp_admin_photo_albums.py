"""Tests for the admin (write) photo album MCP tools (#1807)."""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.mcp.admin import photo_albums as mcp_albums
from app.models import Edition, Venue
from app.services import album_photo_files, photo_albums_service
from tests.helpers import mcp_session_factory
from tests.photo_album_helpers import varied_photo


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "photo_album_root", str(tmp_path / "photo-albums"))


@pytest.fixture
async def edition(db_session) -> str:
    db_session.add(Venue(id="v1", name="Venue", address="A", city="C", country="BE"))
    await db_session.flush()
    db_session.add(Edition(id="ed-1", year=2024, month="march", venue_id="v1", edition_type="festival", published=True))
    await db_session.commit()
    return "ed-1"


async def test_create_list_get_update_and_delete(db_session, edition):
    factory = mcp_session_factory(db_session)
    album = await mcp_albums.create_photo_album(
        factory, "admin-1", edition_id=edition, title_nl="Opening", title_en="Open"
    )
    assert album["published"] is False and album["photos"] == [] and album["title_en"] == "Open"
    listed = (await mcp_albums.list_photo_albums(factory))["photo_albums"]
    assert [row["id"] for row in listed] == [album["id"]] and "photos" not in listed[0]
    assert (await mcp_albums.list_photo_albums(factory, edition_id="other"))["photo_albums"] == []
    assert (await mcp_albums.get_photo_album(factory, album["id"]))["title_nl"] == "Opening"

    cleared = await mcp_albums.update_photo_album(
        factory, "admin-1", album["id"], title_en="", description_nl="Een avond"
    )
    assert cleared["title_en"] is None and cleared["description_nl"] == "Een avond"
    assert await mcp_albums.delete_photo_album(factory, "admin-1", album["id"]) == {"deleted": True, "id": album["id"]}
    assert (await mcp_albums.list_photo_albums(factory))["photo_albums"] == []


async def test_publishing_needs_a_photo_which_an_agent_cannot_upload(db_session, edition):
    factory = mcp_session_factory(db_session)
    album = await mcp_albums.create_photo_album(factory, "admin-1", edition_id=edition, title_nl="Opening")
    with pytest.raises(ValueError, match="Upload a photo"):
        await mcp_albums.update_photo_album(factory, "admin-1", album["id"], published=True)
    assert (await mcp_albums.update_photo_album(factory, "admin-1", album["id"], published=False))["published"] is False


async def test_photo_texts_order_and_deletion(db_session, edition):
    factory = mcp_session_factory(db_session)
    album = await mcp_albums.create_photo_album(factory, "admin-1", edition_id=edition, title_nl="Opening")
    ids = []
    for seed in range(2):
        async with factory() as db:
            photo, _created = await photo_albums_service.add_photo(
                db,
                actor="admin-1",
                album_id=album["id"],
                processed=album_photo_files.process(varied_photo(seed=seed)),
            )
        ids.append(photo.id)

    texted = await mcp_albums.update_album_photo(
        factory, "admin-1", album["id"], ids[0], alt_nl="Een glas", caption_en="Cheers"
    )
    assert texted["alt_nl"] == "Een glas" and texted["caption_en"] == "Cheers"
    reordered = await mcp_albums.reorder_album_photos(factory, "admin-1", album["id"], ordered_ids=[ids[1], ids[0]])
    assert [photo["id"] for photo in reordered["photos"]] == [ids[1], ids[0]]
    with pytest.raises(ValueError, match="every photo"):
        await mcp_albums.reorder_album_photos(factory, "admin-1", album["id"], ordered_ids=[ids[0]])
    assert await mcp_albums.update_photo_album(factory, "admin-1", album["id"], published=True)
    assert await mcp_albums.delete_album_photo(factory, "admin-1", album["id"], ids[0]) == {
        "deleted": True,
        "id": ids[0],
    }
    assert len(list(album_photo_files.root().iterdir())) == 2  # the other photo's two renditions remain


async def test_validation_and_unknown_records(db_session, edition):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="title_nl"):
        await mcp_albums.create_photo_album(factory, "admin-1", edition_id=edition, title_nl=None)
    with pytest.raises(ValueError, match="edition_id"):
        await mcp_albums.create_photo_album(factory, "admin-1", edition_id=None, title_nl="X")
    with pytest.raises(ValueError, match="not found"):
        await mcp_albums.create_photo_album(factory, "admin-1", edition_id="missing", title_nl="X")
    album = await mcp_albums.create_photo_album(factory, "admin-1", edition_id=edition, title_nl="Opening")
    with pytest.raises(ValueError, match="title_nl"):
        await mcp_albums.update_photo_album(factory, "admin-1", album["id"], title_nl="")
    for call in (
        mcp_albums.get_photo_album(factory, "missing"),
        mcp_albums.update_photo_album(factory, "admin-1", "missing", published=False),
        mcp_albums.delete_photo_album(factory, "admin-1", "missing"),
        mcp_albums.update_album_photo(factory, "admin-1", album["id"], "missing", alt_nl="x"),
        mcp_albums.delete_album_photo(factory, "admin-1", album["id"], "missing"),
    ):
        with pytest.raises(ValueError, match="not found"):
            await call
