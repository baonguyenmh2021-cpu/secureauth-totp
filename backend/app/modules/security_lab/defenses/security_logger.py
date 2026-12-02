"""Minimum mandatory audit writer for the real Auth/2FA adapter."""
from app.database.models import SecurityLog

EVENTS = frozenset({
    "REGISTER_SUCCESS", "REGISTER_FAILED", "PASSWORD_SUCCESS", "PASSWORD_FAILED",
    "PASSWORD_BLOCKED", "OTP_CHALLENGE_ISSUED", "CHALLENGE_REJECTED",
    "OTP_VERIFICATION_FAILED", "OTP_REPLAY_REJECTED", "OTP_BLOCKED",
    "LOGIN_SUCCESS", "LOGOUT_SUCCESS", "TWO_FACTOR_SETUP", "TWO_FACTOR_CANCEL",
    "TWO_FACTOR_ENABLE", "TWO_FACTOR_DISABLE",
})
REASONS = frozenset({
    "ACCOUNT_CONFLICT", "RATE_LIMITED", "INVALID_CREDENTIALS", "UNAUTHENTICATED",
    "TWO_FACTOR_ALREADY_ENABLED", "SETUP_ALREADY_PENDING", "SETUP_NOT_PENDING",
    "SETUP_EXPIRED", "TWO_FACTOR_NOT_ENABLED", "INVALID_OTP", "OTP_REPLAY",
    "INVALID_CHALLENGE", "REPLAY",
})


def write_event(db, *, user_id, context, event_type, outcome, reason, ip, now):
    if event_type not in EVENTS or outcome not in {"SUCCESS", "FAILED", "BLOCKED", "INFO"}:
        raise ValueError("Unsupported audit event")
    if reason is not None and reason not in REASONS:
        raise ValueError("Unsupported audit reason")
    db.add(SecurityLog(user_id=user_id, event_type=event_type, outcome=outcome,
                       reason=reason, ip_address=ip, request_id=context.request_id,
                       created_at=now))
    db.flush()
