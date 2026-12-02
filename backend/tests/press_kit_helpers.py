"""Sample files and request helpers shared by the press kit tests (#1806)."""

import zipfile
from io import BytesIO

from PIL import Image

from tests.helpers import ADMIN_HEADERS


def png_bytes(size=(64, 48), color="red") -> bytes:
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return output.getvalue()


def jpeg_bytes(size=(64, 48), color="blue") -> bytes:
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="JPEG")
    return output.getvalue()


def webp_bytes(size=(64, 48), color="green") -> bytes:
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="WEBP")
    return output.getvalue()


def pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def zip_bytes(name="logo.txt", content=b"logo") -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(name, content)
    return output.getvalue()


async def add_item(client, **overrides) -> dict:
    body = {"title_nl": "Logo Champagnefestival"}
    body.update(overrides)
    response = await client.post("/api/press-kit", json=body, headers=ADMIN_HEADERS)
    assert response.status_code == 201, response.text
    return response.json()


async def upload_file(client, item_id, data=None, mime="application/octet-stream", name="untrusted.svg"):
    return await client.post(
        f"/api/press-kit/{item_id}/file",
        files={"file": (name, data if data is not None else png_bytes(), mime)},
        headers=ADMIN_HEADERS,
    )


async def add_published_item(client, data=None, **overrides) -> dict:
    item = await add_item(client, **overrides)
    uploaded = await upload_file(client, item["id"], data)
    assert uploaded.status_code == 200, uploaded.text
    response = await client.put(f"/api/press-kit/{item['id']}", json={"published": True}, headers=ADMIN_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()
