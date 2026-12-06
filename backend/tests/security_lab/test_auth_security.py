"""Group B integration with real limiter, Auth service and 2FA lifecycle."""
import base64
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.security import digest_token, hash_password
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, RateLimitState, SecurityLog, TotpCredential, User
from app.database.session import get_db
from app.modules.auth.challenge_service import database_now
from app.modules.auth.router import router
from app.modules.auth.schemas import LoginRequest
from app.modules.auth.service import AuthFailure, AuthService, OTPRequired, PasswordAuthenticated, RequestContext
from app.modules.auth.session_service import SessionService
from app.modules.security_lab.service import SecurityAdapter
from app.modules.two_factor.encryption import decrypt_secret
from app.modules.two_factor.schemas import DisableRequest, EnableRequest, SetupRequest
from app.modules.two_factor.secret_manager import decode_secret
from app.modules.two_factor.service import LifecycleFailure, LifecycleSucceeded, SetupSucceeded, TwoFactorService
from app.modules.totp import generate_totp

KEY = bytes(range(32))  # synthetic fixture only
FERNET = base64.urlsafe_b64encode(bytes(reversed(KEY)))
PASSWORD = "TV5 synthetic password 2026!"
HEADERS = {"Origin": "http://localhost:5173", "X-CSRF-Guard": "1"}


def ctx():
    return RequestContext(uuid4(), "127.0.0.1")


@pytest.fixture
def account(lab_db, lab_identity):
    with lab_db.session() as db, db.begin():
        user = User(**lab_identity, password_hash=hash_password(PASSWORD))
        db.add(user)
        db.flush()
        uid = user.id
        session = SessionService(db).issue_password_session(uid)
    return uid, lab_identity["username"], session.token


def setup_pending(lab_db, account, adapter):
    uid, _, token = account
    with lab_db.session() as db:
        result = TwoFactorService(db, security=adapter, encryption_key=FERNET).setup(
            SetupRequest(password=PASSWORD), ctx(), session_token=token)
        assert isinstance(result, SetupSucceeded)
    with lab_db.session() as db, db.begin():
        row = db.scalar(select(TotpCredential).where(TotpCredential.user_id == uid))
        raw = decode_secret(decrypt_secret(row.encrypted_secret, FERNET))
        now = database_now(db)
        otp = generate_totp(raw, timestamp=now.timestamp())
        return otp, row.pending_expires_at


def test_auth_failure_counter_commit_and_block_before_verifier(lab_db, account, monkeypatch):
    uid, username, _ = account
    adapter = SecurityAdapter(KEY)
    for _ in range(5):
        with lab_db.session() as db:
            result = AuthService(db, adapter).login(LoginRequest(username=username, password="wrong"), ctx())
            assert result == AuthFailure("INVALID_CREDENTIALS")

    def forbidden(*args, **kwargs):
        pytest.fail("Blocked request must not call password verifier")
    monkeypatch.setattr("app.modules.auth.service.verify_password", forbidden)
    with lab_db.session() as db:
        result = AuthService(db, adapter).login(LoginRequest(username=username, password=PASSWORD), ctx())
        assert result.code == "RATE_LIMITED" and result.retry_after > 0
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 6
        assert db.scalar(select(func.count()).select_from(SecurityLog).where(
            SecurityLog.event_type == "PASSWORD_FAILED")) == 5


def test_audit_error_rolls_back_counter_attempt_and_session(lab_db, account, monkeypatch):
    _, username, _ = account
    adapter = SecurityAdapter(KEY)
    def fail(*args, **kwargs):
        raise SQLAlchemyError("Synthetic audit outage")
    monkeypatch.setattr(adapter, "record_event", fail)
    with lab_db.session() as db:
        result = AuthService(db, adapter).login(LoginRequest(username=username, password=PASSWORD), ctx())
        assert result == AuthFailure("SERVICE_UNAVAILABLE")
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 0
        assert db.scalar(select(func.count()).select_from(RateLimitState)) == 0
        assert db.scalar(select(func.count()).select_from(AuthSession)) == 1  # seed session only


def test_setup_enable_with_real_adapter_and_core(lab_db, account):
    uid, username, token = account
    adapter = SecurityAdapter(KEY)
    otp, _ = setup_pending(lab_db, account, adapter)
    with lab_db.session() as db:
        result = TwoFactorService(db, security=adapter, encryption_key=FERNET).enable(
            EnableRequest(password=PASSWORD, otp=otp), ctx(), session_token=token)
        assert isinstance(result, LifecycleSucceeded)
    with lab_db.session() as db, db.begin():
        row = db.scalar(select(TotpCredential).where(TotpCredential.user_id == uid))
        assert row.status == "ENABLED" and row.last_used_time_step is not None
        assert SessionService(db).resolve(token) is None
        assert db.get(RateLimitState, ("ENROLLMENT", f"user:{uid}")).failed_count == 0
    with lab_db.session() as db:
        result = AuthService(db, adapter).login(LoginRequest(username=username, password=PASSWORD), ctx())
        assert isinstance(result, OTPRequired)  # never issue a password session for ENABLED


def test_enable_late_expiry_undoes_success_and_records_failure(lab_db, account, monkeypatch):
    uid, _, token = account
    adapter = SecurityAdapter(KEY)
    otp, expiry = setup_pending(lab_db, account, adapter)
    original = adapter.record_event
    def record(*args, **kwargs):
        original(*args, **kwargs)
        if kwargs["event_type"] == "TWO_FACTOR_ENABLE" and kwargs["outcome"] == "SUCCESS":
            monkeypatch.setattr("app.modules.two_factor.service.database_now", lambda db: expiry)
    monkeypatch.setattr(adapter, "record_event", record)
    request_ctx = ctx()
    with lab_db.session() as db:
        result = TwoFactorService(db, security=adapter, encryption_key=FERNET).enable(
            EnableRequest(password=PASSWORD, otp=otp), request_ctx, session_token=token)
        assert result == LifecycleFailure("SETUP_EXPIRED")
    with lab_db.session() as db, db.begin():
        row = db.scalar(select(TotpCredential).where(TotpCredential.user_id == uid))
        assert row.status == "PENDING" and row.last_used_time_step is None
        assert SessionService(db).resolve(token) is not None
        outcomes = db.execute(select(LoginAttempt.attempt_type, LoginAttempt.outcome).where(
            LoginAttempt.request_id == request_ctx.request_id)).all()
        assert set(outcomes) == {("PASSWORD", "SUCCESS"), ("ENROLLMENT", "FAILED")}
        assert db.get(RateLimitState, ("ENROLLMENT", f"user:{uid}")).failed_count == 1


def test_disable_uses_password_and_otp_scope_with_real_adapter(lab_db, account):
    uid, _, token = account
    adapter = SecurityAdapter(KEY)
    otp, _ = setup_pending(lab_db, account, adapter)
    with lab_db.session() as db:
        result = TwoFactorService(db, security=adapter, encryption_key=FERNET).enable(
            EnableRequest(password=PASSWORD, otp=otp), ctx(), session_token=token)
        assert isinstance(result, LifecycleSucceeded)
    # Synthetic persisted TOTP session evidence; TV2's HTTP verify route is not implemented.
    fresh_token = "T" * 43
    with lab_db.session() as db, db.begin():
        now = database_now(db)
        challenge = AuthChallenge(user_id=uid, token_digest=digest_token("C" * 43),
            purpose="LOGIN_OTP", created_at=now, consumed_at=now,
            expires_at=now + timedelta(seconds=120))
        db.add(challenge)
        db.flush()
        db.add(AuthSession(token_digest=digest_token(fresh_token), user_id=uid,
            auth_challenge_id=challenge.id, created_at=now,
            expires_at=now + timedelta(hours=8)))
        row = db.scalar(select(TotpCredential).where(TotpCredential.user_id == uid))
        raw = decode_secret(decrypt_secret(row.encrypted_secret, FERNET))
        # Next step is inside the application's ±1 window and newer than enrollment.
        otp = generate_totp(raw, timestamp=(row.last_used_time_step + 1) * 30)
    request_ctx = ctx()
    with lab_db.session() as db:
        result = TwoFactorService(db, security=adapter, encryption_key=FERNET).disable(
            DisableRequest(password=PASSWORD, otp=otp), request_ctx, session_token=fresh_token)
        assert isinstance(result, LifecycleSucceeded)
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(TotpCredential.status).where(TotpCredential.user_id == uid)) == "DISABLED"
        assert SessionService(db).resolve(fresh_token) is None
        assert db.get(RateLimitState, ("OTP", f"user:{uid}")).failed_count == 0
        assert set(db.scalars(select(LoginAttempt.attempt_type).where(
            LoginAttempt.request_id == request_ctx.request_id))) == {"PASSWORD", "OTP"}


def test_enrollment_block_never_invokes_core(lab_db, account, monkeypatch):
    uid, _, token = account
    adapter = SecurityAdapter(KEY)
    otp, _ = setup_pending(lab_db, account, adapter)
    # Seed five legitimate failed ENROLLMENT outcomes through the real adapter.
    for _ in range(5):
        request_ctx = ctx()
        with lab_db.session() as db, db.begin():
            adapter.check_reauth(db, username=account[1], user_id=uid,
                                 context=request_ctx, scope="ENROLLMENT")
            adapter.record_password(db, username=account[1], user_id=uid,
                                    context=request_ctx, outcome="SUCCESS")
            adapter.record_otp(db, user_id=uid, context=request_ctx,
                               scope="ENROLLMENT", outcome="FAILED")
    def forbidden(*args, **kwargs):
        pytest.fail("Blocked ENROLLMENT must not invoke Core")
    monkeypatch.setattr("app.modules.two_factor.service.match_totp", forbidden)
    with lab_db.session() as db:
        result = TwoFactorService(db, security=adapter, encryption_key=FERNET).enable(
            EnableRequest(password=PASSWORD, otp=otp), ctx(), session_token=token)
        assert result.code == "RATE_LIMITED" and result.retry_after > 0


def test_http_429_has_matching_retry_after_and_no_cookie(lab_db, account, monkeypatch):
    _, username, _ = account
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.delenv("AUTH_ALLOWED_ORIGINS", raising=False)
    app = FastAPI()
    app.include_router(router)
    app.state.auth_security = SecurityAdapter(KEY)
    def provide_db():
        with lab_db.session() as db:
            yield db
    app.dependency_overrides[get_db] = provide_db
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        for _ in range(5):
            r = client.post("/api/auth/login", json={"username": username, "password": "wrong"}, headers=HEADERS)
            assert r.status_code == 401
        r = client.post("/api/auth/login", json={"username": username, "password": PASSWORD}, headers=HEADERS)
        assert r.status_code == 429
        assert int(r.headers["Retry-After"]) == r.json()["retry_after"] >= 1
        assert r.json()["code"] == "RATE_LIMITED" and "set-cookie" not in r.headers


@pytest.mark.parametrize("configured", [False, True])
def test_app_lifespan_uses_only_explicit_persistent_key(monkeypatch, configured):
    from app.main import app
    monkeypatch.setattr(settings, "TOTP_ACTIVATION_APPROVED", False)
    key = SecretStr(base64.urlsafe_b64encode(KEY).decode()) if configured else None
    monkeypatch.setattr(settings, "SECURITY_IDENTIFIER_HMAC_KEY", key)
    with TestClient(app):
        assert isinstance(app.state.auth_security, SecurityAdapter) is configured
        assert getattr(app.state, "two_factor_activation_ready", False) is False
    assert app.state.auth_security is None


def test_app_lifespan_rejects_malformed_key_without_echo(monkeypatch):
    from app.main import app
    value = "synthetic-invalid-key"
    monkeypatch.setattr(settings, "SECURITY_IDENTIFIER_HMAC_KEY", SecretStr(value))
    with pytest.raises(ValueError) as err, TestClient(app):
        pass
    assert value not in str(err.value)
