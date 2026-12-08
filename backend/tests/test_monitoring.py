"""What may leave the server with an error report: see app/core/monitoring.py."""
import json
import logging

import pytest
import sentry_sdk

from app.core import monitoring

SECRETS = ("person@example.com", "123456", "Оплата аренды", "Bearer abc.def", "hunter2-password")


@pytest.fixture()
def sent(monkeypatch):
    """The SDK as in production, with the network replaced by a list of what would be sent."""
    out: list[dict] = []
    monkeypatch.setenv("SENTRY_DSN", "https://public@example.invalid/1")
    real_init = sentry_sdk.init

    def init(**kw):
        def collect(envelope):
            out.append(envelope)
        return real_init(**kw, transport=collect)

    monkeypatch.setattr(sentry_sdk, "init", init)
    assert monitoring.init()
    yield out
    real_init(dsn=None)  # switch it off for the other tests


def _flat(events):
    return json.dumps(events, ensure_ascii=False)


def test_without_dsn_nothing_is_set_up(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert monitoring.init() is False


def test_unhandled_error_carries_no_data(client, auth, sent, monkeypatch):
    from app.routers import auth as auth_router

    def boom(db, u):
        amount, note = 123456, "Оплата аренды"  # noqa: F841 (local variables must not be sent)
        raise RuntimeError(f"{' '.join(SECRETS)}")

    monkeypatch.setattr(auth_router, "user_out", boom)
    r = client.get("/api/v1/me", headers=auth)
    assert r.status_code == 500
    sentry_sdk.flush()
    [event] = sent
    assert event["exception"]["values"][0]["type"] == "RuntimeError"
    assert event["exception"]["values"][0]["stacktrace"]["frames"][-1]["function"] == "boom"
    assert event["tags"] == {"route": "/api/v1/me", "method": "GET", "request_id": r.headers["x-request-id"]}
    assert list(event["user"]) == ["id"]
    assert not {"request", "breadcrumbs", "extra", "contexts", "modules", "server_name"} & set(event)
    assert all("vars" not in f for f in event["exception"]["values"][0]["stacktrace"]["frames"])
    # the source lines around a frame are code from the public repository; nothing else may hold a value
    for value in event["exception"]["values"]:
        for frame in value["stacktrace"]["frames"]:
            for key in ("context_line", "pre_context", "post_context"):
                frame.pop(key, None)
    assert not [s for s in (*SECRETS, auth["Authorization"]) if s in _flat(sent)]


def test_log_arguments_are_not_sent(sent):
    logging.getLogger("app.test").error("import failed for %s", "person@example.com")
    logging.getLogger("app.test").error(f"ready text with {123456}")
    sentry_sdk.flush()
    assert sent[0]["message"] == "import failed for %s"
    assert "person@example.com" not in _flat(sent) and "123456" not in _flat(sent)


def test_browser_error_is_forwarded_without_text(client, auth, sent):
    body = {"name": "TypeError", "page": "/expenses",
            "frames": [{"filename": "/assets/index-a1.js", "function": "render", "lineno": 1, "colno": 200}]}
    assert client.post("/api/v1/client-errors", json=body, headers=auth).status_code == 204
    sentry_sdk.flush()
    assert sent[0]["tags"] == {"source": "frontend", "page": "/expenses"}
    assert sent[0]["user"]["id"].isdigit()
    for bad in ({**body, "message": "person@example.com"}, {**body, "name": "сумма 123456"},
                {**body, "page": "/x?email=person@example.com"}):
        r = client.post("/api/v1/client-errors", json=bad)
        sentry_sdk.flush()
        assert r.status_code in (204, 422)
    assert "person@example.com" not in _flat(sent) and "123456" not in _flat(sent)


def test_healthz_reports_a_dead_database(client, monkeypatch):
    from app import main

    class Dead:
        def connect(self):
            raise OSError("no database")

    monkeypatch.setattr(main, "engine", Dead())
    assert client.get("/healthz").status_code == 503


def test_route_without_template_loses_ids():
    assert monitoring.route_of({"path": "/api/v1/goals/42"}) == "/api/v1/goals/{id}"
