"""TV4 lifecycle QA. Database cases reuse TV6's isolated PostgreSQL fixture.

The adapter is a test double only. No proof of real TV5 rate-limiter behavior.
"""
import pytest
from pydantic import ValidationError

from app.modules.two_factor.schemas import (
    EnableRequest, DisableRequest, CancelSetupRequest, StatusResponse, LifecycleResponse,
)


@pytest.mark.parametrize("dto", [EnableRequest, DisableRequest])
@pytest.mark.parametrize("otp", ["000000", "123456", "081804"])
def test_otp_preserved_and_repr_hidden(dto, otp):
    request = dto(password="  password  ", otp=otp)
    assert request.otp == otp and request.password.get_secret_value() == "  password  "
    assert otp not in repr(request)


@pytest.mark.parametrize("dto", [EnableRequest, DisableRequest])
@pytest.mark.parametrize("otp", ["12345", "1234567", "12345a", "12345 ", "１２３４５６", 123456, True, None])
def test_bad_otp(dto, otp):
    with pytest.raises(ValidationError):
        dto(password="valid", otp=otp)


@pytest.mark.parametrize("dto", [EnableRequest, DisableRequest])
@pytest.mark.parametrize("extra", [{"user_id": 1}, {"window": 2}, {"secret": "test"}])
def test_no_client_override(dto, extra):
    with pytest.raises(ValidationError):
        dto(password="valid", otp="123456", **extra)


@pytest.mark.parametrize("state,enabled", [("DISABLED", False), ("PENDING", False), ("ENABLED", True)])
def test_status_public_fields(state, enabled):
    assert StatusResponse(status=state, enabled=enabled).model_dump() == {"status": state, "enabled": enabled}


@pytest.mark.parametrize("state,enabled", [("DISABLED", True), ("PENDING", True), ("ENABLED", False), ("EXPIRED", False)])
def test_inconsistent_status(state, enabled):
    with pytest.raises(ValidationError):
        StatusResponse(status=state, enabled=enabled)


def test_cancel_empty_body():
    assert CancelSetupRequest().model_dump() == {}
    with pytest.raises(ValidationError):
        CancelSetupRequest(user_id=1)


# DB_CASES_START: do not run without the isolated secureauth_test database.
from datetime import timedelta
from sqlalchemy import select

from app.core.security import digest_token, generate_secure_token
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, SecurityLog
from app.modules.auth.challenge_service import database_now
from app.modules.auth.service import PasswordGate
from app.modules.auth.session_service import SessionService
from app.modules.totp import calculate_time_step, generate_hotp, match_totp_step
from app.modules.two_factor.encryption import encrypt_secret
from app.modules.two_factor.secret_manager import decode_secret
from app.modules.two_factor.service import (
    LifecycleFailure, LifecycleSucceeded, ReauthGates, TwoFactorService,
)
from tests.test_two_factor_setup import (
    db, qa_connection, key, account, credential, context, SetupSecurityDouble, PASSWORD,
)


class LifecycleSecurityDouble(SetupSecurityDouble):
    def __init__(self, *, password_blocked=False, otp_blocked=False, fail_audit=False):
        super().__init__(fail_audit=fail_audit)
        self.password_blocked = password_blocked
        self.otp_blocked = otp_blocked
        self.scopes = []

    def check_reauth(self, db, *, username, user_id, context, scope):
        self.calls.append("check_reauth")
        self.scopes.append(scope)
        return ReauthGates(
            PasswordGate(False, 30) if self.password_blocked else PasswordGate(True),
            PasswordGate(False, 60) if self.otp_blocked else PasswordGate(True),
        )

    def record_otp(self, db, *, user_id, context, scope, outcome):
        self.calls.append("record_otp")
        db.add(LoginAttempt(user_id=user_id, attempt_type=scope, outcome=outcome,
            ip_address=context.ip_address, request_id=context.request_id))
        db.flush()


def svc(db, key, security=None):
    return TwoFactorService(db, encryption_key=key, security=security)


def attempt_map(db, ctx):
    return {x.attempt_type: x.outcome for x in db.scalars(select(LoginAttempt).where(
        LoginAttempt.request_id == ctx.request_id))}


def audit(db, ctx):
    return db.scalar(select(SecurityLog).where(SecurityLog.request_id == ctx.request_id))


def prepare_otp(db, uid, raw_secret, monkeypatch):
    """Pin TV4 clock after account creation, choose a uniquely matching code."""
    now = database_now(db)
    monkeypatch.setattr("app.modules.two_factor.service.database_now", lambda _: now)
    raw = decode_secret(raw_secret)
    base_step = calculate_time_step(now.timestamp())
    for step in (base_step, base_step - 1, base_step + 1):
        otp = generate_hotp(raw, step)
        if match_totp_step(raw, otp, now.timestamp(), window=1) == step:
            return otp, step, now
    pytest.fail("QA could not find unique match in this window")


def wrong_otp(raw_secret, now):
    raw = decode_secret(raw_secret)
    # At most three accepted values; four distinct candidates suffice.
    return next(f"{i:06d}" for i in range(4)
                if match_totp_step(raw, f"{i:06d}", now.timestamp(), window=1) is None)


def change(db, key, token, otp, security, *, enabling=True, password=PASSWORD, ctx=None):
    service = svc(db, key, security)
    ctx = ctx or context()
    if enabling:
        return service.enable(EnableRequest(password=password, otp=otp), ctx, session_token=token)
    return service.disable(DisableRequest(password=password, otp=otp), ctx, session_token=token)


def add_access_rows(db, uid):
    now = database_now(db)
    open_challenge = AuthChallenge(user_id=uid, token_digest=digest_token(generate_secure_token()),
        created_at=now, expires_at=now + timedelta(minutes=2))
    extra_session = AuthSession(user_id=uid, token_digest=digest_token(generate_secure_token()),
        created_at=now, expires_at=now + timedelta(hours=8))
    db.add_all([open_challenge, extra_session]); db.flush()
    values = open_challenge.id, extra_session.token_digest
    db.commit()
    return values


@pytest.mark.parametrize("state,expected", [(None,"DISABLED"),("DISABLED","DISABLED"),
    ("PENDING","PENDING"),("EXPIRED","DISABLED"),("ENABLED","ENABLED")])
def test_status_read_only(db, key, state, expected):
    uid, token, _ = account(db, key, state)
    result = svc(db, None).status(session_token=token)
    assert result == StatusResponse(status=expected, enabled=expected == "ENABLED")
    row = credential(db, uid)
    if state is None:
        assert row is None
    elif state == "EXPIRED":
        assert row.status == "PENDING"  # GET must not mutate
    else:
        assert row.status == state


@pytest.mark.parametrize("state", [None,"DISABLED","PENDING","EXPIRED"])
def test_cancel_pending_or_idempotent(db, key, state):
    uid, token, _ = account(db, key, state)
    ctx = context()
    result = svc(db, None, SetupSecurityDouble()).cancel_setup(CancelSetupRequest(), ctx, session_token=token)
    assert result == LifecycleSucceeded(LifecycleResponse(status="DISABLED", enabled=False, reauthentication_required=False))
    row = credential(db, uid)
    if state is None:
        assert row is None
    else:
        assert row.status == "DISABLED" and row.encrypted_secret is None
        assert row.pending_expires_at is None and row.last_used_time_step is None and row.verified_at is None
    assert SessionService(db).resolve(token) is not None
    assert audit(db, ctx).outcome == "SUCCESS" and attempt_map(db, ctx) == {}


def test_cancel_enabled_rejected(db, key):
    uid, token, _ = account(db, key, "ENABLED")
    result = svc(db, key, SetupSecurityDouble()).cancel_setup(CancelSetupRequest(), context(), session_token=token)
    assert result == LifecycleFailure("TWO_FACTOR_ALREADY_ENABLED")
    assert credential(db, uid).status == "ENABLED"


def test_cancel_audit_failure_rollback(db, key):
    uid, token, _ = account(db, key, "PENDING")
    ctx = context()
    result = svc(db, key, SetupSecurityDouble(fail_audit=True)).cancel_setup(CancelSetupRequest(), ctx, session_token=token)
    assert result == LifecycleFailure("SERVICE_UNAVAILABLE")
    assert credential(db, uid).status == "PENDING" and audit(db, ctx) is None


def test_enable_consumes_enrollment_step_and_revokes(db, key, monkeypatch):
    uid, token, secret = account(db, key, "PENDING")
    other, other_token, _ = account(db, key)
    challenge, extra = add_access_rows(db, uid)
    otp, step, _ = prepare_otp(db, uid, secret, monkeypatch); db.commit()
    ctx, sec = context(), LifecycleSecurityDouble()
    result = change(db, key, token, otp, sec, ctx=ctx)
    assert result == LifecycleSucceeded(LifecycleResponse(status="ENABLED", enabled=True, reauthentication_required=True))
    row = credential(db, uid)
    assert row.status == "ENABLED" and row.last_used_time_step == step
    assert row.pending_expires_at is None and row.verified_at is not None
    assert db.get(AuthChallenge, challenge).revoked_at is not None
    assert db.get(AuthSession, extra).revoked_at is not None
    assert SessionService(db).resolve(token) is None
    assert SessionService(db).resolve(other_token).user_id == other
    assert sec.scopes == ["ENROLLMENT"] and attempt_map(db, ctx) == {"PASSWORD":"SUCCESS","ENROLLMENT":"SUCCESS"}
    assert audit(db, ctx).outcome == "SUCCESS"


@pytest.mark.parametrize("state,code", [(None,"SETUP_NOT_PENDING"),("DISABLED","SETUP_NOT_PENDING"),
                                        ("EXPIRED","SETUP_EXPIRED"),("ENABLED","TWO_FACTOR_ALREADY_ENABLED")])
def test_enable_wrong_state(db, key, state, code):
    uid, token, _ = account(db, key, state)
    ctx = context()
    result = change(db, key, token, "123456", LifecycleSecurityDouble(), ctx=ctx)
    assert result == LifecycleFailure(code)
    assert attempt_map(db, ctx) == {"PASSWORD":"SUCCESS"}
    assert audit(db, ctx).reason == code


@pytest.mark.parametrize("case", ["password","password_gate","otp_gate","otp"])
def test_enable_failed_attempt_no_activation(db, key, monkeypatch, case):
    uid, token, secret = account(db, key, "PENDING")
    otp, _, now = prepare_otp(db, uid, secret, monkeypatch)
    bad = wrong_otp(secret, now); db.commit()
    sec = LifecycleSecurityDouble(password_blocked=case=="password_gate", otp_blocked=case=="otp_gate")
    ctx = context()
    result = change(db, key, token, bad if case=="otp" else otp, sec, ctx=ctx,
        password="wrong" if case=="password" else PASSWORD)
    expected = {"password":("INVALID_CREDENTIALS",None,{"PASSWORD":"FAILED"}),
                "password_gate":("RATE_LIMITED",30,{"PASSWORD":"BLOCKED"}),
                "otp_gate":("RATE_LIMITED",60,{"PASSWORD":"SUCCESS","ENROLLMENT":"BLOCKED"}),
                "otp":("INVALID_OTP",None,{"PASSWORD":"SUCCESS","ENROLLMENT":"FAILED"})}[case]
    assert result == LifecycleFailure(expected[0], expected[1])
    assert attempt_map(db, ctx) == expected[2] and credential(db, uid).status == "PENDING"
    assert SessionService(db).resolve(token) is not None


@pytest.mark.parametrize("enabling", [True,False])
def test_lifecycle_audit_failure_rolls_back_access_and_state(db, key, monkeypatch, enabling):
    state = "PENDING" if enabling else "ENABLED"
    uid, token, secret = account(db, key, state)
    challenge, extra = add_access_rows(db, uid)
    otp, _, _ = prepare_otp(db, uid, secret, monkeypatch); db.commit()
    ctx = context()
    result = change(db, key, token, otp, LifecycleSecurityDouble(fail_audit=True), enabling=enabling, ctx=ctx)
    assert result == LifecycleFailure("SERVICE_UNAVAILABLE")
    assert credential(db, uid).status == state and SessionService(db).resolve(token) is not None
    assert db.get(AuthChallenge, challenge).revoked_at is None
    assert db.get(AuthSession, extra).revoked_at is None
    assert attempt_map(db, ctx) == {} and audit(db, ctx) is None


def test_enable_late_expiry_savepoint(db, key, monkeypatch):
    uid, token, secret = account(db, key, "PENDING")
    challenge, extra = add_access_rows(db, uid)
    otp, _, now = prepare_otp(db, uid, secret, monkeypatch)
    expiry = credential(db, uid).pending_expires_at; db.commit()
    ctx = context()
    sec = LifecycleSecurityDouble()
    original = sec.record_event
    def record(*args, **kwargs):
        original(*args, **kwargs)
        if kwargs["outcome"] == "SUCCESS":
            monkeypatch.setattr("app.modules.two_factor.service.database_now", lambda _: expiry)
    monkeypatch.setattr(sec, "record_event", record)
    result = change(db, key, token, otp, sec, ctx=ctx)
    assert result == LifecycleFailure("SETUP_EXPIRED")
    assert credential(db, uid).status == "PENDING" and credential(db, uid).last_used_time_step is None
    assert db.get(AuthChallenge, challenge).revoked_at is None and db.get(AuthSession, extra).revoked_at is None
    assert attempt_map(db, ctx) == {"PASSWORD":"SUCCESS","ENROLLMENT":"FAILED"}
    assert audit(db, ctx).reason == "SETUP_EXPIRED"


@pytest.mark.parametrize("case", ["missing","wrong_key","no_combined_gate","malformed_gate"])
def test_enable_fail_closed(db, key, monkeypatch, case):
    uid, token, secret = account(db, key, "PENDING")
    otp, _, _ = prepare_otp(db, uid, secret, monkeypatch); db.commit()
    sec = LifecycleSecurityDouble()
    if case == "malformed_gate":
        monkeypatch.setattr(sec, "check_reauth", lambda *a, **kw: True)
    if case == "no_combined_gate":
        sec = SetupSecurityDouble()
    ctx = context()
    result = change(db, None if case=="missing" else ("bad-key" if case=="wrong_key" else key), token, otp, sec, ctx=ctx)
    assert result == LifecycleFailure("INTERNAL_SERVER_ERROR" if case=="malformed_gate" else "SERVICE_UNAVAILABLE")
    assert credential(db, uid).status == "PENDING" and attempt_map(db, ctx) == {} and audit(db, ctx) is None


def test_disable_requires_enabled_and_new_otp(db, key, monkeypatch):
    uid, token, secret = account(db, key, "ENABLED")
    challenge, extra = add_access_rows(db, uid)
    otp, step, _ = prepare_otp(db, uid, secret, monkeypatch)
    # Already-used step must fail; a newer step may disable.
    row = credential(db, uid); row.last_used_time_step = step; db.commit()
    ctx = context()
    assert change(db, key, token, otp, LifecycleSecurityDouble(), enabling=False, ctx=ctx) == LifecycleFailure("OTP_REPLAY")
    assert attempt_map(db, ctx) == {"PASSWORD":"SUCCESS","OTP":"FAILED"}
    row = credential(db, uid); row.last_used_time_step = step - 1; db.commit()
    ctx, sec = context(), LifecycleSecurityDouble()
    result = change(db, key, token, otp, sec, enabling=False, ctx=ctx)
    assert result == LifecycleSucceeded(LifecycleResponse(status="DISABLED", enabled=False, reauthentication_required=True))
    row = credential(db, uid)
    assert row.status == "DISABLED" and row.encrypted_secret is None and row.last_used_time_step is None and row.verified_at is None
    assert SessionService(db).resolve(token) is None and db.get(AuthSession, extra).revoked_at is not None
    assert db.get(AuthChallenge, challenge).revoked_at is not None
    consumed = db.scalar(select(AuthChallenge).where(AuthChallenge.user_id == uid, AuthChallenge.consumed_at.is_not(None)))
    assert consumed is not None and consumed.revoked_at is None
    assert sec.scopes == ["OTP"] and attempt_map(db, ctx) == {"PASSWORD":"SUCCESS","OTP":"SUCCESS"}


def test_disable_password_session_rejected(db, key):
    uid, token, _ = account(db, key)
    result = change(db, key, token, "123456", LifecycleSecurityDouble(), enabling=False)
    assert result == LifecycleFailure("TWO_FACTOR_NOT_ENABLED")
    assert credential(db, uid) is None and SessionService(db).resolve(token) is not None


@pytest.mark.parametrize("operation", ["status","cancel","enable","disable"])
def test_invalid_session(db, key, operation):
    service = svc(db, key, LifecycleSecurityDouble())
    if operation == "status":
        result = service.status(session_token="short")
    elif operation == "cancel":
        result = service.cancel_setup(CancelSetupRequest(), context(), session_token="short")
    elif operation == "enable":
        result = service.enable(EnableRequest(password=PASSWORD, otp="123456"), context(), session_token="short")
    else:
        result = service.disable(DisableRequest(password=PASSWORD, otp="123456"), context(), session_token="short")
    assert result == LifecycleFailure("UNAUTHENTICATED")


@pytest.mark.parametrize("enabling", [True, False])
@pytest.mark.parametrize("status,expected", [("NO_MATCH", "INVALID_OTP"), ("AMBIGUOUS", "OTP_AMBIGUOUS")])
def test_typed_core_failure_preserves_lifecycle(db, key, monkeypatch, enabling, status, expected):
    from app.modules.totp import TOTPMatchResult, TOTPMatchStatus
    state = "PENDING" if enabling else "ENABLED"
    uid, token, secret = account(db, key, state)
    challenge, extra = add_access_rows(db, uid)
    otp, _, _ = prepare_otp(db, uid, secret, monkeypatch)
    row = credential(db, uid)
    before = (row.status, row.encrypted_secret, row.last_used_time_step,
              row.pending_expires_at, row.verified_at)
    db.commit()
    match = TOTPMatchResult(TOTPMatchStatus(status))
    monkeypatch.setattr("app.modules.two_factor.service.match_totp", lambda *args, **kwargs: match)
    ctx = context()
    result = change(db, key, token, otp, LifecycleSecurityDouble(), enabling=enabling, ctx=ctx)
    assert result == LifecycleFailure(expected)
    row = credential(db, uid)
    assert (row.status, row.encrypted_secret, row.last_used_time_step,
            row.pending_expires_at, row.verified_at) == before
    assert SessionService(db).resolve(token) is not None
    assert db.get(AuthChallenge, challenge).revoked_at is None
    assert db.get(AuthSession, extra).revoked_at is None
    scope = "ENROLLMENT" if enabling else "OTP"
    assert attempt_map(db, ctx) == {"PASSWORD": "SUCCESS", scope: "FAILED"}
    assert audit(db, ctx).reason == "INVALID_OTP"
    assert audit(db, ctx).outcome == "FAILED"
