"""The v2 contract itself is checked; its behaviour is not implemented, so those tests are strict xfail: the first
endpoint that appears turns its test into a failure here and asks for a real contract test."""
import json
import re
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from app.main import app

ROOT = Path(__file__).parents[3]
SPEC = yaml.safe_load((ROOT / "docs/api/openapi-v2.yaml").read_text())
GAP = (ROOT / "docs/api/v1-to-v2-gap.md").read_text()
FIXTURES = Path(__file__).parents[1] / "fixtures/v2"
OPS = [(p, m, op) for p, ms in SPEC["paths"].items() for m, op in ms.items()]
IDS = [f"{m.upper()} {p}" for p, m, _ in OPS]
SCHEMAS = SPEC["components"]["schemas"]
# not part of v2: auth stays in v1 (ADR-0005); «Откуда это число» is new in v1 and gets its v2 place with the number
# registry (research/number-cards-design.md)
STAYS_IN_V1 = {"DELETE /planned-payments/{pid}/settlements/{tx_id}", "POST /client-errors",
               "GET /transactions/manual-duplicates", "POST /transactions/manual-duplicates/confirm", "POST /transactions/manual-duplicates/dismiss",  # «это одна и та же трата?»: ручная и загруженная операция
               "POST /imports/parsed", "POST /imports/parsed/preview",  # a statement read in the browser: the way in, not the model API
               "GET /support/faq", "GET /support/thread", "POST /support/say", "GET /admin/support", "GET /admin/support/{thread_id}", "POST /admin/support/{thread_id}/reply", "PATCH /admin/support/{thread_id}", "GET /admin/dashboard", "GET /admin/anomalies", "GET /admin/problems", "PATCH /admin/problems/{pid}", "GET /admin/problems/{pid}/file", "POST /admin/users/{user_id}/delete", "POST /admin/users/{user_id}/restore",  # support chat and the administrator's CRM: staff and service, not the data API
               "GET /research-share", "POST /research-share", "DELETE /research-share", "GET /research-share/preview", "GET /research-share/rows",  # consent to share monthly numbers (data-sharing): not data of the model API  # operations, not part of the data API
               "GET /me/telegram", "POST /me/telegram/link", "DELETE /me/telegram", "PATCH /me/telegram",
               "POST /auth/telegram", "POST /auth/telegram/register", "POST /auth/telegram/link",  # sign-in of the Mini App (ADR-0014)
               "GET /auth/passkeys", "POST /auth/passkeys/options", "POST /auth/passkeys", "DELETE /auth/passkeys/{passkey_id}",
               "POST /auth/telegram/email", "POST /auth/telegram/email/verify", "POST /me/email", "POST /me/email/verify",  # a code to the address: Mini App sign-in, adding an address
               "GET /auth/oauth/{key}/start", "GET /auth/oauth/{key}/callback", "POST /auth/oauth/complete", "GET /me/identities", "POST /me/identities/{key}/start", "DELETE /me/identities/{key}",  # sign-in with Google
               "POST /me/onboarded",  # the first-run steps are done: kept on the server
               "POST /auth/email/send", "POST /auth/email/confirm", "POST /auth/password/forgot", "POST /auth/password/reset",  # proof of the address, forgotten password: auth stays in v1
               "POST /auth/passkey/options", "POST /auth/passkey/login",  # sign-in with a passkey: auth stays in v1
               # the Telegram bot: a channel, not data
               "POST /auth/register", "POST /auth/login", "POST /auth/logout", "POST /auth/password",
               "GET /auth/session", "POST /auth/cookie", "POST /auth/back",
               "POST /me/delete-account", "GET /auth/sessions", "POST /auth/sessions/others", "POST /auth/sessions/all",
               "DELETE /auth/sessions/{session_id}", "PUT /categories/order", "GET /explain", "GET /explain/{number_id}",
               # roles, system variables, scenario reference, sharing with observers, export and consent: new in v1, no v2 place yet
               "GET /coverage",  # statement coverage by account (DP-23)
               "GET /imports", "GET /imports/{import_id}/undo", "DELETE /imports/{import_id}",
               "GET /imports/links", "PATCH /imports/links/{link_id}", "DELETE /imports/links/{link_id}",  # remembered statement -> account  # undo an import (SoT-017)
               "PUT /money-plan/strategy",  # the picked spending strategy (SoT-015): no v2 place yet
               "POST /income-sources/{inc_id}/late",  # the answer about a payout that did not come: no v2 place yet
               "PUT /money-plan/windfall",  # a one-off income: all of it in the limit or a part aside: no v2 place yet
               "POST /refresh",  # the button «Обновить данные»: the server forgets the kept values of the person
               # subcategories inside a category and the optional survey about them (2026-12-16): no v2 place yet
               "GET /subcategories", "POST /subcategories/custom", "PATCH /subcategories/custom/{sub_id}",
               "DELETE /subcategories/custom/{sub_id}", "GET /subcategories/survey/next",
               "GET /subcategories/survey/{category}", "POST /subcategories/survey/{category}/answer",
               "POST /subcategories/survey/{category}/skip", "PUT /merchant-subs", "PUT /transactions/{tx_id}/sub",
               "GET /categories/{category}/breakdown", "POST /categories/{category}/not-this",
               "GET /assistant", "POST /assistant/ask", "POST /assistant/chat",
               "GET /assistant/chat/history", "DELETE /assistant/chat/history",
               "GET /assistant/mcp/tokens", "POST /assistant/mcp/tokens", "DELETE /assistant/mcp/tokens/{token_id}",
               "GET /assistant/mcp/calls",  # the assistant: v1 only
               "GET /challenge", "POST /challenge", "DELETE /challenge",
               "GET /prices", "PUT /prices", "DELETE /prices",  # prices from people: v1 only
               "GET /dreams", "POST /dreams", "PATCH /dreams/{dream_id}", "DELETE /dreams/{dream_id}",  # dreams: v1 only
               "POST /dreams/{dream_id}/stages", "DELETE /dreams/{dream_id}/stages/{goal_id}",  # the weekly challenge: v1 only
               "GET /stories/month", "GET /stories/banner", "POST /stories/month/seen",  # the month story: v1 only
               "GET /push/key", "POST /push/subscriptions", "DELETE /push/subscriptions",
               "POST /loans/{ob_id}/prepay",  # «что если погасить досрочно» in the loan window: v1 only
               "POST /loans/{ob_id}/close", "POST /loans/{ob_id}/reopen",  # close an instalment by hand and take it back: v1 only
               "POST /loans/certificate",  # save the debts of a bank's certificate: v1 only
               "POST /plan/compare",  # «Сравнить два варианта», decisions on the forecast (SoT-018): no v2 place yet
               "GET /money-plan/spend-check",  # «Могу ли я потратить»: a read of the daily limit with one amount, no v2 place yet
               "POST /notifications/read",  # read marks of the notification centre: no v2 place yet
               "GET /assistant/messages", "POST /assistant/messages/{message_id}/actions", "PUT /assistant/nudges",
               "GET /assistant/plan", "POST /assistant/plan/apply", "POST /assistant/plan/done",
               "GET /me/export", "POST /me/import", "POST /me/import/preview", "POST /me/consent", "GET /admin/users", "PATCH /admin/users/{user_id}", "GET /admin/audit",
               # admin tools: one user, imports, alerts, health, the journal
               "GET /admin/users/{user_id}", "POST /admin/users/{user_id}/password", "POST /admin/users/{user_id}/logout", "POST /admin/users/{user_id}/impersonate", "POST /admin/users/{user_id}/erase", "GET /admin/imports", "GET /admin/alerts", "GET /admin/health", "GET /admin/audit/actions", "GET /admin/audit/export", "GET /admin/errors", "GET /admin/errors/groups", "GET /admin/errors/{error_id}", "POST /admin/errors/prune", "GET /admin/mail", "PUT /admin/mail", "POST /admin/mail/test", "GET /admin/mail/outbox",
               "GET /system/variables", "GET /system/variables/{key}", "GET /system/variables/{key}/versions",
               "PUT /admin/variables/{key}", "GET /system/scenarios", "POST /admin/scenarios/validate",
               "POST /admin/scenarios/import", "PATCH /admin/scenarios/{scenario_id}", "GET /shares", "POST /shares",
               "DELETE /shares/{share_id}", "GET /shared/accounts", "GET /shared/accounts/{account_id}/transactions",
               "GET /assets", "POST /assets", "PATCH /assets/{asset_id}", "DELETE /assets/{asset_id}", "GET /capital",
               "GET /report/bank",
               # deleting an account (what to do with its operations) and attaching operations without an account
               "DELETE /accounts/{account_id}", "GET /accounts/{account_id}/usage", "POST /transactions/attach",
               # «Мой путь»: level, XP and stations on the server
               "GET /path", "POST /path/sync", "POST /path/event", "PATCH /path/settings",
               # «С чего начать экономить»: places, limits and steps, no v2 place yet
               "GET /reports/custom", "GET /savings-start", "POST /savings-start/done", "POST /savings-start/skip", "PUT /savings-start/target",
               "DELETE /savings-start/targets/{spend_target_id}", "PUT /savings-start/subscription",
               "PUT /savings-start/merge", "PUT /savings-start/hide", "POST /savings-start/groups",
               "DELETE /savings-start/groups/{group_id}", "PUT /savings-start/weekly",
               # early gap radar: the money calendar to the second payday, no v2 place yet
               "GET /radar",
               # candidates for regular payments found among the expenses: the user picks, no v2 place yet
               "GET /obligations/candidates", "POST /obligations/candidates/dismiss",
               # switches of functions: what is open for the person and the administrator's panel
               "GET /features", "GET /features/public", "GET /admin/features", "PUT /admin/features/{key}",
               "GET /admin/features/{key}/versions", "POST /admin/features/{key}/rollback",
               "GET /admin/merchant-defaults", "PUT /admin/merchant-defaults/{key}", "DELETE /admin/merchant-defaults/{key}"}


def _v1_routes():
    return {f"{m.upper()} {p.removeprefix('/api/v1')}" for p, ms in app.openapi()["paths"].items() if p.startswith("/api/v1") for m in ms}


def _walk(x, path=""):
    yield path, x
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _walk(v, f"{path}/{k}")
    elif isinstance(x, list):
        for n, v in enumerate(x):
            yield from _walk(v, f"{path}/{n}")


def test_every_reference_resolves():
    for path, x in _walk(SPEC):
        if isinstance(x, dict) and isinstance(x.get("$ref"), str):
            node = SPEC
            for part in x["$ref"].removeprefix("#/").split("/"):
                assert part in node, (path, x["$ref"])
                node = node[part]


def test_operations_are_described():
    ids = [op["operationId"] for _, _, op in OPS]
    assert len(ids) == len(set(ids))
    for p, m, op in OPS:
        assert op["x-v1-status"] in ("implemented", "partial", "planned"), p
        assert bool(op.get("x-v1-routes")) == (op["x-v1-status"] != "planned"), (m, p)
        assert op["x-v1-status"] != "partial" or op.get("x-v1-gap"), (m, p)
        names = set(re.findall(r"{(\w+)}", p))
        assert names == {x["name"] for x in op.get("parameters", []) if x.get("in") == "path"}, p


def test_every_v1_route_has_a_place_in_v2_and_in_the_gap_map():
    linked = {r for _, _, op in OPS for r in op.get("x-v1-routes", [])}
    assert linked - _v1_routes() == set()  # no link to a route that does not exist
    assert _v1_routes() - linked == STAYS_IN_V1
    missing = [r for r in _v1_routes() if f"`{r}`" not in GAP]
    assert missing == []


def test_money_is_a_string_everywhere():
    for name, s in SCHEMAS.items():
        for k, v in s.get("properties", {}).items() if isinstance(s, dict) else ():
            if k.endswith("Minor"):
                assert "AmountMinor" in json.dumps(v) or "#/components/schemas/AmountMinor" in json.dumps(v), (name, k)
    assert not any(isinstance(x, dict) and x.get("type") == "number" for _, x in _walk(SPEC))  # no floats at all


def test_money_commands_are_idempotent_and_lists_are_paged():
    ref = "#/components/parameters/"
    for p, m, op in OPS:
        params = {x.get("$ref", "").removeprefix(ref) for x in op.get("parameters", [])}
        body = json.dumps(op.get("requestBody", {}))
        names = re.findall(r"schemas/(\w+)", body)
        if m == "post" and any("amountMinor" in SCHEMAS[n].get("properties", {}) for n in names):
            assert "IdempotencyKey" in params, (m, p)
        if m == "get" and '"items"' in json.dumps(op["responses"]["200"]) and "nextCursor" in json.dumps(op["responses"]["200"]):
            assert {"Cursor", "Limit"} <= params, p
    assert SPEC["components"]["parameters"]["Limit"]["schema"]["maximum"] == 100


def test_reads_return_meta_and_errors_have_one_format():
    for p, m, op in OPS:
        if m == "get":
            assert "Meta" in json.dumps(op["responses"]["200"]), p
        assert {"401", "403", "404"} <= op["responses"].keys(), p
        if m != "get":
            assert "409" in op["responses"], p
    assert {"code", "message", "fieldErrors", "requestId", "retryable"} == set(SCHEMAS["Error"]["required"])
    assert "currentVersion" in SCHEMAS["Error"]["properties"]


def _validator(name):
    reg = Registry().with_resource("urn:v2", Resource(contents=SPEC, specification=DRAFT202012))
    return Draft202012Validator({"$ref": f"urn:v2#/components/schemas/{name}"}, registry=reg)


@pytest.mark.parametrize("file", sorted(FIXTURES.glob("*.json")), ids=lambda f: f.stem)
def test_fixtures_match_the_contract(file):
    d = json.loads(file.read_text())
    errors = [f"{list(e.path)}: {e.message}" for e in _validator(d["schema"]).iter_errors(d["value"])]
    assert bool(errors) != d.get("valid", True), errors


def test_fixtures_have_no_personal_data():
    for f in FIXTURES.glob("*.json"):
        text = f.read_text()
        assert not re.search(r"[\w.]+@(?!example\.com)\w+\.\w+|\b\d{12}\b|KZ\d{2}[A-Z0-9]{16}", text), f.name


@pytest.mark.parametrize("path,method,op", OPS, ids=IDS)
@pytest.mark.xfail(strict=True, reason="v2 не реализован (пакет 2 и дальше)")
def test_v2_endpoint_exists(client, auth, path, method, op):
    url = "/api/v2" + re.sub(r"{\w+}", "1", path)
    assert client.request(method, url, headers=auth).status_code not in (404, 405)
