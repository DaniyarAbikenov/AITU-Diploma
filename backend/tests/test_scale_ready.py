"""Scaling switches: pool sizes from the environment, jobs out of the web process, the worker entry point."""
import asyncio
import importlib

from app.core import config


def test_pool_defaults_are_the_single_instance_values():
    assert config.settings.db_pool_size == 10 and config.settings.db_max_overflow == 20
    assert config.settings.jobs_in_web is True


def test_jobs_in_web_can_be_turned_off(monkeypatch):
    keep = config.settings  # a reload makes a new settings object: the other tests (and their monkeypatches) hold this one
    monkeypatch.setenv("JOBS_IN_WEB", "0")
    try:
        assert importlib.reload(config).Settings.jobs_in_web is False
    finally:
        monkeypatch.delenv("JOBS_IN_WEB")
        importlib.reload(config)
        config.settings = keep


def test_start_jobs_starts_only_configured_loops(monkeypatch):
    from app import main

    async def scenario():
        monkeypatch.setattr(main.settings, "nbk_rates", False)
        monkeypatch.setattr(main.settings, "price_stats", False)
        monkeypatch.setattr(main.settings, "vapid_private_key", "")
        monkeypatch.setattr(main.mail, "configured", lambda: False)
        monkeypatch.setattr(main.telegram_api, "configured", lambda: False)
        assert main.start_jobs() == []
        monkeypatch.setattr(main.mail, "configured", lambda: True)
        tasks = main.start_jobs()
        assert len(tasks) == 1
        for t in tasks:
            t.cancel()

    asyncio.run(scenario())


def test_worker_waits_for_nothing_on_a_ready_schema(client):
    from app import worker
    worker.wait_for_schema(timeout=1)  # tests create the tables, cache_versions among them


class FakeRedis:
    def __init__(self):
        self.rows = {}

    def get(self, name):
        return self.rows.get(name)

    def set(self, name, value, ex=None):
        self.rows[name] = value


def _answer():
    return [{"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]},
            {"type": "http.response.body", "body": '{"ок": 1}'.encode(), "more_body": False}]


def test_shared_answer_survives_the_trip_through_redis(monkeypatch):
    from app.core import respshared
    fake = FakeRedis()
    monkeypatch.setenv("REDIS_URL", "redis://x")
    monkeypatch.setattr(respshared, "_client", lambda: fake)
    key = ("/api/v1/money-plan", b"", "token")
    respshared.put(key, 60, _answer(), 7, (1, 2))
    seconds, messages, reader, counters = respshared.get(key)
    assert 0 < seconds <= 60 and messages == _answer() and reader == 7 and counters == (1, 2)
    assert respshared.get(("/api/v1/money-plan", b"", "another token")) is None


def test_a_broken_redis_is_a_miss_not_an_error(monkeypatch):
    from app.core import respshared

    def boom():
        raise ConnectionError("down")

    monkeypatch.setattr(respshared, "_client", boom)
    assert respshared.get(("a", b"", "t")) is None
    respshared.put(("a", b"", "t"), 60, _answer(), 1, (0, 0))  # does not raise


def test_an_expired_shared_answer_is_not_served(monkeypatch):
    from app.core import respshared
    fake = FakeRedis()
    monkeypatch.setattr(respshared, "_client", lambda: fake)
    key = ("p", b"", "t")
    respshared.put(key, 60, _answer(), 1, (0, 0))
    name = respshared._name(key)
    fake.rows[name] = fake.rows[name].replace('"exp": ', '"exp": -')
    assert respshared.get(key) is None
