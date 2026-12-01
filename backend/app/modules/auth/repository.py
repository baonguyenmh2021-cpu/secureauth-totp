"""Authentication persistence: user lookups and explicit row locks.

The calling service owns the transaction and validation. Inputs are canonical
username/email values from auth schemas; password_hash is an Argon2id hash
produced by core.security, never a plaintext password.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import User


class UserRepository:
    """Use the caller's Session; never commit, rollback or close it."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def find_by_id(self, user_id: int) -> User | None:
        return self._db.scalar(select(User).where(User.id == user_id))

    def find_by_username(self, username: str) -> User | None:
        return self._db.scalar(select(User).where(User.username == username))

    def find_by_email(self, email: str) -> User | None:
        """Registration uniqueness lookup; not an alternative login identifier."""
        return self._db.scalar(select(User).where(User.email == email))

    def lock_by_id(self, user_id: int) -> User | None:
        """Lock the User row in the current transaction, refreshing cached state.

        Acquire in the agreed lock order, before mutating the ORM instance.
        The caller must keep the transaction open through its protected work.
        """
        stmt = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._db.scalar(stmt)

    def lock_by_username(self, username: str) -> User | None:
        """Lock an existing user by canonical username (no email fallback)."""
        stmt = (
            select(User)
            .where(User.username == username)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._db.scalar(stmt)

    def create(self, *, username: str, email: str, password_hash: str) -> User:
        """Insert a normal account and flush for identity/constraint checks.

        No role parameter, TOTP credential or session is created. Uniqueness
        violations propagate as IntegrityError; services must handle them within
        their transaction/savepoint. Pre-checks alone cannot prevent races.
        """
        if not password_hash.startswith("$argon2id$"):
            raise ValueError("Expected an Argon2id password hash")
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            role="user",
        )
        self._db.add(user)
        self._db.flush()
        return user
