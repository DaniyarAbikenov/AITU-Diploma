"""The error log (what an administrator sees, what a person sees, what is never written) and the mail groundwork."""
import smtplib
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import Depends
from sqlalchemy import delete, func, select

from app.core import errorlog
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import principal
from app.main import app
from app.models import EmailOutbox, ErrorLog
from app.parsers import sandbox
from app.services import mail, mail_templates, sysvars
from tests.conftest import API
from tests.test_admin_tools import person

SECRET = "hunter2-very-secret"


@pytest.fixture(scope="module", autouse=True)
def boom_routes():
    """Routes that fail in the ways we want to look at; they need a signed-in person, like the real ones."""
    from app.core.errors import ApiError

    async def boom(_=Depends(principal)):
        raise RuntimeError(f"cannot continue password={SECRET} card 4400430012345678")

    async def refused(_=Depends(principal)):
        raise ApiError(409, "Так нельзя")

    async def missing(_=Depends(principal)):
        raise ApiError(404, "Нет такого")

    n = len(app.router.routes)
    app.add_api_route("/api/v1/_t/boom/{n}", boom, methods=["GET"])
    app.add_api_route("/api/v1/_t/refused", refused, methods=["POST"])
    app.add_api_route("/api/v1/_t/missing", missing, methods=["GET"])
    yield
    del app.router.routes[n:]


@pytest.fixture()
def clean():
    with SessionLocal() as db:
        db.execute(delete(ErrorLog))
        db.commit()


def rows():
    with SessionLocal() as db:
        return db.scalars(select(ErrorLog).order_by(ErrorLog.id)).all()


# ---- what a person and an administrator get
def test_person_gets_a_short_text_and_a_code_nothing_else(client, clean):
    u = person(client)
    r = client.get(f"{API}/_t/boom/7?token=abc123&month=2026-10", headers=u["h"])
    assert r.status_code == 500
    body = r.json()
    assert body["detail"].startswith("Что-то сломалось у нас") and body["requestId"] in body["detail"]
    assert "debug" not in body and "RuntimeError" not in r.text and SECRET not in r.text
    assert r.headers["x-request-id"] == body["requestId"]


def test_admin_gets_the_details_but_not_the_secrets(client, clean):
    a = person(client, "admin")
    r = client.get(f"{API}/_t/boom/7?token=abc123&month=2026-10", headers=a["h"])
    dbg = r.json()["debug"]
    assert dbg["type"] == "RuntimeError" and dbg["route"] == "/api/v1/_t/boom/{id}" and "boom" in dbg["stack"]
    assert SECRET not in r.text and "4400430012345678" not in r.text
    [row] = rows()
    assert row.actor_id == a["id"] and row.status == 500 and row.level == "error" and row.request_id == r.json()["requestId"]
    assert row.query == "token=[скрыто]&month=2026-10"
    assert SECRET not in (row.message or "") + (row.stack or "") + (row.query or "")
    assert "password=[скрыто]" in row.message and "[число]" in row.message


def test_admin_acting_as_someone_else_gets_no_details(client, clean):
    a, u = person(client, "admin"), person(client)
    token = client.post(f"{API}/admin/users/{u['id']}/impersonate", headers=a["h"]).cookies["session"]
    r = client.get(f"{API}/_t/boom/1", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 500 and "debug" not in r.json()
    assert rows()[0].impersonator_id == a["id"]


def test_refused_requests_are_logged_as_warnings_and_noise_is_not(client, clean):
    u = person(client)
    assert client.post(f"{API}/_t/refused", headers=u["h"]).status_code == 409
    assert client.get(f"{API}/_t/missing", headers=u["h"]).status_code == 404
    assert client.get(f"{API}/goals").status_code == 401
    [row] = rows()
    assert row.level == "warn" and row.status == 409 and row.actor_id == u["id"]


def test_validation_error_keeps_the_place_not_the_typed_value(client, clean):
    u = person(client)
    r = client.post(f"{API}/accounts", headers=u["h"], json={"bank": "Kaspi", "name": "Секретное имя" * 100, "kind": "current"})
    assert r.status_code == 422
    [row] = rows()
    assert "Секретное" not in (row.message or "") + (row.stack or "")


def test_statement_errors_keep_no_text_at_all(client, clean, monkeypatch):
    async def boom(*_a, **_k):
        raise RuntimeError("строка выписки: Иванов И. 123456789012 перевод 5000")

    monkeypatch.setattr(sandbox, "parse", boom)
    u = person(client)
    r = client.post(f"{API}/imports", headers=u["h"], files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 500
    [row] = [x for x in rows() if x.status == 500]
    assert row.message is None and "Иванов" not in (row.stack or "") and "RuntimeError" in row.stack


# ---- the admin's log
def test_log_endpoints_are_for_admins_only_and_filter(client, clean):
    a, u = person(client, "admin"), person(client)
    assert client.get(f"{API}/admin/errors", headers=u["h"]).status_code == 403
    op = person(client, "operator")
    assert client.get(f"{API}/admin/errors", headers=op["h"]).status_code == 403
    with SessionLocal() as db:  # the refusals above are logged too
        db.execute(delete(ErrorLog))
        db.commit()
    client.get(f"{API}/_t/boom/1", headers=u["h"])
    client.get(f"{API}/_t/boom/2", headers=u["h"])
    client.post(f"{API}/_t/refused", headers=a["h"])
    allrows = client.get(f"{API}/admin/errors", headers=a["h"]).json()
    assert len(allrows) == 3 and allrows[0]["id"] > allrows[-1]["id"]
    get = lambda **p: client.get(f"{API}/admin/errors", headers=a["h"], params=p).json()  # noqa: E731
    assert len(get(level="error")) == 2 and len(get(level="warn")) == 1
    assert len(get(status=409)) == 1 and len(get(user=u["id"])) == 2 and len(get(type="RuntimeError")) == 2
    assert len(get(route="boom")) == 2 and len(get(q="refus")) == 1 and get(q="no-such-thing") == []
    rid = allrows[0]["requestId"]
    assert [x["id"] for x in get(request_id=rid)] == [allrows[0]["id"]]
    assert get(user=u["id"])[0]["actorEmail"] == u["email"]
    detail = client.get(f"{API}/admin/errors/{get(level='error')[0]['id']}", headers=a["h"]).json()
    assert "RuntimeError" in detail["stack"] and detail["sameCount"] == 2 and detail["context"]["environment"] == "development"
    assert client.get(f"{API}/admin/errors/999999", headers=a["h"]).status_code == 404
    [g] = client.get(f"{API}/admin/errors/groups", headers=a["h"]).json()
    assert g["count"] == 2 and g["users"] == 1 and g["type"] == "RuntimeError"


def test_old_rows_are_pruned(client, clean):
    with SessionLocal() as db:
        db.add(ErrorLog(at=datetime(2020, 1, 1, tzinfo=timezone.utc), error_type="Old", fingerprint="x"))
        db.add(ErrorLog(error_type="New", fingerprint="y"))
        db.commit()
        assert errorlog.prune(db, 30) == 1
        assert db.scalar(select(func.count(ErrorLog.id))) == 1


def test_frontend_errors_reach_the_log(client, clean):
    r = client.post(f"{API}/client-errors", json={"name": "TypeError", "page": "/navigator",
                                                   "frames": [{"filename": "/assets/a.js", "function": "f", "lineno": 3, "colno": 4}]})
    assert r.status_code == 204
    [row] = rows()
    assert row.source == "frontend" and row.error_type == "TypeError" and "a.js:3:4" in row.stack


@pytest.mark.parametrize("raw, bad", [
    ("Authorization: Bearer abcdefghijkl1234", "abcdefghijkl1234"),
    ("token eyJhbGciOi.eyJzdWIiOiIx.SflKxwRJSM", "eyJzdWIiOiIx"),
    ("api_key=sk-12345", "sk-12345"),
    ("card 4400 4300 1234 5678", "4300 1234"),
    ("KZ75125KZT1001300335", "125KZT1001300335"),
])
def test_scrub_hides_secrets(raw, bad):
    assert bad not in errorlog.scrub(raw)


def test_log_survives_a_burst(client, clean, monkeypatch):
    monkeypatch.setattr(errorlog, "PER_MINUTE", 3)
    errorlog._stamps.clear()
    u = person(client)
    for _ in range(6):
        client.get(f"{API}/_t/boom/1", headers=u["h"])
    assert len(rows()) == 3
    errorlog._stamps.clear()


# ---- mail
@pytest.fixture()
def smtp(monkeypatch):
    """A configured server that records what it is given instead of sending it."""
    sent = []
    for k, v in (("smtp_host", "smtp.test.invalid"), ("smtp_from", "noreply@test.invalid"), ("smtp_user", "u"),
                 ("smtp_password", "p4ss-w0rd-secret"), ("smtp_security", "starttls")):
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr(mail, "_smtp_send", lambda msg: sent.append(msg))
    with SessionLocal() as db:
        db.execute(delete(EmailOutbox))
        sysvars.put(db, "mail.enabled", False, None)
        db.commit()
    return sent


def switch(on: bool):
    with SessionLocal() as db:
        sysvars.put(db, "mail.enabled", on, None)
        db.commit()


def test_nothing_is_sent_while_unconfigured_or_off(client, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "")
    with SessionLocal() as db:
        assert not mail.configured() and not mail.enabled(db)
        row = mail.enqueue(db, "a@example.com", "welcome", params={"name": "Аня"})
        db.commit()
        assert row.status == "skipped" and row.params is None and mail.process(db) == 0


def test_off_switch_keeps_a_configured_server_silent(client, smtp):
    with SessionLocal() as db:
        row = mail.enqueue(db, "a@example.com", "welcome", params={"name": "Аня"})
        db.commit()
        assert mail.configured() and not mail.enabled(db) and row.status == "skipped" and row.error == "Почта выключена"
    assert smtp == []


def test_queue_sends_in_the_background_and_wipes_params(client, smtp):
    switch(True)
    with SessionLocal() as db:
        row = mail.enqueue(db, "a@example.com", "welcome", lang="kk", params={"name": "Аян", "link": "x"}, user_id=None)
        db.commit()
        assert row.status == "pending" and row.params
        assert mail.process(db) == 1
        db.refresh(row)
        assert row.status == "sent" and row.params is None and row.sent_at
    [msg] = smtp
    assert msg["To"] == "a@example.com" and "noreply@test.invalid" in msg["From"] and "Аян" in msg.get_body(("plain",)).get_content()
    switch(False)


def test_failed_letter_is_retried_then_given_up_without_the_password(client, smtp, monkeypatch):
    switch(True)

    def down(_msg):
        raise smtplib.SMTPAuthenticationError(535, b"bad login p4ss-w0rd-secret")

    monkeypatch.setattr(mail, "_smtp_send", down)
    with SessionLocal() as db:
        db.execute(delete(ErrorLog))
        row = mail.enqueue(db, "a@example.com", "test")
        db.commit()
        now = datetime.now(timezone.utc)
        for n in range(1, mail.MAX_ATTEMPTS + 1):
            assert mail.process(db, now=now + timedelta(days=n)) == 0
            db.refresh(row)
        assert row.status == "failed" and row.attempts == mail.MAX_ATTEMPTS and row.params is None
        assert "p4ss-w0rd-secret" not in (row.error or "")
    [e] = [x for x in rows() if x.source == "mail"]
    assert "p4ss-w0rd-secret" not in (e.message or "") + (e.stack or "")
    switch(False)


def test_bad_addresses_and_links_are_refused(client, smtp, monkeypatch):
    with SessionLocal() as db:
        for bad in ("a@example.com\nBcc: x@y.z", "no-at-sign", "a b@example.com", "a@b"):
            with pytest.raises(mail.MailError):
                mail.enqueue(db, bad, "test")
        with pytest.raises(mail.MailError):
            mail.enqueue(db, "a@example.com", "no-such-template")
    monkeypatch.setattr(settings, "app_url", "https://app.example.kz")
    assert mail.safe_link("https://app.example.kz/confirm?t=1")
    for bad in ("https://evil.example/confirm", "https://app.example.kz.evil.io/x"):
        with pytest.raises(mail.MailError):
            mail.safe_link(bad)


def test_every_template_renders_in_every_language_and_escapes():
    for name in mail_templates.TEMPLATES:
        for lang in mail_templates.LANGS:
            subject, text, html = mail_templates.render(name, lang, {"name": "<b>Аня</b>", "link": "https://x.kz/a?b=1&c=2", "hours": 24})
            assert subject and text and "<b>Аня</b>" not in html and "&lt;b&gt;" in html or name in ("test", "login_code")  # these two greet nobody by name
    assert mail_templates.render("test", "de", None)[0] == "Проверка почты"  # unknown language: Russian


def test_insecure_or_half_set_data_is_not_configured(monkeypatch, smtp):
    monkeypatch.setattr(settings, "smtp_password", "")
    assert "SMTP_USER и SMTP_PASSWORD задаются вместе" in mail.problems()
    monkeypatch.setattr(settings, "smtp_password", "x")
    monkeypatch.setattr(settings, "production", True)
    monkeypatch.setattr(settings, "smtp_security", "none")
    assert not mail.configured()


def test_admin_mail_endpoints(client, smtp):
    a, u = person(client, "admin"), person(client)
    assert client.get(f"{API}/admin/mail", headers=u["h"]).status_code == 403
    st = client.get(f"{API}/admin/mail", headers=a["h"])
    assert st.status_code == 200 and "p4ss-w0rd-secret" not in st.text
    assert st.json()["configured"] and not st.json()["enabled"] and st.json()["login"] is True
    # a test letter works with the switch off and says what went wrong when it does not
    assert client.post(f"{API}/admin/mail/test", headers=a["h"], json={"to": "me@example.com", "lang": "en"}).status_code == 200
    assert len(smtp) == 1 and smtp[0]["Subject"] == "Mail check"
    assert client.post(f"{API}/admin/mail/test", headers=a["h"], json={"to": "bad"}).status_code == 502
    assert client.put(f"{API}/admin/mail", headers=a["h"], json={"enabled": True}).json()["enabled"] is True
    assert client.put(f"{API}/admin/mail", headers=a["h"], json={"enabled": False}).json()["enabled"] is False
    log = client.get(f"{API}/admin/audit", headers=a["h"], params={"action": "mail_switch"}).json()
    assert len(log) == 2
    assert client.get(f"{API}/admin/mail/outbox", headers=a["h"]).status_code == 200


def test_switch_cannot_be_turned_on_without_data(client, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "")
    a = person(client, "admin")
    r = client.put(f"{API}/admin/mail", headers=a["h"], json={"enabled": True})
    assert r.status_code == 409 and "SMTP_HOST" in r.json()["detail"]


def test_cli(client, smtp, capsys):
    from app import mail_cli

    assert mail_cli.main(["status"]) == 0
    assert "p4ss-w0rd-secret" not in capsys.readouterr().out
    assert mail_cli.main(["test", "me@example.com", "--lang", "kk"]) == 0 and len(smtp) == 1
    assert mail_cli.main(["test", "not-an-address"]) == 1
