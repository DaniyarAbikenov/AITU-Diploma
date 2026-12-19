"""/api/v1 stays compatible while v2 is built: routes, status codes and response fields are pinned."""
import json
import uuid

import pytest

from tests.conftest import API
from tests.contract.v1_shape import OPENAPI, SNAPSHOT, openapi, shape

HINT = "The v1 contract changed. If intended: python -m tests.contract.v1_shape, and describe it in docs/api."


def test_v1_matches_the_snapshot():
    want, got = json.loads(SNAPSHOT.read_text()), shape()
    assert got["routes"] == want["routes"], HINT
    assert got["schemas"] == want["schemas"], HINT


@pytest.mark.skipif(not OPENAPI.exists(), reason="docs/ is not in the backend image")
def test_openapi_file_is_up_to_date():
    assert openapi() == json.loads(OPENAPI.read_text()), HINT


# endpoints without a response model: their keys are pinned on a synthetic user
UNTYPED = {
    "/money-plan": {"asOf", "liquid", "liquidForeign", "protected", "accounts", "plan", "expected", "everydayKnown", "needs", "needToday", "everyday",
                    "suggestedDaily", "setAside", "strategies", "liquidAccounts",
                    "protectedItems", "week"},
    "/profile/basis": {"month", "days", "asOf", "essential", "income"},
    "/income-allocations": {"proposals", "confirmed"},
}


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"c-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.mark.parametrize("path,keys", UNTYPED.items())
def test_untyped_responses_keep_their_keys(client, h, path, keys):
    r = client.get(API + path, headers=h)
    assert r.status_code == 200 and set(r.json()) == keys


def test_v1_error_is_problem_json(client, h):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": ""})
    assert r.status_code == 422 and r.headers["content-type"].startswith("application/problem+json")
    assert set(r.json()) == {"type", "title", "status", "detail"}


def test_v1_money_stays_a_number_in_tenge(client, h):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "G", "kind": "current", "balance": 1234.5})
    assert r.json()["balance"] == 1234.5
