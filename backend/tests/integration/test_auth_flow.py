"""TV2 OTP HTTP and PostgreSQL QA. Test-only security doubles, never runtime."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.database.session import get_db
from app.modules.auth.router import router
from app.modules.auth.schemas import CurrentUserResponse
from app.modules.auth.service import AuthFailure, AuthService, TOTPAuthenticated
from app.modules.auth.session_service import IssuedSession

ORIGIN = "http://localhost:5173"
HEADERS = {"Origin": ORIGIN, "X-CSRF-Guard": "1"}
PAYLOAD = {"challenge_id": "a" * 43, "otp": "012345"}
PATH = "/api/auth/verify-otp"


def make_app(monkeypatch, database=None):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.delenv("AUTH_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setattr(settings, "TOTP_ENCRYPTION_KEY", None)
    app = FastAPI()
    app.include_router(router)
    def provide_db():
        yield database if database is not None else object()
    app.dependency_overrides[get_db] = provide_db
    return app


@pytest.fixture
def http(monkeypatch):
    with TestClient(make_app(monkeypatch), base_url="http://localhost:8000",
                    client=("127.0.0.1", 50000)) as client:
        yield client


def assert_error(r, status, code):
    assert r.status_code == status
    assert r.json()["code"] == code
    assert str(UUID(r.headers["X-Request-ID"])) == r.json()["request_id"]
    assert r.headers["Cache-Control"] == "no-store"
    assert "set-cookie" not in r.headers


@pytest.mark.parametrize("headers", [{}, {"Origin": ORIGIN},
    {"Origin": "http://evil.example", "X-CSRF-Guard": "1"}])
def test_otp_csrf_first(http, headers):
    assert_error(http.post(PATH, content="invalid-json", headers=headers), 403, "CSRF_REJECTED")


def test_otp_media_first(http):
    assert_error(http.post(PATH, content="invalid-json", headers=HEADERS), 415, "UNSUPPORTED_MEDIA_TYPE")


@pytest.mark.parametrize("body", [{"challenge_id": "short", "otp": "012345"},
    {**PAYLOAD, "otp": 12345}, {**PAYLOAD, "otp": "１２３４５６"},
    {**PAYLOAD, "secret-field": "sensitive-QA-value"}])
def test_otp_validation(http, body):
    r = http.post(PATH, json=body, headers=HEADERS)
    assert_error(r, 422, "VALIDATION_ERROR")
    assert "sensitive-QA-value" not in r.text and "secret-field" not in r.text


@pytest.mark.parametrize("code,status", [("INVALID_OTP", 401), ("INVALID_CHALLENGE", 401),
    ("ALREADY_AUTHENTICATED", 409), ("SERVICE_UNAVAILABLE", 503),
    ("INTERNAL_SERVER_ERROR", 500), ("RATE_LIMITED", 429)])
def test_otp_error_mapping(http, monkeypatch, code, status):
    monkeypatch.setattr(AuthService, "verify_otp", lambda *a, **kw:
                        AuthFailure(code, 60 if status == 429 else None))
    r = http.post(PATH, json=PAYLOAD, headers=HEADERS)
    assert_error(r, status, code)
    if status == 429:
        assert r.headers["Retry-After"] == "60" and r.json()["retry_after"] == 60


@pytest.mark.parametrize("production", [False, True])
def test_otp_cookie_only_on_success(http, monkeypatch, production):
    if production:
        monkeypatch.setattr(settings, "APP_ENV", "production")
        monkeypatch.setenv("AUTH_ALLOWED_ORIGINS", "https://auth.example.com")
    token = "b" * 43
    result = TOTPAuthenticated(CurrentUserResponse(id="1", username="qa", email="qa@example.com",
        role="user", two_factor_enabled=True, auth_level="TOTP"),
        IssuedSession(token, datetime.now(timezone.utc) + timedelta(hours=8)))
    def verify(self, request, context, **kwargs):
        assert request.otp == "012345" and request.challenge_id == PAYLOAD["challenge_id"]
        return result
    monkeypatch.setattr(AuthService, "verify_otp", verify)
    url = "https://auth.example.com" + PATH if production else PATH
    r = http.post(url, json=PAYLOAD, headers={**HEADERS, "Origin": "https://auth.example.com" if production else ORIGIN})
    assert r.status_code == 200 and r.json()["user"]["auth_level"] == "TOTP"
    assert r.headers["Cache-Control"] == "no-store" and token not in r.text and token not in repr(result)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie and "domain=" not in cookie
    assert ("; secure" in cookie) == production
    assert cookie.startswith("__host-secureauth_session=" if production else "secureauth_session=")


# DB_CASES_START: requires the original guarded PostgreSQL test fixture.
from uuid import uuid4
from sqlalchemy import select, func
from app.core.security import digest_token, generate_secure_token
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, SecurityLog
from app.modules.auth.challenge_service import ChallengeService, ChallengeExpired, database_now
from app.modules.auth.schemas import VerifyOTPRequest, LoginRequest
from app.modules.auth.service import PasswordGate, RequestContext, OTPRequired
from app.modules.auth.session_service import SessionService
from app.modules.two_factor.service import TwoFactorService
from app.modules.two_factor.encryption import SecretEncryptionError
from app.modules.totp import match_totp_step
from tests.test_two_factor_setup import db, qa_connection, key, account, credential, PASSWORD, SetupSecurityDouble
from tests.test_two_factor_verify import prepare_otp, wrong_otp


class OtpSecurityDouble(SetupSecurityDouble):
    """Real QA evidence writes, no actual limiter; scope only OTP here."""
    def __init__(self, *, blocked=False, fail_event=None, fail_attempt=False):
        super().__init__()
        self.otp_blocked = blocked
        self.fail_event = fail_event
        self.fail_attempt = fail_attempt
        self.gate_users = []

    def check_otp(self, db, *, user_id, context):
        self.gate_users.append(user_id)
        return PasswordGate(False, 60) if self.otp_blocked else PasswordGate(True)

    def record_otp(self, db, *, user_id, context, scope, outcome):
        assert scope == "OTP" and type(user_id) is int and user_id > 0
        db.add(LoginAttempt(user_id=user_id, attempt_type=scope, outcome=outcome,
                            ip_address=context.ip_address, request_id=context.request_id))
        db.flush()
        if self.fail_attempt:
            raise SQLAlchemyError("QA forced attempt failure")

    def record_invalid_challenge(self, db, *, context, outcome):
        assert outcome in {"FAILED", "BLOCKED"}
        db.add(LoginAttempt(user_id=None, attempt_type="OTP", outcome=outcome,
                            ip_address=context.ip_address, request_id=context.request_id))
        db.flush()

    def record_event(self, db, *, user_id, context, event_type, outcome, reason=None):
        super().record_event(db, user_id=user_id, context=context, event_type=event_type,
                             outcome=outcome, reason=reason)
        if self.fail_event == event_type:
            raise SQLAlchemyError("QA forced audit failure")


def ctx():
    return RequestContext(uuid4(), "127.0.0.1")


def case(db, key, monkeypatch, security=None):
    uid, _, secret = account(db, key, "ENABLED")
    # Exercise TV2 password login for the OTP Challenge, not a fabricated token.
    from app.database.models import User
    name = db.get(User, uid).username
    db.commit()
    login = AuthService(db, security if security is not None else OtpSecurityDouble()).login(LoginRequest(username=name, password=PASSWORD), ctx())
    assert isinstance(login, OTPRequired)
    otp, step, now = prepare_otp(db, uid, secret, monkeypatch)
    db.commit()
    return uid, login.challenge, secret, otp, step, now


def run(db, key, challenge, otp, security, context, token=None):
    return AuthService(db, security).verify_otp(VerifyOTPRequest(challenge_id=challenge, otp=otp),
        context, encryption_key=key, current_session_token=token)


def attempt(db, context):
    return db.scalar(select(LoginAttempt).where(LoginAttempt.request_id == context.request_id))


def events(db, context):
    return {r.event_type: r.reason for r in db.scalars(select(SecurityLog).where(SecurityLog.request_id == context.request_id))}


def count_sessions(db, issued):
    return db.scalar(select(func.count()).select_from(AuthSession).where(AuthSession.auth_challenge_id == issued.challenge_id))


def assert_no_success(db, uid, issued, prior=0):
    assert credential(db, uid).last_used_time_step == prior
    assert db.get(AuthChallenge, issued.challenge_id).consumed_at is None
    assert count_sessions(db, issued) == 0


def test_real_otp_transaction(db, key, monkeypatch):
    uid, issued, _, otp, step, _ = case(db, key, monkeypatch)
    context = ctx()
    result = run(db, key, issued.token, otp, OtpSecurityDouble(), context)
    assert isinstance(result, TOTPAuthenticated)
    assert result.user.auth_level == "TOTP" and result.user.id == str(uid)
    assert credential(db, uid).last_used_time_step == step
    c = db.get(AuthChallenge, issued.challenge_id)
    row = db.get(AuthSession, digest_token(result.session.token))
    assert c.created_at <= c.consumed_at < c.expires_at
    assert row.auth_challenge_id == c.id and row.user_id == uid
    assert row.expires_at - row.created_at == timedelta(hours=8)
    assert count_sessions(db, issued) == 1 and attempt(db, context).outcome == "SUCCESS"
    assert events(db, context) == {"LOGIN_SUCCESS": None}
    assert SessionService(db).resolve(result.session.token).auth_level == "TOTP"
    db.commit()
    again = ctx()
    assert run(db, key, issued.token, otp, OtpSecurityDouble(), again) == AuthFailure("INVALID_CHALLENGE")
    assert count_sessions(db, issued) == 1 and attempt(db, again).outcome == "FAILED"


@pytest.mark.parametrize("mode", ["wrong", "replay", "blocked", "expired", "revoked", "unknown"])
def test_otp_business_failure_commits_audit(db, key, monkeypatch, mode):
    uid, issued, secret, otp, step, now = case(db, key, monkeypatch)
    token, prior = issued.token, 0
    if mode == "wrong": otp = wrong_otp(secret, now)
    elif mode == "replay":
        credential(db, uid).last_used_time_step = prior = step
    elif mode == "expired":
        challenge = db.get(AuthChallenge, issued.challenge_id)
        challenge.created_at = now - timedelta(minutes=3)
        challenge.expires_at = now - timedelta(minutes=1)
    elif mode == "revoked": db.get(AuthChallenge, issued.challenge_id).revoked_at = now
    elif mode == "unknown": token = generate_secure_token()
    db.commit()
    context, sec = ctx(), OtpSecurityDouble(blocked=mode == "blocked")
    result = run(db, key, token, otp, sec, context)
    code = {"wrong":"INVALID_OTP", "replay":"INVALID_OTP", "blocked":"RATE_LIMITED"}.get(mode,"INVALID_CHALLENGE")
    assert result == AuthFailure(code, 60 if mode == "blocked" else None)
    assert sec.gate_users == [None if mode == "unknown" else uid]
    assert_no_success(db, uid, issued, prior)
    assert attempt(db, context).outcome == ("BLOCKED" if mode == "blocked" else "FAILED")
    event_type = {"blocked": "OTP_BLOCKED", "wrong": "OTP_VERIFICATION_FAILED",
                  "replay": "OTP_REPLAY_REJECTED"}.get(mode, "CHALLENGE_REJECTED")
    assert events(db, context) == {event_type: "OTP_REPLAY" if mode == "replay" else code}


@pytest.mark.parametrize("mode", ["no_adapter", "old_adapter", "missing_key", "wrong_key", "bad_gate", "attempt_write", "audit_login"])
def test_otp_system_failure_rollback(db, key, monkeypatch, mode):
    uid, issued, _, otp, _, _ = case(db, key, monkeypatch)
    context = ctx()
    sec = OtpSecurityDouble(fail_event="LOGIN_SUCCESS" if mode == "audit_login" else None,
                            fail_attempt=mode == "attempt_write")
    if mode == "no_adapter": sec = None
    elif mode == "old_adapter": sec = SetupSecurityDouble()
    elif mode == "missing_key": key = None
    elif mode == "wrong_key":
        from cryptography.fernet import Fernet
        key = Fernet.generate_key()
    elif mode == "bad_gate": monkeypatch.setattr(sec, "check_otp", lambda *a, **kw: True)
    assert run(db, key, issued.token, otp, sec, context) == AuthFailure("INTERNAL_SERVER_ERROR" if mode == "bad_gate" else "SERVICE_UNAVAILABLE")
    assert_no_success(db, uid, issued)
    assert attempt(db, context) is None and events(db, context) == {}


def test_late_expiry_undoes_tv4_step(db, key, monkeypatch):
    uid, issued, _, otp, _, _ = case(db, key, monkeypatch)
    def expired(db, challenge):
        # Check TV4 already staged a step, then simulate late expiry at consume.
        assert credential(db, uid).last_used_time_step > 0
        raise ChallengeExpired("QA late expiry")
    monkeypatch.setattr("app.modules.auth.service.consume_verified_challenge", expired)
    context = ctx()
    assert run(db, key, issued.token, otp, OtpSecurityDouble(), context) == AuthFailure("INVALID_CHALLENGE")
    assert_no_success(db, uid, issued)
    assert attempt(db, context).outcome == "FAILED"


def test_real_http_otp_me_and_logout(db, key, monkeypatch):
    uid, issued, _, otp, _, _ = case(db, key, monkeypatch)
    app = make_app(monkeypatch, db)
    monkeypatch.setattr(settings, "TOTP_ENCRYPTION_KEY", SecretStr(key.decode()))
    app.state.auth_security = OtpSecurityDouble()
    with TestClient(app, base_url="http://localhost:8000", client=("127.0.0.1", 50000)) as client:
        r = client.post(PATH, json={"challenge_id":issued.token,"otp":otp}, headers=HEADERS)
        assert r.status_code == 200 and r.json()["user"]["auth_level"] == "TOTP"
        token = client.cookies["secureauth_session"]
        assert token not in r.text
        me = client.get("/api/auth/me")
        assert me.status_code == 200 and me.json()["id"] == str(uid) and me.json()["auth_level"] == "TOTP"
        assert client.post("/api/auth/logout", json={}, headers=HEADERS).status_code == 204
        assert client.get("/api/auth/me").status_code == 401
    assert db.get(AuthSession, digest_token(token)).revoked_at is not None


def test_existing_session_conflict(db, key, monkeypatch):
    uid, issued, _, otp, _, _ = case(db, key, monkeypatch)
    _, token, _ = account(db, key, None)
    context = ctx()
    sec = OtpSecurityDouble()
    assert run(db, key, issued.token, otp, sec, context, token) == AuthFailure("ALREADY_AUTHENTICATED")
    assert not sec.gate_users
    assert_no_success(db, uid, issued)
    assert attempt(db, context) is None


def test_unknown_challenge_ip_gate_blocks(db, key):
    context, sec = ctx(), OtpSecurityDouble(blocked=True)
    assert run(db, key, generate_secure_token(), "012345", sec, context) == AuthFailure("RATE_LIMITED", 60)
    assert sec.gate_users == [None]
    row = attempt(db, context)
    assert row.user_id is None and row.outcome == "BLOCKED"
    assert events(db, context) == {"CHALLENGE_REJECTED": "RATE_LIMITED"}


from tests.integration.test_concurrency import qa, set_path, make_user  # noqa: F401


@pytest.mark.parametrize("real_adapter", [False, True])
def test_concurrent_same_challenge_only_one_session(qa, key, monkeypatch, real_adapter):
    """Two independent PostgreSQL transactions; actual TV2 + TV4, QA adapter only."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from app.modules.two_factor.secret_manager import generate_secret, decode_secret
    from app.modules.two_factor.encryption import encrypt_secret
    from app.modules.totp import calculate_time_step, generate_hotp
    engine, schema = qa
    secret = generate_secret()
    with engine.begin() as conn:
        set_path(conn, schema)
        uid = make_user(conn)
        conn.execute(text("""INSERT INTO totp_credentials
            (user_id,status,encrypted_secret,last_used_time_step,verified_at)
            VALUES (:u,'ENABLED',:secret,0,clock_timestamp())"""),
            {"u": uid, "secret": encrypt_secret(secret, key)})
    # Use only the isolated QA schema. The session starts a fresh transaction
    # after setting connection-local search_path; never access app/public data.
    assert schema.startswith("qa_con_") and len(schema) == 39
    assert all(c in "0123456789abcdef" for c in schema[7:])

    def configure(conn):
        conn.exec_driver_sql(f'SET search_path TO "{schema}", pg_catalog')
        conn.exec_driver_sql("SET lock_timeout TO '8s'")
        conn.exec_driver_sql("SET statement_timeout TO '12s'")
        conn.commit()

    with engine.connect() as conn:
        configure(conn)
        with Session(bind=conn, autoflush=False, expire_on_commit=False) as db:
            with db.begin():
                issued = ChallengeService(db).issue(uid)
                now = database_now(db)
    monkeypatch.setattr("app.modules.two_factor.service.database_now", lambda _: now)
    raw = decode_secret(secret)
    base = calculate_time_step(now.timestamp())
    step, otp = next((n, generate_hotp(raw, n)) for n in (base, base-1, base+1)
                     if match_totp_step(raw, generate_hotp(raw, n), now.timestamp(), window=1) == n)
    barrier = Barrier(2, timeout=8)
    security = real_security() if real_adapter else OtpSecurityDouble()

    def worker():
        with engine.connect() as conn:
            configure(conn)
            with Session(bind=conn, autoflush=False, expire_on_commit=False) as db:
                barrier.wait()
                return run(db, key, issued.token, otp, security, ctx())

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(worker), pool.submit(worker)
        results = [a.result(timeout=25), b.result(timeout=25)]
    assert sum(isinstance(r, TOTPAuthenticated) for r in results) == 1
    assert sum(r == AuthFailure("INVALID_CHALLENGE") for r in results) == 1
    with engine.begin() as conn:
        set_path(conn, schema)
        assert conn.scalar(text("SELECT count(*) FROM sessions WHERE auth_challenge_id=:id"),
                           {"id": issued.challenge_id}) == 1
        assert conn.scalar(text("SELECT last_used_time_step FROM totp_credentials WHERE user_id=:uid"),
                           {"uid": uid}) == step
        assert conn.scalar(text("SELECT consumed_at FROM auth_challenges WHERE id=:id"),
                           {"id": issued.challenge_id}) is not None


# B10: production adapter, isolated PostgreSQL only. No runtime gate changes.
def real_security(**kwargs):
    from app.modules.security_lab.service import SecurityAdapter
    return SecurityAdapter(b"B10-isolated-QA-key-not-for-prod", **kwargs)


def otp_states(db):
    from app.database.models import RateLimitState
    return {r.scope_key: (r.failed_count, r.blocked_until) for r in db.scalars(
        select(RateLimitState).where(RateLimitState.scope == "OTP"))}


@pytest.mark.parametrize("mode", ["success", "wrong", "replay", "expired", "revoked", "unknown"])
def test_b10_real_adapter_contract(db, key, monkeypatch, mode):
    sec = real_security()
    uid, issued, secret, otp, step, now = case(db, key, monkeypatch, security=sec)
    token, prior = issued.token, 0
    if mode == "wrong":
        otp = wrong_otp(secret, now)
    elif mode == "replay":
        credential(db, uid).last_used_time_step = prior = step
    elif mode == "expired":
        row = db.get(AuthChallenge, issued.challenge_id)
        row.created_at, row.expires_at = now - timedelta(minutes=3), now - timedelta(minutes=1)
    elif mode == "revoked":
        db.get(AuthChallenge, issued.challenge_id).revoked_at = now
    elif mode == "unknown":
        token = generate_secure_token()
    db.commit()
    context = ctx()
    result = run(db, key, token, otp, sec, context)
    expected_events = {
        "success": {"LOGIN_SUCCESS": None}, "wrong": {"OTP_VERIFICATION_FAILED": "INVALID_OTP"},
        "replay": {"OTP_REPLAY_REJECTED": "OTP_REPLAY"},
    }
    assert events(db, context) == expected_events.get(mode, {"CHALLENGE_REJECTED": "INVALID_CHALLENGE"})
    record = attempt(db, context)
    assert record.user_id == (None if mode == "unknown" else uid)
    states = otp_states(db)
    if mode == "success":
        assert isinstance(result, TOTPAuthenticated)
        assert record.outcome == "SUCCESS" and count_sessions(db, issued) == 1
        assert credential(db, uid).last_used_time_step == step
        assert states[f"user:{uid}"][0] == states["ip:127.0.0.1"][0] == 0
    else:
        assert result == AuthFailure("INVALID_OTP" if mode in {"wrong", "replay"} else "INVALID_CHALLENGE")
        assert record.outcome == "FAILED"
        assert_no_success(db, uid, issued, prior)
        assert states["ip:127.0.0.1"][0] == 1
        if mode == "unknown":
            assert set(states) == {"ip:127.0.0.1"}
        else:
            assert states[f"user:{uid}"][0] == 1


def test_b10_real_rate_limit_and_cooldown(db, key, monkeypatch):
    # Fake only the limiter clock; challenge/OTP remain in their valid window.
    clock = [database_now(db)]
    db.commit()
    sec = real_security(clock=lambda _: clock[0])
    uid, issued, secret, otp, step, now = case(db, key, monkeypatch, security=sec)
    invalid = wrong_otp(secret, now)
    for _ in range(5):
        assert run(db, key, issued.token, invalid, sec, ctx()) == AuthFailure("INVALID_OTP")
    context = ctx()
    assert run(db, key, issued.token, otp, sec, context) == AuthFailure("RATE_LIMITED", 60)
    assert events(db, context) == {"OTP_BLOCKED": "RATE_LIMITED"}
    assert_no_success(db, uid, issued)
    before = otp_states(db)
    assert before[f"user:{uid}"][0] == before["ip:127.0.0.1"][0] == 5
    db.commit()
    clock[0] += timedelta(seconds=60)
    assert isinstance(run(db, key, issued.token, otp, sec, ctx()), TOTPAuthenticated)
    assert otp_states(db)[f"user:{uid}"][0] == 0


def test_b10_real_unknown_ip_block(db, key):
    from app.modules.security_lab.schemas import RateLimitPolicy
    # Short test-only policy exercises IP-only path; production defaults unchanged.
    sec = real_security(policy=RateLimitPolicy(ip_failures=2))
    for _ in range(2):
        assert run(db, key, generate_secure_token(), "012345", sec, ctx()) == AuthFailure("INVALID_CHALLENGE")
    context = ctx()
    result = run(db, key, generate_secure_token(), "012345", sec, context)
    assert isinstance(result, AuthFailure) and result.code == "RATE_LIMITED" and 1 <= result.retry_after <= 60
    assert events(db, context) == {"CHALLENGE_REJECTED": "RATE_LIMITED"}
    assert attempt(db, context).user_id is None and attempt(db, context).outcome == "BLOCKED"
    assert set(otp_states(db)) == {"ip:127.0.0.1"}
    assert otp_states(db)["ip:127.0.0.1"][0] == 2


@pytest.mark.parametrize("mode", ["audit", "late_expiry", "owner_lost"])
def test_b10_real_adapter_rollback(db, key, monkeypatch, mode):
    sec = real_security()
    uid, issued, _, otp, _, _ = case(db, key, monkeypatch, security=sec)
    context = ctx()
    if mode == "audit":
        original = sec.record_event
        def fail(*args, **kwargs):
            original(*args, **kwargs)
            raise SQLAlchemyError("QA injected after real audit write")
        monkeypatch.setattr(sec, "record_event", fail)
    elif mode == "late_expiry":
        def expire(*args, **kwargs):
            assert credential(db, uid).last_used_time_step > 0
            raise ChallengeExpired("QA expiry after TV4 step")
        monkeypatch.setattr("app.modules.auth.service.consume_verified_challenge", expire)
    else:
        # Simulate a stale owner lookup without deleting real application data.
        monkeypatch.setattr("app.modules.auth.repository.UserRepository.lock_by_id", lambda *a, **kw: None)
    result = run(db, key, issued.token, otp, sec, context)
    assert_no_success(db, uid, issued)
    if mode == "late_expiry":
        assert result == AuthFailure("INVALID_CHALLENGE")
        assert events(db, context) == {"CHALLENGE_REJECTED": "INVALID_CHALLENGE"}
        assert otp_states(db)[f"user:{uid}"][0] == 1
    else:
        assert result == AuthFailure("SERVICE_UNAVAILABLE")
        assert attempt(db, context) is None and events(db, context) == {} and otp_states(db) == {}


def test_b10_real_http_full_lifecycle(db, key, monkeypatch):
    from app.modules.two_factor.router import router as mfa_router
    from app.modules.two_factor.encryption import decrypt_secret
    from app.modules.two_factor.secret_manager import decode_secret
    from app.modules.totp import calculate_time_step, generate_hotp
    sec = real_security()
    app = make_app(monkeypatch, db)
    app.include_router(mfa_router)
    app.state.auth_security = sec
    monkeypatch.setattr(settings, "TOTP_ENCRYPTION_KEY", SecretStr(key.decode()))
    # Only this isolated QA app is allowed to activate. Production remains gated.
    app.state.two_factor_activation_ready = True
    name = "qa_" + uuid4().hex
    with TestClient(app, base_url="http://localhost:8000", client=("127.0.0.1", 50000)) as client:
        def post(path, payload):
            return client.post(path, json=payload, headers=HEADERS)
        registered = post("/api/auth/register", {"username": name, "email": name + "@example.com", "password": PASSWORD})
        assert registered.status_code == 201, registered.status_code
        uid = int(registered.json()["id"])
        login = post("/api/auth/login", {"username": name, "password": PASSWORD})
        assert login.status_code == 200 and login.json()["user"]["auth_level"] == "PASSWORD"
        setup = post("/api/2fa/setup", {"password": PASSWORD})
        assert setup.status_code == 200 and setup.json()["status"] == "PENDING"
        secret = decrypt_secret(credential(db, uid).encrypted_secret, key)
        otp, used_step, now = prepare_otp(db, uid, secret, monkeypatch)
        db.commit()
        enabled = post("/api/2fa/enable", {"password": PASSWORD, "otp": otp})
        assert enabled.status_code == 200 and enabled.json()["status"] == "ENABLED"
        assert client.get("/api/auth/me").status_code == 401
        challenge = post("/api/auth/login", {"username": name, "password": PASSWORD})
        assert challenge.status_code == 200 and challenge.json()["status"] == "OTP_REQUIRED"
        # Advance only TV4's QA clock. No OS clock changes or sleep.
        future = max(now, database_now(db)) + timedelta(seconds=60)
        db.commit()
        monkeypatch.setattr("app.modules.two_factor.service.database_now", lambda _: future)
        raw = decode_secret(secret)
        base = calculate_time_step(future.timestamp())
        fresh = next(generate_hotp(raw, n) for n in (base, base-1, base+1)
                     if n > used_step and match_totp_step(raw, generate_hotp(raw, n), future.timestamp(), window=1) == n)
        verified = post(PATH, {"challenge_id": challenge.json()["challenge_id"], "otp": fresh})
        assert verified.status_code == 200 and verified.json()["user"]["auth_level"] == "TOTP"
        assert client.get("/api/auth/me").json()["id"] == str(uid)
        assert post("/api/auth/logout", {}).status_code == 204
        assert client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("status", ["NO_MATCH", "AMBIGUOUS"])
def test_b10_typed_failure_real_http(db, key, monkeypatch, status):
    from app.modules.totp import TOTPMatchResult, TOTPMatchStatus
    sec = real_security()
    uid, issued, _, otp, _, _ = case(db, key, monkeypatch, security=sec)
    app = make_app(monkeypatch, db)
    app.state.auth_security = sec
    monkeypatch.setattr(settings, "TOTP_ENCRYPTION_KEY", SecretStr(key.decode()))
    match = TOTPMatchResult(TOTPMatchStatus(status))
    monkeypatch.setattr("app.modules.two_factor.service.match_totp", lambda *args, **kwargs: match)
    with TestClient(app, base_url="http://localhost:8000", client=("127.0.0.1", 50000)) as client:
        r = client.post(PATH, json={"challenge_id": issued.token, "otp": otp}, headers=HEADERS)
        assert_error(r, 401, "INVALID_OTP")
        assert "AMBIGUOUS" not in r.text
        assert client.get("/api/auth/me").status_code == 401
    context = RequestContext(UUID(r.headers["X-Request-ID"]), "127.0.0.1")
    assert_no_success(db, uid, issued)
    record = attempt(db, context)
    assert record.user_id == uid and record.outcome == "FAILED"
    assert events(db, context) == {"OTP_VERIFICATION_FAILED": "INVALID_OTP"}
    states = otp_states(db)
    assert states[f"user:{uid}"][0] == states["ip:127.0.0.1"][0] == 1
