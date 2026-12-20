"""/api/v1 stays compatible while v2 is built: routes, status codes and response fields are pinned."""
import json
import uuid

import pytest
from pydantic import BaseModel

from app.schemas import calculated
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


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"c-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


# answers built as plain dicts: FastAPI does not check them, so this does. No field may be missing from the model either
DOCUMENTED = {"/money-plan": calculated.MoneyPlanOut, "/profile/basis": calculated.PlanBasisOut,
              "/income-allocations": calculated.IncomeAllocationsOut, "/savings-start": calculated.SavingsStartOut,
              "/insights/settings": calculated.InsightSettingsOut, "/report/bank": calculated.BankReportOut,
              "/explain/safe_daily": calculated.ExplainOut}


def extras(value, model, at=""):
    """Paths of the answer's fields that its model does not know."""
    known = {f.alias or n: getattr(value, n) for n, f in type(value).model_fields.items()}
    out = [f"{at}.{k}" for k in model.keys() - known.keys()]
    for k, v in known.items():
        pairs = zip(v, model[k], strict=True) if isinstance(v, list) else [(v, model.get(k))]
        for x, raw in pairs:
            if isinstance(x, BaseModel):
                out += extras(x, raw, f"{at}.{k}")
    return out


@pytest.mark.parametrize("path,model", DOCUMENTED.items())
def test_plain_answers_match_their_models(client, path, model):
    h = client.post(f"{API}/auth/login", json={"email": "demo@zapas.kz", "password": "demo1234"})
    h = {"Authorization": f"Bearer {h.cookies['session']}"}
    r = client.get(API + path, headers=h)
    assert r.status_code == 200
    assert extras(model.model_validate(r.json()), r.json()) == []


def test_v1_error_is_problem_json(client, h):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": ""})
    assert r.status_code == 422 and r.headers["content-type"].startswith("application/problem+json")
    assert set(r.json()) == {"type", "title", "status", "detail"}


def test_v1_money_stays_a_number_in_tenge(client, h):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "G", "kind": "current", "balance": 1234.5})
    assert r.json()["balance"] == 1234.5
