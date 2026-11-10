import jwt

from app.core.config import get_settings
from app.models.user import User
from app.security.passwords import validate_password_strength
from tests.conftest import PASSWORD, login

import pytest


def test_login_success_returns_token_and_user(client, users):
    r = login(client, "officer1")
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["user"]["role"] == "officer"
    assert "password" not in str(body).lower()


def test_login_username_case_insensitive(client, users):
    assert login(client, "OFFICER1").status_code == 200


def test_wrong_password_and_unknown_user_same_response(client, users):
    a = login(client, "officer1", "wrong-password-X1!")
    b = login(client, "ghost", "wrong-password-X1!")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_inactive_user_cannot_login(client, db, users):
    users["officer"].is_active = False
    db.commit()
    assert login(client, "officer1").status_code == 401


def test_lockout_after_repeated_failures(client, users):
    for _ in range(get_settings().max_failed_logins):
        assert login(client, "officer1", "bad-password-1A!").status_code == 401
    assert (
        login(client, "officer1").status_code == 423
    )  # even the right password is refused


def test_success_resets_failed_counter(client, db, users):
    login(client, "officer1", "bad-password-1A!")
    login(client, "officer1")
    db.expire_all()
    assert db.query(User).filter_by(username="officer1").one().failed_attempts == 0


def test_me_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer junk"}
        ).status_code
        == 401
    )


def test_me_returns_profile(client, auth):
    r = client.get("/api/v1/auth/me", headers=auth("reviewer"))
    assert r.status_code == 200 and r.json()["username"] == "reviewer1"


def test_logout_revokes_token(client, auth):
    h = auth("officer")
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 204
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_forged_and_alg_none_tokens_rejected(client, users):
    s = get_settings()
    claims = {
        "sub": str(users["admin"].id),
        "role": "admin",
        "jti": "x",
        "iss": s.jwt_issuer,
        "iat": 1,
        "exp": 9999999999,
    }
    forged = jwt.encode(
        claims, "attacker-key-attacker-key-attacker-key", algorithm="HS256"
    )
    none_tok = jwt.encode(claims, key=None, algorithm="none")
    for t in (forged, none_tok):
        assert (
            client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {t}"}
            ).status_code
            == 401
        )


def test_expired_token_rejected(client, users):
    s = get_settings()
    claims = {
        "sub": str(users["admin"].id),
        "role": "admin",
        "jti": "y",
        "iss": s.jwt_issuer,
        "iat": 1,
        "exp": 2,
    }
    t = jwt.encode(claims, s.secret_key, algorithm="HS256")
    assert (
        client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {t}"}
        ).status_code
        == 401
    )


def test_deactivated_user_token_stops_working(client, db, auth, users):
    h = auth("officer")
    users["officer"].is_active = False
    db.commit()
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_change_password_flow(client, auth):
    h = auth("officer")
    new = "An0ther!Strong#Pw"
    bad = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": "nope", "new_password": new},
    )
    assert bad.status_code == 400
    weak = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": PASSWORD, "new_password": "short"},
    )
    assert weak.status_code == 422
    ok = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": PASSWORD, "new_password": new},
    )
    assert ok.status_code == 204
    assert login(client, "officer1", new).status_code == 200
    assert login(client, "officer1", PASSWORD).status_code == 401


def test_password_policy():
    assert validate_password_strength(PASSWORD)
    for weak in (
        "short1A!",
        "alllowercase1234!",
        "ALLUPPERCASE1234!",
        "NoDigitsHere!!!!",
        "NoSymbols12345Aa",
    ):
        with pytest.raises(ValueError):
            validate_password_strength(weak)


def test_password_stored_as_argon2(db, users):
    assert users["officer"].password_hash.startswith("$argon2id$")


def test_login_rate_limit(client, users, monkeypatch):
    monkeypatch.setenv("LOGIN_RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    try:
        codes = [login(client, "officer1").status_code for _ in range(5)]
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]
