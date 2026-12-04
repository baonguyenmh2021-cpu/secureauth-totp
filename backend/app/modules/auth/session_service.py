"""Internal server-side session foundation; no routes or cookie handling.

Password session issuance requires successful password verification by the
caller. OTP session issuance is an internal primitive used only after TV4 verification
and challenge consumption within the caller success savepoint.
No transaction is committed or rolled back by this service.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import digest_token, generate_secure_token
from app.database.models import AuthChallenge, AuthSession, User
from app.modules.auth.challenge_service import (
    AuthStateError, database_now, lock_user_and_credential, token_digest_or_none,
)

SESSION_TTL = timedelta(hours=8)


@dataclass(frozen=True, slots=True)
class IssuedSession:
    token: str = field(repr=False)
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class SessionContext:
    user_id: int
    username: str
    email: str
    role: str
    auth_level: Literal["PASSWORD", "TOTP"]
    expires_at: datetime


class SessionService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def issue_password_session(self, user_id: int) -> IssuedSession:
        """Internal primitive, only after caller verifies password + rate limit.

        Reject ENABLED TOTP even if invoked by mistake. Audit and commit must
        succeed before the caller sends a cookie. Never expose as a route.
        """
        credential = lock_user_and_credential(self._db, user_id)
        if credential is not None and credential.status == "ENABLED":
            raise AuthStateError("OTP required")
        now = database_now(self._db)
        token = generate_secure_token()
        row = AuthSession(token_digest=digest_token(token), user_id=user_id,
                          auth_challenge_id=None, created_at=now,
                          expires_at=now + SESSION_TTL)
        self._db.add(row)
        self._db.flush()
        return IssuedSession(token, row.expires_at)

    def issue_totp_session(self, *, user_id: int, challenge: AuthChallenge) -> IssuedSession:
        """Only after verified OTP and consumed challenge under caller locks.

        The unique composite FK is a second defense against duplicate sessions.
        The caller must audit and commit before releasing the raw token.
        """
        if not self._db.in_transaction():
            raise AuthStateError("session issuance requires transaction")
        now = database_now(self._db)
        if (challenge.user_id != user_id or challenge.purpose != "LOGIN_OTP"
            or challenge.revoked_at is not None or challenge.consumed_at is None
            or not challenge.created_at <= challenge.consumed_at < challenge.expires_at
            or challenge.consumed_at > now):
            raise AuthStateError("invalid consumed challenge evidence")
        # Caller already holds User/Credential/Challenge locks; do not acquire
        # additional earlier-order locks after writing the challenge.
        token = generate_secure_token()
        row = AuthSession(token_digest=digest_token(token), user_id=user_id,
                          auth_challenge_id=challenge.id, created_at=now,
                          expires_at=now + SESSION_TTL)
        self._db.add(row)
        self._db.flush()
        return IssuedSession(token, row.expires_at)

    def resolve(self, token: str) -> SessionContext | None:
        """Read persisted session + user + challenge evidence, no TTL renewal.

        This lookup does not lock rows. State-changing protected operations
        must revalidate authorization in their own transaction as appropriate.
        """
        digest = token_digest_or_none(token)
        if digest is None:
            return None
        result = self._db.execute(select(AuthSession, User, AuthChallenge).select_from(AuthSession)
            .join(User, User.id == AuthSession.user_id)
            .outerjoin(AuthChallenge, (AuthChallenge.id == AuthSession.auth_challenge_id)
                       & (AuthChallenge.user_id == AuthSession.user_id))
            .where(AuthSession.token_digest == digest)
            .execution_options(populate_existing=True)).one_or_none()
        if result is None:
            return None
        row, user, challenge = result
        now = database_now(self._db)
        if row.revoked_at is not None or not row.created_at <= now < row.expires_at:
            return None
        if user.role not in {"user", "admin"}:
            return None
        level: Literal["PASSWORD", "TOTP"] = "PASSWORD"
        if row.auth_challenge_id is not None:
            if (challenge is None or challenge.purpose != "LOGIN_OTP"
                or challenge.revoked_at is not None or challenge.consumed_at is None
                or not challenge.created_at <= challenge.consumed_at < challenge.expires_at
                or challenge.consumed_at > row.created_at):
                return None
            level = "TOTP"
        return SessionContext(user.id, user.username, user.email, user.role, level, row.expires_at)

    def revoke(self, token: str) -> bool:
        """Revoke the presented session, idempotently; caller commits/audits.

        Lock User then Credential before Session, following shared lock order.
        Never delete evidence or revoke other sessions of the same account.
        """
        digest = token_digest_or_none(token)
        if digest is None:
            return False
        user_id = self._db.scalar(select(AuthSession.user_id).where(
            AuthSession.token_digest == digest))
        if user_id is None:
            return False
        try:
            lock_user_and_credential(self._db, user_id)
        except AuthStateError:
            return False
        now = database_now(self._db)
        changed = self._db.scalar(update(AuthSession).where(
            AuthSession.token_digest == digest,
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        ).values(revoked_at=now).returning(AuthSession.token_digest))
        return changed is not None
