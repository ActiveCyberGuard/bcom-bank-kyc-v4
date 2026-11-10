from tests.conftest import PASSWORD

NEW = {
    "username": "new.officer",
    "email": "new.officer@demo.example.com",
    "full_name": "New Officer",
    "role": "officer",
    "password": PASSWORD,
}


def test_admin_can_list_and_create_users(client, auth):
    h = auth("admin")
    assert len(client.get("/api/v1/users", headers=h).json()) == 4
    r = client.post("/api/v1/users", headers=h, json=NEW)
    assert r.status_code == 201 and "password" not in r.json()
    assert client.post("/api/v1/users", headers=h, json=NEW).status_code == 409


def test_create_user_validation(client, auth):
    h = auth("admin")
    assert (
        client.post(
            "/api/v1/users", headers=h, json={**NEW, "password": "weak"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/users", headers=h, json={**NEW, "role": "godmode"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/users", headers=h, json={**NEW, "username": "bad name!"}
        ).status_code
        == 422
    )


def test_non_admins_forbidden_on_user_admin(client, auth):
    for role in ("officer", "reviewer", "compliance"):
        h = auth(role)
        assert client.get("/api/v1/users", headers=h).status_code == 403
        assert client.post("/api/v1/users", headers=h, json=NEW).status_code == 403


def test_unauthenticated_gets_401(client):
    assert client.get("/api/v1/users").status_code == 401
    assert client.get("/api/v1/audit").status_code == 401


def test_admin_update_role_and_deactivate(client, auth, users):
    h = auth("admin")
    uid = users["officer"].id
    r = client.patch(
        f"/api/v1/users/{uid}", headers=h, json={"role": "reviewer", "is_active": False}
    )
    assert (
        r.status_code == 200
        and r.json()["role"] == "reviewer"
        and r.json()["is_active"] is False
    )
    assert (
        client.patch(
            "/api/v1/users/00000000-0000-0000-0000-000000000000",
            headers=h,
            json={"full_name": "Zed Zed"},
        ).status_code
        == 404
    )


def test_admin_cannot_demote_or_deactivate_self(client, auth, users):
    h = auth("admin")
    uid = users["admin"].id
    assert (
        client.patch(
            f"/api/v1/users/{uid}", headers=h, json={"role": "officer"}
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/v1/users/{uid}", headers=h, json={"is_active": False}
        ).status_code
        == 400
    )


def test_admin_unlock(client, auth, users):
    from tests.conftest import login

    for _ in range(5):
        login(client, "officer1", "bad-password-1A!")
    assert login(client, "officer1").status_code == 423
    r = client.post(
        f"/api/v1/users/{users['officer'].id}/unlock", headers=auth("admin")
    )
    assert r.status_code == 200
    assert login(client, "officer1").status_code == 200


def test_access_denied_is_audited(client, auth):
    client.get("/api/v1/users", headers=auth("officer"))
    rows = client.get(
        "/api/v1/audit?action=ACCESS_DENIED", headers=auth("admin")
    ).json()
    assert rows["total"] == 1 and rows["items"][0]["username"] == "officer1"
