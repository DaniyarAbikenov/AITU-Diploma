import json
import logging

from app.core import logs


def _lines(caplog_text):
    return [json.loads(x) for x in caplog_text.splitlines() if x.startswith("{")]


def test_json_line_has_context_and_hides_secrets(capsys):
    logs.configure(production=True)
    logs.request_id.set("abc123")
    logging.getLogger("app.test").info("user a@b.kz paid 5 000 000 000 000 token=SECRETVALUE")
    logs.event("login", actor_role="user")
    out = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    first, second = out[-2], out[-1]
    assert first["request_id"] == "abc123" and first["level"] == "INFO"
    assert "SECRETVALUE" not in first["msg"] and "5 000 000 000 000" not in first["msg"]
    assert second["action"] == "login" and second["logger"] == "app.events" and second["actor_role"] == "user"
    logs.request_id.set(None)


def test_event_ignores_unknown_fields(capsys):
    logs.configure(production=True)
    logs.event("x", email="a@b.kz", amount=100)
    line = json.loads([x for x in capsys.readouterr().out.splitlines() if x.startswith("{")][-1])
    assert "email" not in line and "amount" not in line


def test_access_line_written_for_request(client, capsys):
    logs.configure(production=True)
    client.get("/healthz")
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    acc = [x for x in lines if x["logger"] == "app.access"]
    assert acc and acc[-1]["status"] == 200 and acc[-1]["route"] == "/healthz" and acc[-1].get("request_id")
