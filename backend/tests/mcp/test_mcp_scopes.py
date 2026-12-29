"""The MCP read and write scopes (#1889), over the full tool manifest and over real HTTP requests."""

from __future__ import annotations

from typing import Any, cast
from unittest.mock import MagicMock

import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, AuthContext, run_auth_checks
from fastmcp.server.auth.providers.jwt import JWTVerifier
from sqlalchemy import func, select

from app.core.config import settings
from app.mcp import middleware as mcp_middleware
from app.mcp.auth import build_keycloak_auth
from app.mcp.capabilities import MCP_READ_SCOPE, MCP_WRITE_SCOPE, get_mcp_capabilities, tool_auth
from app.mcp.server import create_mcp_server
from app.models import Venue
from app.services import integration_clients_service as ics
from tests.helpers import mcp_session_factory
from tests.mcp.test_mcp_http_auth import BASE_URL, ISSUER, JWKS, KEYS, RESOURCE

pytestmark = pytest.mark.anyio

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}},
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


@pytest.fixture(autouse=True)
def keycloak_with_scopes(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "oidc_issuer_url", ISSUER)
    monkeypatch.setattr(settings, "oidc_audience", "champagnefestival")
    monkeypatch.setattr(settings, "mcp_resource_url", RESOURCE)

    async def fetch_jwks(_verifier: JWTVerifier):
        return JWKS

    monkeypatch.setattr(JWTVerifier, "_fetch_jwks", fetch_jwks)


def _token(*scopes: str, roles: tuple[str, ...] = ("admin",)) -> str:
    return KEYS.create_token(
        subject="keycloak-user-1",
        issuer=ISSUER,
        audience=[RESOURCE, "account"],
        scopes=["profile", *scopes],
        additional_claims={"realm_access": {"roles": list(roles)}, "azp": "champagnefestival"},
    )


def _app(db_session):
    factory = mcp_session_factory(db_session)
    server = create_mcp_server(session_factory=factory, auth=build_keycloak_auth(session_factory=factory))
    return server.http_app(path="/", stateless_http=True)


class _Connection:
    """One MCP client over the in-process HTTP app."""

    def __init__(self, db_session, token: str) -> None:
        self._app = _app(db_session)
        self._client = Client(
            StreamableHttpTransport(f"{BASE_URL}/", auth=token, httpx_client_factory=self._http_client)
        )

    def _http_client(self, headers=None, timeout=None, auth=None, **_kwargs):
        transport = httpx2.ASGITransport(app=self._app)
        return httpx2.AsyncClient(
            transport=transport,
            headers=headers,
            timeout=timeout or httpx2.Timeout(30),
            auth=auth,
            follow_redirects=True,
        )

    async def __aenter__(self) -> Client:
        self._lifespan = self._app.router.lifespan_context(self._app)
        await self._lifespan.__aenter__()
        return await self._client.__aenter__()

    async def __aexit__(self, *exc) -> None:
        await self._client.__aexit__(*exc)
        await self._lifespan.__aexit__(*exc)


async def _call(client: Client, tool: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return cast(dict[str, Any], (await client.call_tool(tool, arguments or {})).structured_content)


async def _allowed_tools(*scopes: str, roles: tuple[str, ...] = ("admin",)) -> set[str]:
    """Run each registered tool's own authorization, as FastMCP does for listing and for calling."""
    token = AccessToken(
        token="t",
        client_id="c",
        scopes=list(scopes),
        claims={"realm_access": {"roles": list(roles)}, "azp": "champagnefestival"},
    )
    tools = await create_mcp_server(session_factory=MagicMock()).local_provider.list_tools()
    allowed = set()
    for tool in tools:
        assert tool.auth, tool.name
        if await run_auth_checks(tool.auth, AuthContext(token=token, component=tool)):
            allowed.add(tool.name)
    return allowed


async def _manifest(effect: str | None = None) -> set[str]:
    manifest = await get_mcp_capabilities(create_mcp_server(session_factory=MagicMock()))
    entries = cast(list[dict[str, Any]], manifest["tools"])
    return {entry["name"] for entry in entries if effect in (None, entry["effect"])}


async def test_scopes_decide_over_the_full_manifest():
    reads, everything = await _manifest("read"), await _manifest()
    assert reads
    assert reads < everything

    assert await _allowed_tools(MCP_READ_SCOPE) == reads
    assert await _allowed_tools(MCP_WRITE_SCOPE) == everything
    assert await _allowed_tools("profile", "mcp:*", "other:mcp:write") == set()


async def test_scopes_only_narrow_the_role():
    volunteer = await _allowed_tools(MCP_READ_SCOPE, MCP_WRITE_SCOPE, roles=("volunteer",))

    assert "find_guest" in volunteer
    assert "list_registrations" not in volunteer
    assert volunteer <= await _manifest("read")


async def test_an_unknown_tool_needs_the_write_scope():
    def token(scope):
        return AccessToken(token="t", client_id="c", scopes=[scope], claims={"realm_access": {"roles": ["admin"]}})

    checks = tool_auth("future_tool_without_policy")
    component = MagicMock()
    assert not await run_auth_checks(checks, AuthContext(token=token(MCP_READ_SCOPE), component=component))
    assert await run_auth_checks(checks, AuthContext(token=token(MCP_WRITE_SCOPE), component=component))


async def test_a_read_only_token_cannot_find_or_call_a_write_tool(db_session):
    async with _Connection(db_session, _token(MCP_READ_SCOPE)) as client:
        assert (await _call(client, "whoami"))["scopes"] == [MCP_READ_SCOPE]
        found = await _call(client, "search_tools", {"query": "create update delete list venue"})
        names = {tool["name"] for tool in found["result"]}
        assert "list_venues" in names
        assert names <= await _manifest("read")
        assert await _call(client, "call_tool", {"name": "list_venues"}) == {"venues": []}

        arguments = {"name": "Nope"}
        with pytest.raises(ToolError, match="Unknown tool"):
            await client.call_tool("create_venue", arguments)
        with pytest.raises(ToolError, match="Unknown tool"):
            await client.call_tool("call_tool", {"name": "create_venue", "arguments": arguments})
    assert await db_session.scalar(select(func.count()).select_from(Venue)) == 0


async def test_a_write_token_and_an_integration_key_keep_full_access(db_session):
    _row, key = await ics.create_integration_client(
        db_session, actor="admin-1", creator_role="admin", name="Assistant", allowed_role="admin"
    )
    for name, token in (("Write scope", _token(MCP_WRITE_SCOPE)), ("Integration key", key)):
        async with _Connection(db_session, token) as client:
            assert (await _call(client, "whoami"))["scopes"] == [MCP_READ_SCOPE, MCP_WRITE_SCOPE]
            created = await _call(client, "call_tool", {"name": "create_venue", "arguments": {"name": name}})
            assert created["name"] == name


async def test_a_token_without_either_scope_is_refused(db_session):
    app = _app(db_session)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=BASE_URL) as http,
    ):
        response = await http.post("/", headers={**HEADERS, "Authorization": f"Bearer {_token()}"}, json=INITIALIZE)
        metadata = (await http.get("/.well-known/oauth-protected-resource/mcp/")).json()

    assert response.status_code == 403
    assert response.json()["error"] == "insufficient_scope"
    assert metadata["scopes_supported"] == [MCP_READ_SCOPE, MCP_WRITE_SCOPE]


async def test_tool_calls_are_rate_limited_per_caller(db_session, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(mcp_middleware, "_REQUESTS_PER_SECOND", 0.001)
    monkeypatch.setattr(mcp_middleware, "_BURST_REQUESTS", 5)

    async with _Connection(db_session, _token(MCP_WRITE_SCOPE)) as client:
        with pytest.raises(Exception, match="(?i)rate limit"):
            for _ in range(6):
                await client.call_tool("whoami")
