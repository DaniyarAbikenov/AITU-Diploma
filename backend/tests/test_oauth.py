"""Sign-in with Google: the trip (state, cookie, ticket), what happens to accounts on the same address, the ID token checks."""
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import PasskeyCredential, User, UserIdentity
from app.services import oauth
from tests.conftest import API
from tests.test_email_auth import PASSWORD, register

GOOGLE = f"{API}/auth/oauth/google"


@pytest.fixture()
def google(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "cid.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "google_client_secret", "gsecret")
    monkeypatch.setattr(settings, "app_url", "https://navigator.test")
    monkeypatch.setattr(settings, "require_consent", True)
    answer = {}
    monkeypatch.setattr(oauth, "fetch_claims", lambda p, code, state: answer["claims"])

    def as_google(email, sub=None, name="Аня Гугл"):
        answer["claims"] = oauth.Claims(subject=sub or f"sub-{uuid.uuid4().hex}", email=email, name=name)
        return answer["claims"].subject

    return as_google


def trip(client, as_google, email, sub=None, headers=None):
    """Start, come back from Google as `email`: the callback answer and the Set-Cookie session if any."""
    r = client.get(f"{GOOGLE}/start", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("https://accounts.google.com/")
    q = parse_qs(urlsplit(r.headers["location"]).query)
    assert q["code_challenge_method"] == ["S256"] and q["redirect_uri"] == ["https://navigator.test/api/v1/auth/oauth/google/callback"]
    state = q["state"][0]
    subject = as_google(email, sub)
    back = client.get(f"{GOOGLE}/callback", params={"code": "c", "state": state}, headers={"Cookie": f"oauth_state={state}"},
                      follow_redirects=False)
    return back, subject, state


def new_email():
    return f"g-{uuid.uuid4().hex[:8]}@example.com"


def identity(sub):
    with SessionLocal() as db:
        return db.scalar(select(UserIdentity.user_id).where(UserIdentity.provider == "google", UserIdentity.subject == sub))


def test_off_without_settings(client):
    assert client.get(f"{GOOGLE}/start", follow_redirects=False).status_code == 404
    assert client.get(f"{API}/features/public").json()["oauth"] == []


def test_a_new_person_gives_consent_then_gets_an_account_and_returns_by_the_identity(client, google):
    email = new_email()
    back, sub, _ = trip(client, google, email)
    assert back.status_code == 303 and back.headers["location"].startswith("/oauth-consent?ticket=")
    ticket = back.headers["location"].split("ticket=")[1]
    assert identity(sub) is None  # nothing exists before the consent
    assert client.post(f"{API}/auth/oauth/complete", json={"ticket": ticket, "consent": False}).status_code == 422
    r = client.post(f"{API}/auth/oauth/complete", json={"ticket": ticket, "consent": True})
    assert r.status_code == 201 and r.json()["user"]["email"] == email and r.json()["user"]["emailVerified"] is True
    assert identity(sub) is not None
    assert client.post(f"{API}/auth/oauth/complete", json={"ticket": ticket, "consent": True}).status_code == 400  # one use
    again, _, _ = trip(client, google, email, sub=sub)
    assert again.headers["location"] == "/navigator" and again.cookies.get("session")


def test_a_proved_account_on_that_address_is_connected(client, google):
    email, _ = register(client)
    with SessionLocal() as db:
        db.execute(User.__table__.update().where(User.email == email).values(email_verified_at=User.created_at))
        db.commit()
    back, sub, _ = trip(client, google, email)
    assert back.headers["location"] == "/navigator" and back.cookies.get("session")
    assert identity(sub) is not None
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200  # password kept


def test_an_unproved_account_is_taken_back_by_the_owner_of_the_mailbox(client, google):
    email, squatter = register(client)
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == email))
        db.add(PasskeyCredential(user_id=uid, credential_id=b"g1", public_key=b"k", sign_count=0, name="x"))
        db.commit()
    back, sub, _ = trip(client, google, email)
    assert back.headers["location"] == "/navigator" and identity(sub) == uid
    assert client.get(f"{API}/me", headers=squatter).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(PasskeyCredential.id).where(PasskeyCredential.user_id == uid)) is None


def test_the_cookie_must_match_and_a_trip_is_used_once(client, google):
    r = client.get(f"{GOOGLE}/start", follow_redirects=False)
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    google(new_email())
    other = client.get(f"{GOOGLE}/callback", params={"code": "c", "state": state}, headers={"Cookie": "oauth_state=someone-else"}, follow_redirects=False)
    assert other.headers["location"] == "/login?oauth=failed"
    ok, _, _ = trip(client, google, new_email())
    assert "oauth-consent" in ok.headers["location"]
    replay = client.get(f"{GOOGLE}/callback", params={"code": "c", "state": state}, headers={"Cookie": f"oauth_state={state}"}, follow_redirects=False)
    assert replay.headers["location"] == "/login?oauth=failed"  # the state was spent
    none = client.get(f"{GOOGLE}/callback", params={"code": "c", "state": "x"}, follow_redirects=False)
    assert none.headers["location"] == "/login?oauth=failed"
    assert client.get(f"{GOOGLE}/callback", params={"error": "access_denied", "state": state}, follow_redirects=False).headers["location"] == "/login?oauth=denied"


def test_a_signed_in_person_connects_and_disconnects(client, google):
    email, h = register(client)
    r = client.post(f"{API}/me/identities/google/start", headers=h)
    assert r.status_code == 200
    state = parse_qs(urlsplit(r.json()["url"]).query)["state"][0]
    sub = google(email)  # the same address: Google proves it
    back = client.get(f"{GOOGLE}/callback", params={"code": "c", "state": state}, headers={"Cookie": f"oauth_state={state}"}, follow_redirects=False)
    assert back.headers["location"] == "/navigator?tab=profile&section=security"
    assert identity(sub) is not None
    assert client.get(f"{API}/me", headers=h).json()["emailVerified"] is True
    items = client.get(f"{API}/me/identities", headers=h).json()
    assert items["available"] == ["google"] and [i["provider"] for i in items["items"]] == ["google"]
    # the address is proved, so the password can be reset: leaving is allowed
    assert client.delete(f"{API}/me/identities/google", headers=h).status_code == 200
    assert identity(sub) is None
    assert client.delete(f"{API}/me/identities/google", headers=h).status_code == 404


def test_the_last_way_in_stays(client, google):
    back, sub, _ = trip(client, google, new_email())
    ticket = back.headers["location"].split("ticket=")[1]
    r = client.post(f"{API}/auth/oauth/complete", json={"ticket": ticket, "consent": True})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    with SessionLocal() as db:  # an address that was never proved and nothing else: Google is the only way in
        db.execute(User.__table__.update().where(User.email == r.json()["user"]["email"]).values(email_verified_at=None))
        db.commit()
    assert client.delete(f"{API}/me/identities/google", headers=h).status_code == 409


def test_an_identity_of_another_account_is_not_stolen(client, google):
    first, _ = register(client)
    back, sub, _ = trip(client, google, first)  # connected to the first account
    assert identity(sub) is not None
    second, h2 = register(client)
    r = client.post(f"{API}/me/identities/google/start", headers=h2)
    state = parse_qs(urlsplit(r.json()["url"]).query)["state"][0]
    google(second, sub=sub)  # the same Google person
    back = client.get(f"{GOOGLE}/callback", params={"code": "c", "state": state}, headers={"Cookie": f"oauth_state={state}"}, follow_redirects=False)
    assert back.headers["location"] == "/navigator?tab=profile&section=security&oauth=taken"
    with SessionLocal() as db:
        assert db.scalar(select(UserIdentity.user_id).where(UserIdentity.subject == sub)) != db.scalar(select(User.id).where(User.email == second))


# --- the ID token itself ---------------------------------------------------

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWKS = {"keys": [{**jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True), "kid": "k1", "alg": "RS256", "use": "sig"}]}


def token(monkeypatch, nonce="n1", **over):
    monkeypatch.setattr(settings, "google_client_id", "cid")
    now = int(time.time())
    claims = {"iss": "https://accounts.google.com", "aud": "cid", "sub": "123", "iat": now, "exp": now + 600, "nonce": nonce,
              "email": "A@Example.com", "email_verified": True, "name": "Аня", **over}
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": "k1"})


def test_a_good_token_is_read(monkeypatch):
    c = oauth.check_id_token(oauth.GOOGLE, token(monkeypatch), "n1", JWKS)
    assert (c.subject, c.email, c.name) == ("123", "a@example.com", "Аня")


@pytest.mark.parametrize("over", [{"aud": "other"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "nope"},
                                  {"email_verified": False}, {"email": None}, {"sub": None}])
def test_a_bad_token_is_refused(monkeypatch, over):
    from app.core.errors import ApiError

    with pytest.raises(ApiError):
        oauth.check_id_token(oauth.GOOGLE, token(monkeypatch, **over), "n1", JWKS)


def test_a_token_signed_by_another_key_or_with_none_is_refused(monkeypatch):
    from app.core.errors import ApiError

    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode({"iss": "https://accounts.google.com", "aud": "cid", "sub": "1", "iat": 1, "exp": int(time.time()) + 600, "nonce": "n1",
                         "email": "a@b.co", "email_verified": True}, other, algorithm="RS256", headers={"kid": "k1"})
    monkeypatch.setattr(settings, "google_client_id", "cid")
    for bad in (forged, jwt.encode({"aud": "cid", "sub": "1"}, "", algorithm="none")):
        with pytest.raises(ApiError):
            oauth.check_id_token(oauth.GOOGLE, bad, "n1", JWKS)
