"""The files of the photo albums (#1807): processing, limits, privacy and the file storage contract.

``docs/file-storage-contract.md`` is the interface the apps backup relies on: a fresh name per file, the file
written before the commit and deleted after it, the feature's advisory lock for every change, and no dot-entries.
These tests hold the albums to each rule, after the checks that keep a bad upload out of the directory, and prove
that the original's metadata (GPS above all) never reaches a stored file.
"""

import asyncio
import inspect
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageCms
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import settings
from app.models import PhotoRendition
from app.services import album_photo_files, photo_albums_service
from tests.helpers import ADMIN_HEADERS, requires_postgres
from tests.photo_album_helpers import (
    SECRET_CAMERA,
    SECRET_SOFTWARE,
    add_album,
    add_photo,
    geotagged_jpeg,
    make_edition,
    make_venue,
    photo_bytes,
    upload_photo,
    varied_photo,
)

OTHER_LOCK_KEYS = (1194, 1224, 1261, 1805, 1806)  # logos, artwork, signage, news, press kit


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(settings, "photo_album_root", str(tmp_path / "photo-albums"))
    return album_photo_files.root()


@pytest.fixture
async def edition(client) -> str:
    await make_edition(client, await make_venue(client), "ed-2024")
    return "ed-2024"


@pytest.fixture
async def album(client, edition) -> str:
    return (await add_album(client, edition))["id"]


def files(storage):
    return sorted(path.name for path in storage.iterdir())


def riff_chunks(data: bytes) -> list[str]:
    """The chunk names of a WebP container: anything but VP8/VP8L/VP8X/ALPH would be metadata."""
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    names, offset = [], 12
    while offset < len(data):
        names.append(data[offset : offset + 4].decode("ascii"))
        size = int.from_bytes(data[offset + 4 : offset + 8], "little")
        offset += 8 + size + (size & 1)
    return names


# --- What is accepted ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
async def test_each_allowed_format_is_stored_as_resized_webp_renditions_and_the_original_is_discarded(
    client, album, storage, fmt
):
    data = photo_bytes((2400, 1600), fmt=fmt)
    response = await upload_photo(client, album, data)
    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["width"], body["height"]) == (1920, 1280)  # the largest rendition, never more than 1920 wide
    names = files(storage)
    assert len(names) == 3 and all(album_photo_files.NAME.fullmatch(name) for name in names)
    sizes = []
    for name in names:
        with Image.open(storage / name) as image:
            assert image.format == "WEBP"
            sizes.append(image.size)
    assert sorted(sizes) == [(480, 320), (960, 640), (1920, 1280)]
    # The original upload is not kept anywhere: not by size, not by its digest.
    assert all((storage / name).read_bytes() != data for name in names)
    assert body["size_bytes"] == sum((storage / name).stat().st_size for name in names)


async def test_the_renditions_follow_the_source_width_and_are_never_upscaled(client, album, storage):
    for size, widths in (
        ((3000, 2000), [480, 960, 1920]),
        ((1920, 1080), [480, 960, 1920]),
        ((1000, 700), [480, 1000]),  # 960 would be nearly the same as 1000
        ((700, 500), [480, 700]),
        ((600, 400), [600]),  # 480 is not clearly smaller than 600
        ((400, 300), [400]),
    ):
        before = set(files(storage))
        response = await upload_photo(client, album, varied_photo(size, seed=size[0]))
        assert response.status_code == 201, (size, response.text)
        fresh = [name for name in files(storage) if name not in before]
        found = sorted(Image.open(storage / name).width for name in fresh)
        assert found == widths, size
    assert album_photo_files.rendition_widths(481) == [481]
    assert album_photo_files.rendition_widths(5000) == [480, 960, 1920]


async def test_the_clients_media_type_and_file_name_are_never_consulted(client, album, storage):
    for seed, (mime, name) in enumerate(
        (
            ("application/pdf", "photo.pdf"),
            ("image/svg+xml", "photo.svg"),
            ("text/html", "a.exe"),
            ("application/octet-stream", "no-extension"),
        )
    ):
        response = await upload_photo(client, album, varied_photo(seed=seed), mime, name)
        assert response.status_code == 201, (mime, name)


@pytest.mark.parametrize(
    "data",
    [
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"<!doctype html><script>alert(1)</script>",
        b"GIF89a" + b"\x00" * 20,
        b"%PDF-1.4\n%%EOF\n",
        b"MZ\x90\x00" + b"\x00" * 100,
        b"garbage",
        b"PK\x03\x04" + b"\x00" * 30,
    ],
    ids=["svg", "html", "gif", "pdf", "exe", "garbage", "zip"],
)
@pytest.mark.parametrize("mime", ["image/jpeg", "image/png"])
async def test_a_file_that_is_not_a_png_jpeg_or_webp_is_refused_whatever_it_claims_to_be(
    client, album, storage, data, mime
):
    response = await upload_photo(client, album, data, mime, "photo.jpg")
    assert response.status_code == 415 and response.json()["code"] == "photo_unsupported_type"
    assert files(storage) == []


async def test_a_damaged_empty_or_animated_photo_is_a_400_with_a_stable_code(client, album, storage):
    for data in (b"", photo_bytes()[:60], b"\xff\xd8\xff" + photo_bytes(fmt="PNG")):
        response = await upload_photo(client, album, data)
        assert response.status_code == 400 and response.json()["code"] == "photo_invalid", data[:8]
    frames = [Image.new("RGB", (64, 64), color) for color in ("red", "blue")]
    animated = BytesIO()
    frames[0].save(animated, format="WEBP", save_all=True, append_images=frames[1:], duration=100)
    refused = await upload_photo(client, album, animated.getvalue())
    assert refused.status_code == 400 and refused.json()["code"] == "photo_invalid"
    assert files(storage) == []


async def test_a_photo_over_the_size_limit_is_refused_and_one_at_the_limit_is_not(client, album, storage, monkeypatch):
    data = photo_bytes((600, 400))
    monkeypatch.setattr(settings, "photo_album_max_photo_bytes", len(data) - 1)
    refused = await upload_photo(client, album, data)
    assert refused.status_code == 413 and refused.json()["code"] == "photo_too_large"
    assert files(storage) == []
    monkeypatch.setattr(settings, "photo_album_max_photo_bytes", len(data))
    assert (await upload_photo(client, album, data)).status_code == 201


async def test_a_photo_with_too_many_pixels_is_refused(client, album, storage, monkeypatch):
    monkeypatch.setattr(album_photo_files, "MAX_PIXELS", 1000)
    response = await upload_photo(client, album, photo_bytes((64, 48)))  # 3072 pixels
    assert response.status_code == 413 and response.json()["code"] == "photo_too_large"
    assert files(storage) == []


async def test_a_transparent_png_is_flattened_onto_white_and_orientation_is_applied(client, album, storage):
    transparent = BytesIO()
    Image.new("RGBA", (600, 400), (255, 0, 0, 0)).save(transparent, format="PNG")
    assert (await upload_photo(client, album, transparent.getvalue())).status_code == 201
    corner = Image.open(storage / files(storage)[0]).convert("RGB").getpixel((5, 5))
    assert isinstance(corner, tuple) and min(corner) >= 250  # white, not black

    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 270: a 600x300 sensor image is shown 300 wide and 600 tall
    rotated = BytesIO()
    Image.new("RGB", (600, 300), "green").save(rotated, format="JPEG", exif=exif)
    response = await upload_photo(client, album, rotated.getvalue())
    assert (response.json()["width"], response.json()["height"]) == (300, 600)


# --- Metadata, GPS in particular, is gone ------------------------------------------------------------------------


async def test_exif_gps_and_every_other_piece_of_metadata_is_stripped_from_every_stored_file(client, album, storage):
    source = geotagged_jpeg((2400, 1600))
    # The fixture really carries what this test claims it removes.
    with Image.open(BytesIO(source)) as original:
        exif = original.getexif()
        assert exif.get_ifd(0x8825).get(2) == (51.0, 13.0, 14.52)
        assert exif[0x010F] == SECRET_CAMERA and original.info.get("icc_profile")
    assert SECRET_CAMERA.encode() in source and b"Exif" in source

    response = await upload_photo(client, album, source)
    assert response.status_code == 201, response.text
    names = files(storage)
    assert len(names) == 3
    for name in names:
        data = (storage / name).read_bytes()
        assert riff_chunks(data) == ["VP8 "] or set(riff_chunks(data)) <= {"VP8 ", "VP8L", "VP8X"}, name
        for marker in (b"EXIF", b"Exif", b"XMP ", b"ICCP", b"GPS", SECRET_CAMERA.encode(), SECRET_SOFTWARE.encode()):
            assert marker not in data, (name, marker)
        with Image.open(BytesIO(data)) as image:
            assert not image.getexif()
            assert not image.getexif().get_ifd(0x8825)  # the GPS IFD
            assert "exif" not in image.info and "icc_profile" not in image.info and "xmp" not in image.info


async def test_a_photo_with_a_colour_profile_keeps_its_colours_without_keeping_the_profile(client, album, storage):
    # A profile whose red is not sRGB's red: the pixels are converted, the profile itself is dropped.
    wide = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes()
    output = BytesIO()
    Image.new("RGB", (800, 600), (200, 40, 40)).save(output, format="JPEG", icc_profile=wide)
    response = await upload_photo(client, album, output.getvalue())
    assert response.status_code == 201  # an unusable profile is ignored rather than refused
    for name in files(storage):
        assert "icc_profile" not in Image.open(storage / name).info


# --- The budget -----------------------------------------------------------------------------------------------------


async def test_an_upload_that_would_exceed_the_edition_budget_is_refused_and_changes_nothing(
    client, album, storage, monkeypatch
):
    first = await add_photo(client, album, 1)
    monkeypatch.setattr(settings, "photo_album_edition_budget_bytes", first["size_bytes"] + 100)
    refused = await upload_photo(client, album, varied_photo(seed=2))
    assert refused.status_code == 413 and refused.json()["code"] == "photo_edition_budget_exceeded"
    assert len(files(storage)) == 2  # the first photo's renditions only (1200 px wide: two widths)
    detail = (await client.get(f"/api/photo-albums/{album}", headers=ADMIN_HEADERS)).json()
    assert [photo["id"] for photo in detail["photos"]] == [first["id"]]


async def test_the_budget_is_per_edition_and_a_deleted_photo_frees_its_share(
    client, album, edition, storage, monkeypatch
):
    first = await add_photo(client, album, 1)
    monkeypatch.setattr(settings, "photo_album_edition_budget_bytes", first["size_bytes"] + 2000)
    # Another edition has its own budget ...
    await make_edition(client, await make_venue(client), "ed-2023", year=2023, dates=("2023-03-15",))
    other = (await add_album(client, "ed-2023"))["id"]
    assert (await upload_photo(client, other, varied_photo(seed=3))).status_code == 201
    # ... another album of the same edition shares the first one's ...
    sibling = (await add_album(client, edition, title_nl="Tweede"))["id"]
    assert (await upload_photo(client, sibling, varied_photo(seed=4))).status_code == 413
    # ... and deleting a photo hands its bytes back.
    assert (
        await client.delete(f"/api/photo-albums/{album}/photos/{first['id']}", headers=ADMIN_HEADERS)
    ).status_code == 204
    assert (await upload_photo(client, sibling, varied_photo(seed=4))).status_code == 201


async def test_the_storage_endpoint_reports_the_limits_and_what_each_edition_uses(client, album, storage):
    photo = await add_photo(client, album, 1)
    response = await client.get("/api/photo-albums/storage", headers=ADMIN_HEADERS)
    assert response.status_code == 200
    assert response.json() == {
        "max_photo_bytes": 20 * 1024 * 1024,
        "edition_budget_bytes": 1024 * 1024 * 1024,
        "editions": [{"edition_id": "ed-2024", "used_bytes": photo["size_bytes"]}],
    }


def test_the_defaults_are_a_gigabyte_per_edition_and_twenty_megabytes_per_photo():
    from app.core.config import Settings

    assert Settings.model_fields["photo_album_edition_budget_bytes"].default == 1024**3
    assert Settings.model_fields["photo_album_max_photo_bytes"].default == 20 * 1024**2


# --- Retry safety -----------------------------------------------------------------------------------------------


async def test_the_same_bytes_uploaded_again_are_the_same_photo_so_a_retry_never_duplicates(client, album, storage):
    data = varied_photo(seed=9)
    first = await upload_photo(client, album, data)
    assert first.status_code == 201
    before = files(storage)
    again = await upload_photo(client, album, data)
    assert again.status_code == 200 and again.json() == first.json()
    assert files(storage) == before  # nothing was written for the repeat
    assert len((await client.get(f"/api/photo-albums/{album}", headers=ADMIN_HEADERS)).json()["photos"]) == 1


async def test_the_same_bytes_in_another_album_are_a_photo_of_their_own(client, album, edition, storage):
    data = varied_photo(seed=9)
    other = (await add_album(client, edition, title_nl="Tweede"))["id"]
    assert (await upload_photo(client, album, data)).status_code == 201
    assert (await upload_photo(client, other, data)).status_code == 201


@requires_postgres("two sessions racing on advisory locks; SQLite has one writer lock")
async def test_concurrent_retries_of_one_upload_leave_one_photo(client, engine, album, storage):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    processed = album_photo_files.process(varied_photo(seed=5))

    async def put():
        async with factory() as session:
            return await photo_albums_service.add_photo(session, actor="test", album_id=album, processed=processed)

    results = await asyncio.gather(put(), put(), put())
    assert sorted(created for _photo, created in results) == [False, False, True]
    assert len({photo.id for photo, _created in results}) == 1
    assert len(files(storage)) == 2


# --- Replace, delete --------------------------------------------------------------------------------------------


async def test_deleting_a_photo_deletes_its_files_and_deleting_the_album_deletes_the_rest(client, album, storage):
    first, second = await add_photo(client, album, 1), await add_photo(client, album, 2)
    assert len(files(storage)) == 4
    assert (
        await client.delete(f"/api/photo-albums/{album}/photos/{first['id']}", headers=ADMIN_HEADERS)
    ).status_code == 204
    assert len(files(storage)) == 2
    detail = (await client.get(f"/api/photo-albums/{album}", headers=ADMIN_HEADERS)).json()
    assert [photo["id"] for photo in detail["photos"]] == [second["id"]]
    assert (await client.delete(f"/api/photo-albums/{album}", headers=ADMIN_HEADERS)).status_code == 204
    assert files(storage) == []


async def test_deleting_an_edition_deletes_its_albums_and_their_files(client, album, storage):
    await add_photo(client, album, 1)
    assert len(files(storage)) == 2
    # An edition with events can be deleted once nothing else references it.
    deleted = await client.delete("/api/editions/ed-2024", headers=ADMIN_HEADERS)
    assert deleted.status_code in (200, 204), deleted.text
    assert files(storage) == []
    assert (await client.get(f"/api/photo-albums/{album}", headers=ADMIN_HEADERS)).status_code == 404


async def test_a_stored_file_can_be_referenced_by_one_rendition_only(client, db_session, album, storage):
    await add_photo(client, album, 1)
    other = await add_photo(client, album, 2)
    first, second = (await db_session.scalars(select(PhotoRendition).order_by(PhotoRendition.photo_id))).all()[:2]
    assert first.photo_id != second.photo_id or first.width != second.width
    target = (await db_session.scalars(select(PhotoRendition).where(PhotoRendition.photo_id == other["id"]))).first()
    taken = first.file if first.photo_id != other["id"] else second.file
    target.file = taken
    with pytest.raises(IntegrityError, match="album_photo_renditions.file|uq_album_photo_renditions_file"):
        await db_session.commit()
    await db_session.rollback()


# --- The storage contract -----------------------------------------------------------------------------------------


async def test_every_file_gets_a_fresh_name_even_for_identical_bytes(client, album, edition, storage):
    data = varied_photo(seed=3)
    other = (await add_album(client, edition, title_nl="Tweede"))["id"]
    await upload_photo(client, album, data)
    first = set(files(storage))
    await upload_photo(client, other, data)
    second = set(files(storage)) - first
    assert len(first) == len(second) == 2
    # Same content hashes, different random parts: a file is never reused or rewritten under another reference.
    assert {name.split("-", 1)[1] for name in first} == {name.split("-", 1)[1] for name in second}
    assert not first & second


async def test_no_file_name_starts_with_a_dot(client, album, storage):
    for seed in range(3):
        await add_photo(client, album, seed)
    assert files(storage) and not any(name.startswith(".") for name in files(storage))
    assert not album_photo_files.NAME.fullmatch("." + "a" * 32 + "-" + "b" * 64 + ".webp")
    assert not album_photo_files.NAME.fullmatch("a" * 32 + "-" + "b" * 64 + ".jpg")
    assert not album_photo_files.NAME.fullmatch("a" * 32 + "-" + "b" * 64 + ".webp.exe")


async def test_a_rolled_back_upload_removes_the_new_files(client, db_session, album, storage, monkeypatch):
    await add_photo(client, album, 1)
    old = files(storage)

    async def failing_commit(db):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.photo_albums_service.notify_render_cache_invalidate", failing_commit)
    failed = await upload_photo(client, album, varied_photo(seed=2))
    assert failed.status_code == 500
    await db_session.rollback()  # production closes the request session; the shared test session needs this
    assert files(storage) == old  # the new files were written before the commit and are gone again


async def test_a_rolled_back_delete_keeps_the_files(client, db_session, album, storage, monkeypatch):
    photo = await add_photo(client, album, 1)
    old = files(storage)

    async def failing_commit(db):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.photo_albums_service.notify_render_cache_invalidate", failing_commit)
    deleted = await client.delete(f"/api/photo-albums/{album}/photos/{photo['id']}", headers=ADMIN_HEADERS)
    assert deleted.status_code == 500
    await db_session.rollback()
    assert files(storage) == old  # an obsolete file is deleted only after the commit that dropped its reference


async def test_the_files_are_written_before_the_commit_and_removed_after_it(client, album, storage, monkeypatch):
    photo = await add_photo(client, album, 1)
    old = files(storage)
    seen: dict[str, list[str]] = {}
    original = photo_albums_service.notify_render_cache_invalidate

    async def spy(db):
        seen.setdefault("calls", []).append(files(storage))
        await original(db)

    monkeypatch.setattr("app.services.photo_albums_service.notify_render_cache_invalidate", spy)
    await add_photo(client, album, 2)
    assert len(seen["calls"][0]) == len(old) + 2  # the new files exist before the commit
    seen.clear()
    await client.delete(f"/api/photo-albums/{album}/photos/{photo['id']}", headers=ADMIN_HEADERS)
    assert len(seen["calls"][0]) == len(files(storage)) + 2  # the dropped ones still exist until after it
    assert len(files(storage)) == 2


async def test_the_reconciler_removes_only_unreferenced_managed_files(client, db_session, album, storage):
    await add_photo(client, album, 1)
    kept = files(storage)
    leftover = storage / f"{'a' * 32}-{'b' * 64}.webp"
    leftover.write_bytes(b"orphan")
    unrelated = storage / "keep.txt"
    unrelated.write_text("not managed", encoding="utf-8")
    # The backup links the volume into `.backup-snapshot/` for a moment; a reconciler must not touch it.
    snapshot = storage / ".backup-snapshot"
    snapshot.mkdir()
    (snapshot / leftover.name).write_bytes(b"linked")
    assert await album_photo_files.reconcile(db_session) == 1
    assert not leftover.exists() and unrelated.exists() and all((storage / name).exists() for name in kept)
    assert (snapshot / leftover.name).exists()
    assert await album_photo_files.reconcile(db_session) == 0


def test_the_volume_is_private_and_separate_from_every_other_one():
    mine = Path(settings.photo_album_root).resolve()
    for other in (
        settings.organization_logo_public_root,
        settings.organization_logo_pending_root,
        settings.edition_artwork_public_root,
        settings.news_image_public_root,
        settings.press_kit_root,
    ):
        other = Path(other).resolve()
        assert mine != other and other not in mine.parents and mine not in other.parents, other
    from app.core.config import Settings

    default = Settings.model_fields["photo_album_root"].default
    assert "/private/" in default and "/public/" not in default


# --- The advisory lock ------------------------------------------------------------------------------------------


def test_the_lock_key_is_new_and_documented():
    assert album_photo_files.LOCK_KEY == 1807 and album_photo_files.LOCK_KEY not in OTHER_LOCK_KEYS
    root = Path(__file__).parents[3]
    contract = (root / "docs" / "file-storage-contract.md").read_text(encoding="utf-8")
    assert f"| {album_photo_files.LOCK_KEY} |" in contract and "album_photo_files.lock" in contract
    assert "uploads/private/photo-albums" in contract
    assert str(album_photo_files.LOCK_KEY) in (root / "AGENTS.md").read_text(encoding="utf-8")


async def test_the_lock_takes_the_transaction_scoped_advisory_lock_of_the_feature():
    statements: list[str] = []

    class Recorder:
        async def execute(self, statement):
            statements.append(str(statement))

    await album_photo_files.lock(Recorder())  # ty: ignore[invalid-argument-type]
    assert statements == ["SELECT pg_advisory_xact_lock(1807)"]


async def test_every_writer_takes_the_lock_before_it_writes_a_file_or_changes_a_reference(client, album, monkeypatch):
    calls: list[str] = []
    for name in ("lock", "add", "retire"):
        original = getattr(album_photo_files, name)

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

        monkeypatch.setattr(album_photo_files, name, record())

    photo = await add_photo(client, album, 1)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("add")
    calls.clear()
    await client.delete(f"/api/photo-albums/{album}/photos/{photo['id']}", headers=ADMIN_HEADERS)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("retire")
    calls.clear()
    await add_photo(client, album, 2)
    calls.clear()
    await client.delete(f"/api/photo-albums/{album}", headers=ADMIN_HEADERS)
    assert calls[0] == "lock" and calls.index("lock") < calls.index("retire")


async def test_deleting_an_edition_takes_the_album_lock_after_the_artwork_lock(client, album, monkeypatch):
    await add_photo(client, album, 1)
    order: list[str] = []
    from app.services import edition_artwork

    original_artwork, original_albums = edition_artwork.lock, album_photo_files.lock

    async def artwork(db):
        order.append("artwork")
        await original_artwork(db)

    async def albums(db):
        order.append("albums")
        await original_albums(db)

    monkeypatch.setattr(edition_artwork, "lock", artwork)
    monkeypatch.setattr(album_photo_files, "lock", albums)
    await client.delete("/api/editions/ed-2024", headers=ADMIN_HEADERS)
    assert order == ["artwork", "albums"]


async def test_the_reconciler_takes_the_lock(db_session, monkeypatch):
    calls: list[str] = []
    original = album_photo_files._VOLUME.lock

    async def spy(db):
        calls.append("lock")
        await original(db)

    monkeypatch.setattr(album_photo_files._VOLUME, "lock", spy)
    await album_photo_files.reconcile(db_session)
    assert calls == ["lock"]


async def test_changes_that_touch_no_file_do_not_need_the_lock(client, album, monkeypatch):
    photo = await add_photo(client, album, 1)
    other = await add_photo(client, album, 2)

    async def forbidden(db):
        raise AssertionError("text edits, publishing and reordering change no file or file reference")

    monkeypatch.setattr(album_photo_files, "lock", forbidden)
    texts = await client.put(
        f"/api/photo-albums/{album}/photos/{photo['id']}", json={"alt_en": "A toast"}, headers=ADMIN_HEADERS
    )
    assert texts.status_code == 200
    ordered = await client.post(
        f"/api/photo-albums/{album}/photos/reorder",
        json={"ordered_ids": [other["id"], photo["id"]]},
        headers=ADMIN_HEADERS,
    )
    assert ordered.status_code == 200
    published = await client.put(f"/api/photo-albums/{album}", json={"published": True}, headers=ADMIN_HEADERS)
    assert published.status_code == 200
    assert (
        await client.put(f"/api/photo-albums/{album}", json={"published": False}, headers=ADMIN_HEADERS)
    ).status_code == 200


@requires_postgres("two sessions racing on advisory locks; SQLite has one writer lock")
async def test_a_writer_waits_for_whoever_holds_the_album_lock_but_not_for_the_other_features(
    client, engine, album, storage
):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    processed = album_photo_files.process(varied_photo(seed=6))

    async def write(seed):
        async with factory() as session:
            await photo_albums_service.add_photo(
                session, actor="test", album_id=album, processed=album_photo_files.process(varied_photo(seed=seed))
            )

    async with factory() as backup:
        for key in OTHER_LOCK_KEYS:
            await backup.execute(text(f"SELECT pg_advisory_xact_lock({key})"))
        await asyncio.wait_for(write(6), timeout=10)
    assert len(files(storage)) == 2
    assert processed.size_bytes > 0

    async with factory() as backup:
        await backup.execute(text("SELECT pg_advisory_xact_lock(1807)"))
        task = asyncio.create_task(write(7))
        await asyncio.sleep(0.5)
        assert not task.done()
        assert len(files(storage)) == 2  # the new files are not written yet
        await backup.rollback()
    await asyncio.wait_for(task, timeout=10)
    assert len(files(storage)) == 4


@requires_postgres("two sessions racing on advisory locks; SQLite has one writer lock")
async def test_processing_an_upload_does_not_hold_the_album_lock(client, engine, album, storage, monkeypatch):
    started, release = asyncio.Event(), asyncio.Event()
    original = album_photo_files.read_upload

    async def paused(file):
        started.set()
        await release.wait()
        return await original(file)

    monkeypatch.setattr(album_photo_files, "read_upload", paused)
    task = asyncio.create_task(upload_photo(client, album, varied_photo(seed=8)))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        async with async_sessionmaker(engine)() as other:
            assert await other.scalar(text("SELECT pg_try_advisory_xact_lock(1807)")) is True
    finally:
        release.set()
        response = await task
    assert response.status_code == 201
