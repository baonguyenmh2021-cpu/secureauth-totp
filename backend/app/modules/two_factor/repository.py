"""TV4 credential persistence. Caller owns the transaction and security checks."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import TotpCredential, User
from app.modules.auth.repository import UserRepository


class CredentialRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def lock_for_user(self, user_id: int) -> tuple[User | None, TotpCredential | None]:
        """Lock User first, then Credential, also serializing missing-row creation."""
        user = UserRepository(self._db).lock_by_id(user_id)
        if user is None:
            return None, None
        credential = self._db.scalar(
            select(TotpCredential).where(TotpCredential.user_id == user_id)
            .with_for_update().execution_options(populate_existing=True)
        )
        return user, credential

    def store_pending(self, *, user: User, credential: TotpCredential | None,
                      ciphertext: str, now: datetime, expires_at: datetime) -> TotpCredential:
        """Only call with User/Credential locked and after successful re-auth.

        Existing ENABLED or live PENDING must never be overwritten. Expired
        pending rows may be reused. Never commit, close or log secret data here.
        """
        if not self._db.in_transaction():
            raise RuntimeError("credential mutation requires transaction")
        if not isinstance(ciphertext, str) or not ciphertext:
            raise ValueError("invalid encrypted credential")
        if now.utcoffset() is None or expires_at.utcoffset() is None or expires_at <= now:
            raise ValueError("invalid enrollment expiry")
        if credential is None:
            credential = TotpCredential(user_id=user.id)
            self._db.add(credential)
        else:
            if credential.user_id != user.id:
                raise RuntimeError("credential owner mismatch")
            if credential.status == "PENDING":
                if credential.pending_expires_at is None or now < credential.pending_expires_at:
                    raise RuntimeError("pending enrollment still active")
            elif credential.status != "DISABLED":
                raise RuntimeError("credential state not eligible for setup")
        credential.status = "PENDING"
        credential.encrypted_secret = ciphertext
        credential.digits = 6
        credential.period = 30
        credential.algorithm = "SHA1"
        credential.pending_expires_at = expires_at
        credential.last_used_time_step = None
        credential.verified_at = None
        self._db.flush()
        return credential

    def clear(self, credential: TotpCredential) -> None:
        """Clear a locked PENDING/ENABLED credential; never delete history."""
        if not self._db.in_transaction() or credential.status not in {"PENDING", "ENABLED"}:
            raise RuntimeError("invalid credential clear")
        credential.status = "DISABLED"
        credential.encrypted_secret = None
        credential.pending_expires_at = None
        credential.last_used_time_step = None
        credential.verified_at = None
        self._db.flush()

    def activate(self, credential: TotpCredential, *, step: int, now: datetime) -> None:
        """Consume enrollment step as part of the state transition under lock."""
        if (not self._db.in_transaction() or credential.status != "PENDING"
                or credential.pending_expires_at is None or now.utcoffset() is None
                or now >= credential.pending_expires_at or credential.last_used_time_step is not None
                or type(step) is not int or not 0 <= step <= (1 << 63) - 1):
            raise RuntimeError("invalid credential activation")
        credential.status = "ENABLED"
        credential.pending_expires_at = None
        credential.last_used_time_step = step
        credential.verified_at = now
        self._db.flush()

    def lock_open_challenges(self, user_id: int) -> None:
        """User/Credential already locked; acquire Challenge locks before Session."""
        from app.database.models import AuthChallenge
        list(self._db.scalars(select(AuthChallenge.id).where(
            AuthChallenge.user_id == user_id,
            AuthChallenge.consumed_at.is_(None), AuthChallenge.revoked_at.is_(None),
        ).order_by(AuthChallenge.id).with_for_update()))

    def lock_sessions(self, user_id: int) -> None:
        """User/Credential/Challenge already locked; acquire sessions in stable order."""
        from app.database.models import AuthSession
        list(self._db.scalars(select(AuthSession.token_digest).where(
            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None),
        ).order_by(AuthSession.token_digest).with_for_update()))

    def revoke_access(self, user_id: int, *, now: datetime) -> None:
        """Revoke all sessions/open challenges in caller transaction. Keep consumed evidence."""
        from sqlalchemy import update
        from app.database.models import AuthChallenge, AuthSession
        self._db.execute(update(AuthChallenge).where(
            AuthChallenge.user_id == user_id,
            AuthChallenge.consumed_at.is_(None), AuthChallenge.revoked_at.is_(None),
        ).values(revoked_at=now))
        self._db.execute(update(AuthSession).where(
            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None),
        ).values(revoked_at=now))

    def consume_login_step(self, *, user_id: int, credential_id: int, step: int) -> bool:
        """Atomic monotonic update; caller holds User/Credential locks.

        Recheck identity, state and stored step in SQL. Do not commit here.
        False means the conditional UPDATE changed no eligible row.
        """
        from sqlalchemy import update
        from app.modules.two_factor.replay_protection import validate_step

        if not self._db.in_transaction():
            raise RuntimeError("replay update requires caller transaction")
        validate_step(step)
        updated = self._db.scalar(update(TotpCredential).where(
            TotpCredential.id == credential_id,
            TotpCredential.user_id == user_id,
            TotpCredential.status == "ENABLED",
            TotpCredential.last_used_time_step.is_not(None),
            TotpCredential.last_used_time_step < step,
        ).values(last_used_time_step=step).returning(TotpCredential.id)
          .execution_options(synchronize_session="fetch"))
        return updated is not None
