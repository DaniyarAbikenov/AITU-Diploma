"""Calculation log (dev only): off by default and free, ignored in production, and its last step is the number shown."""
from app.core import calclog
from app.core.config import settings
from tests.conftest import API
from tests.test_explain import full, h, register  # noqa: F401 (fixtures)


def test_steps_are_noops_when_no_log_is_collected():
    assert not calclog.on()
    calclog.step("x", 1, inputs={"a": calclog.inp(1, "manual")})
    with calclog.group("g") as g:
        g["output"] = 5  # nothing to keep it in
        calclog.step("inner", 2)
    assert not calclog.on()


def test_groups_nest_and_the_log_ends_with_the_block():
    with calclog.collect(today="2026-12-14") as lg:
        with calclog.group("outer") as g:
            calclog.step("inner", 2, source="manual")
            g["output"] = 3
        calclog.step("final", 4)
    assert not calclog.on()
    t = lg.tree()
    assert t["today"] == "2026-12-14" and [s["name"] for s in t["steps"]] == ["outer", "final"]
    assert t["steps"][0]["steps"][0] == {"name": "inner", "output": 2, "source": "manual"}
    assert t["steps"][0]["output"] == 3 and "ms" in t["steps"][0] and lg.last()["output"] == 4


def _explain(client, h, log=True):  # noqa: F811
    r = client.get(f"{API}/explain/safe_daily", headers=h, params={"log": "1"} if log else {})
    assert r.status_code == 200, r.text
    return r.json()


def test_safe_daily_log_ends_with_the_number_shown(client, h, full):  # noqa: F811
    e = _explain(client, h)
    log = e["log"]
    assert log["today"] == e["asOf"] and log["timezone"] == "Asia/Almaty" and log["calcVersion"] == e["calcVersion"]
    top = log["steps"][-1]
    assert top["name"] == "safe_to_spend" and top["output"] == e["value"]
    names = [s["name"] for s in top["steps"]]
    assert names[-1] == "safe_daily" and top["steps"][-1]["output"] == e["value"]
    assert {"liquid", "protected", "horizon", "payments", "tightest_day"} <= set(names)
    liquid = next(s for s in top["steps"] if s["name"] == "liquid")
    assert all(v["source"] in calclog.SOURCES for v in liquid["inputs"].values())


def test_no_log_without_the_parameter(client, h, full):  # noqa: F811
    assert "log" not in _explain(client, h, log=False)


def test_log_parameter_is_ignored_in_production(client, h, full, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "production", True)
    assert "log" not in _explain(client, h)
