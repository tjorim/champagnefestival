"""Application settings loaded from environment variables / .env file."""

import logging
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlsplit

from limits import parse as parse_rate_limit_string
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.request_limits import trusted_proxy_address

logger = logging.getLogger(__name__)

GUEST_ACCESS_TOKEN_TTL_MAX_MINUTES = 60


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Environment ---
    environment: str = "development"
    """Deployment environment. Must be 'development' or 'production'."""

    # --- OIDC ---
    oidc_issuer_url: str = ""
    """OIDC provider base URL. Required in production. Example: https://auth.example.com/application/o/champagnefestival"""

    oidc_audience: str = ""
    """Expected audience claim in the JWT; guards the REST API only. Optional, but required when
    MCP_RESOURCE_URL is set (validate_mcp_requires_api_audience)."""

    mcp_interactive_client_ids: str = "champagnefestival,champagnefestival-android"
    """Comma-separated OIDC client IDs allowed to manage MCP credentials."""

    oidc_jwks_uri: str = ""
    """JWKS endpoint override. Discovered from OIDC metadata when empty."""

    oidc_algorithms: str = "RS256"
    """Comma-separated list of accepted JWT signing algorithms."""

    dev_auth_bypass_token: str = ""
    """Local-dev-only shortcut that skips real OIDC/JWKS verification entirely
    — no Keycloak/IdP container needed. When set, a request bearing this exact
    string as its Bearer token is treated as a fixed dev user (see
    oidc_config._DEV_BYPASS_CLAIMS). Empty by default; validate_production_oidc()
    refuses to start if this is ever set outside environment == "development"."""

    # --- Database ---
    database_url: str = "postgresql+asyncpg://localhost/champagne"
    """SQLAlchemy async database URL.
    Defaults to a local PostgreSQL database named 'champagne'.
    Set via DATABASE_URL environment variable, e.g.:
      postgresql+asyncpg://user:password@host:5432/champagne
    Takes precedence over DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD_FILE below —
    intended as a local-dev override so a plaintext URL never has to be used in production.
    """

    database_pool_size: int = 5
    """Number of persistent connections in the pool."""

    database_pool_max_overflow: int = 10
    """Extra connections allowed beyond pool size."""

    db_host: str = ""
    """Database host. Combined with DB_PORT/DB_NAME/DB_USER/DB_PASSWORD_FILE to build
    DATABASE_URL without ever putting the password in a plaintext .env file. Ignored
    when DATABASE_URL is set directly."""

    db_port: int = 5432
    """Database port, used only when building DATABASE_URL from DB_* parts."""

    db_name: str = ""
    """Database name, used only when building DATABASE_URL from DB_* parts."""

    db_user: str = ""
    """Database user, used only when building DATABASE_URL from DB_* parts."""

    db_password_file: str = ""
    """Path to a file containing the database password (e.g. a Docker secret).
    Combined with DB_HOST/DB_PORT/DB_NAME/DB_USER to build DATABASE_URL. Ignored
    when DATABASE_URL is set directly."""

    # --- CORS ---
    cors_origins: str = ""
    """Allowed CORS origins as a comma-separated string.
    Must be set in production via the CORS_ORIGINS environment variable, e.g.:
      CORS_ORIGINS=https://champagnefestival.be
    An empty string means no browser origins are allowed (safe default).
    For local development add http://localhost:5173 to your .env file.
    Wildcard '*' is only permitted outside production.
    """

    # --- Metrics ---
    metrics_hmac_secret: str = ""
    """Shared secret used to compute the HMAC in the ``X-Metrics-Token`` header
    (format ``<unix-timestamp>:<hex-hmac-sha256>``) required to access ``GET
    /api/metrics``. Tokens older than 60 seconds are rejected, limiting the
    value of a leaked token. Leave empty to disable the metrics endpoint entirely."""

    # --- Error tracking ---
    sentry_dsn: str = ""
    """Sentry DSN for backend error tracking. Leave empty to disable Sentry.
    Example: https://<key>@<org>.ingest.sentry.io/<project>
    """

    sentry_traces_sample_rate: float = 0.0
    """Fraction (0.0-1.0) of transactions sampled for Sentry performance monitoring.
    0.0 (default) disables performance tracing entirely; error tracking is unaffected."""

    # --- Rate limiting ---
    rate_limit_enabled: bool = True
    """Whether the general rate limiter applies to eligible /api routes.
    Token-gated check-in routes are exempt because their purpose-specific
    per-registration and shared-IP limits in app/core/ratelimit.py always apply."""

    rate_limit_default: str = "60/minute"
    """Default rate limit applied per client IP and route, e.g. "60/minute".
    See https://limits.readthedocs.io/en/stable/quickstart.html#rate-limit-string-notation
    for the accepted syntax."""

    rate_limit_trusted_proxy_ip: str = ""
    """Private, non-loopback IP address of the one reverse proxy whose ``X-Real-IP``
    header names the client, for the general and the purpose-specific limits, and whose
    ``X-Forwarded-Proto`` header sets the request scheme. Empty (the default) keys
    every request on its socket peer and keeps the connection's scheme. Behind a proxy
    it must be set, or all visitors share the proxy's bucket and redirects use ``http``.
    The server must run without Uvicorn's proxy header handling (``--no-proxy-headers``)
    so the peer is the proxy itself."""

    # --- Host header validation ---
    trusted_hosts: str = ""
    """Comma-separated list of allowed Host header values (Starlette's
    TrustedHostMiddleware). Supports a leading wildcard for subdomains, e.g.
    "*.champagnefestival.be". Required in production. Leave empty in development
    to disable Host header validation entirely."""

    # --- MCP server ---
    mcp_resource_url: str = ""
    """Canonical public URL of the MCP endpoint, trailing slash required (e.g.
    https://champagnefestival.tjor.im/mcp/). When set, mounts the FastMCP server at /mcp and
    enables Keycloak auth enforcement. It is advertised as the OAuth protected-resource
    identifier and is the only audience MCP OAuth tokens may carry; OIDC_AUDIENCE keeps
    guarding the REST API."""
    # Retired MCP_BASE_URL, read from every settings source (environment and .env) only so
    # startup can refuse a config that still uses it. Nothing else reads it.
    retired_mcp_base_url: str = Field(default="", validation_alias="MCP_BASE_URL", exclude=True, repr=False)

    # --- Anti-spam ---
    min_form_seconds: int = 3
    """Minimum seconds between form load and submission (bot protection)."""

    guest_access_token_ttl_minutes: int = 30
    """How long a visitor reservation access link remains valid."""

    translation_service_url: str = ""
    """Self-hosted LibreTranslate base URL; empty disables description drafts."""
    translation_languages: str = "nl,en"
    """Comma-separated loaded site languages; French requires infra approval."""
    translation_api_key_file: str = ""
    """Backend-only credential file; configured files must be readable and valid."""

    organization_review_recipient: str = ""
    organization_logo_public_root: str = "./uploads/public/organizations"
    organization_logo_pending_root: str = "./uploads/pending/organizations"
    edition_artwork_public_root: str = "./uploads/public/editions"
    """Public root of edition flyers, heroes and sharing images (#1224); admin uploads go live immediately."""
    news_image_public_root: str = "./uploads/public/news"
    """Public root of the images of press mentions (#1805); a sibling of the logo and artwork roots, lock 1805."""
    press_kit_root: str = "./uploads/private/press-kit"
    """Private root of the press kit downloads (#1806, lock 1806). Never served as a directory: the API serves a file
    only while its item is published (``docs/press-kit.md``)."""
    photo_album_root: str = "./uploads/private/photo-albums"
    """Private root of the resized photos of the photo albums (#1807, lock 1807). Never served as a directory: the API
    serves a photo only while its album is published (``docs/photo-albums.md``)."""
    photo_album_edition_budget_bytes: int = 1024 * 1024 * 1024
    """What the stored renditions of one edition's albums may add up to; an upload over it is refused (default 1 GiB)."""
    photo_album_max_photo_bytes: int = 20 * 1024 * 1024
    """The largest upload accepted per photo, before it is resized (default 20 MiB)."""
    """Optional shared mailbox for pending organization proposals; no fallback."""

    # --- Member mailings (#1407): no production adapter selected yet ---
    member_mail_provider: Literal["disabled"] = "disabled"
    """Separate from transactional SMTP. Unsupported providers fail configuration
    validation; enabling delivery requires an explicitly implemented adapter."""
    member_mail_from: str = ""
    """Bulk sender address, deliberately separate from ``smtp_from`` (transactional). Member mail is
    unavailable while empty."""
    member_mail_signing_key: str = ""
    """Secret signing the category unsubscribe links. Rotating it invalidates every link already
    mailed. Member mail is unavailable while empty; at least 32 characters when set."""
    member_mail_max_per_minute: int = Field(default=60, ge=1, le=6000)
    """Recipients submitted per minute: dispatch staggers the per-recipient jobs accordingly."""

    # --- SMTP delivery ---
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    """SMTP credentials used to send guest reservation-access links.
    E-mail delivery is disabled when smtp_host or smtp_from is empty; SMTP
    authentication is optional. Reservation confirmation e-mails are a
    separate, currently unimplemented product flow.
    """

    contact_recipient: str = ""
    """Organizer mailbox notified about contact submissions. Defaults to SMTP_FROM."""

    frontend_url: str = "http://localhost:5173"
    """Public frontend origin used for absolute links in transactional email."""

    outbox_poll_seconds: float = 2.0
    outbox_lease_seconds: int = 300
    outbox_retention_days: int = 90

    # --- Web Push (#941) ---
    vapid_public_key: str = ""
    """Base64url-encoded VAPID public key. Safe to expose to clients
    (served by GET /api/push/vapid-public-key) — this is the *public* half."""
    vapid_private_key: str = ""
    """VAPID private key: a raw, base64url-encoded 32-byte string (not PEM —
    py_vapid.Vapid.from_string only accepts a PEM *file path*, not PEM text,
    for this setting). Deployment-managed secret, never exposed to any
    client. Generate a pair with:
    uv run python scripts/generate_vapid_keys.py"""
    vapid_subject: str = ""
    """Contact URI required by the Web Push protocol's VAPID claims — a
    mailto: address or an https:// URL push services may contact if a
    sender's traffic needs throttling. Web Push is disabled when
    vapid_private_key, vapid_public_key, or vapid_subject is empty."""
    push_subscription_expiry_days: int = 180
    """Auto-retire a subscription after this many days with no successful
    delivery, on top of explicit unsubscribe and 404/410 retirement —
    covers accounts that go stale without the push service ever reporting
    it (e.g. browser data cleared). See docs/decisions/941-web-push-foundation.md."""

    # --- Public page rendering (#992) ---
    public_url: str = "https://champagnefestival.tjor.im"
    """The deployed site's canonical origin, no trailing slash — shares its
    source of truth with `frontend/.env.production`'s `VITE_PUBLIC_URL`
    (frontend/src/config/site.ts's own comment explains why that one exists);
    duplicated here because this process cannot read a Vite env file. Used
    for og:url/twitter:url/canonical rewriting and JSON-LD absolute URLs."""
    frontend_dist_path: str = "../frontend/dist"
    """Directory containing the built frontend (`index.html` plus its hashed
    assets) that `GET /` and `GET /privacy` inject server-rendered content
    into. In production this is a read-only bind mount of the same directory
    Caddy serves the rest of the SPA from — see
    docs/decisions/992-live-public-render.md's infra companion requirement.
    The default assumes a sibling checkout, matching this repo's layout for
    local `uv run uvicorn`. A missing or unbuilt directory makes both routes
    404 rather than crash, so backend tests and development work without a
    prior `pnpm build`."""

    # --- TODO: reCAPTCHA (planned, not yet implemented) ---
    recaptcha_secret: str = ""
    """Google reCAPTCHA v2/v3 secret key.
    Leaving this empty skips reCAPTCHA validation (currently always skipped).
    """

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------

    # Private media adapter is explicitly opt-in; no browser receives these values.
    media_worker_url: str = ""
    media_worker_token_file: str = "/run/secrets/media_champagnefestival_token"
    signage_video_storage: str = "./private/signage-video"

    @field_validator("media_worker_url")
    @classmethod
    def validate_media_worker_url(cls, value: str) -> str:
        from urllib.parse import urlsplit

        if value:
            parsed = urlsplit(value)
            # Accessing port also validates numeric range and malformed authorities.
            _ = parsed.port
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or parsed.path not in {"", "/"}
            ):
                raise ValueError("MEDIA_WORKER_URL must be an HTTP(S) origin without credentials or a path.")
        return value.rstrip("/")

    @field_validator("translation_languages")
    @classmethod
    def validate_translation_languages(cls, value: str) -> str:
        languages = list(dict.fromkeys(part.strip() for part in value.split(",")))
        if len(languages) < 2 or any(language not in {"nl", "fr", "en"} for language in languages):
            raise ValueError("TRANSLATION_LANGUAGES requires at least two of nl, fr, en.")
        return ",".join(languages)

    @field_validator("translation_service_url")
    @classmethod
    def validate_translation_service_url(cls, value: str) -> str:
        if value and not value.startswith(("http://", "https://")):
            raise ValueError("TRANSLATION_SERVICE_URL must be an HTTP(S) base URL.")
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Validate database_url uses an async driver: asyncpg, or aiosqlite for local development."""
        if not v or not v.strip():
            raise ValueError("DATABASE_URL cannot be empty")
        if not v.startswith(("postgresql+asyncpg://", "sqlite+aiosqlite://")):
            raise ValueError("DATABASE_URL must use the asyncpg driver: postgresql+asyncpg://...")
        return v

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        v = v.lower()
        if v not in ("development", "production"):
            raise ValueError(f"ENVIRONMENT must be 'development' or 'production', got: {v}")
        return v

    @field_validator("mcp_resource_url")
    @classmethod
    def validate_mcp_resource_url(cls, v: str) -> str:
        """Require the canonical public MCP URL, so the audience can be compared byte for byte."""
        if not v:
            return v
        parts = urlsplit(v)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.path != "/mcp/"
            or parts.query
            or parts.fragment
            or parts.username is not None
            or parts.password is not None
            or v != parts.geturl()
        ):
            raise ValueError("MCP_RESOURCE_URL must be a canonical HTTP(S) URL ending in /mcp/")
        return v

    @model_validator(mode="after")
    def validate_mcp_base_url_is_retired(self) -> Settings:
        """Fail loudly instead of silently unmounting MCP when only the old variable is set."""
        if self.retired_mcp_base_url and not self.mcp_resource_url:
            raise ValueError(
                "MCP_BASE_URL is no longer read: set MCP_RESOURCE_URL to the canonical https://<host>/mcp/ URL."
            )
        return self

    @model_validator(mode="after")
    def validate_mcp_requires_api_audience(self) -> Settings:
        """Keep MCP and REST tokens apart: an empty OIDC_AUDIENCE skips the REST audience check."""
        if self.mcp_resource_url and not self.oidc_audience:
            raise ValueError(
                "OIDC_AUDIENCE must be set when MCP_RESOURCE_URL is: without it the REST API accepts MCP tokens."
            )
        return self

    @field_validator("sentry_traces_sample_rate")
    @classmethod
    def validate_sentry_traces_sample_rate(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("SENTRY_TRACES_SAMPLE_RATE must be between 0.0 and 1.0.")
        return v

    @field_validator("rate_limit_default")
    @classmethod
    def validate_rate_limit_default(cls, v: str) -> str:
        try:
            parse_rate_limit_string(v)
        except ValueError as exc:
            raise ValueError(f"RATE_LIMIT_DEFAULT is not a valid rate limit string: {v!r} ({exc})") from exc
        return v

    @field_validator("rate_limit_trusted_proxy_ip")
    @classmethod
    def validate_rate_limit_trusted_proxy_ip(cls, v: str) -> str:
        try:
            return trusted_proxy_address(v)
        except ValueError as exc:
            raise ValueError(
                f"RATE_LIMIT_TRUSTED_PROXY_IP must be empty or a private, non-loopback IP address: {exc}"
            ) from exc

    @field_validator("guest_access_token_ttl_minutes")
    @classmethod
    def validate_guest_access_token_ttl_minutes(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("GUEST_ACCESS_TOKEN_TTL_MINUTES must be greater than 0.")
        if v > GUEST_ACCESS_TOKEN_TTL_MAX_MINUTES:
            raise ValueError(
                f"GUEST_ACCESS_TOKEN_TTL_MINUTES must be less than or equal to {GUEST_ACCESS_TOKEN_TTL_MAX_MINUTES}."
            )
        return v

    @field_validator("outbox_poll_seconds")
    @classmethod
    def validate_outbox_poll_seconds(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("OUTBOX_POLL_SECONDS must be greater than 0.")
        return value

    @field_validator("outbox_retention_days")
    @classmethod
    def validate_positive_outbox_integer(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("OUTBOX_RETENTION_DAYS must be greater than 0.")
        return value

    @field_validator("outbox_lease_seconds")
    @classmethod
    def validate_outbox_lease_seconds(cls, value: int) -> int:
        if value < 30:
            raise ValueError("OUTBOX_LEASE_SECONDS must be at least 30 seconds.")
        return value

    @field_validator("push_subscription_expiry_days")
    @classmethod
    def validate_push_subscription_expiry_days(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("PUSH_SUBSCRIPTION_EXPIRY_DAYS must be greater than 0.")
        return value

    @model_validator(mode="before")
    @classmethod
    def build_database_url_from_parts(cls, data: Any) -> Any:
        """Build DATABASE_URL from DB_HOST/DB_PORT/DB_NAME/DB_USER + DB_PASSWORD_FILE.

        Keeps the database password out of a plaintext .env file in production —
        DB_PASSWORD_FILE points at a mounted secret (e.g. a Docker secret) instead.
        Only runs when DATABASE_URL isn't set directly, which always wins as a
        local-dev override.
        """
        if not isinstance(data, dict) or data.get("database_url"):
            return data

        db_host = data.get("db_host")
        db_name = data.get("db_name")
        db_user = data.get("db_user")
        password_file = data.get("db_password_file")
        if not (db_host and db_name and db_user and password_file):
            return data

        try:
            password = Path(password_file).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ValueError(f"DB_PASSWORD_FILE could not be read: {password_file!r} ({exc})") from exc

        db_port = data.get("db_port") or 5432
        data["database_url"] = (
            f"postgresql+asyncpg://{quote(str(db_user), safe='')}:{quote(password, safe='')}"
            f"@{db_host}:{db_port}/{db_name}"
        )
        return data

    @model_validator(mode="after")
    def validate_production_oidc(self) -> Settings:
        """Refuse to start in production without OIDC issuer URL and trusted hosts."""
        if self.environment == "production":
            if not self.oidc_issuer_url:
                raise ValueError("OIDC_ISSUER_URL must be set in production.")
            if not self.trusted_hosts.strip():
                raise ValueError("TRUSTED_HOSTS must be set in production.")
            if not self.frontend_url.startswith("https://"):
                raise ValueError("FRONTEND_URL must use HTTPS in production.")
        return self

    @model_validator(mode="after")
    def validate_production_no_dev_bypass(self) -> Settings:
        """Refuse to start with DEV_AUTH_BYPASS_TOKEN set outside development.

        Makes it structurally impossible for the auth bypass to be both
        configured and reachable in production at the same time.
        """
        if self.dev_auth_bypass_token and self.environment != "development":
            raise ValueError("DEV_AUTH_BYPASS_TOKEN must not be set outside environment=development.")
        return self

    @model_validator(mode="after")
    def validate_member_mail_signing_key(self) -> Settings:
        if self.member_mail_signing_key and len(self.member_mail_signing_key) < 32:
            raise ValueError("MEMBER_MAIL_SIGNING_KEY must be at least 32 characters.")
        return self

    @model_validator(mode="after")
    def validate_sqlite_only_in_development(self) -> Settings:
        """SQLite is for local development and tests; production runs on PostgreSQL."""
        if self.database_url.startswith("sqlite") and self.environment != "development":
            raise ValueError("A sqlite+aiosqlite DATABASE_URL is only allowed with environment=development.")
        return self

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def get_cors_origins_list(self) -> list[str]:
        """Parse CORS_ORIGINS into a list of allowed origins.

        Wildcard '*' is blocked in production (returns empty list with a warning).
        Empty string returns empty list — no cross-origin access.
        """
        cors_env = self.cors_origins.strip()

        if not cors_env:
            return []

        if cors_env == "*":
            if self.environment == "production":
                logger.warning(
                    "CORS_ORIGINS='*' is not allowed in production. "
                    "No origins will be allowed. Set CORS_ORIGINS to explicit origins."
                )
                return []
            logger.info("CORS: allowing all origins (*) in development mode")
            return ["*"]

        return [origin.strip() for origin in cors_env.split(",") if origin.strip()]

    def get_trusted_hosts_list(self) -> list[str]:
        """Parse TRUSTED_HOSTS into a list of allowed Host header values.

        Empty string returns an empty list — Host header validation is disabled.
        """
        return [host.strip() for host in self.trusted_hosts.split(",") if host.strip()]

    @staticmethod
    def _mask_db_credentials(url: str) -> str:
        """Return url with the password hidden."""
        try:
            from sqlalchemy.engine.url import make_url

            return make_url(url).render_as_string(hide_password=True)
        except Exception:
            return "<unparseable>"

    def log_configuration(self) -> None:
        """Log all configuration at startup, masking sensitive values."""
        logger.info("=" * 60)
        logger.info("Champagnefestival Backend Configuration")
        logger.info("=" * 60)
        logger.info(f"Environment:   {self.environment}")
        logger.info(f"Database URL:  {self._mask_db_credentials(self.database_url)}")

        cors_origins = self.get_cors_origins_list()
        if not cors_origins:
            logger.warning("No CORS origins configured — all cross-origin requests will be blocked!")
        else:
            logger.info(f"CORS Origins:  {', '.join(cors_origins)}")

        logger.info(
            f"OIDC:          {'configured' if self.oidc_issuer_url else 'NOT CONFIGURED — admin endpoints will return 401'}"
        )

        trusted_hosts = self.get_trusted_hosts_list()
        if not trusted_hosts:
            logger.warning("No TRUSTED_HOSTS configured — Host header validation is disabled!")
        else:
            # Logs a count only, not the configured values themselves.
            logger.info(f"Trusted Hosts: {len(trusted_hosts)} allowed host pattern(s) configured")

        logger.info(
            f"Rate limiting: {'enabled' if self.rate_limit_enabled else 'disabled'} ({self.rate_limit_default})"
        )
        # Whether a proxy is trusted, not its address.
        logger.info(
            f"Trusted proxy: {'configured' if self.rate_limit_trusted_proxy_ip else 'none (forwarded headers are ignored)'}"
        )
        logger.info(
            f"Sentry:        {'configured' if self.sentry_dsn else 'not configured'}"
            + (f" (traces_sample_rate={self.sentry_traces_sample_rate})" if self.sentry_dsn else "")
        )
        logger.info("=" * 60)


settings = Settings()
