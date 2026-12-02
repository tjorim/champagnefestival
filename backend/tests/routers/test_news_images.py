"""The optional image of a press mention (#1805): validation and the file storage contract.

``docs/file-storage-contract.md`` is the interface the apps backup relies on: a fresh name per file, the file
written before the commit and deleted after it, the feature's advisory lock for every change, and no
dot-entries. These tests hold the news images to each rule.
"""

import asyncio
import inspect
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import settings
from app.models import AuditEntry, NewsItem
from app.services import news_images, news_service
from app.services.edition_artwork import PREFIX as ARTWORK_PREFIX
from app.services.organization_logos import PREFIX as LOGO_PREFIX
from tests.helpers import ADMIN_HEADERS, requires_postgres

OTHER_LOCK_KEYS = (1194, 1224, 1261)  # logos, edition artwork, signage (docs/file-storage-contract.md)


def image_bytes(format="PNG", size=(640, 480), color="red", mode="RGB"):
    output = BytesIO()
    Image.new(mode, size, color).save(output, format=format)
    return output.getvalue()


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(settings, "news_image_public_root", str(tmp_path / "news"))
    return news_images.public_root()


@pytest.fixture
async def item(client) -> str:
    response = await client.post(
        "/api/news",
        json={
            "title_nl": "Titel",
            "outlet": "Krant",
            "published_on": "2025-03-10",
            "url": "https://example.com/a",
            "published": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def upload(client, item_id, data=None, mime="image/png", headers=ADMIN_HEADERS):
    return await client.post(
        f"/api/news/{item_id}/image",
        files={"file": ("untrusted.svg", data if data is not None else image_bytes(), mime)},
        headers=headers,
    )


async def clear(client, item_id):
    return await client.delete(f"/api/news/{item_id}/image", headers=ADMIN_HEADERS)


def files(storage):
    return sorted(path.name for path in storage.iterdir())


# --- Upload, replace, clear -------------------------------------------------------------------------------------


async def test_upload_serves_a_reencoded_jpeg_and_exposes_its_path(client, item, storage):
    response = await upload(client, item)
    assert response.status_code == 200
    url = response.json()["image"]
    assert url.startswith(news_images.PREFIX) and url.endswith(".jpg")
    assert news_images.NAME.fullmatch(url.rsplit("/", 1)[1])
    assert files(storage) == [url.rsplit("/", 1)[1]]

    public = await client.get(url)
    assert public.status_code == 200
    assert public.headers["content-type"] == "image/jpeg" and public.headers["x-content-type-options"] == "nosniff"
    assert "immutable" in public.headers["cache-control"]
    with Image.open(BytesIO(public.content)) as stored:
        assert stored.format == "JPEG" and not stored.getexif() and stored.size == (640, 480)
    assert (await client.get("/api/news/published")).json()[0]["image"] == url
    assert (await client.get("/api/news", headers=ADMIN_HEADERS)).json()[0]["image"] == url


async def test_every_upload_gets_a_fresh_name_even_for_identical_bytes(client, item, storage):
    data = image_bytes()
    first = (await upload(client, item, data)).json()["image"]
    second = (await upload(client, item, data)).json()["image"]
    assert first != second
    # Same content hash, different random part: a file is never reused or rewritten under another reference.
    assert first.rsplit("-", 1)[1] == second.rsplit("-", 1)[1]
    assert files(storage) == [second.rsplit("/", 1)[1]]


async def test_replace_and_clear_leave_no_orphan_and_clearing_twice_converges(client, db_session, item, storage):
    first = (await upload(client, item)).json()["image"]
    second = (await upload(client, item, image_bytes("JPEG", (640, 480), "blue"), "image/jpeg")).json()["image"]
    assert first != second and files(storage) == [second.rsplit("/", 1)[1]]
    assert (await client.get(first)).status_code == 404 and (await client.get(second)).status_code == 200

    cleared = await clear(client, item)
    assert cleared.status_code == 200 and cleared.json()["image"] is None
    assert files(storage) == [] and (await client.get(second)).status_code == 404

    audits = len(
        (await db_session.scalars(select(AuditEntry).where(AuditEntry.action == "news_item_image_updated"))).all()
    )
    again = await clear(client, item)
    assert again.status_code == 200 and again.json()["image"] is None
    # Clearing an item without an image changes and audits nothing.
    assert (
        len((await db_session.scalars(select(AuditEntry).where(AuditEntry.action == "news_item_image_updated"))).all())
        == audits
    )


async def test_deleting_the_item_deletes_its_file(client, item, storage):
    await upload(client, item)
    assert len(files(storage)) == 1
    assert (await client.delete(f"/api/news/{item}", headers=ADMIN_HEADERS)).status_code == 204
    assert files(storage) == []


async def test_a_file_another_item_still_references_is_kept(client, db_session, item, storage):
    url = (await upload(client, item)).json()["image"]
    other = NewsItem(
        id="news-other",
        title_nl="Ander",
        outlet="Krant",
        published_on=date(2025, 1, 1),
        url="https://example.com/b",
        image=url,
    )
    db_session.add(other)
    await db_session.commit()
    assert (await clear(client, item)).status_code == 200
    assert files(storage) == [url.rsplit("/", 1)[1]]  # still referenced
    assert (await client.delete("/api/news/news-other", headers=ADMIN_HEADERS)).status_code == 204
    assert files(storage) == []


async def test_changes_are_audited(client, db_session, item):
    await upload(client, item)
    await clear(client, item)
    entries = (await db_session.scalars(select(AuditEntry).where(AuditEntry.action == "news_item_image_updated"))).all()
    assert sorted(entry.details["operation"] for entry in entries) == ["clear", "upload"]


# --- Validation -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data,mime,status,code",
    [
        (b"<svg/>", "image/svg+xml", 415, "news_image_unsupported_type"),
        (b"<svg/>", "image/png", 400, "news_image_invalid"),
        (b"garbage", "image/jpeg", 400, "news_image_invalid"),
        (image_bytes("PNG"), "image/jpeg", 400, "news_image_invalid"),
        (b"x" * (news_images.LIMIT + 1), "image/png", 413, "news_image_too_large"),
        (image_bytes("PNG", (7000, 6000), mode="L"), "image/png", 413, "news_image_too_large"),
        (image_bytes("PNG", (200, 200)), "image/png", 422, "news_image_shape"),
        (image_bytes("PNG", (240, 100)), "image/png", 422, "news_image_shape"),
        (image_bytes("PNG", (1500, 400)), "image/png", 422, "news_image_shape"),
        (image_bytes("PNG", (400, 1000)), "image/png", 422, "news_image_shape"),
    ],
    ids=[
        "svg",
        "disguised-svg",
        "corrupt",
        "mime-mismatch",
        "size",
        "pixels",
        "small",
        "too-short",
        "too-wide",
        "too-tall",
    ],
)
async def test_invalid_uploads_are_refused_with_a_stable_code_and_leave_no_file(
    client, item, storage, data, mime, status, code
):
    response = await upload(client, item, data, mime)
    assert response.status_code == status and response.json()["code"] == code
    assert files(storage) == []
    assert (await client.get("/api/news", headers=ADMIN_HEADERS)).json()[0]["image"] is None


async def test_animated_images_are_refused(client, item, storage):
    output = BytesIO()
    Image.new("RGB", (640, 480), "red").save(
        output, format="WEBP", save_all=True, append_images=[Image.new("RGB", (640, 480), "blue")]
    )
    response = await upload(client, item, output.getvalue(), "image/webp")
    assert response.status_code == 400 and files(storage) == []


async def test_a_large_image_is_scaled_down_keeping_its_shape_and_a_transparent_one_is_flattened(client, item):
    big = (await upload(client, item, image_bytes("JPEG", (3000, 2000)), "image/jpeg")).json()["image"]
    with Image.open(BytesIO((await client.get(big)).content)) as stored:
        assert stored.size == (1200, 800)
    clear_png = image_bytes("PNG", (640, 480), (0, 0, 0, 0), mode="RGBA")
    flat = (await upload(client, item, clear_png)).json()["image"]
    with Image.open(BytesIO((await client.get(flat)).content)) as stored:
        assert stored.getpixel((10, 10)) == (255, 255, 255)


async def test_an_unknown_item_is_a_404_and_stores_nothing(client, storage):
    response = await upload(client, "missing")
    assert response.status_code == 404 and response.json()["code"] == "news_item_not_found"
    assert (await clear(client, "missing")).status_code == 404
    assert files(storage) == []


async def test_uploading_needs_a_session(unauth_client, storage):
    assert (await upload(unauth_client, "any", headers={})).status_code == 401
    assert files(storage) == []


async def test_uploading_needs_the_admin_role(forbidden_client, storage):
    assert (await upload(forbidden_client, "any", headers={})).status_code == 403
    assert files(storage) == []


async def test_the_public_route_serves_managed_names_only(client, storage):
    for name in (
        "../secret.jpg",
        "plain.jpg",
        "a" * 32 + "-" + "b" * 64 + ".png",
        "." + "a" * 32 + "-" + "b" * 64 + ".jpg",
    ):
        assert (await client.get(news_images.PREFIX + name)).status_code == 404
    (storage / "readme.txt").write_text("private", encoding="utf-8")
    assert (await client.get(news_images.PREFIX + "readme.txt")).status_code == 404
    leftover = storage / f"{'a' * 32}-{'b' * 64}.jpg"
    leftover.write_bytes(b"x")
    assert (await client.get(news_images.PREFIX + leftover.name)).status_code == 200
    # The three other volumes keep their own prefixes: a name here is never served from another feature's route.
    assert news_images.PREFIX not in (LOGO_PREFIX, ARTWORK_PREFIX)


# --- File storage contract --------------------------------------------------------------------------------------


async def test_no_file_name_starts_with_a_dot(client, item, storage):
    for _ in range(3):
        await upload(client, item)
    assert files(storage) and not any(name.startswith(".") for name in files(storage))
    assert not news_images.NAME.fullmatch(".hidden-" + "a" * 64 + ".jpg")
    assert not news_images.NAME.fullmatch("." + "a" * 32 + "-" + "b" * 64 + ".jpg")


async def test_a_rolled_back_change_removes_the_new_file_and_keeps_the_old(
    client, db_session, item, storage, monkeypatch
):
    old = (await upload(client, item)).json()["image"]

    async def failing_commit(db):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.news_service.notify_render_cache_invalidate", failing_commit)
    failed = await upload(client, item, image_bytes("JPEG", (640, 480), "blue"), "image/jpeg")
    assert failed.status_code == 500
    await db_session.rollback()  # production closes the request session; the shared test session needs this
    assert files(storage) == [old.rsplit("/", 1)[1]]  # the new file was written before the commit and is gone again
    assert (await client.get(old)).status_code == 200


async def test_a_rolled_back_delete_keeps_the_file(client, db_session, item, storage, monkeypatch):
    old = (await upload(client, item)).json()["image"]

    async def failing_commit(db):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.news_service.notify_render_cache_invalidate", failing_commit)
    assert (await client.delete(f"/api/news/{item}", headers=ADMIN_HEADERS)).status_code == 500
    await db_session.rollback()
    # An obsolete file is deleted only after the commit that dropped its last reference.
    assert files(storage) == [old.rsplit("/", 1)[1]]
    assert (await client.get(old)).status_code == 200


async def test_the_file_is_written_before_the_commit_and_removed_after_it(
    client, db_session, item, storage, monkeypatch
):
    old = (await upload(client, item)).json()["image"].rsplit("/", 1)[1]
    seen: dict[str, list[str]] = {}
    original = news_service.notify_render_cache_invalidate

    async def spy(db):
        seen["before_commit"] = files(storage)
        await original(db)

    monkeypatch.setattr("app.services.news_service.notify_render_cache_invalidate", spy)
    new = (await upload(client, item, image_bytes("JPEG", (640, 480), "blue"), "image/jpeg")).json()["image"]
    new_name = new.rsplit("/", 1)[1]
    assert seen["before_commit"] == sorted([old, new_name])  # both exist until the commit
    assert files(storage) == [new_name]  # the old one went after it


async def test_the_reconciler_removes_only_unreferenced_managed_files(client, db_session, item, storage):
    kept = (await upload(client, item)).json()["image"].rsplit("/", 1)[1]
    leftover = storage / f"{'a' * 32}-{'b' * 64}.jpg"
    leftover.write_bytes(b"orphan")
    unrelated = storage / "keep.txt"
    unrelated.write_text("not managed", encoding="utf-8")
    # The backup links the volume into `.backup-snapshot/` for a moment; a reconciler must not touch it.
    snapshot = storage / ".backup-snapshot"
    snapshot.mkdir()
    (snapshot / leftover.name).write_bytes(b"linked")
    assert await news_images.reconcile(db_session) == 1
    assert not leftover.exists() and unrelated.exists() and (storage / kept).exists()
    assert (snapshot / leftover.name).exists()
    assert await news_images.reconcile(db_session) == 0


# --- The advisory lock ------------------------------------------------------------------------------------------


def test_the_lock_key_is_new_and_documented():
    assert news_images.LOCK_KEY == 1805 and news_images.LOCK_KEY not in OTHER_LOCK_KEYS
    docs = (Path(__file__).parents[3] / "docs" / "file-storage-contract.md").read_text(encoding="utf-8")
    assert f"| {news_images.LOCK_KEY} |" in docs and "news_images.lock" in docs
    agents = (Path(__file__).parents[3] / "AGENTS.md").read_text(encoding="utf-8")
    assert str(news_images.LOCK_KEY) in agents


async def test_the_lock_takes_the_transaction_scoped_advisory_lock_of_the_feature():
    statements: list[str] = []

    class Recorder:
        async def execute(self, statement):
            statements.append(str(statement))

    await news_images.lock(Recorder())  # ty: ignore[invalid-argument-type]
    assert statements == ["SELECT pg_advisory_xact_lock(1805)"]


async def test_every_writer_takes_the_lock_before_it_writes_a_file_or_changes_a_reference(client, item, monkeypatch):
    calls: list[str] = []
    for name in ("lock", "add", "retire"):
        original = getattr(news_images, name)

        def record(original=original, name=name):
            if inspect.iscoroutinefunction(original):

                async def wrapper(*args, **kwargs):
                    calls.append(name)
                    return await original(*args, **kwargs)
            else:

                def wrapper(*args, **kwargs):
                    calls.append(name)
                    return original(*args, **kwargs)

            return wrapper

        monkeypatch.setattr(news_images, name, record())

    await upload(client, item)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("add") and "retire" in calls
    calls.clear()
    await upload(client, item, image_bytes("JPEG", (640, 480), "blue"), "image/jpeg")
    assert calls[0] == "lock" and calls.index("lock") < calls.index("add") < calls.index("retire")
    calls.clear()
    await clear(client, item)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("retire")
    await upload(client, item)
    calls.clear()
    await client.delete(f"/api/news/{item}", headers=ADMIN_HEADERS)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("retire")


async def test_the_reconciler_takes_the_lock(db_session, monkeypatch):
    calls: list[str] = []
    original = news_images._VOLUME.lock

    async def spy(db):
        calls.append("lock")
        await original(db)

    monkeypatch.setattr(news_images._VOLUME, "lock", spy)
    await news_images.reconcile(db_session)
    assert calls == ["lock"]


@requires_postgres("two sessions racing on row locks or advisory locks; SQLite has one writer lock")
async def test_a_writer_waits_for_whoever_holds_the_news_lock_but_not_for_the_other_features(
    client, engine, item, storage
):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    data = await asyncio.to_thread(news_images.encode, image_bytes(), "image/png")

    async def write():
        async with factory() as session:
            await news_service.set_image(session, actor="test", item_id=item, data=data)

    # The backup holds the other three locks and the writer is not held up by them ...
    async with factory() as backup:
        for key in OTHER_LOCK_KEYS:
            await backup.execute(text(f"SELECT pg_advisory_xact_lock({key})"))
        await asyncio.wait_for(write(), timeout=10)
    assert len(files(storage)) == 1

    # ... but it waits for the news lock itself, and writes nothing until it is released.
    async with factory() as backup:
        await backup.execute(text("SELECT pg_advisory_xact_lock(1805)"))
        task = asyncio.create_task(write())
        await asyncio.sleep(0.5)
        assert not task.done()
        assert len(files(storage)) == 1  # the new file is not written yet
        await backup.rollback()
    await asyncio.wait_for(task, timeout=10)
    assert len(files(storage)) == 1


@requires_postgres("two sessions racing on row locks or advisory locks; SQLite has one writer lock")
async def test_encoding_an_upload_does_not_hold_the_news_lock(client, engine, item, storage, monkeypatch):
    started, release = asyncio.Event(), asyncio.Event()
    original = news_images.read_upload

    async def paused(file):
        started.set()
        await release.wait()
        return await original(file)

    monkeypatch.setattr(news_images, "read_upload", paused)
    task = asyncio.create_task(upload(client, item))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        async with async_sessionmaker(engine)() as other:
            assert await other.scalar(text("SELECT pg_try_advisory_xact_lock(1805)")) is True
    finally:
        release.set()
        response = await task
    assert response.status_code == 200


@requires_postgres("two sessions racing on row locks or advisory locks; SQLite has one writer lock")
async def test_concurrent_uploads_leave_one_file(client, engine, item, storage):
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def publish(color):
        async with factory() as session:
            data = await asyncio.to_thread(news_images.encode, image_bytes("JPEG", (640, 480), color), "image/jpeg")
            await news_service.set_image(session, actor="test", item_id=item, data=data)

    await asyncio.gather(*(publish(color) for color in ("red", "blue", "green")))
    live = (await client.get("/api/news", headers=ADMIN_HEADERS)).json()[0]["image"]
    assert files(storage) == [live.rsplit("/", 1)[1]]
