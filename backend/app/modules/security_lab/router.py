
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import desc, func, select, union_all

from app.core.dependencies import DbSession, current_token
from app.database.models import LoginAttempt, SecurityLog
from app.modules.auth.router import AuthRoute, _error
from app.modules.auth.session_service import SessionService

router = APIRouter(
    prefix="/api/security",
    tags=["Security"],
    route_class=AuthRoute,
)


@router.get("/login-history")
def get_login_history(
    request: Request,
    db: DbSession,
    token: str | None = Depends(current_token),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    if not token:
        return _error(request, "UNAUTHENTICATED")

    session = SessionService(db).resolve(token)

    if session is None:
        return _error(request, "UNAUTHENTICATED")

    attempts = select(
        LoginAttempt.id.label("id"),
        LoginAttempt.attempt_type.label("event"),
        LoginAttempt.outcome.label("outcome"),
        LoginAttempt.ip_address.label("ip_address"),
        LoginAttempt.attempted_at.label("created_at"),
    ).where(
        LoginAttempt.user_id == session.user_id
    )

    security_events = select(
        SecurityLog.id.label("id"),
        SecurityLog.event_type.label("event"),
        SecurityLog.outcome.label("outcome"),
        SecurityLog.ip_address.label("ip_address"),
        SecurityLog.created_at.label("created_at"),
    ).where(
        SecurityLog.user_id == session.user_id
    )

    combined = union_all(
        attempts,
        security_events,
    ).subquery()

    total = db.scalar(
        select(func.count()).select_from(combined)
    ) or 0

    rows = db.execute(
        select(combined)
        .order_by(
            desc(combined.c.created_at),
            desc(combined.c.id),
        )
        .limit(limit)
        .offset(offset)
    ).mappings().all()

    return {
        "items": [dict(row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
