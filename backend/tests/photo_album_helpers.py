"""Sample photos and request helpers shared by the photo album tests (#1807)."""

from io import BytesIO

from PIL import Image, ImageCms

from tests.helpers import ADMIN_HEADERS, VENUE_PAYLOAD

# A distinctive value that must never survive into a stored rendition.
SECRET_CAMERA = "SECRET-CAMERA-9731"
SECRET_SOFTWARE = "SECRET-SOFTWARE-4408"


def photo_bytes(size=(1200, 800), color="red", fmt="JPEG", **save) -> bytes:
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format=fmt, **save)
    return output.getvalue()


def varied_photo(size=(1200, 800), seed=0, fmt="JPEG") -> bytes:
    """A photo that differs from every other seed (different bytes, so a different upload)."""
    image = Image.new("RGB", size, (seed % 256, (seed * 7) % 256, (seed * 13) % 256))
    for step in range(0, min(size), 40):
        image.paste(((seed * 31 + step) % 256, step % 256, 200), (step, step, step + 20, step + 20))
    output = BytesIO()
    image.save(output, format=fmt)
    return output.getvalue()


def geotagged_jpeg(size=(1200, 800)) -> bytes:
    """A JPEG with EXIF holding a GPS position, a camera make, a software name and an orientation."""
    exif = Image.Exif()
    exif[0x010F] = SECRET_CAMERA  # Make
    exif[0x0131] = SECRET_SOFTWARE  # Software
    exif[0x0112] = 1  # Orientation
    gps = exif.get_ifd(0x8825)
    gps[1] = "N"
    gps[2] = (51.0, 13.0, 14.52)
    gps[3] = "E"
    gps[4] = (2.0, 56.0, 40.0)
    output = BytesIO()
    image = Image.new("RGB", size, "teal")
    image.paste("white", (10, 10, 200, 100))
    image.save(
        output, format="JPEG", exif=exif, icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    )
    return output.getvalue()


async def make_venue(client) -> str:
    response = await client.post(
        "/api/venues",
        json={**VENUE_PAYLOAD, "address": "Zeedijk 1", "city": "Bredene", "country": "Belgium"},
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def make_edition(
    client,
    venue_id: str,
    edition_id: str = "ed-2024",
    *,
    published: bool = True,
    is_current: bool = False,
    dates: tuple[str, ...] = ("2024-03-15", "2024-03-16"),
    month: str = "march",
    year: int = 2024,
) -> dict:
    created = await client.post(
        "/api/editions",
        json={
            "id": edition_id,
            "year": year,
            "month": month,
            "venue_id": venue_id,
            "is_current": is_current,
            "published": published,
        },
        headers=ADMIN_HEADERS,
    )
    assert created.status_code == 201, created.text
    for index, date in enumerate(dates):
        event = await client.post(
            "/api/events",
            json={
                "edition_id": edition_id,
                "title_nl": f"Proeverij {index + 1}",
                "date": date,
                "start_time": "18:00",
                "end_time": "22:00",
                "category": "general",
                "registration_required": True,
            },
            headers=ADMIN_HEADERS,
        )
        assert event.status_code == 201, event.text
    return created.json()


async def add_album(client, edition_id: str = "ed-2024", **overrides) -> dict:
    body = {"edition_id": edition_id, "title_nl": "Openingsavond"}
    body.update(overrides)
    response = await client.post("/api/photo-albums", json=body, headers=ADMIN_HEADERS)
    assert response.status_code == 201, response.text
    return response.json()


async def upload_photo(client, album_id: str, data: bytes | None = None, mime="application/octet-stream", name="x.bin"):
    return await client.post(
        f"/api/photo-albums/{album_id}/photos",
        files={"file": (name, data if data is not None else photo_bytes(), mime)},
        headers=ADMIN_HEADERS,
    )


async def add_photo(client, album_id: str, seed: int = 0, **body) -> dict:
    uploaded = await upload_photo(client, album_id, varied_photo(seed=seed))
    assert uploaded.status_code == 201, uploaded.text
    photo = uploaded.json()
    if body:
        updated = await client.put(
            f"/api/photo-albums/{album_id}/photos/{photo['id']}", json=body, headers=ADMIN_HEADERS
        )
        assert updated.status_code == 200, updated.text
        photo = updated.json()
    return photo


async def publish_album(client, album_id: str, published: bool = True) -> dict:
    response = await client.put(f"/api/photo-albums/{album_id}", json={"published": published}, headers=ADMIN_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


async def published_album(client, edition_id: str = "ed-2024", photos: int = 2, **overrides) -> dict:
    album = await add_album(client, edition_id, **overrides)
    for seed in range(photos):
        await add_photo(client, album["id"], seed)
    return await publish_album(client, album["id"])
