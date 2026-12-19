import os
import secrets
import tempfile

# Must be set before the app is imported: settings are read at import time.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["APP_AS_OF"] = "2026-10-20"
os.environ["JWT_SECRET"] = secrets.token_hex(32)
os.environ["REQUIRE_CONSENT"] = "0"  # old helpers register without it; tests of the consent switch it on
os.environ["RATE_LIMIT"] = "0"  # limits have their own tests
os.environ["MC_PATHS"] = "600"
os.environ["SEED_DEMO"] = "1"
os.environ["DEMO_PASSWORD"] = "demo1234"
os.environ["RESPONSE_CACHE_SECONDS"] = "0"  # tests change the database directly; the cache has its own test
os.environ["NBK_RATES"] = "0"  # no network in tests
os.environ["PRICE_STATS"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DEMO = {"email": "demo@zapas.kz", "password": "demo1234"}
API = "/api/v1"


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        # the tests sign in with Bearer tokens (taken from the cookie a sign-in sets): a cookie kept by the client
        # would sign in every later request too. tests/test_cookie_session.py checks the cookie itself.
        c.event_hooks["response"].append(lambda _: c.cookies.clear())
        yield c


@pytest.fixture(scope="session")
def auth(client):
    r = client.post(f"{API}/auth/login", json=DEMO)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.fixture()
def new_user(client):
    """A fresh registered user with no data (unique e-mail per test)."""
    import uuid

    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.fixture()
def no_estimated_needs(monkeypatch):
    """The limit takes the needs from the history or the subsistence minimum when none are stated (services/limit_inputs;
    tests/test_limit_modes.py). Tests of dates, payments and funds with round figures switch that estimate off."""
    from fractions import Fraction

    from app.services import limit_inputs

    real = limit_inputs.needs
    monkeypatch.setattr(limit_inputs, "needs", lambda s: real(s) if s.needs else limit_inputs.Needs("minimum", Fraction(0)))


# Exchange rates are global (not per user) and the database is shared by every test of a worker, so a rate one test
# stores would change the tenge of another test's operations depending on the order the tests run in (pytest -n
# spreads them over workers differently from run to run). Every test starts from the rates the session started with.
def _rate_tables():
    from app.models import FxRate, FxRateHistory, MacroSeries

    return ((FxRate.__table__, None), (FxRateHistory.__table__, None),
            (MacroSeries.__table__, MacroSeries.__table__.c.code == "usdkzt"))


def _rates_snapshot(db):
    from sqlalchemy import select

    out = []
    for table, where in _rate_tables():
        q = select(table) if where is None else select(table).where(where)
        out.append(sorted((tuple(r) for r in db.execute(q)), key=repr))
    return out


@pytest.fixture(autouse=True)
def _rates_as_the_session_started():
    from sqlalchemy import inspect

    from app.core.db import SessionLocal

    with SessionLocal() as db:
        before = _rates_snapshot(db) if inspect(db.get_bind()).has_table("fx_rates") else None
    yield
    if before is None:  # the app has not created its tables yet (no client in this worker so far)
        return
    with SessionLocal() as db:
        if _rates_snapshot(db) == before:
            return
        for (table, where), rows in zip(_rate_tables(), before, strict=True):
            db.execute(table.delete() if where is None else table.delete().where(where))
            if rows:
                db.execute(table.insert(), [dict(zip(table.c.keys(), r, strict=True)) for r in rows])
        db.commit()
