"""«Onboarded» is kept on the server: a new device or a new Telegram window does not start the first-run steps over."""
from tests.conftest import API
from tests.test_telegram_app import miniapp, signed, tg_id  # noqa: F401


def session_of(client, h):
    return client.get(f"{API}/auth/session", headers=h).json()["onboarded"]


def test_a_new_person_is_not_onboarded_until_they_finish_or_skip(client, new_user):
    assert session_of(client, new_user) is False
    assert client.post(f"{API}/me/onboarded", headers=new_user, json={}).status_code == 200
    assert session_of(client, new_user) is True
    assert client.post(f"{API}/me/onboarded", headers=new_user, json={}).status_code == 200  # again: nothing changes


def test_an_account_means_the_steps_were_made(client, new_user):
    assert session_of(client, new_user) is False
    r = client.post(f"{API}/accounts", headers=new_user, json={"bank": "Kaspi", "name": "Карта", "kind": "current"})
    assert r.status_code in (200, 201), r.text
    assert session_of(client, new_user) is True


def test_telegram_window_opened_again_stays_onboarded(client, miniapp):  # noqa: F811
    uid = tg_id()
    first = client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": True})
    assert first.status_code == 201 and first.json()["onboarded"] is False
    h = {"Authorization": "Bearer " + first.json()["token"]}
    assert client.post(f"{API}/me/onboarded", headers=h, json={}).status_code == 200
    again = client.post(f"{API}/auth/telegram", json={"initData": signed(uid)}).json()
    assert again["status"] == "signed_in" and again["auth"]["onboarded"] is True
