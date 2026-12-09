"""Profile contact fields and the person's own sessions: list, end one, end the others, end all."""
from tests.conftest import API


def _login(client, email, password):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password}, headers={"user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def test_profile_contact_fields(client, new_user):
    h = new_user
    r = client.patch(f"{API}/me", json={"phone": "+7 700 123 45 67", "language": "kk"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["phone"] == "+7 700 123 45 67" and r.json()["language"] == "kk"
    assert client.patch(f"{API}/me", json={"phone": "abc"}, headers=h).status_code == 422
    assert client.patch(f"{API}/me", json={"avatar": "data:text/html;base64,AAAA"}, headers=h).status_code == 422
    png = "data:image/png;base64,iVBORw0KGgo="
    assert client.patch(f"{API}/me", json={"avatar": png}, headers=h).json()["avatar"] == png
    assert client.patch(f"{API}/me", json={"avatar": None}, headers=h).json()["avatar"] is None
    assert client.patch(f"{API}/me", json={"phone": ""}, headers=h).json()["phone"] is None


def test_sessions_list_end_one_others_all(client):
    import uuid

    email = f"sess-{uuid.uuid4().hex[:8]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "С"})
    a = _login(client, email, "secret-test-12")
    b = _login(client, email, "secret-test-12")
    rows = client.get(f"{API}/auth/sessions", headers=a).json()
    assert len(rows) == 3 and sum(r["current"] for r in rows) == 1
    assert any(r["device"] == "Chrome · macOS" for r in rows)
    other = next(r["id"] for r in rows if not r["current"])
    assert client.delete(f"{API}/auth/sessions/{other}", headers=a).status_code == 200
    assert client.delete(f"{API}/auth/sessions/nope", headers=a).status_code == 404
    assert client.post(f"{API}/auth/sessions/others", headers=a).status_code == 200
    rows = client.get(f"{API}/auth/sessions", headers=a).json()
    assert len(rows) == 1 and rows[0]["current"]
    assert client.get(f"{API}/me", headers=b).status_code in (200, 401)
    assert client.post(f"{API}/auth/sessions/all", headers=a).status_code == 200
    assert client.get(f"{API}/me", headers=a).status_code == 401


def test_cannot_end_someone_elses_session(client, new_user, auth):
    mine = client.get(f"{API}/auth/sessions", headers=new_user).json()[0]["id"]
    assert client.delete(f"{API}/auth/sessions/{mine}", headers=auth).status_code == 404
    assert client.get(f"{API}/me", headers=new_user).status_code == 200


def test_category_order_is_personal(client, new_user, auth):
    base = [c["id"] for c in client.get(f"{API}/categories", headers=new_user).json()]
    want = list(reversed(base[:4]))
    r = client.put(f"{API}/categories/order", json={"ids": want}, headers=new_user)
    assert r.status_code == 200, r.text
    ids = [c["id"] for c in r.json()]
    assert ids[:4] == want and set(ids) == set(base)
    assert [c["id"] for c in client.get(f"{API}/categories", headers=new_user).json()][:4] == want
    assert [c["id"] for c in client.get(f"{API}/categories", headers=auth).json()] == base  # another person's order is untouched
    assert client.put(f"{API}/categories/order", json={"ids": ["nope"]}, headers=new_user).status_code == 422
    assert client.put(f"{API}/categories/order", json={"ids": [base[0], base[0]]}, headers=new_user).status_code == 422
