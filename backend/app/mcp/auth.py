"""FastMCP authentication composition for Champagnefestival."""

from __future__ import annotations

from typing import Any

from fastmcp.server.auth import AccessToken, JWTVerifier
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import settings
from app.mcp.capabilities import MCP_READ_SCOPE, MCP_WRITE_SCOPE


class McpJwtVerifier(JWTVerifier):
    """Require the expiry claim in addition to FastMCP's JWT validation, and let the write scope include read.

    The verifier itself requires no scope: a valid token without one must get 403 ``insufficient_scope`` from the
    provider's server-wide check, not 401.
    """

    @property
    def scopes_supported(self) -> list[str]:
        return [MCP_READ_SCOPE, MCP_WRITE_SCOPE]

    async def verify_token(self, token: str) -> AccessToken | None:
        verified = await super().verify_token(token)
        if verified is None or verified.expires_at is None:
            return None
        if MCP_WRITE_SCOPE in verified.scopes and MCP_READ_SCOPE not in verified.scopes:
            return verified.model_copy(update={"scopes": [*verified.scopes, MCP_READ_SCOPE]})
        return verified


def build_keycloak_auth(session_factory: async_sessionmaker | None = None) -> Any:
    """Compose Keycloak and managed integration-client authentication.

    OAuth access tokens must carry the canonical MCP resource URL as their
    audience. The REST API audience (``OIDC_AUDIENCE``) is deliberately not
    accepted here, so a web or Android token cannot call MCP tools.
    """
    resource_url = settings.mcp_resource_url
    if not resource_url:
        return None
    if not settings.oidc_issuer_url:
        raise RuntimeError("OIDC_ISSUER_URL is required when MCP_RESOURCE_URL enables the HTTP MCP server")

    from fastmcp.server.auth import MultiAuth
    from fastmcp.server.auth.providers.keycloak import KeycloakAuthProvider

    from app.mcp.integration_auth import IntegrationKeyTokenVerifier

    if session_factory is None:
        from app.db.session import async_session_factory

        session_factory = async_session_factory

    issuer = settings.oidc_issuer_url.rstrip("/")
    keycloak_provider = KeycloakAuthProvider(
        realm_url=issuer,
        base_url=resource_url,
        token_verifier=McpJwtVerifier(
            jwks_uri=f"{issuer}/protocol/openid-connect/certs",
            issuer=issuer,
            algorithm="RS256",
            audience=resource_url,
        ),
        required_scopes=[MCP_READ_SCOPE],
    )
    return MultiAuth(server=keycloak_provider, verifiers=[IntegrationKeyTokenVerifier(session_factory)])
