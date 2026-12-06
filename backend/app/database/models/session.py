
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    BigInteger,
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.database.models.user import User


class AuthSession(Base, CreatedAtMixin):
    __tablename__ = "sessions"

    __table_args__ = (
        CheckConstraint(
            "token_digest ~ '^[0-9a-f]{64}$'",
            name="ck_sessions_digest",
        ),
        UniqueConstraint(
            "auth_challenge_id",
            name="uq_sessions_auth_challenge",
        ),
        ForeignKeyConstraint(
            ["auth_challenge_id", "user_id"],
            ["auth_challenges.id", "auth_challenges.user_id"],
            name="fk_sessions_challenge_user",
            match="SIMPLE",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_sessions_expiry",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_sessions_revoked",
        ),
        Index("ix_sessions_user", "user_id"),
        Index("ix_sessions_expiry", "expires_at"),
    )

    token_digest: Mapped[str] = mapped_column(
        CHAR(64),
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    auth_challenge_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        nullable=True,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now() + interval '8 hours'"),
        nullable=False,
    )

    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship(
        back_populates="sessions",
    )
