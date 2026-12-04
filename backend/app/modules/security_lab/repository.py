"""PostgreSQL primitives. Caller owns the transaction and Session."""
import re

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database.models import LoginAttempt, RateLimitState, SecurityLog
from app.modules.security_lab.defenses.security_logger import validate_record_context
from app.modules.security_lab.schemas import RateLimitKey


def lock_states(db: Session, keys: tuple[RateLimitKey, ...]) -> dict[RateLimitKey, RateLimitState]:
    if not db.in_transaction() or db.get_bind().dialect.name != "postgresql":
        raise RuntimeError("Limiter requires an active PostgreSQL transaction")
    rows = {}
    # Upsert and lock in the SAME global order, including initially missing rows.
    for key in sorted(set(keys)):
        db.execute(insert(RateLimitState).values(scope=key.scope, scope_key=key.scope_key)
                   .on_conflict_do_nothing(index_elements=["scope", "scope_key"]))
        rows[key] = db.scalars(select(RateLimitState).where(
            RateLimitState.scope == key.scope, RateLimitState.scope_key == key.scope_key,
        ).with_for_update().execution_options(populate_existing=True)).one()
    return rows


def add_attempt(db: Session, *, context, scope: str, outcome: str,
                user_id: int | None, identifier_digest: str | None, ip: str, now) -> None:
    ip, now = validate_record_context(user_id=user_id, context=context, ip=ip, now=now)
    if (type(scope) is not str or type(outcome) is not str or
            scope not in {"PASSWORD", "OTP", "ENROLLMENT"} or
            outcome not in {"SUCCESS", "FAILED", "BLOCKED"}):
        raise ValueError("Invalid attempt classification")
    if identifier_digest is not None and (type(identifier_digest) is not str or
            re.fullmatch(r"[0-9a-f]{64}", identifier_digest) is None):
        raise ValueError("Invalid attempt identifier digest")
    if (scope == "PASSWORD") != (identifier_digest is not None):
        raise ValueError("Attempt identifier does not match scope")
    if outcome == "SUCCESS" and user_id is None:
        raise ValueError("Successful attempt requires known user")
    if not db.in_transaction() or db.get_bind().dialect.name != "postgresql":
        raise RuntimeError("Attempt requires caller PostgreSQL transaction")
    # Database uniqueness remains authoritative, including savepoint rollback.
    existing = db.scalar(select(LoginAttempt.id).where(
        LoginAttempt.request_id == context.request_id, LoginAttempt.attempt_type == scope,
    ))
    if existing is not None:
        raise RuntimeError("Attempt already recorded")
    db.add(LoginAttempt(user_id=user_id, identifier_digest=identifier_digest,
                        attempt_type=scope, outcome=outcome, ip_address=ip,
                        request_id=context.request_id, attempted_at=now))
    db.flush()


def prune_security_records(db, *, cutoff, batch_size, dry_run):
    """Bounded retention; does not touch credentials, sessions or limiter state."""
    counts = {}
    for name, model, timestamp in (
        ("attempts", LoginAttempt, LoginAttempt.attempted_at),
        ("events", SecurityLog, SecurityLog.created_at),
    ):
        if dry_run:
            total = db.scalar(select(func.count()).select_from(model).where(timestamp < cutoff))
            counts[name] = min(total, batch_size)
        else:
            ids = select(model.id).where(timestamp < cutoff).order_by(timestamp, model.id).limit(
                batch_size).with_for_update(skip_locked=True)
            deleted = db.scalars(delete(model).where(model.id.in_(ids)).returning(model.id)).all()
            counts[name] = len(deleted)
    return counts
