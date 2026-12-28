"""Maintenance mode closes the public forms to everyone but administrators."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.core.oidc import OIDCTokenError
from app.models import ContactMessage
from app.schemas import AppSettingsUpdate
from app.services import settings_service

SUBMISSION_ID = "5b0f6c1e-9d0b-4a57-9b0e-3f2d8f0f6a11"
CONTACT = {"submission_id": SUBMISSION_ID, "name": "Alice", "email": "alice@example.com", "message": "Hello!"}
FORMS = {
    "/api/registrations": {
        "name": "Alice",
        "email": "alice@example.com",
        "phone": "+32470123456",
        "guest_count": 1,
        "event_id": "missing",
    },
    "/api/waitlist": {
        "submission_id": SUBMISSION_ID,
        "product_id": "missing",
        "name": "Alice",
        "email": "alice@example.com",
    },
    "/api/contact": CONTACT,
}


@pytest.fixture(autouse=True)
def tokens(monkeypatch):
    roles = {"admin": ["admin"], "volunteer": ["volunteer"]}

    async def decode(token):
        if token not in roles:
            raise OIDCTokenError("invalid")
        return {"sub": token, "realm_access": {"roles": roles[token]}}

    monkeypatch.setattr("app.core.auth.decode_token", decode)


async def _switch_on(db_session):
    await settings_service.update_settings(db_session, actor="test", body=AppSettingsUpdate(maintenance_mode=True))


@pytest.mark.anyio
@pytest.mark.parametrize("path", FORMS)
@pytest.mark.parametrize("token", [None, "volunteer", "stale"])
async def test_public_forms_are_closed(unauth_client, db_session, path, token):
    await _switch_on(db_session)
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    r = await unauth_client.post(path, json=FORMS[path], headers=headers)

    assert r.status_code == 503
    assert r.json()["code"] == "maintenance_mode"
    assert await db_session.scalar(select(func.count()).select_from(ContactMessage)) == 0


@pytest.mark.anyio
@pytest.mark.parametrize("path", FORMS)
async def test_an_administrator_can_still_use_them(unauth_client, db_session, path):
    await _switch_on(db_session)

    r = await unauth_client.post(path, json=FORMS[path], headers={"Authorization": "Bearer admin"})

    # The made-up event and product are looked up, so the request got past the gate.
    assert r.status_code == (200 if path == "/api/contact" else 404), r.text
