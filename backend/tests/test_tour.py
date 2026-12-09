"""The guided tour: shown once per person, remembered on the server."""

def _register(client, email):
    r = client.post("/api/v1/auth/register", json={"email": email, "name": "Тур", "password": "Sup3r-long-pass!", "consent": True})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.cookies['session']}"}, r.json()["user"]


def test_tour_is_remembered_and_reset_with_the_data(client):
    h, user = _register(client, "tour@example.com")
    assert user["tourDone"] is False
    assert client.patch("/api/v1/me", json={"tourDone": True}, headers=h).json()["tourDone"] is True
    # another change leaves it alone, and it cannot be switched back
    assert client.patch("/api/v1/me", json={"city": "Астана"}, headers=h).json()["tourDone"] is True
    assert client.patch("/api/v1/me", json={"tourDone": False}, headers=h).status_code == 422
    assert client.delete("/api/v1/me", headers=h).status_code == 200
    r = client.post("/api/v1/auth/login", json={"email": "tour@example.com", "password": "Sup3r-long-pass!"})
    assert r.json()["user"]["tourDone"] is False
