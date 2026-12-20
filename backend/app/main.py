import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app import models  # noqa: F401  (registers tables)
from app.core import errorlog, logs, monitoring
from app.core.activity import ActivityMiddleware
from app.core.config import check_settings, settings
from app.core.db import Base, SessionLocal, engine
from app.core.errors import ApiError, install_error_handlers
from app.core.leader import become_leader, resign, startup_lock
from app.core.middleware import GuardMiddleware
from app.core.migrate import add_missing_columns, resync_savings_topups
from app.core.respcache import ResponseCacheMiddleware
from app.core.timing import TimingMiddleware
from app.routers import (
    accounts,
    admin,
    admin_ops,
    assets,
    assistant,
    auth,
    categories,
    challenge,
    client_errors,
    debts,
    explain,
    features,
    finance,
    goals,
    hidden,
    imports,
    income,
    macro,
    merchant_defaults,
    money_plan,
    notifications,
    nudge_feed,
    obligations,
    operations,
    path,
    planned,
    rules,
    savings_masks,
    shared,
    smart,
    stories,
    subcategories,
    transfers,
)
from app.routers import (
    savings_start as savings_start_router,
)
from app.scenario_catalog import loader as catalog_loader
from app.seed import ensure_reference_data, seed_all
from app.services import (
    admin_bootstrap,
    gap_radar,
    key_rate,
    labor_stats,
    limit_inputs,
    loans,
    macro_feed,
    mail,
    matching,
    nbk,
    nudges,
    price_stats,
    push,
    savings_start,
    sinking,
    spend_strategy,
)
from app.services import assistant as assistant_svc
from app.services import imports as imports_svc
from app.services import subcategories as subcategories_svc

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


def _refresh_labor() -> None:
    try:
        with SessionLocal() as db:
            labor_stats.load(db)
        logs.event("job_prices", job="labor", ok=True)
    except Exception:  # noqa: BLE001 (a page change keeps the previous numbers)
        logs.event("job_prices", job="labor", ok=False)
        log.exception("labour stats refresh from stat.gov.kz failed")


def _refresh_prices() -> None:
    _refresh_labor()
    with SessionLocal() as db:
        for name, (ok, message) in price_stats.refresh(db).items():
            log.log(logging.INFO if ok else logging.ERROR, "prices from stat.gov.kz, %s: %s", name, message)
            logs.event("job_prices", job=f"prices:{name}", ok=bool(ok))


async def _prices_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_refresh_prices)
        except Exception:  # keep the previous values and try again next time
            log.exception("price refresh from stat.gov.kz failed")
        await asyncio.sleep(settings.price_stats_interval)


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
        except Exception:
            log.exception("sending mail failed")
        await asyncio.sleep(20)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logs.configure(settings.production)
    check_settings()
    monitoring.init()
    with startup_lock():
        _prepare_database()
    leader = become_leader()  # periodic jobs run in one worker only
    log.info("started: production=%s leader=%s", settings.production, leader)
    tasks = [asyncio.create_task(loop()) for enabled, loop in
             ((settings.nbk_rates, _rates_loop), (settings.price_stats, _prices_loop),
              (bool(settings.vapid_private_key), _reminders_loop), (mail.configured(), _mail_loop)) if enabled and leader]
    yield
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    resign()


def _prepare_database() -> None:
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    with SessionLocal() as db:
        imports_svc.backfill_statement_keys(db)
        imports_svc.backfill_deposit_moves(db)
        imports_svc.backfill_deposit_balances(db)
        imports_svc.confirm_imported_accounts(db)
        if settings.seed_demo:
            seed_all(db)
        else:
            ensure_reference_data(db)
        matching.backfill_inherited_categories(db)  # after the reference data: the "taxes" category must exist
        loans.backfill_checkpoints(db)  # debts typed before the day was kept: true from the upgrade on
        admin_bootstrap.bootstrap_from_env(db)
        catalog_loader.load_at_startup(db)
        spend_strategy.ensure_variables(db)  # strategy.* defaults, visible in /admin (SoT-015)
        limit_inputs.ensure_variables(db)  # limit.*, income.grace_days, fx.buffer: the inputs of the daily limit
        macro_feed.ensure_variables(db)  # macro.*: the forecast's use of inflation and the dollar rate
        gap_radar.ensure_variables(db)  # radar.* thresholds of a gap's depth, visible in /admin
        subcategories_svc.ensure_variables(db)  # sub.* weights and thresholds of the breakdown, visible in /admin
        nudges.ensure_variables(db)  # nudge.*, payday.*: thresholds of the proactive savings
        savings_start.ensure_variables(db)  # savings_start.*
        assistant_svc.ensure_variables(db)  # assistant.llm: the admin turns the local model off
        mail.ensure_variables(db)  # mail.enabled = off until the administrator turns it on
        errorlog.ensure_variables(db)  # errors.keep_days
        errorlog.prune(db, errorlog.keep_days())
        sinking.backfill(db)  # sinking funds of yearly mandatory payments typed before funds existed
        resync_savings_topups(db)  # once: top-ups of savings accounts are spending, past months too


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
for r in (macro.rates_router, auth.router, accounts.router, categories.router, operations.router, imports.router, finance.router, macro.router, obligations.router, debts.router, savings_masks.router, income.router, goals.router, planned.router, transfers.router, rules.router, smart.router, notifications.router, nudge_feed.router, money_plan.router, path.router, subcategories.router, explain.router, admin.router, admin_ops.router, shared.router, assets.router, hidden.router, client_errors.router, challenge.router, assistant.router, savings_start_router.router, stories.router, features.router, merchant_defaults.router):
    app.include_router(r, prefix=API_PREFIX)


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
