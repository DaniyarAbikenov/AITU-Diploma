"""Sign-in with a passkey: a software authenticator (ES256, no attestation) plays the device. The checks are the library's;
here is what the app adds: off by default, one-time challenges, one person's keys, the session after the sign-in."""
import base64
import hashlib
import json
import os
import uuid

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.config import settings
from tests.conftest import API

ORIGIN = "https://navigator.test"


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class Device:
    """What a phone does: makes a key pair, answers a registration and a sign-in."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(32)
        self.counter = 0

    def _client(self, kind: str, options: dict, origin: str = ORIGIN) -> bytes:
        return json.dumps({"type": kind, "challenge": options["challenge"], "origin": origin, "crossOrigin": False}).encode()

    def register(self, options: dict, origin: str = ORIGIN) -> dict:
        nums = self.key.public_key().public_numbers()
        cose = {1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")}
        rp = hashlib.sha256(options["rp"]["id"].encode()).digest()
        data = (rp + bytes([0x45]) + self.counter.to_bytes(4, "big") + bytes(16) + len(self.cred_id).to_bytes(2, "big")
                + self.cred_id + cbor2.dumps(cose))
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data})
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64(self._client("webauthn.create", options, origin)),
                             "attestationObject": b64(att), "transports": ["internal"]},
                "clientExtensionResults": {}}

    def sign_in(self, options: dict, origin: str = ORIGIN, counter: int | None = None) -> dict:
        self.counter = self.counter + 1 if counter is None else counter
        rp = hashlib.sha256(options["rpId"].encode()).digest()
        data = rp + bytes([0x05]) + self.counter.to_bytes(4, "big")
        client = self._client("webauthn.get", options, origin)
        sig = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64(client), "authenticatorData": b64(data), "signature": b64(sig),
                             "userHandle": None},
                "clientExtensionResults": {}}


@pytest.fixture()
def on(monkeypatch):
    monkeypatch.setattr(settings, "passkeys_enabled", True)
    monkeypatch.setattr(settings, "passkey_origins", [ORIGIN])
    monkeypatch.setattr(settings, "passkey_rp_id", "navigator.test")


def person(client):
    email = f"pk-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.cookies['session']}"}


def add(client, h, device, name="Мой телефон"):
    o = client.post(f"{API}/auth/passkeys/options", headers=h)
    assert o.status_code == 200, o.text
    body = o.json()
    return client.post(f"{API}/auth/passkeys", headers=h, json={
        "challengeId": body["challengeId"], "credential": device.register(body["options"]), "name": name})


def sign_in(client, device, **kw):
    o = client.post(f"{API}/auth/passkey/options").json()
    return client.post(f"{API}/auth/passkey/login", json={
        "challengeId": o["challengeId"], "credential": device.sign_in(o["options"], **kw)})


def test_everything_is_404_while_off(client, new_user):
    assert client.get(f"{API}/auth/passkeys", headers=new_user).json() == {"enabled": False, "items": []}
    assert client.post(f"{API}/auth/passkey/options").status_code == 404


def test_add_list_sign_in_remove(client, on):
    email, h = person(client)
    d = Device()
    r = add(client, h, d)
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "Мой телефон"
    assert [x["name"] for x in client.get(f"{API}/auth/passkeys", headers=h).json()["items"]] == ["Мой телефон"]

    s = sign_in(client, d)
    assert s.status_code == 200, s.text
    assert s.json()["user"]["email"] == email
    assert "session" in s.cookies
    me = client.get(f"{API}/me", headers={"Authorization": f"Bearer {s.cookies['session']}"})
    assert me.json()["email"] == email
    assert client.get(f"{API}/auth/passkeys", headers=h).json()["items"][0]["lastUsedAt"]

    pid = client.get(f"{API}/auth/passkeys", headers=h).json()["items"][0]["id"]
    assert client.delete(f"{API}/auth/passkeys/{pid}", headers=h).status_code == 200
    assert sign_in(client, d).status_code == 401


def test_a_challenge_works_once(client, on):
    _, h = person(client)
    d = Device()
    add(client, h, d)
    o = client.post(f"{API}/auth/passkey/options").json()
    answer = {"challengeId": o["challengeId"], "credential": d.sign_in(o["options"])}
    assert client.post(f"{API}/auth/passkey/login", json=answer).status_code == 200
    assert client.post(f"{API}/auth/passkey/login", json=answer).status_code == 400


def test_a_wrong_site_or_a_replayed_counter_is_refused(client, on):
    _, h = person(client)
    d = Device()
    add(client, h, d)
    assert sign_in(client, d, origin="https://evil.test").status_code == 401
    assert sign_in(client, d).status_code == 200
    assert sign_in(client, d, counter=1).status_code == 401  # the counter went back: a cloned key


def test_a_key_of_another_device_does_not_sign_in(client, on):
    _, h = person(client)
    add(client, h, Device())
    assert sign_in(client, Device()).status_code == 401


def test_the_same_key_is_not_added_twice_and_not_to_two_people(client, on):
    _, h1 = person(client)
    _, h2 = person(client)
    d = Device()
    assert add(client, h1, d).status_code == 201
    # the device refuses a second registration for the same account (excludeCredentials); a forced one is a conflict
    assert add(client, h2, d).status_code == 409


def test_one_person_cannot_remove_anothers_key(client, on):
    _, h1 = person(client)
    _, h2 = person(client)
    add(client, h1, Device())
    pid = client.get(f"{API}/auth/passkeys", headers=h1).json()["items"][0]["id"]
    assert client.delete(f"{API}/auth/passkeys/{pid}", headers=h2).status_code == 404
    assert len(client.get(f"{API}/auth/passkeys", headers=h1).json()["items"]) == 1


def test_a_registration_challenge_is_not_a_sign_in_challenge(client, on):
    _, h = person(client)
    d = Device()
    o = client.post(f"{API}/auth/passkeys/options", headers=h).json()
    r = client.post(f"{API}/auth/passkey/login", json={"challengeId": o["challengeId"], "credential": d.sign_in({
        "challenge": o["options"]["challenge"], "rpId": "navigator.test"})})
    assert r.status_code == 400


def test_erasing_the_data_removes_the_keys_and_the_export_hides_them(client, on):
    _, h = person(client)
    add(client, h, Device())
    data = client.get(f"{API}/me/export", headers=h).json()["tables"]
    uid = data["users"][0]["id"]
    exported = data["passkey_credentials"]
    assert exported and "public_key" not in exported[0] and "credential_id" not in exported[0]
    assert client.delete(f"{API}/me", headers=h).status_code == 200
    from sqlalchemy import func, select

    from app.core.db import SessionLocal
    from app.models import PasskeyCredential

    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(PasskeyCredential).where(PasskeyCredential.user_id == uid)) == 0
