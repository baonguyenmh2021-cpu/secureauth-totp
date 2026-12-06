"""Internal login-challenge primitives. The caller owns the transaction.

Acquire rate-limit locks (TV5) before calling these methods. Every writer of
TOTP credentials must lock the parent User before the credential row (TV4).
No OTP verification or authentication endpoint is provided by this module.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.security import digest_token, generate_secure_token
from app.database.models import AuthChallenge, TotpCredential
from app.modules.auth.repository import UserRepository

CHALLENGE_TTL = timedelta(seconds=120)
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


class AuthStateError(RuntimeError):
    """Internal failed precondition; never return its details to clients."""


@dataclass(frozen=True, slots=True)
class IssuedChallenge:
    challenge_id: int
    token: str = field(repr=False)
    expires_at: datetime


def database_now(db: Session) -> datetime:
    """Read actual PostgreSQL time, not the transaction-start timestamp."""
    now = db.scalar(select(func.clock_timestamp()))
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise AuthStateError("Expected timezone-aware database clock")
    return now


def token_digest_or_none(token: str) -> str | None:
    if not isinstance(token, str) or _TOKEN_PATTERN.fullmatch(token) is None:
        return None
    return digest_token(token)


def lock_user_and_credential(db: Session, user_id: int) -> TotpCredential | None:
    """Lock User then Credential, before mutation, per DEC-AUTH-53.

    Missing credential is disabled. The parent lock also serializes creation of
    a missing credential when TV4 follows the same contract.
    """
    if UserRepository(db).lock_by_id(user_id) is None:
        raise AuthStateError("Missing user")
    credential = db.scalar(
        select(TotpCredential).where(TotpCredential.user_id == user_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if credential is not None and credential.status not in {"DISABLED", "PENDING", "ENABLED"}:
        raise AuthStateError("Unexpected credential state")
    return credential


class ChallengeService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def issue(self, user_id: int) -> IssuedChallenge:
        """After successful password verification, issue only for ENABLED TOTP.

        Rate-limit checks and audit writes belong to the calling Auth Service.
        The caller must commit before returning the raw token to the client.
        """
        credential = lock_user_and_credential(self._db, user_id)
        if credential is None or credential.status != "ENABLED":
            raise AuthStateError("TOTP is not enabled")
        now = database_now(self._db)
        # Includes expired but nonterminal rows, per DB-REV-01.
        self._db.execute(update(AuthChallenge).where(
            AuthChallenge.user_id == user_id,
            AuthChallenge.consumed_at.is_(None),
            AuthChallenge.revoked_at.is_(None),
        ).values(revoked_at=now))
        token = generate_secure_token()
        row = AuthChallenge(user_id=user_id, token_digest=digest_token(token),
                            purpose="LOGIN_OTP", created_at=now,
                            expires_at=now + CHALLENGE_TTL)
        self._db.add(row)
        self._db.flush()
        return IssuedChallenge(row.id, token, row.expires_at)

    def find_user_id(self, token: str) -> int | None:
        """Non-authorizing lookup for acquiring rate-limit/User locks first."""
        digest = token_digest_or_none(token)
        if digest is None:
            return None
        return self._db.scalar(select(AuthChallenge.user_id).where(
            AuthChallenge.token_digest == digest))

    def lock_active(self, token: str, *, user_id: int) -> AuthChallenge | None:
        """Lock User, Credential, then Challenge; revalidate after waiting.

        Returns an active row, NOT proof of OTP verification. TV4 must verify
        the actual OTP and replay state in the same transaction before consume.
        Do not change locked objects before calling this method.
        """
        digest = token_digest_or_none(token)
        if digest is None:
            return None
        try:
            credential = lock_user_and_credential(self._db, user_id)
        except AuthStateError:
            return None
        if credential is None or credential.status != "ENABLED":
            return None
        row = self._db.scalar(select(AuthChallenge).where(
            AuthChallenge.token_digest == digest,
            AuthChallenge.user_id == user_id,
        ).with_for_update().execution_options(populate_existing=True))
        if row is None or row.purpose != "LOGIN_OTP":
            return None
        now = database_now(self._db)
        if row.consumed_at is not None or row.revoked_at is not None or not row.created_at <= now < row.expires_at:
            return None
        return row


class ChallengeExpired(AuthStateError):
    """Expected late expiry; outer success savepoint must be rolled back."""


def consume_verified_challenge(db: Session, row: AuthChallenge) -> datetime:
    """Caller holds User/Credential/Challenge locks and TV4 verified OTP.

    Never call independently of the enclosing success savepoint. This is an
    internal persistence primitive, not proof of OTP verification by itself.
    """
    if not db.in_transaction():
        raise AuthStateError("challenge consumption requires transaction")
    now = database_now(db)
    if (row.purpose != "LOGIN_OTP" or row.consumed_at is not None
        or row.revoked_at is not None or not row.created_at <= now < row.expires_at):
        raise ChallengeExpired("challenge no longer active")
    row.consumed_at = now
    db.flush()
    return now
