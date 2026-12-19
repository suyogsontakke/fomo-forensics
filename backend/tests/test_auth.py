from __future__ import annotations

import time

import jwt

from .conftest import INVITE, PASSWORD, Api


def test_register_login_me_logout_cycle(env):
    _, client, s = env
    api = Api(client, s).signup("cycle_user")
    me = client.get("/api/auth/me", headers=api.h())
    assert me.status_code == 200 and me.json()["username"] == "cycle_user"
    assert client.post("/api/auth/logout", headers=api.h()).status_code == 204
    r = client.get("/api/auth/me", headers=api.h())
    assert r.status_code == 401 and r.json()["error"]["code"] == "SESSION_REVOKED"


def test_login_contract(env):
    _, client, s = env
    Api(client, s).signup("contract_user")
    r = client.post("/api/auth/login", json={"username": "contract_user", "password": PASSWORD})
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 3600 and body["access_token"]


def test_invite_and_duplicates_and_weak_password(env):
    _, client, _ = env
    bad = client.post("/api/auth/register", json={"username": "x_user", "password": PASSWORD, "invite_code": "nope"})
    assert bad.status_code == 403 and bad.json()["error"]["code"] == "INVALID_INVITE"
    ok = client.post("/api/auth/register", json={"username": "dupe", "password": PASSWORD, "invite_code": INVITE})
    assert ok.status_code == 201 and "password" not in ok.text
    dup = client.post("/api/auth/register", json={"username": "DUPE", "password": PASSWORD, "invite_code": INVITE})
    assert dup.status_code == 409
    weak = client.post("/api/auth/register", json={"username": "weak", "password": "short", "invite_code": INVITE})
    assert weak.status_code == 422


def test_wrong_password_is_generic(env):
    _, client, s = env
    Api(client, s).signup("gen_user")
    a = client.post("/api/auth/login", json={"username": "gen_user", "password": "wrong password!!"})
    b = client.post("/api/auth/login", json={"username": "no_such_user", "password": "wrong password!!"})
    assert a.status_code == b.status_code == 401
    assert a.json()["error"] == b.json()["error"]


def test_tampered_and_expired_tokens(env):
    _, client, s = env
    api = Api(client, s).signup("tok_user")
    claims = jwt.decode(api.token, options={"verify_signature": False})
    forged = jwt.encode(claims, "not-the-secret-" * 4, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    expired = jwt.encode({**claims, "exp": int(time.time()) - 10}, s.JWT_SECRET, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    none_alg = jwt.encode(claims, None, algorithm="none")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {none_alg}"}).status_code == 401


def test_login_rate_limited(env):
    app, client, _ = env
    app.state.auth_rate_limit = 3
    codes = [client.post("/api/auth/login", json={"username": "u", "password": "p"}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3] == 429
    r = client.post("/api/auth/login", json={"username": "u", "password": "p"})
    assert r.json()["error"]["code"] == "RATE_LIMITED" and "Retry-After" in r.headers


def test_registration_can_be_disabled(env):
    app, client, _ = env
    app.state.settings.ENABLE_REGISTRATION = False
    try:
        r = client.post("/api/auth/register", json={"username": "late", "password": PASSWORD, "invite_code": INVITE})
        assert r.status_code == 403 and r.json()["error"]["code"] == "REGISTRATION_DISABLED"
    finally:
        app.state.settings.ENABLE_REGISTRATION = True
