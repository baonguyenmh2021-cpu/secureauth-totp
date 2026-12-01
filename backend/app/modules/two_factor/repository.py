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
