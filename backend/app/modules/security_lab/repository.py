"""PostgreSQL primitives. Caller owns the transaction and Session."""
import re

from sqlalchemy import delete, func, select, tuple_, union_all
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


def history_page(db, *, user_id, limit, boundary=None):
    """Select only public fields plus the internal keyset boundary ID."""
    query = select(SecurityLog.id, SecurityLog.event_type, SecurityLog.created_at,
                   SecurityLog.outcome, SecurityLog.reason).where(SecurityLog.user_id == user_id)
    if boundary is not None:
        query = query.where(tuple_(SecurityLog.created_at, SecurityLog.id) < tuple_(*boundary))
    return db.execute(query.order_by(SecurityLog.created_at.desc(), SecurityLog.id.desc())
                      .limit(limit + 1)).all()


def history_boundary_exists(db, *, user_id, timestamp, row_id):
    # A cursor is valid only for a retained event owned by the current user.
    return db.scalar(select(SecurityLog.id).where(
        SecurityLog.id == row_id, SecurityLog.user_id == user_id,
        SecurityLog.created_at == timestamp)) is not None


def security_statistics(db, *, user_id, start, end):
    """One SQL statement gives all four counts a shared READ COMMITTED snapshot."""
    event_filter = (SecurityLog.user_id == user_id, SecurityLog.created_at >= start,
                    SecurityLog.created_at < end)
    attempt_filter = (LoginAttempt.user_id == user_id, LoginAttempt.attempted_at >= start,
                      LoginAttempt.attempted_at < end)
    events = select(
        func.count().filter(SecurityLog.event_type == "LOGIN_SUCCESS",
                            SecurityLog.outcome == "SUCCESS").label("login_success")
    ).where(*event_filter).scalar_subquery()
    failures = select(
        func.count().filter(LoginAttempt.attempt_type == "PASSWORD",
                            LoginAttempt.outcome == "FAILED").label("login_failed"),
        func.count().filter(LoginAttempt.attempt_type == "OTP",
                            LoginAttempt.outcome == "FAILED").label("otp_failed"),
    ).where(*attempt_filter).subquery()
    blocked = union_all(
        select(SecurityLog.request_id.label("request_id")).where(
            *event_filter, SecurityLog.outcome == "BLOCKED", SecurityLog.request_id.is_not(None)),
        select(LoginAttempt.request_id.label("request_id")).where(
            *attempt_filter, LoginAttempt.outcome == "BLOCKED"),
    ).subquery()
    blocked_count = select(func.count(func.distinct(blocked.c.request_id))).scalar_subquery()
    return db.execute(select(events.label("login_success"), failures.c.login_failed,
                             failures.c.otp_failed, blocked_count.label("rate_limited"))).one()._mapping
