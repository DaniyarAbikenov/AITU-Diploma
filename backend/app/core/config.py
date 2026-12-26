import os
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo


class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
    production: bool = os.getenv("APP_ENV", "") == "production"
    jwt_secret: str = os.getenv("JWT_SECRET", "")  # no default: the app does not start without it
    enable_docs: bool = os.getenv("ENABLE_DOCS", "0") == "1" and not production
    require_consent: bool = os.getenv("REQUIRE_CONSENT", "1") == "1"  # sign-up needs the consent to data processing
    rate_limit: bool = os.getenv("RATE_LIMIT", "1") == "1"
    trusted_proxy: bool = os.getenv("TRUSTED_PROXY", "0") == "1"
    # a sign-in lasts this long and is extended while the person keeps using it (the httpOnly cookie, core/security.py)
    session_days: int = int(os.getenv("SESSION_DAYS", "30"))
    cors_origins: list[str] = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173,http://localhost:8080").split(",")
        if o.strip()
    ]
    seed_demo: bool = os.getenv("SEED_DEMO", "0") == "1" and os.getenv("APP_ENV", "") != "production"
    db_pool_size: int = max(1, int(os.getenv("DB_POOL_SIZE", "10")))
    db_max_overflow: int = max(0, int(os.getenv("DB_MAX_OVERFLOW", "20")))
    # 1: the periodic jobs (rates, prices, reminders, mail, Telegram) run inside the web worker that is the leader;
    # 0: only `python -m app.worker` runs them, so web instances can be added and stopped freely
    jobs_in_web: bool = os.getenv("JOBS_IN_WEB", "1") == "1"
    mc_paths: int = int(os.getenv("MC_PATHS", "2000"))
    # official USD/KZT from nationalbank.kz: loaded at startup and then every NBK_RATES_INTERVAL seconds
    nbk_rates: bool = os.getenv("NBK_RATES", "1") == "1"
    nbk_rates_interval: int = int(os.getenv("NBK_RATES_INTERVAL", "3600"))
    # prices and inflation from stat.gov.kz: checked at startup and then every PRICE_STATS_INTERVAL seconds
    # web push reminders (services/push.py): off while there is no key
    vapid_private_key: str = os.getenv("VAPID_PRIVATE_KEY", "")
    vapid_subject: str = os.getenv("VAPID_SUBJECT", "mailto:admin@example.com")
    # the local model of the assistant (services/assistant.py); empty: template answers only
    ollama_url: str = os.getenv("OLLAMA_URL", "")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen3:4b")
    # the provider of that model (services/llm): "ollama" (local, default when OLLAMA_URL is set), "anthropic" or
    # "openai_compat" (the text then leaves the server). The key is only here, never in the database or a log.
    llm_provider: str = os.getenv("LLM_PROVIDER", "")
    llm_model: str = os.getenv("LLM_MODEL", "")  # empty: the provider's default
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")
    llm_max_tokens: int = int(os.getenv("LLM_MAX_TOKENS", "300"))
    llm_timeout: int = int(os.getenv("LLM_TIMEOUT", "20"))
    price_stats: bool = os.getenv("PRICE_STATS", "1") == "1"
    price_stats_interval: int = int(os.getenv("PRICE_STATS_INTERVAL", "86400"))
    # a statement is parsed in a separate process; a free 0.1 CPU instance needs far more than a laptop does
    parse_timeout: int = int(os.getenv("PARSE_TIMEOUT", "80"))  # seconds; keep below the host's request limit (100 s)
    parse_memory_mb: int = int(os.getenv("PARSE_MEMORY_MB", "1024"))  # address-space cap of that process (Linux)
    # outgoing e-mail (services/mail.py): nothing is sent until the host, the sender and the switch `mail.enabled` in /admin
    # are all set. The password lives only here, never in the database or in a log.
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "")  # the address of the sender
    smtp_from_name: str = os.getenv("SMTP_FROM_NAME", "Financial Life Navigator")
    smtp_security: str = os.getenv("SMTP_SECURITY", "starttls")  # starttls | ssl | none
    smtp_timeout: int = int(os.getenv("SMTP_TIMEOUT", "15"))
    app_url: str = os.getenv("APP_URL", "").rstrip("/")  # the public address, for links in letters
    # the Telegram bot (services/telegram_bot.py): off until the token, the bot's name and the webhook secret are all set.
    # The token lives only here: never in the database, a log or a message to a person.
    telegram_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_bot_username: str = os.getenv("TELEGRAM_BOT_USERNAME", "").lstrip("@")
    telegram_webhook_secret: str = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")  # Telegram repeats it in a header of every update
    # the Telegram Mini App (routers/telegram_app.py): off by default; needs the bot above. A signed `initData` is the sign-in.
    telegram_miniapp_enabled: bool = os.getenv("TELEGRAM_MINIAPP_ENABLED", "0").lower() in ("1", "true", "yes")
    # sign-in with a passkey (routers/passkeys.py): off by default. The site's own address(es) are the allowed origins; the
    # relying-party id is their host unless PASSKEY_RP_ID says otherwise (a passkey is bound to it, change it and every key is lost).
    passkeys_enabled: bool = os.getenv("PASSKEYS_ENABLED", "0").lower() in ("1", "true", "yes")
    passkey_rp_id: str = os.getenv("PASSKEY_RP_ID", "")
    passkey_origins: list[str] = [o.strip().rstrip("/") for o in os.getenv("PASSKEY_ORIGINS", "").split(",") if o.strip()]
    # sign-in with Google (routers/oauth.py, services/oauth.py): on when both are set and APP_URL is known; the redirect address
    # to register at Google is APP_URL/api/v1/auth/oauth/google/callback
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
    google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
    model_version: str = "fc-2.0-oneoff-cal-1"


settings = Settings()

# values that were ever published in the repository are never accepted
COMPROMISED = ("dev-only-change-me", "local-demo", "replace-with", "change-me", "secret", "demo")


def check_settings() -> None:
    """Refuse to start with a missing, short or published secret, and with development switches in production."""
    s = settings.jwt_secret
    if len(s) < 32 or any(x in s.lower() for x in COMPROMISED):
        raise RuntimeError("JWT_SECRET is missing, shorter than 32 characters or was published: "
                           "set a random value, for example `openssl rand -hex 32` (see SECURITY.md)")
    if settings.telegram_token and (not settings.telegram_bot_username or len(settings.telegram_webhook_secret) < 16
                                    or not re.fullmatch(r"[A-Za-z0-9_-]+", settings.telegram_webhook_secret)):
        raise RuntimeError("TELEGRAM_BOT_TOKEN needs TELEGRAM_BOT_USERNAME and TELEGRAM_WEBHOOK_SECRET "
                           "(16 or more characters: letters, digits, _ and -)")
    if settings.production:
        if settings.seed_demo or os.getenv("APP_AS_OF") or not settings.rate_limit or not settings.require_consent:
            raise RuntimeError("SEED_DEMO, APP_AS_OF, RATE_LIMIT=0 and REQUIRE_CONSENT=0 are not allowed in production")
        if not settings.cors_origins or any(o == "*" or not o.startswith("https://") for o in settings.cors_origins):
            raise RuntimeError("CORS_ORIGINS must list exact https origins in production")
        if settings.database_url.startswith("sqlite"):
            raise RuntimeError("SQLite is not allowed in production: set DATABASE_URL to PostgreSQL")


DEMO_EMAIL = "demo@zapas.kz"
DEV_EMAIL = "navigator-test@example.com"  # app/dev_user.py
CONSENT_VERSION = "2026-12-08-ga"  # version of the consent text shown at sign-up (frontend/src/i18n/legal.ts)
RESERVED_EMAILS = (DEMO_EMAIL, DEV_EMAIL)  # nobody signs up with them in production


def demo_allowed() -> bool:
    """Demo data (the demo account, the dev user, their seeds) exists only outside production."""
    return not settings.production
DEFAULT_TZ = "Asia/Almaty"


def today_in(tz: str | None, now: datetime | None = None) -> date:
    """Calendar date in a time zone; the server clock (UTC in a container) is never used as the user's date."""
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(tz or DEFAULT_TZ)).date()


def pinned_today(user=None) -> date | None:
    """APP_AS_OF pins everyone (tests only). DEMO_AS_OF pins the demo account, whose data ends on that date."""
    if settings.production:  # the pin is for tests and the demo account: in production everyone lives in real time
        return None
    pin = os.getenv("APP_AS_OF") or (os.getenv("DEMO_AS_OF") if user is not None and user.email == DEMO_EMAIL else None)
    return date.fromisoformat(pin) if pin else None


def as_of(user=None) -> date:
    """"Today" for all calculations: in the user's time zone (BR-06)."""
    return pinned_today(user) or today_in(user.timezone if user is not None else None)


def demo_account_off(email: str) -> bool:
    """The demo account needs SEED_DEMO; in production neither it nor the dev user can sign in or be looked at."""
    return (email == DEMO_EMAIL and not settings.seed_demo) or (settings.production and email in RESERVED_EMAILS)
