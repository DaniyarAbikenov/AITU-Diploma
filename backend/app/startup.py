"""What the application does with its database before it answers the first request (called under a lock: one worker)."""
from app import models  # noqa: F401  (registers tables)
from app.core import errorlog
from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.core.migrate import prepare_schema, resync_savings_topups, switch_off_category_votes
from app.scenario_catalog import loader as catalog_loader
from app.seed import ensure_reference_data, seed_all
from app.services import (
    admin_bootstrap,
    gap_radar,
    limit_inputs,
    loans,
    macro_feed,
    mail,
    matching,
    nudges,
    problems,
    savings_start,
    sinking,
    spend_strategy,
)
from app.services import assistant as assistant_svc
from app.services import imports as imports_svc
from app.services import subcategories as subcategories_svc


def prepare_database() -> None:
    """Schema, reference data and defaults, then the repairs of rows written before a rule existed. Every step is safe
    to repeat: it changes only what is not yet in the new shape."""
    prepare_schema(engine)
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
        problems.ensure_variables(db)  # problems.keep_days: how long the files of failed imports are kept
        errorlog.prune(db, errorlog.keep_days())
        sinking.backfill(db)  # sinking funds of yearly mandatory payments typed before funds existed
        switch_off_category_votes(db)  # once: sharing category choices is by consent now
        resync_savings_topups(db)  # once: top-ups of savings accounts are spending, past months too
