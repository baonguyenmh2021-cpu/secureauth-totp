"""Group C acceptance: canonical audit, secret exclusion, transactions, retention."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import hash_password
from app.core.config import settings
from app.database.models import AuthSession, LoginAttempt, RateLimitState, SecurityLog, User
from app.database.session import get_db
from app.modules.auth.challenge_service import database_now
from app.modules.auth.schemas import LoginRequest
from app.modules.auth.router import router
from app.modules.auth.service import AuthFailure, AuthService, RequestContext
from app.modules.security_lab import repository
from app.modules.security_lab.defenses.security_logger import canonical_event, write_event
from app.modules.security_lab.service import SecurityAdapter, prune_security_logs

KEY = bytes(range(32))  # public synthetic key, not environment material
CANARY = "TV5_SYNTHETIC_SECRET_DO_NOT_LOG_2f81d8"


def context(ip="127.0.0.1"):
    return RequestContext(uuid4(), ip)


@pytest.fixture
def user(lab_db, lab_identity):
    with lab_db.session() as db, db.begin():
        row = User(**lab_identity, password_hash=hash_password(CANARY))
        db.add(row)
        db.flush()
        return row.id, row.username


def write(adapter, db, uid, ctx, event_type="PASSWORD_FAILED", outcome="FAILED", reason="INVALID_CREDENTIALS"):
    adapter.record_event(db, user_id=uid, context=ctx, event_type=event_type,
                         outcome=outcome, reason=reason)


@pytest.mark.parametrize("legacy,event_type,outcome,reason,expected_reason", [
    ("LOGIN_FAILED", "PASSWORD_FAILED", "FAILED", "INVALID_CREDENTIALS", "INVALID_CREDENTIALS"),
    ("LOGIN_PASSWORD_FAILED", "PASSWORD_FAILED", "FAILED", "INVALID_CREDENTIALS", "INVALID_CREDENTIALS"),
    ("CHALLENGE_CREATED", "OTP_CHALLENGE_ISSUED", "INFO", None, None),
    ("OTP_REQUIRED", "OTP_CHALLENGE_ISSUED", "INFO", None, None),
    ("OTP_FAILED", "OTP_VERIFICATION_FAILED", "FAILED", "INVALID_OTP", "INVALID_OTP"),
    ("2FA_ENABLED", "TWO_FACTOR_ENABLE", "SUCCESS", None, None),
    ("TOTP_ENABLED", "TWO_FACTOR_ENABLE", "SUCCESS", None, None),
    ("2FA_DISABLED", "TWO_FACTOR_DISABLE", "SUCCESS", None, None),
    ("TOTP_DISABLED", "TWO_FACTOR_DISABLE", "SUCCESS", None, None),
    ("CHALLENGE_EXPIRED", "CHALLENGE_REJECTED", "FAILED", None, "INVALID_CHALLENGE"),
    ("OTP_REPLAY_REJECTED", "OTP_REPLAY_REJECTED", "FAILED", "REPLAY", "OTP_REPLAY"),
])
def test_legacy_event_mapping(legacy, event_type, outcome, reason, expected_reason):
    assert canonical_event(legacy, outcome, reason) == (event_type, outcome, expected_reason)


@pytest.mark.parametrize("event_type,outcome,reason", [
    (CANARY, "FAILED", "INVALID_CREDENTIALS"),
    ("PASSWORD_FAILED\r\nFORGED_EVENT", "FAILED", "INVALID_CREDENTIALS"),
    ("PASSWORD_FAILED", CANARY, "INVALID_CREDENTIALS"),
    ("PASSWORD_FAILED", "FAILED", CANARY),
    ("PASSWORD_FAILED", "SUCCESS", None),
    ("LOGIN_SUCCESS", "SUCCESS", "INVALID_CREDENTIALS"),
    ("TWO_FACTOR_ENABLE", "FAILED", "OTP_REPLAY"),
    ("RATE_LIMIT_TRIGGERED", "BLOCKED", "RATE_LIMITED"),
    ("RATE_LIMIT_BLOCKED", "BLOCKED", "RATE_LIMITED"),
    ("OTP_SUCCESS", "FAILED", "INVALID_OTP"),
    ({"event": CANARY}, "FAILED", None),
    ("PASSWORD_FAILED", [CANARY], None),
    ("PASSWORD_FAILED", "FAILED", {"password": CANARY}),
])
def test_unapproved_fields_and_event_combinations_are_rejected_without_echo(event_type, outcome, reason):
    with pytest.raises(ValueError) as err:
        canonical_event(event_type, outcome, reason)
    assert CANARY not in str(err.value) and "FORGED_EVENT" not in str(err.value)


@pytest.mark.parametrize("bad_field", ["password", "otp", "secret", "qr_code", "token", "metadata", "body"])
def test_logger_has_no_arbitrary_sensitive_payload_parameter(bad_field, fake_clock):
    with pytest.raises(TypeError) as err:
        write_event(None, user_id=1, context=context(), event_type="PASSWORD_FAILED",
            outcome="FAILED", reason="INVALID_CREDENTIALS", ip="127.0.0.1",
            now=fake_clock.now(), **{bad_field: CANARY})
    assert CANARY not in str(err.value)


@pytest.mark.parametrize("user_id,ip,now_kind", [
    (True, "127.0.0.1", "aware"), (-1, "127.0.0.1", "aware"),
    (2**63, "127.0.0.1", "aware"), (1, "8.8.8.8", "aware"),
    (1, CANARY, "aware"), (1, "127.0.0.1", "naive"),
])
def test_invalid_identity_peer_or_time_rejected_before_db(user_id, ip, now_kind, fake_clock):
    now = fake_clock.now() if now_kind == "aware" else fake_clock.now().replace(tzinfo=None)
    with pytest.raises(ValueError) as err:
        write_event(None, user_id=user_id, context=context(), event_type="PASSWORD_FAILED",
            outcome="FAILED", reason="INVALID_CREDENTIALS", ip=ip, now=now)
    assert CANARY not in str(err.value)


def test_attempt_event_separation_uuid_utc_and_secret_scan(lab_db, user, fake_clock, caplog):
    uid, username = user
    ctx = context("::ffff:127.0.0.1")
    adapter = SecurityAdapter(KEY, clock=lambda db: fake_clock.now().astimezone(timezone(timedelta(hours=7))))
    with lab_db.session() as db, db.begin():
        adapter.check_password(db, username=username, context=ctx)
        adapter.record_password(db, username=username, user_id=uid, context=ctx, outcome="FAILED")
        write(adapter, db, uid, ctx, event_type="LOGIN_FAILED")
    with lab_db.session() as db, db.begin():
        attempts = db.scalars(select(LoginAttempt)).all()
        logs = db.scalars(select(SecurityLog)).all()
        assert len(attempts) == len(logs) == 1
        a, e = attempts[0], logs[0]
        assert a.request_id == e.request_id == ctx.request_id
        assert e.event_type == "PASSWORD_FAILED" and str(e.ip_address) == "127.0.0.1"
        assert a.attempted_at.astimezone(timezone.utc) == e.created_at.astimezone(timezone.utc) == fake_clock.now()
        assert a.identifier_digest is not None and len(a.identifier_digest) == 64
        persisted = repr([{col.name: getattr(row, col.name) for col in row.__table__.columns}
                          for row in attempts + logs])
        assert CANARY not in persisted and username not in persisted
        assert not any(term in persisted for term in ("otpauth://", "data:image", "Bearer ", "$argon2"))
    assert CANARY not in caplog.text


def test_same_request_can_have_different_attempt_types_without_extra_events(lab_db, user):
    uid, username = user
    adapter, ctx = SecurityAdapter(KEY), context()
    with lab_db.session() as db, db.begin():
        adapter.check_reauth(db, username=username, user_id=uid, context=ctx, scope="ENROLLMENT")
        adapter.record_password(db, username=username, user_id=uid, context=ctx, outcome="SUCCESS")
        adapter.record_otp(db, user_id=uid, scope="ENROLLMENT", context=ctx, outcome="FAILED")
        write(adapter, db, uid, ctx, event_type="TWO_FACTOR_ENABLE", reason="INVALID_OTP")
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 2
        assert db.scalar(select(func.count()).select_from(SecurityLog)) == 1


def test_duplicate_canonical_alias_event_rolls_back_whole_transaction(lab_db, user):
    uid, _ = user
    adapter, ctx = SecurityAdapter(KEY), context()
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        write(adapter, db, uid, ctx)
        write(adapter, db, uid, ctx, event_type="LOGIN_FAILED")
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(SecurityLog)) == 0


def test_different_semantic_events_per_request_are_allowed(lab_db, user):
    uid, _ = user
    adapter, ctx = SecurityAdapter(KEY), context()
    with lab_db.session() as db, db.begin():
        write(adapter, db, uid, ctx, "PASSWORD_SUCCESS", "SUCCESS", None)
        write(adapter, db, uid, ctx, "LOGIN_SUCCESS", "SUCCESS", None)
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(SecurityLog)) == 2


def test_savepoint_rollback_allows_same_event_to_be_recorded_again(lab_db, user):
    uid, _ = user
    adapter, ctx = SecurityAdapter(KEY), context()
    with lab_db.session() as db, db.begin():
        try:
            with db.begin_nested():
                write(adapter, db, uid, ctx, "TWO_FACTOR_ENABLE", "SUCCESS", None)
                raise ValueError("Synthetic late expiry")
        except ValueError:
            pass
        write(adapter, db, uid, ctx, "TWO_FACTOR_ENABLE", "FAILED", "SETUP_EXPIRED")
    with lab_db.session() as db, db.begin():
        row = db.scalars(select(SecurityLog)).one()
        assert row.outcome == "FAILED" and row.reason == "SETUP_EXPIRED"


def test_concurrent_same_uuid_and_event_only_one_insert(lab_db, user):
    uid, _ = user
    adapter, ctx, ready = SecurityAdapter(KEY), context(), Barrier(2)
    def worker(alias):
        ready.wait(timeout=5)
        try:
            with lab_db.session() as db, db.begin():
                write(adapter, db, uid, ctx, event_type=alias)
            return "written"
        except RuntimeError:
            return "duplicate"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(worker, ("PASSWORD_FAILED", "LOGIN_FAILED"))) == ["duplicate", "written"]
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(SecurityLog)) == 1


def test_audit_binds_same_context_as_admission(lab_db, user):
    uid, username = user
    adapter = SecurityAdapter(KEY)
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        adapter.check_password(db, username=username, context=context())
        write(adapter, db, uid, context())


def test_audit_request_binding_cleared_between_transactions(lab_db, user):
    uid, _ = user
    adapter = SecurityAdapter(KEY)
    with lab_db.session() as db:
        for _ in range(2):
            with db.begin():
                write(adapter, db, uid, context())
            assert "tv5_audit_request" not in db.info


def test_cannot_change_uuid_inside_one_audit_transaction(lab_db, user):
    uid, _ = user
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        adapter = SecurityAdapter(KEY)
        write(adapter, db, uid, context())
        write(adapter, db, uid, context())


def test_real_audit_insert_outage_rolls_back_auth_without_secret_echo(lab_db, user, caplog):
    uid, username = user
    def fail_audit(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("INSERT INTO") and "security_logs" in statement:
            raise SQLAlchemyError(CANARY)
    event.listen(lab_db.engine, "before_cursor_execute", fail_audit)
    try:
        with lab_db.session() as db:
            result = AuthService(db, SecurityAdapter(KEY)).login(
                LoginRequest(username=username, password=CANARY), context())
            assert result == AuthFailure("SERVICE_UNAVAILABLE")
            assert CANARY not in repr(result)
    finally:
        event.remove(lab_db.engine, "before_cursor_execute", fail_audit)
    with lab_db.session() as db, db.begin():
        for model in (LoginAttempt, SecurityLog, AuthSession, RateLimitState):
            assert db.scalar(select(func.count()).select_from(model)) == 0
    assert CANARY not in caplog.text


@pytest.mark.parametrize("fail_audit", [False, True])
def test_http_server_request_id_and_audit_error_never_echo_secrets(lab_db, user, monkeypatch, caplog, fail_audit):
    uid, username = user
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.delenv("AUTH_ALLOWED_ORIGINS", raising=False)
    app = FastAPI()
    app.include_router(router)
    app.state.auth_security = SecurityAdapter(KEY)
    def provide_db():
        with lab_db.session() as db:
            yield db
    app.dependency_overrides[get_db] = provide_db
    def force_error(conn, cursor, statement, parameters, context, executemany):
        if fail_audit and statement.lstrip().upper().startswith("INSERT INTO") and "security_logs" in statement:
            raise SQLAlchemyError(CANARY)
    event.listen(lab_db.engine, "before_cursor_execute", force_error)
    try:
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            response = client.post("/api/auth/login",
                json={"username": username, "password": CANARY + "-wrong"},
                headers={"Origin":"http://localhost:5173", "X-CSRF-Guard":"1",
                         "X-Request-ID":CANARY, "X-Forwarded-For":"8.8.8.8"})
        assert response.status_code == (503 if fail_audit else 401)
        assert response.json()["code"] == ("SERVICE_UNAVAILABLE" if fail_audit else "INVALID_CREDENTIALS")
        assert CANARY not in response.text and "set-cookie" not in response.headers
        assert response.json()["request_id"] == response.headers["X-Request-ID"] != CANARY
        with lab_db.session() as db, db.begin():
            rows = db.scalars(select(SecurityLog)).all()
            assert len(rows) == (0 if fail_audit else 1)
            if rows:
                assert str(rows[0].request_id) == response.json()["request_id"]
                assert str(rows[0].ip_address) == "127.0.0.1"  # not untrusted forwarded header
    finally:
        event.remove(lab_db.engine, "before_cursor_execute", force_error)
    assert CANARY not in caplog.text


@pytest.mark.parametrize("digest", [CANARY, "A" * 64, "f" * 63])
def test_plaintext_identifier_is_not_accepted_as_attempt_digest(digest, fake_clock):
    with pytest.raises(ValueError) as err:
        repository.add_attempt(None, context=context(), scope="PASSWORD", outcome="FAILED",
            user_id=None, identifier_digest=digest, ip="127.0.0.1", now=fake_clock.now())
    assert CANARY not in str(err.value)


@pytest.fixture
def historical_records(lab_db, user, monkeypatch):
    uid, _ = user
    with lab_db.session() as db, db.begin():
        now = database_now(db)
        for age in (31, 30, 29):
            when = now - timedelta(days=age)
            db.add(SecurityLog(user_id=uid, request_id=uuid4(), event_type="PASSWORD_FAILED",
                outcome="FAILED", reason="INVALID_CREDENTIALS", created_at=when))
            db.add(LoginAttempt(user_id=uid, request_id=uuid4(), attempt_type="OTP",
                outcome="FAILED", attempted_at=when))
        db.add(RateLimitState(scope="OTP", scope_key=f"user:{uid}", failed_count=5,
            window_started_at=now, blocked_until=now + timedelta(seconds=60)))
    monkeypatch.setattr("app.modules.security_lab.service.database_now", lambda db: now)
    return now


def test_retention_defaults_to_dry_run_and_preserves_exact_boundary(lab_db, historical_records):
    with lab_db.session() as db, db.begin():
        result = prune_security_logs(db)
        assert result.dry_run and result.attempts == result.events == 1
        assert result.cutoff == historical_records - timedelta(days=30)
        assert db.scalar(select(func.count()).select_from(SecurityLog)) == 3


def test_retention_prune_only_old_audit_and_attempts(lab_db, historical_records):
    with lab_db.session() as db, db.begin():
        result = prune_security_logs(db, dry_run=False)
        assert result.events == result.attempts == 1
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(SecurityLog)) == 2
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 2
        assert db.scalar(select(func.count()).select_from(RateLimitState)) == 1
        assert db.scalar(select(func.count()).select_from(User)) == 1


def test_retention_can_rollback_and_batch_is_bounded(lab_db, historical_records):
    with lab_db.session() as db:
        with db.begin():
            row = db.scalars(select(SecurityLog).order_by(SecurityLog.id)).first()
            db.add(SecurityLog(user_id=row.user_id, request_id=uuid4(), event_type="PASSWORD_FAILED",
                outcome="FAILED", reason="INVALID_CREDENTIALS", created_at=historical_records - timedelta(days=32)))
        tx = db.begin()
        assert prune_security_logs(db, dry_run=False, batch_size=1).events == 1
        tx.rollback()
        with db.begin():
            assert db.scalar(select(func.count()).select_from(SecurityLog)) == 4


@pytest.mark.parametrize("options", [{"dry_run":1}, {"batch_size":0}, {"batch_size":1001}, {"batch_size":True}])
def test_retention_rejects_invalid_options(options):
    with pytest.raises(ValueError):
        prune_security_logs(None, **options)


def test_retention_cannot_run_inside_auth_transaction(lab_db, user):
    uid, username = user
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        SecurityAdapter(KEY).check_password(db, username=username, context=context())
        prune_security_logs(db, dry_run=False)
