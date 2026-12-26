"""The journal of user actions. Every successful change made through the API becomes one row of `audit_log`: who,
when, which action and the numeric ids from the address. Request bodies, amounts and texts of operations are never
stored. Reads, previews and calculations are not actions. Staff endpoints write their own rows (core/roles.audit)."""
import asyncio
import logging

from app.core import logs
from app.core.db import SessionLocal
from app.models import AuditLog

log = logging.getLogger("app.activity")

# writes that only calculate something, or that the interface sends by itself
SILENT = {"preview_my_import", "move_to_cookie", "match_preview", "preview", "run_scenario", "run", "decision_tree", "compare", "compare_variants", "ask", "sync_path", "path_event", "seen",
          "dismiss",
          "hide", "snooze", "refresh", "read_notifications", "message_action"}
# a failed attempt is worth a row too: the admin sees which imports did not work
LOG_FAILURES = {"import_statement": "import_failed", "preview_import": "import_failed"}
ID_PARAMS = ("_id", "pid", "month")
# two routers use the same function name for different things
NAMES = {("app.routers.accounts", "delete_account"): "delete_bank_account",
         ("app.routers.categories", "delete_rule"): "delete_merchant_rule",
         ("app.routers.rules", "delete_rule"): "delete_amount_rule"}
OWN_JOURNAL = ("app.routers.admin", "app.routers.admin_ops", "app.routers.admin_crm", "app.routers.support", "app.routers.features", "app.routers.hidden")


def _write(actor: dict, action: str, detail: str | None) -> None:
    try:
        with SessionLocal() as db:
            db.add(AuditLog(actor_id=actor["id"], actor_role=actor["role"], impersonator_id=actor.get("imp"),
                            action=action, detail=detail))
            db.commit()
        logs.event("audit", actor_role=actor["role"], reason=action)
    except Exception:  # the journal must never break the request it describes
        log.exception("could not write the journal row for %s", action)


class ActivityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)

        async def send_logged(message):
            if message["type"] == "http.response.start":
                await self._record(scope, message["status"])
            await send(message)

        await self.app(scope, receive, send_logged)

    async def _record(self, scope, status: int) -> None:
        state = scope.get("state", {})
        actor, endpoint = state.get("actor"), scope.get("endpoint")
        if actor is None or endpoint is None or endpoint.__module__ in OWN_JOURNAL or endpoint.__name__ in SILENT:
            return
        name = endpoint.__name__
        if status >= 400:
            action = LOG_FAILURES.get(name)
            if action is None:
                return
            detail = " ".join(x for x in (f"status={status}", state.get("note")) if x)
        else:
            action = "impersonation_end" if actor.get("imp") and name in ("logout", "back_to_admin") else NAMES.get((endpoint.__module__, name), name)
            detail = " ".join(f"{k}={v}" for k, v in (scope.get("path_params") or {}).items()
                              if k.endswith(ID_PARAMS) and str(v).replace("-", "").isdigit()) or None
        await asyncio.to_thread(_write, actor, action, detail)
