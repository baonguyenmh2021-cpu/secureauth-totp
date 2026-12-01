"""Isolated TV2 orchestration tests; fake TV5 only within tests, never runtime."""
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import digest_token, hash_password, verify_password
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, SecurityLog, TotpCredential, User
from app.modules.auth.challenge_service import database_now
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.auth.service import (
    AuthFailure, AuthService, OTPRequired, PasswordAuthenticated, PasswordGate,
    Registered, RequestContext,
)
from .test_database import db, qa_connection  # noqa: F401

PASSWORD = "QA-only-password-2026!"


class TestOnlySecurity:
    """Records DB evidence, but intentionally does NOT implement real limiter.

    Tests exercise service orchestration, not TV5 limiter correctness.
    """
    __test__ = False

    def __init__(self, blocked=False, fail_event=None):
        self.blocked = blocked
        self.fail_event = fail_event
        self.checks = 0

    def check_password(self, db, *, username, context):
        self.checks += 1
        return PasswordGate(False, 60) if self.blocked else PasswordGate(True)

    def record_password(self, db, *, username, user_id, context, outcome):
        db.add(LoginAttempt(user_id=user_id, identifier_digest=digest_token(username),
            attempt_type="PASSWORD", outcome=outcome, ip_address=context.ip_address,
            request_id=context.request_id))
        db.flush()

    def record_event(self, db, *, user_id, context, event_type, outcome, reason=None):
        db.add(SecurityLog(user_id=user_id, event_type=event_type, outcome=outcome,
            reason=reason, ip_address=context.ip_address, request_id=context.request_id))
        db.flush()
        if self.fail_event == event_type:
            raise SQLAlchemyError("QA forced audit failure")


def ctx():
    return RequestContext(uuid4(), "127.0.0.1")


def registration(username=None, email=None):
    username = username or "qa_" + uuid4().hex
    return RegisterRequest(username=username, email=email or f"{username}@example.com", password=PASSWORD)


def account(db, status=None, corrupt=False):
    name = "qa_" + uuid4().hex
    row = UserRepository(db).create(username=name, email=f"{name}@example.com",
        password_hash=hash_password(PASSWORD))
    if corrupt:
        row.password_hash = "corrupt-hash"
    if status is not None:
        now = database_now(db)
        fields = {"user_id": row.id, "status": status}
        if status == "ENABLED":
            fields.update(encrypted_secret="QA-only-placeholder", verified_at=now, last_used_time_step=1)
        elif status == "PENDING":
            fields.update(encrypted_secret="QA-only-placeholder", pending_expires_at=now + timedelta(minutes=5))
        db.add(TotpCredential(**fields))
    user_id = row.id
    db.commit()  # isolated fixture savepoint; outer QA transaction still rolls back
    return user_id, name


def count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where))


def events(db, context):
    return set(db.scalars(select(SecurityLog.event_type).where(SecurityLog.request_id == context.request_id)))


def attempt(db, context):
    return db.scalar(select(LoginAttempt).where(LoginAttempt.request_id == context.request_id))


def test_register_creates_only_normal_account(db):
    request, context = registration(), ctx()
    result = AuthService(db, TestOnlySecurity()).register(request, context)
    assert isinstance(result, Registered)
    row = db.get(User, int(result.user.id))
    assert row.role == "user" and verify_password(PASSWORD, row.password_hash)
    assert PASSWORD not in repr(result)
    for model in (TotpCredential, AuthChallenge, AuthSession):
        assert count(db, model, model.user_id == row.id) == 0
    assert events(db, context) == {"REGISTER_SUCCESS"}


@pytest.mark.parametrize("field", ["username", "email"])
def test_register_duplicate_returns_generic_conflict(db, field):
    service = AuthService(db, TestOnlySecurity())
    original = registration()
    assert isinstance(service.register(original, ctx()), Registered)
    duplicate = registration(username=original.username if field == "username" else None,
                             email=str(original.email) if field == "email" else None)
    context = ctx()
    assert service.register(duplicate, context) == AuthFailure("ACCOUNT_CONFLICT")
    assert events(db, context) == {"REGISTER_FAILED"}


def test_register_audit_failure_rolls_back_account(db):
    request, context = registration(), ctx()
    result = AuthService(db, TestOnlySecurity(fail_event="REGISTER_SUCCESS")).register(request, context)
    assert result == AuthFailure("SERVICE_UNAVAILABLE")
    assert UserRepository(db).find_by_username(request.username) is None
    assert not events(db, context)


@pytest.mark.parametrize("status", [None, "DISABLED", "PENDING"])
def test_login_password_branch(db, status):
    user_id, name = account(db, status)
    context = ctx()
    result = AuthService(db, TestOnlySecurity()).login(LoginRequest(username=name, password=PASSWORD), context)
    assert isinstance(result, PasswordAuthenticated)
    assert result.user.auth_level == "PASSWORD" and not result.user.two_factor_enabled
    assert result.session.token not in repr(result)
    assert db.get(AuthSession, digest_token(result.session.token)).user_id == user_id
    assert count(db, AuthChallenge, AuthChallenge.user_id == user_id) == 0
    assert attempt(db, context).outcome == "SUCCESS"
    assert events(db, context) == {"PASSWORD_SUCCESS", "LOGIN_SUCCESS"}


def test_enabled_requires_challenge_not_session(db):
    user_id, name = account(db, "ENABLED")
    context = ctx()
    result = AuthService(db, TestOnlySecurity()).login(LoginRequest(username=name, password=PASSWORD), context)
    assert isinstance(result, OTPRequired)
    assert db.get(AuthChallenge, result.challenge.challenge_id).token_digest == digest_token(result.challenge.token)
    assert count(db, AuthSession, AuthSession.user_id == user_id) == 0
    assert attempt(db, context).outcome == "SUCCESS"
    assert events(db, context) == {"PASSWORD_SUCCESS", "OTP_CHALLENGE_ISSUED"}


@pytest.mark.parametrize("missing", [True, False])
def test_missing_and_wrong_password_are_indistinguishable(db, missing):
    user_id, name = account(db)
    if missing:
        name = "qa_" + uuid4().hex
    context = ctx()
    result = AuthService(db, TestOnlySecurity()).login(LoginRequest(username=name, password="wrong"), context)
    assert result == AuthFailure("INVALID_CREDENTIALS")
    assert attempt(db, context).outcome == "FAILED"
    assert events(db, context) == {"PASSWORD_FAILED"}
    assert count(db, AuthSession, AuthSession.user_id == user_id) == 0


def test_blocked_before_password_verification(db, monkeypatch):
    user_id, name = account(db)
    def forbidden(*args):
        pytest.fail("Must not verify blocked request")
    monkeypatch.setattr("app.modules.auth.service.verify_password", forbidden)
    monkeypatch.setattr("app.modules.auth.service.verify_dummy_password", forbidden)
    context = ctx()
    result = AuthService(db, TestOnlySecurity(blocked=True)).login(LoginRequest(username=name, password=PASSWORD), context)
    assert result == AuthFailure("RATE_LIMITED", 60)
    assert attempt(db, context).outcome == "BLOCKED"
    assert count(db, AuthSession, AuthSession.user_id == user_id) == 0


@pytest.mark.parametrize("operation", ["register", "login"])
def test_missing_security_adapter_fails_closed(db, operation):
    service = AuthService(db)
    request = registration() if operation == "register" else LoginRequest(username="qa_missing", password=PASSWORD)
    assert getattr(service, operation)(request, ctx()) == AuthFailure("SERVICE_UNAVAILABLE")
    assert not db.in_transaction()


def test_login_audit_failure_rolls_back_session_and_attempt(db):
    user_id, name = account(db)
    context = ctx()
    result = AuthService(db, TestOnlySecurity(fail_event="LOGIN_SUCCESS")).login(LoginRequest(username=name, password=PASSWORD), context)
    assert result == AuthFailure("SERVICE_UNAVAILABLE")
    assert count(db, AuthSession, AuthSession.user_id == user_id) == 0
    assert attempt(db, context) is None and not events(db, context)


def test_challenge_audit_failure_rolls_back_issue(db):
    user_id, name = account(db, "ENABLED")
    context = ctx()
    result = AuthService(db, TestOnlySecurity(fail_event="OTP_CHALLENGE_ISSUED")).login(LoginRequest(username=name, password=PASSWORD), context)
    assert result == AuthFailure("SERVICE_UNAVAILABLE")
    assert count(db, AuthChallenge, AuthChallenge.user_id == user_id) == 0
    assert attempt(db, context) is None and not events(db, context)


def test_existing_session_rejects_login(db):
    user_id, name = account(db)
    adapter = TestOnlySecurity()
    service = AuthService(db, adapter)
    request = LoginRequest(username=name, password=PASSWORD)
    first = service.login(request, ctx())
    assert isinstance(first, PasswordAuthenticated)
    second = service.login(request, ctx(), current_session_token=first.session.token)
    assert second == AuthFailure("ALREADY_AUTHENTICATED")
    assert adapter.checks == 1
    assert count(db, AuthSession, AuthSession.user_id == user_id) == 1


def test_corrupt_hash_fails_closed(db):
    user_id, name = account(db, corrupt=True)
    result = AuthService(db, TestOnlySecurity()).login(LoginRequest(username=name, password=PASSWORD), ctx())
    assert result == AuthFailure("INTERNAL_SERVER_ERROR")
    assert count(db, AuthSession, AuthSession.user_id == user_id) == 0


def test_commit_failure_never_returns_session(db):
    from sqlalchemy import event
    user_id, name = account(db)
    context = ctx()
    def reject_commit(session):
        raise SQLAlchemyError("QA forced commit failure")
    event.listen(db, "before_commit", reject_commit)
    try:
        result = AuthService(db, TestOnlySecurity()).login(
            LoginRequest(username=name, password=PASSWORD), context)
    finally:
        event.remove(db, "before_commit", reject_commit)
    assert result == AuthFailure("SERVICE_UNAVAILABLE")
    assert count(db, AuthSession, AuthSession.user_id == user_id) == 0
    assert attempt(db, context) is None and not events(db, context)


def test_service_does_not_commit_caller_transaction(db):
    request = registration()
    with db.begin():
        result = AuthService(db, TestOnlySecurity()).register(request, ctx())
        assert result == AuthFailure("SERVICE_UNAVAILABLE")
        assert db.in_transaction()
        assert UserRepository(db).find_by_username(request.username) is None
