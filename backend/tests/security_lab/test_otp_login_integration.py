"""TV2 OTP login with real TV5/TV4, secureauth_test private schemas only."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, SecurityLog, TotpCredential
from app.database.session import get_db
from app.modules.auth.challenge_service import database_now
from app.modules.auth.router import router as auth_router
from app.modules.auth.schemas import LoginRequest, VerifyOTPRequest
from app.modules.auth.service import AuthFailure, AuthService, OTPRequired, RequestContext, TOTPAuthenticated
from app.modules.security_lab.defenses.security_logger import canonical_event
from app.modules.security_lab.router import router as security_router
from app.modules.security_lab.service import SecurityAdapter
from app.modules.totp import TOTPMatchStatus, generate_totp, match_totp
from app.modules.two_factor.encryption import encrypt_secret
from tests.security_lab.test_auth_security import account, KEY, FERNET, PASSWORD

RAW = bytes(range(20))  # synthetic test secret, never persisted unencrypted
SECRET = base64.b32encode(RAW).decode()


def ctx():
    return RequestContext(uuid4(), "127.0.0.1")


def issue(lab_db, name, adapter, monkeypatch):
    with lab_db.session() as db:
        result = AuthService(db, adapter).login(LoginRequest(username=name, password=PASSWORD), ctx())
        assert isinstance(result, OTPRequired)
    with lab_db.session() as db, db.begin():
        now = database_now(db)
    monkeypatch.setattr("app.modules.two_factor.service.database_now", lambda db: now)
    otp = generate_totp(RAW, timestamp=now.timestamp())
    assert match_totp(RAW, otp, timestamp=now.timestamp(), window=1).status is TOTPMatchStatus.MATCHED
    return result.challenge, otp, now


@pytest.fixture
def ready(lab_db, account, monkeypatch):
    uid, name, _ = account
    with lab_db.session() as db, db.begin():
        db.add(TotpCredential(user_id=uid, status="ENABLED", encrypted_secret=encrypt_secret(SECRET, FERNET),
                              last_used_time_step=0, verified_at=database_now(db)))
    adapter = SecurityAdapter(KEY)
    issued, otp, now = issue(lab_db, name, adapter, monkeypatch)
    return uid, name, adapter, issued, otp, now


def verify(lab_db, ready, *, token=None, otp=None, context=None):
    _, _, adapter, issued, good, _ = ready
    with lab_db.session() as db:
        return AuthService(db, adapter).verify_otp(
            VerifyOTPRequest(challenge_id=token or issued.token, otp=otp or good),
            context or ctx(), encryption_key=FERNET)


@pytest.mark.parametrize("event_type,outcome,reason,expected", [
    ("LOGIN_SUCCESS", "SUCCESS", None, "LOGIN_SUCCESS"),
    ("CHALLENGE_REJECTED", "FAILED", "INVALID_CHALLENGE", "CHALLENGE_REJECTED"),
    ("OTP_REPLAY_REJECTED", "FAILED", "OTP_REPLAY", "OTP_REPLAY_REJECTED"),
])
def test_tv2_audit_semantics_are_canonical(event_type, outcome, reason, expected):
    assert canonical_event(event_type, outcome, reason)[0] == expected


def test_success_and_consumed_challenge_reuse(lab_db, ready):
    request = ctx()
    result = verify(lab_db, ready, context=request)
    assert isinstance(result, TOTPAuthenticated)
    with lab_db.session() as db, db.begin():
        challenge = db.get(AuthChallenge, ready[3].challenge_id)
        assert challenge.consumed_at is not None
        assert db.scalar(select(func.count()).select_from(AuthSession).where(
            AuthSession.auth_challenge_id == challenge.id)) == 1
        assert set(db.scalars(select(SecurityLog.event_type).where(
            SecurityLog.request_id == request.request_id))) == {"LOGIN_SUCCESS"}
        assert db.scalar(select(LoginAttempt.outcome).where(LoginAttempt.request_id == request.request_id)) == "SUCCESS"
    assert verify(lab_db, ready) == AuthFailure("INVALID_CHALLENGE")


@pytest.mark.parametrize("mode", ["wrong", "unknown", "expired", "revoked", "replay"])
def test_expected_failures_persist_attempt_and_canonical_audit(lab_db, ready, mode):
    token, code, reason, expected = ready[3].token, "INVALID_CHALLENGE", "INVALID_CHALLENGE", "CHALLENGE_REJECTED"
    otp = ready[4]
    if mode == "unknown": token = "Z" * 43
    if mode == "wrong":
        otp = next(f"{i:06d}" for i in range(4) if match_totp(RAW, f"{i:06d}", timestamp=ready[5].timestamp(), window=1).status is TOTPMatchStatus.NO_MATCH)
        code, reason, expected = "INVALID_OTP", "INVALID_OTP", "OTP_VERIFICATION_FAILED"
    with lab_db.session() as db, db.begin():
        challenge = db.get(AuthChallenge, ready[3].challenge_id)
        if mode == "expired":
            challenge.created_at = ready[5] - timedelta(minutes=3)
            challenge.expires_at = ready[5] - timedelta(minutes=1)
        elif mode == "revoked": challenge.revoked_at = database_now(db)
        elif mode == "replay":
            row = db.scalar(select(TotpCredential).where(TotpCredential.user_id == ready[0]))
            match = match_totp(RAW, otp, timestamp=ready[5].timestamp(), window=1)
            assert match.status is TOTPMatchStatus.MATCHED
            row.last_used_time_step = match.matched_step
            code, reason, expected = "INVALID_OTP", "OTP_REPLAY", "OTP_REPLAY_REJECTED"
    request = ctx()
    assert verify(lab_db, ready, token=token, otp=otp, context=request) == AuthFailure(code)
    with lab_db.session() as db, db.begin():
        attempt = db.scalar(select(LoginAttempt).where(LoginAttempt.request_id == request.request_id))
        assert attempt.outcome == "FAILED" and attempt.user_id == (None if mode == "unknown" else ready[0])
        audit = db.scalar(select(SecurityLog).where(SecurityLog.request_id == request.request_id))
        assert (audit.event_type, audit.reason) == (expected, reason)
        assert db.get(AuthChallenge, ready[3].challenge_id).consumed_at is None


def test_five_failures_then_block_before_verifier(lab_db, ready, monkeypatch):
    wrong = next(f"{i:06d}" for i in range(4) if match_totp(RAW, f"{i:06d}", timestamp=ready[5].timestamp(), window=1).status is TOTPMatchStatus.NO_MATCH)
    for _ in range(5):
        assert verify(lab_db, ready, otp=wrong) == AuthFailure("INVALID_OTP")
    monkeypatch.setattr("app.modules.two_factor.service.TwoFactorService.verify_login_otp",
                        lambda *args, **kwargs: pytest.fail("Blocked request reached OTP verifier"))
    result = verify(lab_db, ready)
    assert isinstance(result, AuthFailure) and result.code == "RATE_LIMITED" and 1 <= result.retry_after <= 60
    # A fresh challenge and a fresh adapter instance cannot reset DB counters.
    adapter = SecurityAdapter(KEY)
    issued, otp, now = issue(lab_db, ready[1], adapter, monkeypatch)
    updated = (ready[0], ready[1], adapter, issued, otp, now)
    assert verify(lab_db, updated).code == "RATE_LIMITED"


def test_unknown_challenges_use_ip_only_and_block_at_thirty(lab_db, ready):
    for _ in range(30):
        assert verify(lab_db, ready, token="Z" * 43) == AuthFailure("INVALID_CHALLENGE")
    request = ctx()
    result = verify(lab_db, ready, token="Y" * 43, context=request)
    assert result.code == "RATE_LIMITED" and result.retry_after > 0
    with lab_db.session() as db, db.begin():
        row = db.scalar(select(LoginAttempt).where(LoginAttempt.request_id == request.request_id))
        assert row.user_id is None and row.outcome == "BLOCKED"


@pytest.mark.parametrize("scope", ["PASSWORD", "ENROLLMENT", None])
def test_login_gate_rejects_non_otp_scope(scope):
    with pytest.raises(TypeError, match="scope"):
        SecurityAdapter(KEY).check_otp(None, user_id=1, context=ctx(), scope=scope)


def test_audit_outage_rolls_back_step_challenge_session_and_attempt(lab_db, ready):
    def fail(conn, cursor, statement, params, context, many):
        if statement.lstrip().upper().startswith("INSERT INTO") and "security_logs" in statement:
            raise SQLAlchemyError("synthetic audit outage")
    request = ctx()
    event.listen(lab_db.engine, "before_cursor_execute", fail)
    try:
        assert verify(lab_db, ready, context=request) == AuthFailure("SERVICE_UNAVAILABLE")
    finally:
        event.remove(lab_db.engine, "before_cursor_execute", fail)
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(TotpCredential.last_used_time_step).where(TotpCredential.user_id == ready[0])) == 0
        assert db.get(AuthChallenge, ready[3].challenge_id).consumed_at is None
        assert db.scalar(select(func.count()).select_from(AuthSession).where(AuthSession.auth_challenge_id == ready[3].challenge_id)) == 0
        assert db.scalar(select(func.count()).select_from(LoginAttempt).where(LoginAttempt.request_id == request.request_id)) == 0


def test_concurrent_same_challenge_only_one_session(lab_db, ready):
    barrier = Barrier(2)
    def worker():
        barrier.wait(timeout=5)
        return verify(lab_db, ready)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert sum(isinstance(item, TOTPAuthenticated) for item in results) == 1
    assert sum(item == AuthFailure("INVALID_CHALLENGE") for item in results) == 1


def test_http_verify_session_reads_security_and_logout(lab_db, ready, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.delenv("AUTH_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setattr(settings, "TOTP_ENCRYPTION_KEY", SecretStr(FERNET.decode()))
    app = FastAPI()
    app.include_router(auth_router)
    app.include_router(security_router)
    app.state.auth_security = ready[2]
    def provide_db():
        with lab_db.session() as db:
            yield db
    app.dependency_overrides[get_db] = provide_db
    headers = {"Origin": "http://localhost:5173", "X-CSRF-Guard": "1"}
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post("/api/auth/verify-otp", json={"challenge_id": ready[3].token, "otp": ready[4]}, headers=headers)
        assert response.status_code == 200 and response.json()["user"]["auth_level"] == "TOTP"
        assert "secureauth_session" in client.cookies
        assert client.get("/api/auth/me").status_code == 200
        history = client.get("/api/security/history")
        assert history.status_code == 200
        assert "LOGIN_SUCCESS" in {item["event_type"] for item in history.json()["items"]}
        assert client.get("/api/security/statistics").json()["login_success"] == 1
        assert client.post("/api/auth/logout", json={}, headers=headers).status_code == 204
        assert client.get("/api/security/history").status_code == 401
