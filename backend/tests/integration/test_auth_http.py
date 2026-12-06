"""HTTP integration tests. Only isolated QA schema; TV5 test adapter never runtime."""
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.security import digest_token
from app.database.models import AuthSession, SecurityLog
from app.database.session import get_db
from app.modules.auth.router import router
from app.modules.auth.schemas import LoginRequest
from app.modules.auth.service import AuthService, PasswordAuthenticated
from .test_database import db, qa_connection  # noqa: F401
from .test_auth_service import PASSWORD, TestOnlySecurity, account, ctx

ORIGIN = "http://localhost:5173"
HEADERS = {"Origin": ORIGIN, "X-CSRF-Guard": "1"}
COOKIE = "secureauth_session"


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.delenv("AUTH_ALLOWED_ORIGINS", raising=False)
    app = FastAPI()
    app.include_router(router)
    app.state.auth_security = TestOnlySecurity()

    def qa_db():
        yield db

    app.dependency_overrides[get_db] = qa_db
    with TestClient(app, base_url="http://localhost:8000", client=("127.0.0.1", 50000)) as c:
        yield c


def post(client, path, payload):
    return client.post("/api/auth/" + path, json=payload, headers=HEADERS)


def login(client, name, password=PASSWORD):
    return post(client, "login", {"username": name, "password": password})


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code
    assert str(UUID(body["request_id"])) == body["request_id"]
    assert response.headers["X-Request-ID"] == body["request_id"]
    assert response.headers["Cache-Control"] == "no-store"
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("headers", [
    {}, {"Origin": ORIGIN}, {"Origin": "http://evil.example", "X-CSRF-Guard": "1"},
    {"Origin": ORIGIN, "X-CSRF-Guard": "0"},
])
def test_csrf_before_media_and_schema(client, headers):
    r = client.post("/api/auth/login", content="not json", headers=headers)
    assert_error(r, 403, "CSRF_REJECTED")


def test_media_type_before_schema(client):
    r = client.post("/api/auth/login", content="not json", headers=HEADERS)
    assert_error(r, 415, "UNSUPPORTED_MEDIA_TYPE")


def test_invalid_json_sanitized(client):
    secret = "sensitive-invalid-json"
    r = client.post("/api/auth/login", content=secret,
        headers={**HEADERS, "Content-Type": "application/json"})
    assert_error(r, 422, "VALIDATION_ERROR")
    assert secret not in r.text and r.json()["errors"]


def test_extra_field_and_password_not_echoed(client):
    secret = "SENSITIVE-FIELD-NAME"
    r = post(client, "login", {"username": "abc", "password": PASSWORD, secret: "private"})
    assert_error(r, 422, "VALIDATION_ERROR")
    assert secret not in r.text and PASSWORD not in r.text and "private" not in r.text


def test_register_no_auto_login(client):
    name = "qa_" + uuid4().hex
    r = post(client, "register", {"username": name, "email": f"{name}@example.com", "password": PASSWORD})
    assert r.status_code == 201, r.text
    assert set(r.json()) == {"id", "username", "email"}
    assert r.json()["username"] == name and "set-cookie" not in r.headers
    assert PASSWORD not in r.text and r.headers["Cache-Control"] == "no-store"


def test_duplicate_register(client):
    name = "qa_" + uuid4().hex
    payload = {"username": name, "email": f"{name}@example.com", "password": PASSWORD}
    assert post(client, "register", payload).status_code == 201
    assert_error(post(client, "register", payload), 409, "ACCOUNT_CONFLICT")


def test_password_cookie_me_and_no_sliding(client, db):
    user_id, name = account(db)
    r = login(client, name)
    assert r.status_code == 200, r.text
    token = client.cookies[COOKIE]
    assert len(token) == 43 and token not in r.text
    assert r.json()["user"]["auth_level"] == "PASSWORD"
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header and "path=/" in header
    assert "domain=" not in header and "; secure" not in header and "expires=" in header
    with db.begin():
        expires = db.get(AuthSession, digest_token(token)).expires_at
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["id"] == str(user_id)
    assert "set-cookie" not in me.headers and token not in me.text
    with db.begin():
        assert db.get(AuthSession, digest_token(token)).expires_at == expires


def test_production_cookie(client, db, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setenv("AUTH_ALLOWED_ORIGINS", "https://auth.example.com")
    _, name = account(db)
    r = client.post("https://auth.example.com/api/auth/login", json={"username": name, "password": PASSWORD},
                    headers={"Origin": "https://auth.example.com", "X-CSRF-Guard": "1"})
    assert r.status_code == 200, r.text
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("__Host-secureauth_session=") and "; Secure" in cookie
    assert "Domain=" not in cookie and "Path=/" in cookie


def test_otp_required_never_sets_session_cookie(client, db):
    _, name = account(db, "ENABLED")
    r = login(client, name)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "OTP_REQUIRED" and body["two_factor_required"] is True
    assert len(body["challenge_id"]) == 43 and 1 <= body["expires_in"] <= 120
    assert "set-cookie" not in r.headers
    assert_error(post(client, "verify-otp", {"challenge_id": body["challenge_id"], "otp": "000001"}),
                 503, "SERVICE_UNAVAILABLE")


def test_wrong_password(client, db):
    _, name = account(db)
    assert_error(login(client, name, "wrong"), 401, "INVALID_CREDENTIALS")


def test_blocked_retry_header(client):
    client.app.state.auth_security = TestOnlySecurity(blocked=True)
    r = login(client, "qa_missing")
    assert_error(r, 429, "RATE_LIMITED")
    assert r.headers["Retry-After"] == str(r.json()["retry_after"]) == "60"


@pytest.mark.parametrize("path", ["register", "login"])
def test_no_adapter_fail_closed(client, path):
    client.app.state.auth_security = None
    name = "qa_" + uuid4().hex
    payload = {"username": name, "password": PASSWORD}
    if path == "register":
        payload["email"] = f"{name}@example.com"
    assert_error(post(client, path, payload), 503, "SERVICE_UNAVAILABLE")


def test_active_session_conflict(client, db):
    _, name = account(db)
    assert login(client, name).status_code == 200
    assert_error(login(client, name), 409, "ALREADY_AUTHENTICATED")
    new = "qa_" + uuid4().hex
    assert_error(post(client, "register", {"username": new, "email": f"{new}@example.com", "password": PASSWORD}),
                 409, "ALREADY_AUTHENTICATED")
    assert_error(post(client, "verify-otp", {"challenge_id": "a" * 43, "otp": "000001"}),
                 409, "ALREADY_AUTHENTICATED")


def test_me_without_cookie(client):
    assert_error(client.get("/api/auth/me"), 401, "UNAUTHENTICATED")


def test_logout_revokes_only_presented_session(client, db):
    _, name = account(db)
    assert login(client, name).status_code == 200
    token = client.cookies[COOKIE]
    other = AuthService(db, TestOnlySecurity()).login(LoginRequest(username=name, password=PASSWORD), ctx())
    assert isinstance(other, PasswordAuthenticated)
    r = post(client, "logout", {})
    assert r.status_code == 204 and r.content == b""
    assert "max-age=0" in r.headers["set-cookie"].lower()
    with db.begin():
        assert db.get(AuthSession, digest_token(token)).revoked_at is not None
        assert db.get(AuthSession, digest_token(other.session.token)).revoked_at is None
        assert db.scalar(select(SecurityLog.event_type).where(
            SecurityLog.request_id == UUID(r.headers["X-Request-ID"]))) == "LOGOUT_SUCCESS"
    assert_error(client.get("/api/auth/me"), 401, "UNAUTHENTICATED")
    assert post(client, "logout", {}).status_code == 204


def test_logout_audit_failure_preserves_cookie_and_session(client, db):
    _, name = account(db)
    assert login(client, name).status_code == 200
    token = client.cookies[COOKIE]
    client.app.state.auth_security = TestOnlySecurity(fail_event="LOGOUT_SUCCESS")
    assert_error(post(client, "logout", {}), 503, "SERVICE_UNAVAILABLE")
    assert client.cookies[COOKIE] == token
    with db.begin():
        assert db.get(AuthSession, digest_token(token)).revoked_at is None


def test_request_id_server_generated(client):
    r = client.get("/api/auth/me", headers={"X-Request-ID": "untrusted-value"})
    assert_error(r, 401, "UNAUTHENTICATED")
    assert r.headers["X-Request-ID"] != "untrusted-value"
