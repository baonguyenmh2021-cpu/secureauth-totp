"""SecureAuth V3: isolated PostgreSQL/ORM acceptance checks.

Run only against secureauth_test. The canonical app DDL is executed inside
an outer transaction in a unique temporary QA schema; all DDL and rows are rolled back.
Existing objects in public are not used or changed. Requires CREATE on secureauth_test.
No changes are made to secureauth_app. Requires the V3 SQL file in backend/sql/schema.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.database.models import (
    AuthChallenge, AuthSession, LoginAttempt, RateLimitState,
    SecurityLog, TotpCredential, User,
)

SCHEMA = Path(__file__).resolve().parents[2] / "sql" / "schema" / "secureauth_schema_v3_app.sql"
TEST_DB = "secureauth_test"
TABLES = {"users", "totp_credentials", "auth_challenges", "sessions",
          "login_attempts", "security_logs", "rate_limit_states"}


@pytest.fixture(scope="module")
def qa_connection():
    url = settings.test_database_url
    if url.database != TEST_DB or settings.DB_NAME == TEST_DB:
        pytest.fail("Safety: expected a separate secureauth_test database")
    engine = create_engine(url, isolation_level="READ COMMITTED", poolclass=NullPool)
    try:
        with engine.connect() as conn:
            outer = conn.begin()
            try:
                target = conn.execute(text("SELECT current_database(), current_user")).one()
                if tuple(target) != (TEST_DB, "secureauth_app"):
                    pytest.fail(f"Safety: unexpected test target {target}")
                if not conn.scalar(text("SELECT pg_try_advisory_xact_lock(160016, 603)")):
                    pytest.fail("Another database QA run holds the test lock")
                if not conn.scalar(text("SELECT has_database_privilege(current_user, current_database(), 'CREATE')")):
                    pytest.fail("Test role needs CREATE on database secureauth_test (not on app database)")
                # Generated identifier contains only lowercase ASCII letters, digits and underscore.
                schema = "qa_v3_" + uuid4().hex
                conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
                # Reuse the canonical DDL, excluding its app-only guard, GRANT,
                # SET ROLE, BEGIN and final COMMIT. Never execute the full app script here.
                source = SCHEMA.read_text(encoding="utf-8-sig")
                marker = "CREATE TABLE public.users ("
                if source.count(marker) != 1 or not source.rstrip().endswith("COMMIT;"):
                    pytest.fail("Unexpected V3 SQL layout; review the schema file")
                ddl = source[source.index(marker):source.rindex("COMMIT;")]
                # The canonical V3 DDL uses explicit public. qualifiers.
                # Redirect only this reviewed DDL body to the isolated schema.
                ddl = ddl.replace("public.", f'"{schema}".')
                conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", pg_catalog')
                with conn.connection.driver_connection.cursor() as cursor:
                    cursor.execute(ddl, prepare=False)
                    while cursor.nextset():
                        pass
                actual = set(conn.scalars(
                    text("SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = :schema"),
                    {"schema": schema},
                ))
                assert actual == TABLES
                yield conn
            finally:
                if outer.is_active:
                    outer.rollback()
    finally:
        engine.dispose()


@pytest.fixture
def db(qa_connection):
    case = qa_connection.begin_nested()
    try:
        with Session(bind=qa_connection, autoflush=False, expire_on_commit=False,
                     join_transaction_mode="create_savepoint") as session:
            yield session
    finally:
        if case.is_active:
            case.rollback()


def digest():
    return uuid4().hex + uuid4().hex


def make_user(db):
    name = "qa_" + uuid4().hex
    user = User(username=name, email=f"{name}@example.com", password_hash="qa-placeholder-not-a-real-hash")
    db.add(user)
    db.flush()
    return user


def make_challenge(db, user, **kwargs):
    challenge = AuthChallenge(user_id=user.id, token_digest=digest(), **kwargs)
    db.add(challenge)
    db.flush()
    return challenge


def reject(db, model, constraint, **values):
    with pytest.raises(IntegrityError) as error:
        with db.begin_nested():
            db.execute(insert(model).values(**values))
    assert error.value.orig.diag.constraint_name == constraint


def test_user_crud_and_defaults(db):
    user = make_user(db)
    db.refresh(user)
    assert user.role == "user"
    assert user.created_at.utcoffset() is not None
    assert db.scalar(select(User).where(User.username == user.username)).id == user.id
    user.email = "updated_" + user.email
    db.flush()
    db.refresh(user)
    assert user.email.startswith("updated_")
    db.delete(user)
    db.flush()
    assert db.scalar(select(User.id).where(User.id == user.id)) is None


def test_user_constraints(db):
    user = make_user(db)
    reject(db, User, "users_username_key", username=user.username,
           email=uuid4().hex + "@example.com", password_hash="dummy")
    reject(db, User, "ck_users_role", username="qa_" + uuid4().hex,
           email=uuid4().hex + "@example.com", password_hash="dummy", role="invalid")


def test_totp_lifecycle(db):
    user = make_user(db)
    credential = TotpCredential(user_id=user.id)
    db.add(credential)
    db.flush()
    db.refresh(credential)
    assert (credential.status, credential.digits, credential.period, credential.algorithm) == ("DISABLED", 6, 30, "SHA1")
    credential.status = "PENDING"
    credential.encrypted_secret = "qa-placeholder-ciphertext"
    credential.pending_expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
    db.flush()
    credential.status = "ENABLED"
    credential.pending_expires_at = None
    credential.verified_at = datetime.now(timezone.utc)
    credential.last_used_time_step = 123
    db.flush()
    db.refresh(credential)
    assert credential.status == "ENABLED"
    assert credential.last_used_time_step == 123


def test_totp_invalid_lifecycle(db):
    user = make_user(db)
    reject(db, TotpCredential, "ck_totp_lifecycle", user_id=user.id, status="ENABLED")


def test_rev01_open_challenge_and_expired_challenge(db):
    user = make_user(db)
    now = datetime.now(timezone.utc)
    challenge = make_challenge(db, user, created_at=now - timedelta(minutes=3),
                               expires_at=now - timedelta(minutes=1))
    # Expiry alone does not free the partial unique index.
    reject(db, AuthChallenge, "uq_challenges_one_open_per_user", user_id=user.id, token_digest=digest())
    challenge.revoked_at = now
    db.flush()
    next_challenge = make_challenge(db, user)
    assert next_challenge.id != challenge.id


def test_rev02_password_and_totp_session(db):
    user = make_user(db)
    challenge = make_challenge(db, user)
    challenge.consumed_at = challenge.created_at
    db.flush()
    first = AuthSession(token_digest=digest(), user_id=user.id)
    second = AuthSession(token_digest=digest(), user_id=user.id, auth_challenge_id=challenge.id)
    db.add_all([first, second])
    db.flush()
    assert db.get(AuthSession, first.token_digest).auth_challenge_id is None
    assert db.get(AuthSession, second.token_digest).auth_challenge_id == challenge.id
    reject(db, AuthSession, "uq_sessions_auth_challenge", token_digest=digest(),
           user_id=user.id, auth_challenge_id=challenge.id)


def test_rev02_cross_user_and_retention(db):
    user = make_user(db)
    other = make_user(db)
    challenge = make_challenge(db, user)
    challenge.consumed_at = challenge.created_at
    db.flush()
    reject(db, AuthSession, "fk_sessions_challenge_user", token_digest=digest(),
           user_id=other.id, auth_challenge_id=challenge.id)
    session = AuthSession(token_digest=digest(), user_id=user.id, auth_challenge_id=challenge.id)
    db.add(session)
    db.flush()
    with pytest.raises(IntegrityError) as error:
        with db.begin_nested():
            db.execute(delete(AuthChallenge).where(AuthChallenge.id == challenge.id))
    assert error.value.orig.diag.constraint_name == "fk_sessions_challenge_user"


def test_rev03_rate_scope(db):
    key = "ip:192.0.2.10"
    for scope in ("PASSWORD", "OTP", "ENROLLMENT"):
        db.add(RateLimitState(scope=scope, scope_key=key))
    db.flush()
    for scope in ("PASSWORD", "OTP", "ENROLLMENT"):
        assert db.get(RateLimitState, (scope, key)).failed_count == 0
    reject(db, RateLimitState, "ck_rate_scope", scope="INVALID", scope_key=key)
    reject(db, RateLimitState, "ck_rate_window", scope="PASSWORD", scope_key="ip:192.0.2.11", failed_count=1)


def test_rev04_attempt_types_and_inet_uuid(db):
    user = make_user(db)
    request = uuid4()
    for kind in ("PASSWORD", "OTP", "ENROLLMENT"):
        attempt = LoginAttempt(user_id=user.id, request_id=request, attempt_type=kind,
                               outcome="FAILED", ip_address="192.0.2.10")
        db.add(attempt)
        db.flush()
        db.refresh(attempt)
        assert attempt.request_id == request
        assert str(attempt.ip_address) == "192.0.2.10"
    reject(db, LoginAttempt, "uq_attempt_request_type", user_id=user.id,
           request_id=request, attempt_type="OTP", outcome="FAILED")


def test_security_log(db):
    user = make_user(db)
    event = SecurityLog(user_id=user.id, event_type="LOGIN_SUCCESS", outcome="SUCCESS",
                        request_id=uuid4(), ip_address="2001:db8::1")
    db.add(event)
    db.flush()
    db.refresh(event)
    assert event.created_at.utcoffset() is not None
    assert str(event.ip_address) == "2001:db8::1"
    reject(db, SecurityLog, "ck_log_event", event_type="bad", outcome="INFO")


def test_all_three_update_triggers(db):
    user = make_user(db)
    credential = TotpCredential(user_id=user.id)
    rate = RateLimitState(scope="PASSWORD", scope_key="ip:192.0.2.12")
    db.add_all([credential, rate])
    db.flush()
    old = datetime(2000, 1, 1, tzinfo=timezone.utc)
    # An explicitly supplied old value is overridden by the real DB trigger.
    for obj in (user, credential, rate):
        obj.updated_at = old
        db.flush()
        db.refresh(obj)
        assert obj.updated_at > old
        assert obj.updated_at.utcoffset() is not None


def test_session_rollback_and_savepoint_commit(db):
    user = make_user(db)
    name = user.username
    db.rollback()
    assert db.scalar(select(User.id).where(User.username == name)) is None
    user = make_user(db)
    name = user.username
    db.commit()  # releases ORM savepoint only; fixture's outer transaction remains
    assert db.scalar(select(User.id).where(User.username == name)) == user.id
