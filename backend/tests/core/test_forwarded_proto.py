"""The request scheme comes from X-Forwarded-Proto, but only from the trusted proxy."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.forwarded_proto import ForwardedProtoMiddleware
from app.main import app

PROXY = "172.30.52.2"
HTTPS = [("X-Forwarded-Proto", "https")]


def seen_by_app(headers, *, peer=PROXY, trusted_proxy=PROXY, url="http://localhost"):
    async def echo(scope, receive, send):
        request = Request(scope)
        seen = {"scheme": scope["scheme"], "client": scope["client"][0], "host": request.url.netloc}
        await JSONResponse(seen)(scope, receive, send)

    wrapped = ForwardedProtoMiddleware(echo, trusted_proxy=trusted_proxy)
    return TestClient(wrapped, base_url=url, client=(peer, 1)).get("/", headers=headers).json()


@pytest.mark.parametrize("peer", [PROXY, f"::ffff:{PROXY}"])
def test_the_trusted_proxy_sets_only_the_scheme(peer):
    forged = [("X-Forwarded-For", "1.1.1.1"), ("X-Real-IP", "1.1.1.1"), ("X-Forwarded-Host", "evil.test")]
    assert seen_by_app([*HTTPS, *forged], peer=peer) == {"scheme": "https", "client": peer, "host": "localhost"}


def test_the_trusted_proxy_can_report_plain_http():
    assert seen_by_app([("X-Forwarded-Proto", "http")], url="https://localhost")["scheme"] == "http"


def test_a_proxy_on_the_same_host_is_trusted_when_configured():
    assert seen_by_app(HTTPS, peer="127.0.0.1", trusted_proxy="127.0.0.1")["scheme"] == "https"


@pytest.mark.parametrize("peer", ["172.30.52.3", "172.30.52.200", "127.0.0.1", "8.8.8.8", "testclient"])
def test_another_peer_cannot_choose_the_scheme(peer):
    assert seen_by_app(HTTPS, peer=peer)["scheme"] == "http"
    assert seen_by_app([("X-Forwarded-Proto", "http")], peer=peer, url="https://localhost")["scheme"] == "https"


@pytest.mark.parametrize("peer", [PROXY, "127.0.0.1", ""])
def test_an_empty_setting_trusts_nobody(peer):
    assert seen_by_app(HTTPS, peer=peer, trusted_proxy="")["scheme"] == "http"


@pytest.mark.parametrize(
    "values",
    [(), ("https", "https"), ("https", "http"), ("https, http",), ("HTTPS",), ("wss",), ("javascript",), ("",)],
)
def test_the_proxy_must_send_exactly_one_known_scheme(values):
    assert seen_by_app([("X-Forwarded-Proto", value) for value in values])["scheme"] == "http"


@pytest.fixture
def proxied_app(monkeypatch):
    """The real application with PROXY configured, as seen from a given peer."""
    entry = next(middleware for middleware in app.user_middleware if middleware.cls is ForwardedProtoMiddleware)
    monkeypatch.setitem(entry.kwargs, "trusted_proxy", PROXY)
    monkeypatch.setattr(app, "middleware_stack", None)  # rebuilt with the setting above

    def connect(peer):
        return TestClient(app, base_url="http://localhost", client=(peer, 1), headers=dict(HTTPS))

    return connect


@pytest.mark.parametrize(("peer", "scheme"), [(PROXY, "https"), ("172.30.52.200", "http")])
def test_slash_redirects_use_the_scheme_the_proxy_reports(proxied_app, peer, scheme):
    response = proxied_app(peer).get("/api/health/", headers={"X-Forwarded-Host": "evil.test"}, follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == f"{scheme}://localhost/api/health"


def test_redirects_inside_a_mounted_app_and_url_for_use_the_forwarded_scheme():
    mounted = FastAPI()

    @mounted.get("/item", name="item")
    def item(request: Request):
        return {"url": str(request.url_for("item"))}

    outer = FastAPI()
    outer.mount("/sub", mounted)
    outer.add_middleware(ForwardedProtoMiddleware, trusted_proxy=PROXY)
    proxy = TestClient(outer, client=(PROXY, 1), headers=dict(HTTPS))

    assert proxy.get("/sub/item/", follow_redirects=False).headers["location"] == "https://testserver/sub/item"
    assert proxy.get("/sub/item").json() == {"url": "https://testserver/sub/item"}


def test_the_mcp_origin_guard_compares_with_the_public_scheme():
    # Off by default and not enabled here; it compares ``Origin`` with the scheme and host of the request.
    host = "champagnefestival.example"
    guarded = FastMCP("guarded").http_app(path="/", host_origin_protection=True, allowed_hosts=[host])
    outer = FastAPI()
    outer.mount("/mcp", guarded)
    outer.add_middleware(ForwardedProtoMiddleware, trusted_proxy=PROXY)

    def status(peer, origin):
        client = TestClient(outer, base_url=f"http://{host}", client=(peer, 1), headers=dict(HTTPS))
        return client.get("/mcp/unrouted", headers={"Origin": origin}).status_code

    assert status(PROXY, f"https://{host}") == 404  # past the guard
    assert status(PROXY, f"http://{host}") == 403
    assert status("172.30.52.200", f"https://{host}") == 403


@pytest.mark.parametrize("configured", [PROXY, "127.0.0.1", ""])
def test_the_setting_reaches_the_application(configured):
    # Settings, the MCP mount and the middleware are built at import, so read them in a fresh interpreter.
    script = f"""
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, base_url="http://champagnefestival.example", client=({configured or PROXY!r}, 1))
locations = [
    client.get(path, headers={{"X-Forwarded-Proto": "https"}}, follow_redirects=False).headers["location"]
    for path in ("/api/health/", "/mcp")
]
print(app.state.limiter.trusted_proxy, *locations, sep="|")
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[2],
        env={
            **os.environ,
            "ENVIRONMENT": "development",
            "RATE_LIMIT_TRUSTED_PROXY_IP": configured,
            "TRUSTED_HOSTS": "champagnefestival.example",
            "MCP_RESOURCE_URL": "https://champagnefestival.example/mcp/",
            "OIDC_ISSUER_URL": "https://id.example/realms/champagne",
            "OIDC_AUDIENCE": "champagnefestival-api",
        },
        capture_output=True,
        text=True,
        check=True,
    )
    scheme = "https" if configured else "http"
    assert result.stdout.strip().splitlines()[-1] == "|".join(
        [configured, f"{scheme}://champagnefestival.example/api/health", f"{scheme}://champagnefestival.example/mcp/"]
    )
