from __future__ import annotations

from sqlalchemy import text

from app.core.security import create_access_token
from tests.helpers import ADMIN_PASSWORD, ADMIN_USERNAME, assert_error, login, register_user


def test_health_and_unified_errors(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "code": 0,
        "message": "success",
        "data": {"status": "ok", "env": "test", "version": "1.0.0"},
    }
    assert "x-request-id" in response.headers

    response = client.get("/does-not-exist")
    assert_error(response, 3001, 404)
    response = client.get("/api/auth/me")
    assert_error(response, 2001, 401)
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert_error(response, 2001, 401)
    response = client.get("/api/tickets")
    assert_error(response, 2001, 401)


def test_login_me_and_logout_revocation(client):
    response = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": "bad"})
    assert_error(response, 2001, 401)

    headers = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    me = client.get("/api/auth/me", headers=headers).json()["data"]
    assert me["username"] == ADMIN_USERNAME
    assert "admin" in me["roles"]
    assert "user:manage" in me["permissions"]

    response = client.post("/api/auth/logout", headers=headers)
    assert response.status_code == 200 and response.json()["code"] == 0
    assert_error(client.get("/api/auth/me", headers=headers), 2005, 401)
    # 重新登录不受影响
    login(client, ADMIN_USERNAME, ADMIN_PASSWORD)


def test_expired_token_returns_2002(client):
    headers = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    me = client.get("/api/auth/me", headers=headers).json()["data"]
    settings = client.app.state.settings
    expired, _ = create_access_token(
        me["id"], settings.jwt_secret.get_secret_value(), -1
    )
    body = assert_error(
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}),
        2002,
        401,
    )
    assert "过期" in body["message"]


def test_register_rbac_duplicate_and_password_policy(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    user = register_user(client, admin, "normal1")
    assert user["roles"] == ["user"]
    assert "ticket:create" in user["permissions"]
    assert "knowledge:write" not in user["permissions"]

    user_headers = login(client, "normal1", "User@123456")
    response = client.post(
        "/api/auth/register",
        headers=user_headers,
        json={"username": "normal2", "password": "User@123456", "role": "user"},
    )
    assert_error(response, 2003, 403)

    response = client.post(
        "/api/auth/register",
        headers=admin,
        json={"username": "normal1", "password": "User@123456", "role": "user"},
    )
    assert_error(response, 3002)
    response = client.post(
        "/api/auth/register",
        headers=admin,
        json={"username": "shortpw", "password": "1234567", "role": "user"},
    )
    assert_error(response, 1001)
    response = client.post(
        "/api/auth/login",
        json={"username": "normal1", "password": "User@123456", "extra": True},
    )
    assert_error(response, 1001)


def test_disabled_account_is_rejected_for_login_and_existing_token(client, sync_engine):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    register_user(client, admin, "normal1")
    user_headers = login(client, "normal1", "User@123456")
    with sync_engine.begin() as connection:
        connection.execute(
            text("UPDATE users SET status = 0 WHERE username = :username"),
            {"username": "normal1"},
        )
    response = client.post(
        "/api/auth/login", json={"username": "normal1", "password": "User@123456"}
    )
    assert_error(response, 2004, 403)
    assert_error(client.get("/api/auth/me", headers=user_headers), 2004, 403)


def test_cors_preflight_allows_configured_origin(client):
    allowed = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    denied = client.options(
        "/health",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers
