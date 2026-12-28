"""Dependencies shared by routers that need a service (``app.core.dependencies`` holds the rest)."""

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import is_admin_token, optional_bearer_scheme
from app.db.session import get_db
from app.services import settings_service
from app.services.errors import ApiHTTPException


async def require_public_intake_open(
    credentials: HTTPAuthorizationCredentials | None = Depends(optional_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Refuse new bookings and messages from the public while maintenance mode is on.

    Administrators are let through, so they can try the forms in the website preview.
    """
    if await settings_service.is_maintenance_mode(db) and not await is_admin_token(credentials):
        raise ApiHTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "maintenance_mode",
            "Registrations and messages are closed while the site is in maintenance mode.",
        )
