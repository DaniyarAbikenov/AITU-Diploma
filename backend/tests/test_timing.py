"""app/core/timing.py: slow requests are logged with where the time went; the header only when switched on."""
import logging

from tests.conftest import API


def test_a_slow_request_is_logged_with_its_db_share(client, new_user, monkeypatch, caplog):
    monkeypatch.setenv("SLOW_REQUEST_MS", "0")
    with caplog.at_level(logging.WARNING, logger="app.slow"):
        assert client.get(f"{API}/money-plan", headers=new_user).status_code == 200
    line = next(r.getMessage() for r in caplog.records if "money-plan" in r.getMessage())
    assert "db " in line and "queries" in line and "in flight" in line


def test_a_fast_request_is_not_logged(client, new_user, monkeypatch, caplog):
    monkeypatch.setenv("SLOW_REQUEST_MS", "600000")
    with caplog.at_level(logging.WARNING, logger="app.slow"):
        client.get(f"{API}/accounts", headers=new_user)
    assert not [r for r in caplog.records if r.name == "app.slow"]


def test_server_timing_header_is_off_by_default_and_on_by_switch(client, new_user, monkeypatch):
    monkeypatch.delenv("SERVER_TIMING", raising=False)
    assert "server-timing" not in client.get(f"{API}/accounts", headers=new_user).headers
    monkeypatch.setenv("SERVER_TIMING", "1")
    value = client.get(f"{API}/accounts", headers=new_user).headers["server-timing"]
    assert "app;dur=" in value and "db;dur=" in value and "peers" in value
