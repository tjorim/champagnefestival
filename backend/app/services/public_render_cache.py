"""In-process TTL cache for the server-rendered `/` and `/privacy` fragments (#992).

A 60-second TTL is the
correctness floor regardless of worker count. Proactive invalidation over a
dedicated Postgres NOTIFY channel (kept separate from `app.services.live.notify`'s
``live_events`` — a render-cache invalidation is a different message shape
than an SSE client's invalidate-these-query-keys event) expires entries
early on FAQ/edition/event/policy mutations, but the TTL is never removed as
a floor: a dropped NOTIFY degrades to at most 60s of staleness, never
unbounded.

Last-known-good: a cache entry is kept past its own expiry and served stale
when a refresh raises, so a transient database failure never 5xxs the public
homepage — only a cold cache (nothing ever successfully rendered) propagates
the failure, letting the caller fall back to the unmodified static shell.

Not found: a `NotFoundError` is remembered for a shorter time (#1826), so repeated
requests for an unknown or unpublished page answer from memory instead of querying
the database each time. Visitors choose the ids in those URLs, so the number of
remembered misses is bounded; an invalidation forgets them all.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.errors import NotFoundError

logger = logging.getLogger(__name__)

TTL_SECONDS = 60
#: How long a `NotFoundError` is remembered. Shorter than `TTL_SECONDS`: this is how long a
#: page that appears without a notification (or whose notification is lost) can stay a 404.
NOT_FOUND_TTL_SECONDS = 30
#: Upper bound on remembered misses; the oldest is forgotten first.
NOT_FOUND_MAX_ENTRIES = 1024

#: Postgres NOTIFY channel for render-cache invalidation — see module docstring.
RENDER_CACHE_INVALIDATE_CHANNEL = "public_render_invalidate"

_NOTIFY_SQL = text("SELECT pg_notify(:channel, '')")


@dataclass
class _CacheEntry:
    value: str
    rendered_at: float


@dataclass(frozen=True)
class _Miss:
    message: str
    code: str | None
    expires_at: float


class RenderCache:
    """Keyed by an opaque string (route + locale); one entry or one remembered miss per key."""

    def __init__(
        self,
        ttl_seconds: float = TTL_SECONDS,
        *,
        not_found_ttl_seconds: float = NOT_FOUND_TTL_SECONDS,
        not_found_max_entries: int = NOT_FOUND_MAX_ENTRIES,
    ) -> None:
        self._ttl_seconds = ttl_seconds
        self._not_found_ttl_seconds = not_found_ttl_seconds
        self._not_found_max_entries = not_found_max_entries
        self._entries: dict[str, _CacheEntry] = {}
        # One TTL for every miss, so insertion order is also expiry order.
        self._misses: dict[str, _Miss] = {}

    async def get_or_render(self, key: str, render: Callable[[], Awaitable[str]]) -> str:
        """Return the cached value for *key*, refreshing it if expired.

        On a refresh failure, falls back to the previous value if one exists
        (last-known-good — see module docstring) and re-raises only when
        there is nothing to fall back to. A `NotFoundError` is an answer, not a
        failure: it drops the entry, propagates and is raised again without
        rendering until it expires or the cache is invalidated.
        """
        now = time.monotonic()
        miss = self._misses.get(key)
        if miss is not None and now < miss.expires_at:
            # A new exception each time: re-raising one instance would grow its traceback.
            raise NotFoundError(miss.message, code=miss.code)
        entry = self._entries.get(key)
        if entry is not None and (now - entry.rendered_at) < self._ttl_seconds:
            return entry.value
        try:
            value = await render()
        except NotFoundError as exc:
            # A page that was unpublished or removed must 404, not linger as a stale render.
            self._entries.pop(key, None)
            self._remember_miss(key, exc)
            raise
        except Exception:
            if entry is not None:
                logger.warning("public_render_cache: refresh failed for key=%r, serving stale value.", key)
                return entry.value
            raise
        # Timestamp taken after render() returns, not before — otherwise a
        # render slower than the TTL would store an entry already expired,
        # forcing every subsequent request to re-render too.
        self._misses.pop(key, None)
        self._entries[key] = _CacheEntry(value=value, rendered_at=time.monotonic())
        return value

    def _remember_miss(self, key: str, error: NotFoundError) -> None:
        self._misses.pop(key, None)  # re-inserted at the end, keeping expiry order
        while len(self._misses) >= self._not_found_max_entries:
            del self._misses[next(iter(self._misses))]
        self._misses[key] = _Miss(
            message=error.message,
            code=error.code,
            expires_at=time.monotonic() + self._not_found_ttl_seconds,
        )

    def invalidate(self) -> None:
        """Force every entry to re-render on its next request, without
        discarding the values themselves — a blanket invalidate, not per-key.

        Remembered misses are discarded outright, so a page that was just
        published answers on its next request.

        Resets each entry's `rendered_at` to force a refresh rather than
        deleting it: dropping the value here would break the last-known-good
        contract (see module docstring) for the specific window right after
        an invalidation — a mutation NOTIFY fires often enough that a
        transient database failure on the very next request would otherwise
        have nothing to fall back to.

        Mirrors the notify-then-pull live-update contract's own "reconnect
        does a blanket invalidate" precedent (#929): simpler than tracking
        which of the handful of keys a given mutation could have affected,
        and the cost of over-invalidating is one extra render per key, not a
        correctness issue.
        """
        self._misses.clear()
        for entry in self._entries.values():
            # Not 0.0: the monotonic clock starts at boot, so that is still fresh in the first minute.
            entry.rendered_at = -math.inf

    def clear(self) -> None:
        """Forget everything, the last-known-good values included."""
        self._misses.clear()
        self._entries.clear()


#: Module-level singleton; each worker process holds its own copy — see the
#: module docstring for why that's fine for a pure cache (unlike #932's rate
#: limiter or live bus, no cross-worker state has to be correct here).
public_render_cache = RenderCache()


async def notify_render_cache_invalidate(db: AsyncSession) -> None:
    """Queue a render-cache invalidation, committed atomically with the caller's write.

    Call before ``db.commit()`` on the same session as the mutation, matching
    ``app.services.live.notify.notify_live_event``'s contract — Postgres holds a
    NOTIFY sent inside a transaction until it commits, and drops it if the
    transaction rolls back.
    """
    await db.execute(_NOTIFY_SQL, {"channel": RENDER_CACHE_INVALIDATE_CHANNEL})
