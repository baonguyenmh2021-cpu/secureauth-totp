"""TV2 Sprint 02; isolated PostgreSQL QA fixture supplied by TV6."""
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.core.security import digest_token, generate_secure_token, hash_password
from app.database.models import AuthChallenge, AuthSession, TotpCredential
from app.modules.auth.challenge_service import (
    AuthStateError, ChallengeService, database_now,
)
from app.modules.auth.repository import UserRepository
from app.modules.auth.session_service import SessionService
from .test_database import db, qa_connection  # noqa: F401


@pytest.fixture(scope="module")
def password_hash():
    return hash_password("QA-only-password-2026!")


def account(db, password_hash, status=None):
    name = "qa_" + uuid4().hex
    user = UserRepository(db).create(username=name, email=f"{name}@example.com", password_hash=password_hash)
    if status is not None:
        now = database_now(db)
        fields = {"user_id": user.id, "status": status}
        if status == "ENABLED":
            fields.update(encrypted_secret="QA-placeholder-not-a-real-secret", verified_at=now, last_used_time_step=1)
        elif status == "PENDING":
            fields.update(encrypted_secret="QA-placeholder-not-a-real-secret", pending_expires_at=now + timedelta(minutes=5))
        db.add(TotpCredential(**fields))
        db.flush()
    return user


def test_challenge_digest_and_exact_ttl(db, password_hash):
    user = account(db, password_hash, "ENABLED")
    issued = ChallengeService(db).issue(user.id)
    row = db.get(AuthChallenge, issued.challenge_id)
    assert len(issued.token) == 43
    assert issued.token not in repr(issued)
    assert row.token_digest == digest_token(issued.token)
    assert row.purpose == "LOGIN_OTP"
    assert row.expires_at - row.created_at == timedelta(seconds=120)
    assert issued.expires_at == row.expires_at


@pytest.mark.parametrize("status", [None, "DISABLED", "PENDING"])
def test_challenge_requires_enabled_credential(db, password_hash, status):
    user = account(db, password_hash, status)
    with pytest.raises(AuthStateError):
        ChallengeService(db).issue(user.id)
    assert db.scalar(select(func.count()).select_from(AuthChallenge).where(AuthChallenge.user_id == user.id)) == 0


def test_challenge_replaces_expired_nonterminal_row(db, password_hash):
    user = account(db, password_hash, "ENABLED")
    now = database_now(db)
    old = AuthChallenge(user_id=user.id, token_digest=digest_token(generate_secure_token()),
                        created_at=now - timedelta(minutes=3), expires_at=now - timedelta(minutes=1))
    db.add(old)
    db.flush()
    issued = ChallengeService(db).issue(user.id)
    db.refresh(old)
    assert old.revoked_at is not None
    assert issued.challenge_id != old.id
    assert db.scalar(select(func.count()).select_from(AuthChallenge).where(
        AuthChallenge.user_id == user.id, AuthChallenge.revoked_at.is_(None), AuthChallenge.consumed_at.is_(None))) == 1


def test_challenge_lookup_owner_and_revocation(db, password_hash):
    user = account(db, password_hash, "ENABLED")
    other = account(db, password_hash, "ENABLED")
    service = ChallengeService(db)
    issued = service.issue(user.id)
    assert service.find_user_id(issued.token) == user.id
    assert service.lock_active(issued.token, user_id=user.id).id == issued.challenge_id
    assert service.lock_active(issued.token, user_id=other.id) is None
    assert service.find_user_id("invalid") is None
    assert service.lock_active("invalid", user_id=user.id) is None
    service.issue(user.id)
    assert service.lock_active(issued.token, user_id=user.id) is None


def test_expired_challenge_cannot_be_locked_active(db, password_hash):
    user = account(db, password_hash, "ENABLED")
    now = database_now(db)
    token = generate_secure_token()
    db.add(AuthChallenge(user_id=user.id, token_digest=digest_token(token),
                         created_at=now - timedelta(minutes=3), expires_at=now - timedelta(minutes=1)))
    db.flush()
    assert ChallengeService(db).lock_active(token, user_id=user.id) is None


@pytest.mark.parametrize("status", [None, "DISABLED", "PENDING"])
def test_password_session_digest_ttl_and_context(db, password_hash, status):
    user = account(db, password_hash, status)
    service = SessionService(db)
    issued = service.issue_password_session(user.id)
    row = db.get(AuthSession, digest_token(issued.token))
    assert issued.token not in repr(issued)
    assert row.auth_challenge_id is None
    assert row.expires_at - row.created_at == timedelta(hours=8)
    context = service.resolve(issued.token)
    assert context.user_id == user.id
    assert context.role == "user"
    assert context.auth_level == "PASSWORD"
    assert context.expires_at == issued.expires_at
    assert service.resolve(issued.token).expires_at == issued.expires_at


def test_password_session_denied_for_enabled_credential(db, password_hash):
    user = account(db, password_hash, "ENABLED")
    with pytest.raises(AuthStateError):
        SessionService(db).issue_password_session(user.id)
    assert db.scalar(select(func.count()).select_from(AuthSession).where(AuthSession.user_id == user.id)) == 0


def test_revoke_is_idempotent_and_only_current_session(db, password_hash):
    user = account(db, password_hash)
    service = SessionService(db)
    first = service.issue_password_session(user.id)
    second = service.issue_password_session(user.id)
    assert service.revoke(first.token) is True
    assert service.revoke(first.token) is False
    assert service.resolve(first.token) is None
    assert service.resolve(second.token).user_id == user.id
    assert service.resolve("invalid") is None
    assert service.revoke("invalid") is False


def test_expired_session_is_denied(db, password_hash):
    user = account(db, password_hash)
    now = database_now(db)
    token = generate_secure_token()
    db.add(AuthSession(user_id=user.id, token_digest=digest_token(token), created_at=now - timedelta(hours=9), expires_at=now - timedelta(hours=1)))
    db.flush()
    assert SessionService(db).resolve(token) is None


def test_unconsumed_challenge_is_not_totp_session_evidence(db, password_hash):
    # Deliberately malformed QA-only row: the DB FK cannot ensure consumption.
    user = account(db, password_hash, "ENABLED")
    challenge = ChallengeService(db).issue(user.id)
    now = database_now(db)
    token = generate_secure_token()
    db.add(AuthSession(user_id=user.id, token_digest=digest_token(token), auth_challenge_id=challenge.challenge_id,
                       created_at=now, expires_at=now + timedelta(hours=8)))
    db.flush()
    assert SessionService(db).resolve(token) is None


def test_services_do_not_commit(db, password_hash):
    # A savepoint rollback must remove all challenge/session/user writes.
    with db.begin_nested() as nested:
        user = account(db, password_hash)
        enabled = account(db, password_hash, "ENABLED")
        issued = SessionService(db).issue_password_session(user.id)
        challenge = ChallengeService(db).issue(enabled.id)
        nested.rollback()
    assert SessionService(db).resolve(issued.token) is None
    assert ChallengeService(db).find_user_id(challenge.token) is None
