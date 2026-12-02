"""PostgreSQL primitives. Caller owns the transaction and Session."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database.models import LoginAttempt, RateLimitState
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
