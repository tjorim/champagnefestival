"""The files of the press kit (#1806): type, size and content checks, and the file storage contract.

``docs/file-storage-contract.md`` is the interface the apps backup relies on: a fresh name per file, the file
written before the commit and deleted after it, the feature's advisory lock for every change, and no dot-entries.
These tests hold the press kit to each rule, after the checks that keep a disallowed upload out of the directory.
"""

import asyncio
import inspect
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import settings
from app.models import PressKitItem
from app.services import press_kit_files, press_kit_service
from tests.helpers import ADMIN_HEADERS, requires_postgres
from tests.press_kit_helpers import (
    add_item,
    add_published_item,
    jpeg_bytes,
    pdf_bytes,
    png_bytes,
    upload_file,
    webp_bytes,
    zip_bytes,
)

OTHER_LOCK_KEYS = (1194, 1224, 1261, 1805)  # logos, edition artwork, signage, news (docs/file-storage-contract.md)


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(settings, "press_kit_root", str(tmp_path / "press-kit"))
    return press_kit_files.root()


@pytest.fixture
async def item(client) -> str:
    return (await add_item(client))["id"]


def files(storage):
    return sorted(path.name for path in storage.iterdir())


async def stored(client, item_id):
    return next(
        row for row in (await client.get("/api/press-kit", headers=ADMIN_HEADERS)).json() if row["id"] == item_id
    )


# --- What is accepted -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data,media_type,extension",
    [
        (png_bytes(), "image/png", "png"),
        (jpeg_bytes(), "image/jpeg", "jpg"),
        (webp_bytes(), "image/webp", "webp"),
        (pdf_bytes(), "application/pdf", "pdf"),
        (zip_bytes(), "application/zip", "zip"),
    ],
    ids=["png", "jpeg", "webp", "pdf", "zip"],
)
async def test_each_allowed_kind_is_stored_exactly_as_uploaded_with_the_type_found_in_its_bytes(
    client, item, storage, data, media_type, extension
):
    response = await upload_file(client, item, data)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file_type"] == media_type and body["file_size"] == len(data)
    (name,) = files(storage)
    assert press_kit_files.NAME.fullmatch(name) and name.endswith(f".{extension}")
    assert (storage / name).read_bytes() == data  # no re-encoding: the original logo, with its metadata


async def test_the_clients_media_type_and_file_name_are_never_consulted(client, item, storage):
    # A PNG that calls itself a PDF, an SVG and an executable is still a PNG ...
    for mime, name in (
        ("application/pdf", "logo.pdf"),
        ("image/svg+xml", "logo.svg"),
        ("text/html", "a.exe"),
        ("application/octet-stream", "no-extension"),
    ):
        response = await upload_file(client, item, png_bytes(), mime, name)
        assert response.status_code == 200 and response.json()["file_type"] == "image/png", (mime, name)
    # ... and a PDF that says it is a PNG is a PDF.
    spoofed = await upload_file(client, item, pdf_bytes(), "image/png", "logo.png")
    assert spoofed.status_code == 200 and spoofed.json()["file_type"] == "application/pdf"


@pytest.mark.parametrize(
    "data",
    [
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"<!doctype html><script>alert(1)</script>",
        b"<?xml version='1.0'?><svg/>",
        b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 100,  # a Windows executable
        b"\x7fELF" + b"\x00" * 100,  # a Linux executable
        b"#!/bin/sh\nrm -rf /\n",
        b"GIF89a" + b"\x00" * 20,  # not in the allowlist
        b"PK\x05\x06" + b"\x00" * 18,  # an empty ZIP is no download
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100,  # an old Office document
        b"garbage",
        b" %PDF-1.4 with a leading space",
    ],
    ids=["svg", "html", "xml", "exe", "elf", "script", "gif", "empty-zip", "office", "garbage", "pdf-not-first"],
)
@pytest.mark.parametrize("mime", ["image/png", "application/pdf", "application/zip"])
async def test_a_disallowed_file_is_refused_whatever_it_claims_to_be(client, item, storage, data, mime):
    response = await upload_file(client, item, data, mime, "logo.png")
    assert response.status_code in (400, 415), response.text
    assert response.json()["code"] in ("press_kit_file_unsupported_type", "press_kit_file_invalid")
    assert files(storage) == []
    row = await stored(client, item)
    assert row["file_type"] is None and row["file_size"] is None


async def test_an_unknown_kind_is_a_415_and_a_damaged_one_a_400_with_stable_codes(client, item):
    unknown = await upload_file(client, item, b"<html></html>", "image/png")
    assert unknown.status_code == 415 and unknown.json()["code"] == "press_kit_file_unsupported_type"
    damaged = await upload_file(client, item, png_bytes()[:40], "image/png")
    assert damaged.status_code == 400 and damaged.json()["code"] == "press_kit_file_invalid"
    empty = await upload_file(client, item, b"", "image/png")
    assert empty.status_code == 400 and empty.json()["code"] == "press_kit_file_invalid"
    zipped = zip_bytes()
    broken = await upload_file(client, item, zipped[: len(zipped) // 2], "application/zip")
    assert broken.status_code == 400 and broken.json()["code"] == "press_kit_file_invalid"


async def test_a_file_over_the_size_cap_is_refused_and_one_at_the_cap_is_not(client, item, storage, monkeypatch):
    too_big = pdf_bytes() + b"0" * (press_kit_files.LIMIT - len(pdf_bytes()) + 1)
    assert len(too_big) == press_kit_files.LIMIT + 1
    response = await upload_file(client, item, too_big, "application/pdf")
    assert response.status_code == 413 and response.json()["code"] == "press_kit_file_too_large"
    assert files(storage) == []
    exactly = pdf_bytes() + b"0" * (press_kit_files.LIMIT - len(pdf_bytes()))
    assert len(exactly) == press_kit_files.LIMIT
    assert (await upload_file(client, item, exactly, "application/pdf")).status_code == 200


async def test_an_image_with_too_many_pixels_is_refused(client, item, storage, monkeypatch):
    monkeypatch.setattr(press_kit_files, "MAX_PIXELS", 1000)
    response = await upload_file(client, item, png_bytes((64, 48)), "image/png")  # 3072 pixels
    assert response.status_code == 413 and response.json()["code"] == "press_kit_file_too_large"
    assert files(storage) == []


async def test_a_png_with_a_valid_header_but_a_corrupt_body_is_refused(client, item, storage):
    data = bytearray(png_bytes((200, 200)))
    data[-20:-12] = b"\x00" * 8  # break the last chunk
    response = await upload_file(client, item, bytes(data), "image/png")
    assert response.status_code == 400 and response.json()["code"] == "press_kit_file_invalid"
    assert files(storage) == []


async def test_an_image_signature_followed_by_another_format_is_refused(client, item, storage):
    jpeg_header_png_body = b"\xff\xd8\xff" + png_bytes()
    assert (await upload_file(client, item, jpeg_header_png_body, "image/jpeg")).status_code == 400
    assert files(storage) == []


async def test_a_zip_is_stored_unopened_so_a_bomb_costs_nothing(client, item, storage):
    output = BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("zeros.bin", b"\x00" * (50 * 1024 * 1024))  # 50 MiB of zeros compress to ~50 KB
    data = output.getvalue()
    assert len(data) < 200_000
    assert (await upload_file(client, item, data, "application/zip")).status_code == 200
    (name,) = files(storage)
    assert (storage / name).read_bytes() == data


async def test_the_validation_is_a_pure_function_of_the_bytes():
    assert press_kit_files.validate(png_bytes()) is press_kit_files.PNG
    assert press_kit_files.validate(pdf_bytes()) is press_kit_files.PDF
    assert press_kit_files.sniff(b"RIFF\x00\x00\x00\x00WEBP") is press_kit_files.WEBP
    assert press_kit_files.sniff(b"RIFF\x00\x00\x00\x00WAVE") is None
    assert press_kit_files.sniff(b"") is None
    with Image.open(BytesIO(png_bytes())) as image:
        assert image.format == "PNG"


async def test_an_unknown_item_is_a_404_and_stores_nothing(client, storage):
    response = await upload_file(client, "missing")
    assert response.status_code == 404 and response.json()["code"] == "press_kit_item_not_found"
    assert files(storage) == []


async def test_uploading_needs_a_session(unauth_client, storage):
    assert (await upload_file(unauth_client, "x")).status_code == 401
    assert files(storage) == []


async def test_uploading_needs_the_admin_role(forbidden_client, storage):
    assert (await upload_file(forbidden_client, "x")).status_code == 403
    assert files(storage) == []


# --- Replace, delete --------------------------------------------------------------------------------------------


async def test_every_upload_gets_a_fresh_name_even_for_identical_bytes(client, item, storage):
    data = png_bytes()
    await upload_file(client, item, data)
    (first,) = files(storage)
    await upload_file(client, item, data)
    (second,) = files(storage)
    assert first != second
    # Same content hash, different random part: a file is never reused or rewritten under another reference.
    assert first.split("-", 1)[1] == second.split("-", 1)[1]


async def test_a_replacement_deletes_the_old_file_and_keeps_the_item_published(client, item, storage):
    await upload_file(client, item, png_bytes())
    await client.put(f"/api/press-kit/{item}", json={"published": True}, headers=ADMIN_HEADERS)
    replaced = await upload_file(client, item, pdf_bytes())
    assert replaced.json()["file_type"] == "application/pdf" and replaced.json()["published"] is True
    (name,) = files(storage)
    assert name.endswith(".pdf")
    assert (await client.get(f"/api/press-kit/{item}/download")).headers["content-type"] == "application/pdf"


async def test_deleting_the_item_deletes_its_file(client, item, storage):
    await upload_file(client, item)
    assert len(files(storage)) == 1
    assert (await client.delete(f"/api/press-kit/{item}", headers=ADMIN_HEADERS)).status_code == 204
    assert files(storage) == []


async def test_a_file_another_item_still_references_is_kept(client, db_session, item, storage):
    await upload_file(client, item)
    name = files(storage)[0]
    kind = press_kit_files.BY_EXTENSION["png"]
    db_session.add(
        PressKitItem(
            id="press-other",
            title_nl="Ander",
            position=99,
            file=name,
            file_type=kind.media_type,
            file_size=1,
        )
    )
    await db_session.commit()
    assert (await client.delete(f"/api/press-kit/{item}", headers=ADMIN_HEADERS)).status_code == 204
    assert files(storage) == [name]  # still referenced
    assert (await client.delete("/api/press-kit/press-other", headers=ADMIN_HEADERS)).status_code == 204
    assert files(storage) == []


# --- The storage contract ---------------------------------------------------------------------------------------


async def test_no_file_name_starts_with_a_dot(client, item, storage):
    for _ in range(3):
        await upload_file(client, item)
    assert files(storage) and not any(name.startswith(".") for name in files(storage))
    assert not press_kit_files.NAME.fullmatch("." + "a" * 32 + "-" + "b" * 64 + ".png")
    assert not press_kit_files.NAME.fullmatch("a" * 32 + "-" + "b" * 64 + ".svg")
    assert not press_kit_files.NAME.fullmatch("a" * 32 + "-" + "b" * 64 + ".png.exe")


async def test_a_rolled_back_change_removes_the_new_file_and_keeps_the_old(
    client, db_session, item, storage, monkeypatch
):
    await upload_file(client, item, png_bytes())
    old = files(storage)

    async def failing_commit(db):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.press_kit_service.notify_render_cache_invalidate", failing_commit)
    failed = await upload_file(client, item, pdf_bytes())
    assert failed.status_code == 500
    await db_session.rollback()  # production closes the request session; the shared test session needs this
    assert files(storage) == old  # the new file was written before the commit and is gone again
    assert (await stored(client, item))["file_type"] == "image/png"


async def test_a_rolled_back_delete_keeps_the_file(client, db_session, item, storage, monkeypatch):
    await upload_file(client, item)
    old = files(storage)

    async def failing_commit(db):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.press_kit_service.notify_render_cache_invalidate", failing_commit)
    assert (await client.delete(f"/api/press-kit/{item}", headers=ADMIN_HEADERS)).status_code == 500
    await db_session.rollback()
    # An obsolete file is deleted only after the commit that dropped its last reference.
    assert files(storage) == old


async def test_the_file_is_written_before_the_commit_and_removed_after_it(client, item, storage, monkeypatch):
    await upload_file(client, item, png_bytes())
    old = files(storage)[0]
    seen: dict[str, list[str]] = {}
    original = press_kit_service.notify_render_cache_invalidate

    async def spy(db):
        seen["before_commit"] = files(storage)
        await original(db)

    monkeypatch.setattr("app.services.press_kit_service.notify_render_cache_invalidate", spy)
    await upload_file(client, item, pdf_bytes())
    (new_name,) = [name for name in files(storage) if name != old]
    assert seen["before_commit"] == sorted([old, new_name])  # both exist until the commit
    assert files(storage) == [new_name]  # the old one went after it


async def test_the_reconciler_removes_only_unreferenced_managed_files(client, db_session, item, storage):
    await upload_file(client, item)
    kept = files(storage)[0]
    leftover = storage / f"{'a' * 32}-{'b' * 64}.pdf"
    leftover.write_bytes(b"orphan")
    unrelated = storage / "keep.txt"
    unrelated.write_text("not managed", encoding="utf-8")
    # The backup links the volume into `.backup-snapshot/` for a moment; a reconciler must not touch it.
    snapshot = storage / ".backup-snapshot"
    snapshot.mkdir()
    (snapshot / leftover.name).write_bytes(b"linked")
    assert await press_kit_files.reconcile(db_session) == 1
    assert not leftover.exists() and unrelated.exists() and (storage / kept).exists()
    assert (snapshot / leftover.name).exists()
    assert await press_kit_files.reconcile(db_session) == 0


def test_the_volume_is_private_and_separate_from_every_public_one():
    press = Path(settings.press_kit_root).resolve()
    for public in (
        settings.organization_logo_public_root,
        settings.organization_logo_pending_root,
        settings.edition_artwork_public_root,
        settings.news_image_public_root,
    ):
        other = Path(public).resolve()
        assert press != other and other not in press.parents and press not in other.parents, public
    assert "public" not in Path(press_kit_files.root().name).parts
    assert "/public/" not in Settings_default_root() and "/private/" in Settings_default_root()


def Settings_default_root() -> str:  # noqa: N802 - reads the declared default, not the test's override
    from app.core.config import Settings

    return Settings.model_fields["press_kit_root"].default


# --- The advisory lock ------------------------------------------------------------------------------------------


def test_the_lock_key_is_new_and_documented():
    assert press_kit_files.LOCK_KEY == 1806 and press_kit_files.LOCK_KEY not in OTHER_LOCK_KEYS
    root = Path(__file__).parents[3]
    contract = (root / "docs" / "file-storage-contract.md").read_text(encoding="utf-8")
    assert f"| {press_kit_files.LOCK_KEY} |" in contract and "press_kit_files.lock" in contract
    assert "uploads/private/press-kit" in contract
    assert str(press_kit_files.LOCK_KEY) in (root / "AGENTS.md").read_text(encoding="utf-8")


async def test_the_lock_takes_the_transaction_scoped_advisory_lock_of_the_feature():
    statements: list[str] = []

    class Recorder:
        async def execute(self, statement):
            statements.append(str(statement))

    await press_kit_files.lock(Recorder())  # ty: ignore[invalid-argument-type]
    assert statements == ["SELECT pg_advisory_xact_lock(1806)"]


async def test_every_writer_takes_the_lock_before_it_writes_a_file_or_changes_a_reference(client, item, monkeypatch):
    calls: list[str] = []
    for name in ("lock", "add", "retire"):
        original = getattr(press_kit_files, name)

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

        monkeypatch.setattr(press_kit_files, name, record())

    await upload_file(client, item)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("add")
    calls.clear()
    await upload_file(client, item, pdf_bytes())
    assert calls[0] == "lock" and calls.index("lock") < calls.index("add") < calls.index("retire")
    calls.clear()
    await client.delete(f"/api/press-kit/{item}", headers=ADMIN_HEADERS)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("retire")


async def test_the_reconciler_takes_the_lock(db_session, monkeypatch):
    calls: list[str] = []
    original = press_kit_files._VOLUME.lock

    async def spy(db):
        calls.append("lock")
        await original(db)

    monkeypatch.setattr(press_kit_files._VOLUME, "lock", spy)
    await press_kit_files.reconcile(db_session)
    assert calls == ["lock"]


async def test_changes_that_touch_no_file_do_not_need_the_lock(client, item, monkeypatch):
    async def forbidden(db):
        raise AssertionError("text edits and reordering change no file or file reference")

    monkeypatch.setattr(press_kit_files, "lock", forbidden)
    assert (
        await client.put(f"/api/press-kit/{item}", json={"title_en": "Logo"}, headers=ADMIN_HEADERS)
    ).status_code == 200
    ordered = await client.post("/api/press-kit/reorder", json={"ordered_ids": [item]}, headers=ADMIN_HEADERS)
    assert ordered.status_code == 200


@requires_postgres("two sessions racing on row locks or advisory locks; SQLite has one writer lock")
async def test_a_writer_waits_for_whoever_holds_the_press_kit_lock_but_not_for_the_other_features(
    client, engine, item, storage
):
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def write():
        async with factory() as session:
            await press_kit_service.set_file(
                session, actor="test", item_id=item, data=png_bytes(), kind=press_kit_files.PNG
            )

    # The backup holds the other locks and the writer is not held up by them ...
    async with factory() as backup:
        for key in OTHER_LOCK_KEYS:
            await backup.execute(text(f"SELECT pg_advisory_xact_lock({key})"))
        await asyncio.wait_for(write(), timeout=10)
    assert len(files(storage)) == 1

    # ... but it waits for the press kit lock itself, and writes nothing until it is released.
    async with factory() as backup:
        await backup.execute(text("SELECT pg_advisory_xact_lock(1806)"))
        task = asyncio.create_task(write())
        await asyncio.sleep(0.5)
        assert not task.done()
        assert len(files(storage)) == 1  # the new file is not written yet
        await backup.rollback()
    await asyncio.wait_for(task, timeout=10)
    assert len(files(storage)) == 1


@requires_postgres("two sessions racing on row locks or advisory locks; SQLite has one writer lock")
async def test_validating_an_upload_does_not_hold_the_press_kit_lock(client, engine, item, storage, monkeypatch):
    started, release = asyncio.Event(), asyncio.Event()
    original = press_kit_files.read_upload

    async def paused(file):
        started.set()
        await release.wait()
        return await original(file)

    monkeypatch.setattr(press_kit_files, "read_upload", paused)
    task = asyncio.create_task(upload_file(client, item))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        async with async_sessionmaker(engine)() as other:
            assert await other.scalar(text("SELECT pg_try_advisory_xact_lock(1806)")) is True
    finally:
        release.set()
        response = await task
    assert response.status_code == 200


@requires_postgres("two sessions racing on row locks or advisory locks; SQLite has one writer lock")
async def test_concurrent_uploads_leave_one_file(client, engine, item, storage):
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def put(color):
        async with factory() as session:
            await press_kit_service.set_file(
                session, actor="test", item_id=item, data=jpeg_bytes(color=color), kind=press_kit_files.JPEG
            )

    await asyncio.gather(*(put(color) for color in ("red", "blue", "green")))
    assert len(files(storage)) == 1
    live = await session_file(engine, item)
    assert files(storage) == [live]


async def session_file(engine, item_id):
    async with async_sessionmaker(engine)() as session:
        return await session.scalar(select(PressKitItem.file).where(PressKitItem.id == item_id))


async def test_a_published_item_with_a_replaced_file_never_serves_a_half_state(client, storage):
    item = await add_published_item(client)
    await upload_file(client, item["id"], jpeg_bytes())
    response = await client.get(f"/api/press-kit/{item['id']}/download")
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    assert len(files(storage)) == 1
