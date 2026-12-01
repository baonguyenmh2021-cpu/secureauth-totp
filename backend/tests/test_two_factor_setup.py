"""TV4 setup tests. DB cases use TV6's isolated PostgreSQL QA fixture only.

TV5 test double is deliberately confined to the test module. This suite
validates TV4 orchestration, NOT actual rate-limit/security-lab correctness.
"""
import pytest
from pydantic import ValidationError

from app.modules.two_factor.schemas import SetupRequest, SetupResponse


@pytest.mark.parametrize("password", ["x", "  x  ", "Mật khẩu", "a" * 128])
def test_setup_request_preserves_password(password):
    request = SetupRequest(password=password)
    assert request.password.get_secret_value() == password
    assert request.model_dump(mode="json")["password"] == "**********"


@pytest.mark.parametrize("password", ["", "x" * 129, 123, True, None, b"bytes"])
def test_setup_request_rejects_invalid_password(password):
    with pytest.raises(ValidationError):
        SetupRequest(password=password)


@pytest.mark.parametrize("extra", [{"user_id": 1}, {"secret": "abc"}, {"window": 2}])
def test_setup_request_rejects_extra_fields(extra):
    with pytest.raises(ValidationError):
        SetupRequest(password="valid", **extra)


def test_setup_response_has_only_public_fields_and_hides_qr_from_repr():
    qr = "data:image/png;base64,TEST_ONLY"
    result = SetupResponse(qr_code=qr, expires_in=300)
    assert set(result.model_dump()) == {"status", "qr_code", "algorithm", "digits", "period", "expires_in"}
    assert qr not in repr(result)
    assert result.model_dump()["qr_code"] == qr


@pytest.mark.parametrize("changes", [
    {"expires_in": 0}, {"expires_in": 301}, {"expires_in": True},
    {"digits": 8}, {"algorithm": "SHA256"}, {"period": 60},
    {"qr_code": "https://example.com/qr.png"}, {"status": "ENABLED"},
])
def test_setup_response_rejects_wrong_profile(changes):
    values = {"qr_code": "data:image/png;base64,TEST_ONLY", "expires_in": 300}
    values.update(changes)
    with pytest.raises(ValidationError):
        SetupResponse(**values)


# DB_CASES_START: the tests below require the real repository and PostgreSQL.
from datetime import timedelta
from uuid import uuid4

from cryptography.fernet import Fernet
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import digest_token, generate_secure_token, hash_password
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, SecurityLog, TotpCredential, User
from app.modules.auth.challenge_service import database_now
from app.modules.auth.repository import UserRepository
from app.modules.auth.service import PasswordGate, RequestContext
from app.modules.auth.session_service import SessionService
from app.modules.two_factor.encryption import decrypt_secret, encrypt_secret
from app.modules.two_factor.repository import CredentialRepository
from app.modules.two_factor.secret_manager import generate_secret, decode_secret
from app.modules.two_factor.service import TwoFactorService, SetupFailure, SetupSucceeded
from tests.integration.test_database import db, qa_connection  # noqa: F401

PASSWORD = "TV4-QA-password-only!"


class SetupSecurityDouble:
    """Persist attempt/audit evidence in QA, never implement a real limiter."""
    def __init__(self, *, blocked=False, fail_audit=False):
        self.blocked = blocked
        self.fail_audit = fail_audit
        self.calls = []

    def check_password(self, db, *, username, context):
        self.calls.append("check_password")
        return PasswordGate(False, 60) if self.blocked else PasswordGate(True)

    def record_password(self, db, *, username, user_id, context, outcome):
        self.calls.append("record_password")
        db.add(LoginAttempt(user_id=user_id, identifier_digest=digest_token(username),
            attempt_type="PASSWORD", outcome=outcome, ip_address=context.ip_address,
            request_id=context.request_id))
        db.flush()

    def record_event(self, db, *, user_id, context, event_type, outcome, reason=None):
        self.calls.append("record_event")
        db.add(SecurityLog(user_id=user_id, event_type=event_type, outcome=outcome,
            reason=reason, ip_address=context.ip_address, request_id=context.request_id))
        db.flush()
        if self.fail_audit:
            raise SQLAlchemyError("QA-only forced audit failure")


@pytest.fixture
def key():
    return Fernet.generate_key()


def context():
    return RequestContext(uuid4(), "127.0.0.1")


def account(db, key, state=None):
    username = "qa_" + uuid4().hex
    user = UserRepository(db).create(username=username, email=username + "@example.com",
                                     password_hash=hash_password(PASSWORD))
    user_id = user.id
    now = database_now(db)
    old_secret = None
    if state is not None:
        row = TotpCredential(user_id=user_id, status="DISABLED")
        if state in {"PENDING", "EXPIRED", "ENABLED"}:
            old_secret = generate_secret()
            row.encrypted_secret = encrypt_secret(old_secret, key)
            if state == "ENABLED":
                row.status = "ENABLED"
                row.last_used_time_step = 0
                row.verified_at = now
            else:
                row.status = "PENDING"
                row.pending_expires_at = now + timedelta(seconds=-60 if state == "EXPIRED" else 300)
        db.add(row)
        db.flush()
    if state == "ENABLED":
        # Synthetic valid consumed challenge evidence, not an OTP verification test.
        challenge = AuthChallenge(user_id=user_id, token_digest=digest_token(generate_secure_token()),
            created_at=now - timedelta(seconds=10), expires_at=now + timedelta(seconds=110), consumed_at=now)
        db.add(challenge)
        db.flush()
        token = generate_secure_token()
        db.add(AuthSession(user_id=user_id, token_digest=digest_token(token),
            auth_challenge_id=challenge.id, created_at=now, expires_at=now + timedelta(hours=8)))
    else:
        token = SessionService(db).issue_password_session(user_id).token
    db.commit()  # nested QA savepoint only, outer fixture rolls everything back
    return user_id, token, old_secret


def credential(db, user_id):
    return db.scalar(select(TotpCredential).where(TotpCredential.user_id == user_id)
                     .execution_options(populate_existing=True))


def attempt(db, ctx):
    return db.scalar(select(LoginAttempt).where(LoginAttempt.request_id == ctx.request_id))


def audit(db, ctx):
    return db.scalar(select(SecurityLog).where(SecurityLog.request_id == ctx.request_id))


def setup(db, key, token, *, security=None, password=PASSWORD, ctx=None):
    ctx = ctx or context()
    return TwoFactorService(db, security=security, encryption_key=key).setup(
        SetupRequest(password=password), ctx, session_token=token)


@pytest.mark.parametrize("state", [None, "DISABLED", "EXPIRED"])
def test_setup_creates_or_reuses_pending(db, key, state):
    user_id, token, old_secret = account(db, key, state)
    before_id = None if state is None else credential(db, user_id).id
    db.commit()
    ctx, sec = context(), SetupSecurityDouble()
    result = setup(db, key, token, security=sec, ctx=ctx)
    assert isinstance(result, SetupSucceeded)
    assert result.response.status == "PENDING"
    assert result.response.qr_code.startswith("data:image/png;base64,")
    assert 1 <= result.response.expires_in <= 300
    row = credential(db, user_id)
    assert row.status == "PENDING" and row.last_used_time_step is None and row.verified_at is None
    assert row.pending_expires_at > database_now(db)
    raw = decrypt_secret(row.encrypted_secret, key)
    assert len(decode_secret(raw)) == 20
    assert raw != old_secret and raw not in row.encrypted_secret
    assert raw not in repr(result) and result.response.qr_code not in repr(result)
    if before_id is not None:
        assert row.id == before_id
    assert db.scalar(select(func.count()).select_from(TotpCredential).where(TotpCredential.user_id == user_id)) == 1
    assert attempt(db, ctx).outcome == "SUCCESS"
    assert audit(db, ctx).outcome == "SUCCESS"
    assert sec.calls == ["check_password", "record_password", "record_event"]
    assert SessionService(db).resolve(token) is not None  # pending is not activation


@pytest.mark.parametrize("state,code", [("PENDING", "SETUP_ALREADY_PENDING"),
                                        ("ENABLED", "TWO_FACTOR_ALREADY_ENABLED")])
def test_setup_never_overwrites_active_credential(db, key, state, code):
    user_id, token, _ = account(db, key, state)
    old = credential(db, user_id)
    original = (old.id, old.encrypted_secret, old.pending_expires_at, old.last_used_time_step, old.verified_at)
    db.commit()
    ctx = context()
    assert setup(db, key, token, security=SetupSecurityDouble(), ctx=ctx) == SetupFailure(code)
    row = credential(db, user_id)
    assert (row.id, row.encrypted_secret, row.pending_expires_at, row.last_used_time_step, row.verified_at) == original
    assert row.status == state
    assert attempt(db, ctx).outcome == "SUCCESS"
    assert audit(db, ctx).reason == code


@pytest.mark.parametrize("blocked", [False, True])
def test_bad_password_or_blocked_never_creates_pending(db, key, blocked):
    user_id, token, _ = account(db, key)
    ctx = context()
    result = setup(db, key, token, security=SetupSecurityDouble(blocked=blocked), password="wrong", ctx=ctx)
    assert result == (SetupFailure("RATE_LIMITED", 60) if blocked else SetupFailure("INVALID_CREDENTIALS"))
    assert credential(db, user_id) is None
    assert attempt(db, ctx).outcome == ("BLOCKED" if blocked else "FAILED")
    assert audit(db, ctx).outcome == ("BLOCKED" if blocked else "FAILED")


@pytest.mark.parametrize("kind", ["missing", "malformed", "unknown", "revoked", "expired"])
def test_invalid_session_cannot_setup(db, key, kind):
    user_id, token, _ = account(db, key)
    if kind == "missing": token = None
    elif kind == "malformed": token = "short"
    elif kind == "unknown": token = generate_secure_token()
    elif kind in {"revoked", "expired"}:
        row = db.get(AuthSession, digest_token(token))
        now = database_now(db)
        if kind == "revoked": row.revoked_at = now
        else:
            row.created_at = now - timedelta(hours=9)
            row.expires_at = now - timedelta(hours=1)
        db.commit()
    sec = SetupSecurityDouble()
    assert setup(db, key, token, security=sec) == SetupFailure("UNAUTHENTICATED")
    assert credential(db, user_id) is None and sec.calls == []


@pytest.mark.parametrize("missing", ["adapter", "key", "invalid_key"])
def test_missing_runtime_dependencies_fail_closed(db, key, missing):
    user_id, token, _ = account(db, key)
    ctx = context()
    result = setup(db, None if missing == "key" else ("bad-key" if missing == "invalid_key" else key),
                   token, security=None if missing == "adapter" else SetupSecurityDouble(), ctx=ctx)
    assert result == SetupFailure("SERVICE_UNAVAILABLE")
    assert credential(db, user_id) is None and attempt(db, ctx) is None and audit(db, ctx) is None


@pytest.mark.parametrize("state", [None, "EXPIRED"])
def test_audit_failure_rolls_back_setup(db, key, state):
    user_id, token, _ = account(db, key, state)
    old = credential(db, user_id)
    old_ciphertext = old.encrypted_secret if old else None
    db.commit()
    ctx = context()
    result = setup(db, key, token, security=SetupSecurityDouble(fail_audit=True), ctx=ctx)
    assert result == SetupFailure("SERVICE_UNAVAILABLE")
    row = credential(db, user_id)
    assert (row.encrypted_secret if row else None) == old_ciphertext
    assert attempt(db, ctx) is None and audit(db, ctx) is None


def test_setup_only_uses_session_owner(db, key):
    first, token, _ = account(db, key)
    second, _, _ = account(db, key)
    result = setup(db, key, token, security=SetupSecurityDouble())
    assert isinstance(result, SetupSucceeded)
    assert credential(db, first).status == "PENDING"
    assert credential(db, second) is None


def test_caller_transaction_is_not_committed_by_service(db, key):
    user_id, token, _ = account(db, key)
    db.scalar(select(User.id).where(User.id == user_id))
    assert db.in_transaction()
    assert setup(db, key, token, security=SetupSecurityDouble()) == SetupFailure("SERVICE_UNAVAILABLE")
    assert db.in_transaction() and credential(db, user_id) is None


def test_repository_rollback_is_owned_by_caller(db, key):
    user_id, _, _ = account(db, key)
    repo = CredentialRepository(db)
    user, row = repo.lock_for_user(user_id)
    assert row is None
    now = database_now(db)
    repo.store_pending(user=user, credential=row, ciphertext=encrypt_secret(generate_secret(), key),
                       now=now, expires_at=now + timedelta(minutes=5))
    assert credential(db, user_id).status == "PENDING"
    db.rollback()
    assert credential(db, user_id) is None


def test_qr_failure_rolls_back_password_attempt(db, key, monkeypatch):
    user_id, token, _ = account(db, key)
    ctx = context()
    def broken_qr(_uri):
        raise RuntimeError("QA-only QR failure")
    monkeypatch.setattr("app.modules.two_factor.service.generate_qr_data_url", broken_qr)
    assert setup(db, key, token, security=SetupSecurityDouble(), ctx=ctx) == SetupFailure("INTERNAL_SERVER_ERROR")
    assert credential(db, user_id) is None and attempt(db, ctx) is None and audit(db, ctx) is None


def test_invalid_gate_result_fails_closed(db, key, monkeypatch):
    user_id, token, _ = account(db, key)
    sec, ctx = SetupSecurityDouble(), context()
    monkeypatch.setattr(sec, "check_password", lambda *args, **kwargs: True)
    assert setup(db, key, token, security=sec, ctx=ctx) == SetupFailure("INTERNAL_SERVER_ERROR")
    assert credential(db, user_id) is None and attempt(db, ctx) is None and audit(db, ctx) is None
