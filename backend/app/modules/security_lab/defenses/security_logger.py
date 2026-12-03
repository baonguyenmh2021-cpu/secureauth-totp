"""Structured audit contract: allowlisted fields, canonical events, no raw input."""
from datetime import datetime, timezone
import hashlib

from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.database.models import SecurityLog
from app.modules.auth.service import RequestContext
from app.modules.security_lab.defenses.rate_limiter import canonical_ip

RETENTION_DAYS = 30
_AUDIT_STATE = "tv5_audit_request"

# Each pair explicitly describes one permitted semantic outcome.
_RULES = {
    "REGISTER_SUCCESS": {("SUCCESS", None)},
    "REGISTER_FAILED": {("FAILED", "ACCOUNT_CONFLICT")},
    "PASSWORD_SUCCESS": {("SUCCESS", None)},
    "PASSWORD_FAILED": {("FAILED", "INVALID_CREDENTIALS")},
    "PASSWORD_BLOCKED": {("BLOCKED", "RATE_LIMITED")},
    "OTP_CHALLENGE_ISSUED": {("INFO", None)},
    "CHALLENGE_REJECTED": {("FAILED", "INVALID_CHALLENGE"), ("BLOCKED", "RATE_LIMITED")},
    "OTP_VERIFICATION_FAILED": {("FAILED", "INVALID_OTP")},
    "OTP_VERIFIED": {("SUCCESS", None)},
    "OTP_REPLAY_REJECTED": {("FAILED", "OTP_REPLAY")},
    "OTP_BLOCKED": {("BLOCKED", "RATE_LIMITED")},
    "LOGIN_SUCCESS": {("SUCCESS", None)},
    "LOGOUT_SUCCESS": {("SUCCESS", None)},
    "UNAUTHORIZED_ACCESS": {("FAILED", "UNAUTHENTICATED"), ("FAILED", "FORBIDDEN")},
    "TWO_FACTOR_SETUP": {("SUCCESS", None), ("BLOCKED", "RATE_LIMITED")} | {
        ("FAILED", r) for r in ("INVALID_CREDENTIALS", "UNAUTHENTICATED",
                                "TWO_FACTOR_ALREADY_ENABLED", "SETUP_ALREADY_PENDING")},
    "TWO_FACTOR_CANCEL": {("SUCCESS", None), ("FAILED", "TWO_FACTOR_ALREADY_ENABLED")},
    "TWO_FACTOR_ENABLE": {("SUCCESS", None), ("BLOCKED", "RATE_LIMITED")} | {
        ("FAILED", r) for r in ("INVALID_CREDENTIALS", "UNAUTHENTICATED", "INVALID_OTP",
                                "TWO_FACTOR_ALREADY_ENABLED", "SETUP_NOT_PENDING", "SETUP_EXPIRED")},
    "TWO_FACTOR_DISABLE": {("SUCCESS", None), ("BLOCKED", "RATE_LIMITED")} | {
        ("FAILED", r) for r in ("INVALID_CREDENTIALS", "UNAUTHENTICATED", "INVALID_OTP",
                                "OTP_REPLAY", "TWO_FACTOR_NOT_ENABLED")},
}
EVENTS = frozenset(_RULES)
REASONS = frozenset(reason for pairs in _RULES.values() for _, reason in pairs if reason is not None)
_ALIASES = {
    "LOGIN_PASSWORD_FAILED": "PASSWORD_FAILED", "LOGIN_FAILED": "PASSWORD_FAILED",
    "CHALLENGE_CREATED": "OTP_CHALLENGE_ISSUED", "OTP_REQUIRED": "OTP_CHALLENGE_ISSUED",
    "TOTP_ENABLED": "TWO_FACTOR_ENABLE", "2FA_ENABLED": "TWO_FACTOR_ENABLE",
    "TOTP_DISABLED": "TWO_FACTOR_DISABLE", "2FA_DISABLED": "TWO_FACTOR_DISABLE",
    "OTP_FAILED": "OTP_VERIFICATION_FAILED",
    "OTP_SUCCESS": "OTP_VERIFIED",
}


@event.listens_for(Session, "after_transaction_end")
def _clear_audit_request(db, transaction):
    if transaction.parent is None:
        db.info.pop(_AUDIT_STATE, None)


def validate_record_context(*, user_id, context, ip, now):
    """Validate before DB I/O; error messages never include supplied values."""
    if (not isinstance(context, RequestContext) or
            (user_id is not None and (type(user_id) is not int or not 0 < user_id < 2**63))):
        raise ValueError("Invalid audit identity")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Invalid audit timestamp")
    try:
        address = canonical_ip(ip)
        if address != canonical_ip(context.ip_address):
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("Invalid audit peer address") from None
    return address, now.astimezone(timezone.utc)


def canonical_event(event_type, outcome, reason):
    if (type(event_type) is not str or type(outcome) is not str or
            (reason is not None and type(reason) is not str)):
        raise ValueError("Unsupported audit event")
    # TV2 uses OTP_FAILED for three distinct outcomes. Canonicalize by reason.
    if event_type == "OTP_FAILED":
        if reason == "INVALID_CHALLENGE":
            event_type = "CHALLENGE_REJECTED"
        elif reason in {"OTP_REPLAY", "REPLAY"}:
            event_type = "OTP_REPLAY_REJECTED"
    if event_type == "CHALLENGE_EXPIRED" and reason in {None, "CHALLENGE_EXPIRED", "INVALID_CHALLENGE"}:
        event_type, reason = "CHALLENGE_REJECTED", "INVALID_CHALLENGE"
    event_type = _ALIASES.get(event_type, event_type)
    if reason == "REPLAY":
        reason = "OTP_REPLAY"
    if (outcome, reason) not in _RULES.get(event_type, ()):
        raise ValueError("Unsupported audit event combination")
    return event_type, outcome, reason


def write_event(db, *, user_id, context, event_type, outcome, reason, ip, now):
    ip, now = validate_record_context(user_id=user_id, context=context, ip=ip, now=now)
    event_type, outcome, reason = canonical_event(event_type, outcome, reason)
    if outcome in {"SUCCESS", "INFO"} and user_id is None:
        raise ValueError("Successful audit event requires known user")
    if not db.in_transaction() or db.get_bind().dialect.name != "postgresql":
        raise RuntimeError("Audit requires caller PostgreSQL transaction")
    binding = (db.get_transaction(), context.request_id, ip)
    if db.info.get(_AUDIT_STATE, binding) != binding:
        raise RuntimeError("One audit request per transaction is required")
    db.info[_AUDIT_STATE] = binding

    # This final-stage lock serializes adapter writes for one server-owned UUID.
    # Reacquire on EVERY write: a savepoint rollback can release an advisory lock.
    key = int.from_bytes(hashlib.sha256(
        b"secureauth:audit:request:v1:" + context.request_id.bytes).digest()[:8],
        "big", signed=True)
    db.execute(select(func.pg_advisory_xact_lock(key)))
    duplicate = db.scalar(select(SecurityLog.id).where(
        SecurityLog.request_id == context.request_id, SecurityLog.event_type == event_type))
    if duplicate is not None:
        raise RuntimeError("Audit event already recorded")
    db.add(SecurityLog(user_id=user_id, event_type=event_type, outcome=outcome,
                       reason=reason, ip_address=ip, request_id=context.request_id,
                       created_at=now))
    db.flush()
