"""Take the request scheme from the reverse proxy.

Uvicorn runs with ``--no-proxy-headers``, so behind a proxy that terminates TLS
the scheme is ``http`` until this applies ``X-Forwarded-Proto``. Slash redirects
and ``request.url_for`` build absolute URLs from it.
"""

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.request_limits import is_trusted_proxy


class ForwardedProtoMiddleware:
    """Apply ``X-Forwarded-Proto``, but only from the trusted proxy.

    The socket peer must be exactly ``trusted_proxy`` (a value accepted by
    ``trusted_proxy_address``; empty trusts nobody) and send the header once,
    as ``http`` or ``https``. Otherwise the scheme stays as it is. The client
    address and host are never changed.

    Register it outside everything that reads the scheme. Only HTTP requests are
    handled: this app serves no WebSockets, which would need ``ws``/``wss``.
    """

    def __init__(self, app: ASGIApp, *, trusted_proxy: str) -> None:
        self.app = app
        self.trusted_proxy = trusted_proxy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            client = scope.get("client")
            if client and is_trusted_proxy(client[0], self.trusted_proxy):
                forwarded = Headers(scope=scope).getlist("x-forwarded-proto")
                if forwarded in (["http"], ["https"]):
                    # In place: middleware around this one reads what routing adds to the scope.
                    scope["scheme"] = forwarded[0]
        await self.app(scope, receive, send)
