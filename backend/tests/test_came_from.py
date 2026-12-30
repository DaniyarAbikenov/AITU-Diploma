"""The label of the link that brought a person (core/came_from.py): kept at sign-up, counted on the administrator's page."""
import uuid

import pytest
from sqlalchemy import select

from app.core.came_from import clean
from app.core.db import SessionLocal
from app.models import User
from tests.test_admin_tools import person
from tests.test_telegram_app import miniapp, signed, tg_id  # noqa: F401 (a fixture)

API = "/api/v1"


@pytest.mark.parametrize("raw, kept", [("instagram", "instagram"), (" TikTok ", "tiktok"), ("chat_1-kk", "chat_1-kk"), ("", None), (None, None),
                                       ("a b", None), ("<script>", None), ("https://x.kz", None), ("x" * 33, None), ("инста", None)])
def test_only_a_short_label_is_kept(raw, kept):
    assert clean(raw) == kept


def register(client, **extra) -> str:
    email = f"src-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест", "consent": True, **extra})
    assert r.status_code == 201, r.text
    return email


def came(email: str) -> str | None:
    with SessionLocal() as db:
        return db.scalar(select(User.came_from).where(User.email == email))


def test_the_label_is_saved_and_a_bad_one_does_not_stop_the_sign_up(client):
    assert came(register(client, cameFrom="Instagram")) == "instagram"
    assert came(register(client, cameFrom="<b>?</b>")) is None
    assert came(register(client)) is None


def test_the_mini_app_saves_it_too(client, miniapp):  # noqa: F811
    r = client.post(f"{API}/auth/telegram/register", json={"initData": signed(tg_id()), "consent": True, "cameFrom": "tiktok"})
    assert r.status_code == 201 and came(r.json()["user"]["email"]) == "tiktok"


def test_the_administrator_sees_sign_ups_by_source(client):
    label = f"s{uuid.uuid4().hex[:8]}"
    register(client, cameFrom=label)
    register(client, cameFrom=label)
    rows = client.get(f"{API}/admin/dashboard", headers=person(client, "admin")["h"]).json()["sources"]
    assert {"source": label, "people": 2, "withData": 0} in rows
