import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core import errorlog, logs, monitoring
from app.core.activity import ActivityMiddleware
from app.core.config import check_settings, settings
from app.core.db import SessionLocal, engine
from app.core.errors import ApiError, install_error_handlers
from app.core.leader import become_leader, resign, startup_lock
from app.core.middleware import GuardMiddleware
from app.core.respcache import ResponseCacheMiddleware
from app.core.timing import TimingMiddleware
from app.routers import (
    accounts,
    admin,
    admin_crm,
    admin_ops,
    assets,
    assistant,
    auth,
    categories,
    challenge,
    client_errors,
    debts,
    email_auth,
    explain,
    features,
    finance,
    goals,
    hidden,
    imports,
    income,
    macro,
    mcp,
    mcp_oauth,
    merchant_defaults,
    money_plan,
    notifications,
    nudge_feed,
    oauth,
    obligations,
    operations,
    passkeys,
    path,
    planned,
    prices,
    reports,
    research,
    rules,
    savings_masks,
    shared,
    smart,
    stories,
    subcategories,
    support,
    telegram,
    telegram_app,
    transfers,
)
from app.routers import (
    savings_start as savings_start_router,
)
from app.services import (
    key_rate,
    labor_stats,
    mail,
    nbk,
    price_stats,
    problems,
    push,
    telegram_api,
    telegram_push,
)
from app.startup import prepare_database

API_PREFIX = "/api/v1"
log = logging.getLogger(__name__)


def _refresh_rates() -> None:
    with SessionLocal() as db:
        rate = nbk.refresh(db)
    logs.event("job_rates", job="nbk_rates", ok=True)
    log.info("USD/KZT from nationalbank.kz: %s", rate)
    _refresh_key_rate()


def _refresh_key_rate() -> None:
    """The base rate changes a few times a year: the page is read once a day, a failure keeps the stored decisions."""
    try:
        with SessionLocal() as db:
            if key_rate.sysvars.get(db, "rate.checked") == date.today().isoformat():
                return
            d = key_rate.refresh(db)
        logs.event("job_rates", job="key_rate", ok=True)
        log.info("base rate from nationalbank.kz: %s from %s", d.rate, d.on)
    except Exception:  # noqa: BLE001 (a page change must not stop the dollar rate; the stored decisions stay)
        key_rate.last_run.update(at=datetime.now(timezone.utc), ok=False)
        logs.event("job_rates", job="key_rate", ok=False)
        log.exception("base rate refresh from nationalbank.kz failed")


async def _rates_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_refresh_rates)
        except Exception:  # network or feed format: keep the previous values and try again next time
            log.exception("USD/KZT refresh from nationalbank.kz failed")
        await asyncio.sleep(settings.nbk_rates_interval)


STAT_RETRY = 3600  # seconds: a failed run of the stat.gov.kz loaders is tried again in an hour, not tomorrow
STAT_ALERT_AFTER = 3  # runs in a row; before that a silent site is a warning, not an error that reaches Sentry
_stat_failures = 0


def _stat_level() -> int:
    return logging.ERROR if _stat_failures + 1 >= STAT_ALERT_AFTER else logging.WARNING


def _refresh_labor() -> bool:
    try:
        with SessionLocal() as db:
            labor_stats.load(db)
        logs.event("job_prices", job="labor", ok=True)
        return True
    except Exception:  # noqa: BLE001 (a page change keeps the previous numbers)
        logs.event("job_prices", job="labor", ok=False)
        log.log(_stat_level(), "labour stats refresh from stat.gov.kz failed", exc_info=True)
        return False


def _refresh_prices() -> bool:
    """True when the labour numbers and all price datasets were read."""
    ok = _refresh_labor()
    with SessionLocal() as db:
        for name, (done, message) in price_stats.refresh(db).items():
            log.log(logging.INFO if done else _stat_level(), "prices from stat.gov.kz, %s: %s", name, message)
            logs.event("job_prices", job=f"prices:{name}", ok=bool(done))
            ok = ok and bool(done)
    return ok


async def _prices_loop() -> None:
    global _stat_failures
    while True:
        ok = False
        try:
            ok = await asyncio.to_thread(_refresh_prices)
        except Exception:  # keep the previous values and try again next time
            log.exception("price refresh from stat.gov.kz failed")
        _stat_failures = 0 if ok else _stat_failures + 1
        await asyncio.sleep(settings.price_stats_interval if ok else min(STAT_RETRY, settings.price_stats_interval))


def _remind() -> None:
    with SessionLocal() as db:
        push.remind(db)
    logs.event("job_reminders", job="push_reminders", ok=True)


async def _reminders_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_remind)
        except Exception:
            log.exception("push reminders failed")
        await asyncio.sleep(3600)


def _send_mail() -> None:
    with SessionLocal() as db:
        mail.process(db)


async def _mail_loop() -> None:
    ticks = 0
    while True:
        try:
            await asyncio.to_thread(_send_mail)
            ticks += 1
            if ticks % 4320 == 0:  # about once a day
                with SessionLocal() as db:
                    mail.prune(db)
                    errorlog.prune(db, errorlog.keep_days())
                    problems.prune(db)
        except Exception:
            log.exception("sending mail failed")
        await asyncio.sleep(20)


async def _telegram_loop() -> None:
    while True:
        try:
            await telegram_push.run_once()
        except Exception:
            log.exception("telegram digest failed")
        await asyncio.sleep(600)


def start_jobs() -> list[asyncio.Task]:
    """Starts the periodic jobs that are configured; the caller must hold the leader lock (core/leader.py)."""
    return [asyncio.create_task(loop()) for enabled, loop in
            ((settings.nbk_rates, _rates_loop), (settings.price_stats, _prices_loop),
             (bool(settings.vapid_private_key), _reminders_loop), (mail.configured(), _mail_loop),
             (telegram_api.configured(), _telegram_loop)) if enabled]


@asynccontextmanager
async def lifespan(_: FastAPI):
    logs.configure(settings.production)
    check_settings()
    monitoring.init()
    with startup_lock():
        prepare_database()
    leader = settings.jobs_in_web and become_leader()  # periodic jobs run in one worker only
    log.info("started: production=%s leader=%s jobs_in_web=%s", settings.production, leader, settings.jobs_in_web)
    tasks = start_jobs() if leader else []
    yield
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    resign()


app = FastAPI(title="Financial Resilience API", version="0.1.0", lifespan=lifespan,
              docs_url="/docs" if settings.enable_docs else None, redoc_url="/redoc" if settings.enable_docs else None,
              openapi_url="/openapi.json" if settings.enable_docs else None)
app.add_middleware(ResponseCacheMiddleware)  # innermost: an answer from memory never skips the guards above
app.add_middleware(ActivityMiddleware)
app.add_middleware(GuardMiddleware)
app.add_middleware(TimingMiddleware)  # outside the guard: its time includes the whole stack
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,  # outermost: every answer carries its headers
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_credentials=True,  # the sign-in cookie
                   allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
                   expose_headers=["Retry-After", "X-Request-Id"])  # else the browser hides how long to wait
install_error_handlers(app)
for r in (macro.rates_router, auth.router, accounts.router, categories.router, operations.router, imports.router, finance.router, macro.router, prices.router, obligations.router, debts.router, savings_masks.router, income.router, goals.router, planned.router, transfers.router, rules.router, smart.router, notifications.router, nudge_feed.router, money_plan.router, path.router, subcategories.router, explain.router, admin.router, admin_crm.router, admin_ops.router, support.router, shared.router, assets.router, hidden.router, client_errors.router, challenge.router, assistant.router, mcp.router, mcp.own, mcp_oauth.router, mcp_oauth.own, savings_start_router.router, reports.router, research.router, stories.router, features.router, merchant_defaults.router, telegram.router, telegram_app.router, passkeys.router, email_auth.router, oauth.router):
    app.include_router(r, prefix=API_PREFIX)
app.include_router(mcp_oauth.well_known)  # at the site's root, where the standard looks for them


@app.get("/healthz", tags=["ops"])
def healthz():
    """For the outside monitor: answers 503 when the database does not, not only when the process is down."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        log.exception("healthz: the database does not answer")
        raise ApiError(503, "База данных не отвечает") from None
    return {"status": "ok"}
