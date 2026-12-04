# REST rate limiting

## Request-limit contract

Rate limiting uses public FastAPI dependencies and the public `limits` API.
Full route templates include static router prefixes: methods and different IDs
share a bucket, while different prefixes and clients remain independent.
`Retry-After` and `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and
`X-RateLimit-Reset` survive explicit responses, authentication/validation errors
and streams. Multiple configured windows are supported; a rejection reports the
longest exhausted window. A 429 is not cacheable and is raised before the route
handler; it does not make an uncertain earlier write safe to retry. Reconcile
writes after a timeout rather than automatically replaying them.

IPv6 subscribers share a /64 bucket and IPv4-mapped addresses share the IPv4
bucket.

## Client address behind a proxy

`RATE_LIMIT_TRUSTED_PROXY_IP` names the one reverse proxy that may say who the
visitor is. `X-Real-IP` is used only when the immediate socket peer is exactly
that address (an IPv4-mapped IPv6 peer compares as IPv4) and the request carries
exactly one well-formed value. Any other peer, a repeated header, a malformed
value or an empty setting keys the request on the socket peer;
`X-Forwarded-For` is never read. A setting that is not a private IP address, or
is a loopback address (`127.0.0.0/8`, `::1` and their IPv4-mapped forms), stops
the application at startup. A proxy on the same host therefore connects over a
private address of that host (see
[Option B](../README.md#the-address-between-nginx-and-the-api-option-b)). An
address with a zone (`%eth0`) is refused in both places.

- Uvicorn runs with `--no-proxy-headers` (the backend image's command), so the
  application sees the socket peer rather than an address taken from forwarding
  headers.
- The proxy must replace `X-Real-IP` on every request it forwards and connect
  from a fixed address. In production the infra stack gives Caddy
  `172.30.52.2` on a private network shared with the backends and sets the
  variable to it (tjorim/apps#384).
- Behind a proxy with the setting empty or wrong, every visitor shares the
  proxy's bucket.

## Request scheme behind a proxy

The same proxy also decides the request scheme, whether or not rate limiting is
enabled: its `X-Forwarded-Proto` header is applied when the immediate socket peer
is exactly `RATE_LIMIT_TRUSTED_PROXY_IP` and the header occurs once with the value
`http` or `https`. This covers slash redirects, the mounted `/mcp` app and any
absolute URL built from the request. Other peers, and every peer while the
setting is empty, keep the scheme of their connection. The client address is not
changed and the host always comes from the `Host` header, so the proxy must pass
it unchanged. Public, canonical, OAuth and MCP metadata URLs come from
`PUBLIC_URL`, `FRONTEND_URL` and `MCP_RESOURCE_URL` and depend on neither header.

## Rollout

Counters are fixed-window and process-local; the current Docker command starts
one worker. Restarting resets counters. Add shared storage before deploying
multiple workers or replicas; do not multiply the effective allowance silently.

Review access logs by client and route before rollout, particularly shared NATs
and polling clients. Keep existing thresholds and exemptions. Where enforcement
or bucket grouping changes, `RATE_LIMIT_ENABLED=false` can stage rollout while
traffic is measured; it is not a shadow-counting mode. Monitor 429 rates when
enabling enforcement. Mounted MCP applications retain their own policies.

Purpose-specific 429 responses retain their own backoff and quota headers. A
general allowance never overwrites a stricter endpoint policy or reports a
positive general balance as the cause of that rejection.

Body admission runs after route selection but before the first body read, so
malformed JSON consumes the same allowance and an exhausted request is rejected
before decoding. The dependency covers bodyless requests; a per-request marker
prevents double charging. Mounted applications remain outside the REST policy.
