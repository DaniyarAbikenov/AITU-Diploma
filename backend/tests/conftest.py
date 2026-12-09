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
