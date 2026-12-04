"""TV4 HTTP boundary and isolated PostgreSQL flows (TV6 shared QA file).

HTTP test doubles below never run outside pytest. DB cases reuse the guarded
secureauth_test fixture; they do NOT certify TV5 or TV2 OTP session issuance.
"""
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, settings
from app.database.session import get_db
from app.modules.two_factor import router as routes
from app.modules.two_factor.schemas import LifecycleResponse, SetupResponse, StatusResponse
from app.modules.two_factor.service import LifecycleFailure, LifecycleSucceeded, SetupFailure, SetupSucceeded

ORIGIN = "http://localhost:5173"
HEADERS = {"Origin": ORIGIN, "X-CSRF-Guard": "1"}
COOKIE = "secureauth_session"
TOKEN = "a" * 43  # synthetic only; no real session
POSTS = {"setup": {"password": "test-only"},
         "enable": {"password": "test-only", "otp": "012345"},
         "disable": {"password": "test-only", "otp": "012345"},
         "cancel-setup": {}}


def make_app(monkeypatch, db=None):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.delenv("AUTH_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setattr(settings, "TOTP_ENCRYPTION_KEY", None)
    app = FastAPI()
    app.include_router(routes.router)
    # Boundary cases do not connect to a database; DB flows pass a real QA session.
    def provide_db():
        yield db if db is not None else object()
    app.dependency_overrides[get_db] = provide_db
    return app


@pytest.fixture
def client(monkeypatch):
    app = make_app(monkeypatch)
    with TestClient(app, base_url="http://localhost:8000", client=("127.0.0.1", 50000)) as c:
        yield c


def post(client, path, payload=None, **kwargs):
    return client.post("/api/2fa/" + path, json=POSTS[path] if payload is None else payload,
                       headers=HEADERS, **kwargs)


def assert_headers(r):
    assert r.headers["Cache-Control"] == "no-store"
    assert str(UUID(r.headers["X-Request-ID"])) == r.headers["X-Request-ID"]


def assert_error(r, status, code):
    assert r.status_code == status
    assert r.json()["code"] == code
    assert_headers(r)
    assert r.json()["request_id"] == r.headers["X-Request-ID"]
    assert "set-cookie" not in r.headers


@pytest.mark.parametrize("path", POSTS)
@pytest.mark.parametrize("headers", [{}, {"Origin": ORIGIN},
    {"Origin": "http://evil.example", "X-CSRF-Guard": "1"},
    {"Origin": ORIGIN, "X-CSRF-Guard": "0"}])
def test_csrf_precedes_parsing(client, path, headers):
    assert_error(client.post("/api/2fa/" + path, content="invalid-json", headers=headers), 403, "CSRF_REJECTED")


@pytest.mark.parametrize("path", POSTS)
def test_media_precedes_parsing(client, path):
    assert_error(client.post("/api/2fa/" + path, content="invalid-json", headers=HEADERS), 415, "UNSUPPORTED_MEDIA_TYPE")


@pytest.mark.parametrize("path", POSTS)
def test_validation_never_echoes_input(client, path):
    payload = {**POSTS[path], "sensitive-unknown-field": "SENSITIVE-QA-VALUE"}
    r = post(client, path, payload)
    assert_error(r, 422, "VALIDATION_ERROR")
    assert "sensitive-unknown-field" not in r.text and "SENSITIVE-QA-VALUE" not in r.text


def test_malformed_json_not_echoed(client):
    r = client.post("/api/2fa/setup", content="SENSITIVE-QA-MALFORMED",
                    headers={**HEADERS, "Content-Type": "application/json"})
    assert_error(r, 422, "VALIDATION_ERROR")
    assert "SENSITIVE-QA-MALFORMED" not in r.text


@pytest.mark.parametrize("path", [*POSTS, "status"])
def test_no_cookie(client, path):
    r = client.get("/api/2fa/status") if path == "status" else post(client, path)
    assert_error(r, 401, "UNAUTHENTICATED")


@pytest.mark.parametrize("path", POSTS)
def test_missing_adapter_fail_closed(client, path):
    client.cookies.set(COOKIE, TOKEN)
    client.app.state.two_factor_activation_ready = True  # test only; still no adapter
    assert_error(post(client, path), 503, "SERVICE_UNAVAILABLE")


def test_activation_not_ready_even_with_adapter(client, monkeypatch):
    client.cookies.set(COOKIE, TOKEN)
    client.app.state.auth_security = object()
    def forbidden(*args, **kwargs):
        pytest.fail("Enable must not call service while activation is gated")
    monkeypatch.setattr(routes, "_service", forbidden)
    assert_error(post(client, "enable"), 503, "SERVICE_UNAVAILABLE")


def test_get_status_no_csrf_and_only_public_fields(client, monkeypatch):
    class Double:
        def status(self, *, session_token):
            assert session_token == TOKEN
            return StatusResponse(status="DISABLED", enabled=False)
    monkeypatch.setattr(routes, "_service", lambda db: Double())
    client.cookies.set(COOKIE, TOKEN)
    r = client.get("/api/2fa/status")
    assert r.status_code == 200 and r.json() == {"status": "DISABLED", "enabled": False}
    assert_headers(r)
    assert "set-cookie" not in r.headers


def test_setup_response_not_cached(client, monkeypatch):
    class Double:
        def setup(self, request, context, *, session_token):
            assert session_token == TOKEN and context.ip_address == "127.0.0.1"
            assert request.password.get_secret_value() == "test-only"
            return SetupSucceeded(SetupResponse(qr_code="data:image/png;base64,QA_ONLY", expires_in=300))
    monkeypatch.setattr(routes, "_service", lambda *args: Double())
    client.cookies.set(COOKIE, TOKEN)
    r = post(client, "setup")
    assert r.status_code == 200 and r.json()["status"] == "PENDING"
    assert set(r.json()) == {"status", "qr_code", "algorithm", "digits", "period", "expires_in"}
    assert_headers(r)
    assert "set-cookie" not in r.headers


@pytest.mark.parametrize("path,state", [("enable", "ENABLED"), ("disable", "DISABLED"), ("cancel-setup", "DISABLED")])
def test_cookie_clear_only_after_enable_disable_success(client, monkeypatch, path, state):
    class Double:
        def change(self, request, context, *, session_token):
            assert session_token == TOKEN
            return LifecycleSucceeded(LifecycleResponse(status=state, enabled=state == "ENABLED",
                reauthentication_required=path != "cancel-setup"))
        enable = disable = cancel_setup = change
    monkeypatch.setattr(routes, "_service", lambda *args: Double())
    client.cookies.set(COOKIE, TOKEN)
    client.app.state.two_factor_activation_ready = True
    r = post(client, path)
    assert r.status_code == 200 and r.json()["status"] == state
    assert_headers(r)
    if path == "cancel-setup":
        assert "set-cookie" not in r.headers
    else:
        header = r.headers["set-cookie"].lower()
        assert "max-age=0" in header and "httponly" in header and "samesite=lax" in header
        assert "path=/" in header and "secureauth_session=" in header


@pytest.mark.parametrize("code,status,public", [
    ("SETUP_ALREADY_PENDING",409,"SETUP_ALREADY_PENDING"),
    ("SETUP_NOT_PENDING",409,"SETUP_NOT_PENDING"),
    ("SETUP_EXPIRED",409,"SETUP_EXPIRED"),
    ("TWO_FACTOR_ALREADY_ENABLED",409,"TWO_FACTOR_ALREADY_ENABLED"),
    ("TWO_FACTOR_NOT_ENABLED",409,"TWO_FACTOR_NOT_ENABLED"),
    ("OTP_REPLAY",401,"INVALID_OTP"), ("OTP_AMBIGUOUS",401,"INVALID_OTP"), ("INVALID_OTP",401,"INVALID_OTP"),
    ("RATE_LIMITED",429,"RATE_LIMITED"), ("SERVICE_UNAVAILABLE",503,"SERVICE_UNAVAILABLE"),
])
def test_safe_error_mapping(client, monkeypatch, code, status, public):
    class Double:
        def enable(self, *args, **kwargs):
            return LifecycleFailure(code, 60 if code == "RATE_LIMITED" else None)
    monkeypatch.setattr(routes, "_service", lambda *args: Double())
    client.cookies.set(COOKIE, TOKEN)
    client.app.state.two_factor_activation_ready = True
    r = post(client, "enable")
    assert_error(r, status, public)
    if code == "RATE_LIMITED":
        assert r.headers["Retry-After"] == "60" and r.json()["retry_after"] == 60
    if code in {"OTP_REPLAY", "OTP_AMBIGUOUS"}:
        assert code not in r.text


@pytest.mark.parametrize("exc,status,code", [(SQLAlchemyError("QA-private"),503,"SERVICE_UNAVAILABLE"),
                                            (RuntimeError("QA-private"),500,"INTERNAL_SERVER_ERROR")])
def test_unexpected_error_sanitized(client, monkeypatch, exc, status, code):
    def broken(*args):
        raise exc
    monkeypatch.setattr(routes, "_service", broken)
    client.cookies.set(COOKIE, TOKEN)
    r = post(client, "setup")
    assert_error(r, status, code)
    assert "QA-private" not in r.text


def test_production_cookie_clear(monkeypatch):
    app = make_app(monkeypatch)
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setenv("AUTH_ALLOWED_ORIGINS", "https://qa.example.com")
    class Double:
        def disable(self, *args, **kwargs):
            return LifecycleSucceeded(LifecycleResponse(status="DISABLED", enabled=False, reauthentication_required=True))
    monkeypatch.setattr(routes, "_service", lambda *args: Double())
    with TestClient(app, base_url="https://qa.example.com", client=("127.0.0.1", 50000)) as c:
        c.cookies.set("__Host-secureauth_session", TOKEN)
        r = c.post("/api/2fa/disable", json=POSTS["disable"], headers={"Origin": "https://qa.example.com", "X-CSRF-Guard": "1"})
        assert r.status_code == 200
        h = r.headers["set-cookie"].lower()
        assert "__host-secureauth_session=" in h and "secure" in h and "httponly" in h
        assert "max-age=0" in h and "path=/" in h and "domain=" not in h


def test_settings_key_optional_and_redacted(monkeypatch):
    monkeypatch.delenv("TOTP_ENCRYPTION_KEY", raising=False)
    values = {"DB_USER": "qa", "DB_PASSWORD": "qa-only"}
    assert Settings(_env_file=None, **values).TOTP_ENCRYPTION_KEY is None
    cfg = Settings(_env_file=None, **values, TOTP_ENCRYPTION_KEY="QA-only-sensitive-key")
    assert isinstance(cfg.TOTP_ENCRYPTION_KEY, SecretStr)
    assert "QA-only-sensitive-key" not in repr(cfg)


def test_main_registers_all_routes():
    from app.main import app
    paths = app.openapi()["paths"]
    assert all("post" in paths["/api/2fa/" + p] for p in POSTS)
    assert "get" in paths["/api/2fa/status"]
    assert "/api/auth/verify-otp" in paths and "/api/health" in paths
    assert {"401", "403", "409", "415", "422", "429", "500", "503"} <= set(paths["/api/2fa/enable"]["post"]["responses"])
    assert getattr(app.state, "two_factor_activation_ready", False) is not True


# DB_CASES_START: real service + isolated PostgreSQL fixture.
from app.core.security import digest_token
from app.database.models import AuthSession
from app.modules.auth.session_service import SessionService
from tests.test_two_factor_setup import db, qa_connection, key, account, credential, PASSWORD
from tests.test_two_factor_verify import LifecycleSecurityDouble, prepare_otp


@pytest.fixture
def qa_client(db, key, monkeypatch):
    app = make_app(monkeypatch, db)
    monkeypatch.setattr(settings, "TOTP_ENCRYPTION_KEY", SecretStr(key.decode("ascii")))
    app.state.auth_security = LifecycleSecurityDouble()
    # Test only: exercise the actual TV4 service via HTTP; does not certify TV2 login.
    app.state.two_factor_activation_ready = True
    with TestClient(app, base_url="http://localhost:8000", client=("127.0.0.1", 50000)) as c:
        yield c


def test_http_setup_status_cancel(qa_client, db, key):
    uid, token, _ = account(db, key)
    qa_client.cookies.set(COOKIE, token)
    r = post(qa_client, "setup", {"password": PASSWORD})
    assert r.status_code == 200 and r.json()["status"] == "PENDING"
    assert_headers(r)
    assert credential(db, uid).status == "PENDING"
    db.commit()
    assert qa_client.get("/api/2fa/status").json() == {"status": "PENDING", "enabled": False}
    assert post(qa_client, "cancel-setup").status_code == 200
    assert credential(db, uid).status == "DISABLED"
    assert SessionService(db).resolve(token) is not None


@pytest.mark.parametrize("enabling", [True, False])
def test_http_enable_disable_revoke(qa_client, db, key, monkeypatch, enabling):
    uid, token, secret = account(db, key, "PENDING" if enabling else "ENABLED")
    otp, step, _ = prepare_otp(db, uid, secret, monkeypatch)
    db.commit()
    qa_client.cookies.set(COOKIE, token)
    r = post(qa_client, "enable" if enabling else "disable", {"password": PASSWORD, "otp": otp})
    assert r.status_code == 200
    assert_headers(r)
    assert r.json()["reauthentication_required"] is True
    assert "max-age=0" in r.headers["set-cookie"].lower()
    row = credential(db, uid)
    assert row.status == ("ENABLED" if enabling else "DISABLED")
    assert row.last_used_time_step == (step if enabling else None)
    assert db.get(AuthSession, digest_token(token)).revoked_at is not None
    assert SessionService(db).resolve(token) is None


def test_http_audit_failure_no_qr_or_mutation(qa_client, db, key):
    uid, token, _ = account(db, key)
    qa_client.cookies.set(COOKIE, token)
    qa_client.app.state.auth_security.fail_audit = True
    r = post(qa_client, "setup", {"password": PASSWORD})
    assert_error(r, 503, "SERVICE_UNAVAILABLE")
    assert "qr_code" not in r.json() and credential(db, uid) is None


def test_http_actual_service_rate_limited(qa_client, db, key):
    uid, token, _ = account(db, key, "PENDING")
    qa_client.cookies.set(COOKIE, token)
    qa_client.app.state.auth_security.password_blocked = True
    r = post(qa_client, "enable", {"password": PASSWORD, "otp": "000000"})
    assert_error(r, 429, "RATE_LIMITED")
    assert r.headers["Retry-After"] == "30" and credential(db, uid).status == "PENDING"


@pytest.mark.parametrize("enabling", [True, False])
def test_http_ambiguous_lifecycle_real_adapter(qa_client, db, key, monkeypatch, enabling):
    from app.database.models import RateLimitState
    from app.modules.auth.service import RequestContext
    from app.modules.security_lab.service import SecurityAdapter
    from app.modules.totp import TOTPMatchResult, TOTPMatchStatus
    from tests.test_two_factor_verify import attempt_map, audit
    state = "PENDING" if enabling else "ENABLED"
    uid, token, secret = account(db, key, state)
    otp, _, _ = prepare_otp(db, uid, secret, monkeypatch)
    row = credential(db, uid)
    prior = row.last_used_time_step
    db.commit()
    qa_client.app.state.auth_security = SecurityAdapter(bytes(range(32)))
    match = TOTPMatchResult(TOTPMatchStatus.AMBIGUOUS)
    monkeypatch.setattr("app.modules.two_factor.service.match_totp", lambda *args, **kwargs: match)
    qa_client.cookies.set(COOKIE, token)
    r = post(qa_client, "enable" if enabling else "disable", {"password": PASSWORD, "otp": otp})
    assert_error(r, 401, "INVALID_OTP")
    assert "AMBIGUOUS" not in r.text
    ctx = RequestContext(UUID(r.headers["X-Request-ID"]), "127.0.0.1")
    row = credential(db, uid)
    assert row.status == state and row.last_used_time_step == prior
    assert SessionService(db).resolve(token) is not None
    scope = "ENROLLMENT" if enabling else "OTP"
    assert attempt_map(db, ctx) == {"PASSWORD": "SUCCESS", scope: "FAILED"}
    assert audit(db, ctx).reason == "INVALID_OTP"
    assert audit(db, ctx).outcome == "FAILED"
    assert db.get(RateLimitState, (scope, f"user:{uid}")).failed_count == 1
    assert db.get(RateLimitState, (scope, "ip:127.0.0.1")).failed_count == 1
