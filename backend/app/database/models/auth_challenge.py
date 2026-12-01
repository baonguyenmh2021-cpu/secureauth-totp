
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    BigInteger,
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.database.models.user import User


class AuthChallenge(Base, CreatedAtMixin):
    __tablename__ = "auth_challenges"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "user_id",
            name="uq_challenges_id_user",
        ),
        CheckConstraint(
            "token_digest ~ '^[0-9a-f]{64}$'",
            name="ck_challenge_digest",
        ),
        CheckConstraint(
            "purpose = 'LOGIN_OTP'",
            name="ck_challenge_purpose",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_challenge_expiry",
        ),
        CheckConstraint(
            "consumed_at IS NULL OR "
            "(consumed_at >= created_at AND consumed_at < expires_at)",
            name="ck_challenge_consumed",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_challenge_revoked",
        ),
        CheckConstraint(
            "consumed_at IS NULL OR revoked_at IS NULL",
            name="ck_challenge_terminal",
        ),
        Index("ix_challenges_user", "user_id"),
        Index("ix_challenges_expiry", "expires_at"),
        Index(
            "uq_challenges_one_open_per_user",
            "user_id",
            unique=True,
            postgresql_where=text(
                "consumed_at IS NULL AND revoked_at IS NULL"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    token_digest: Mapped[str] = mapped_column(
        CHAR(64),
        unique=True,
        nullable=False,
    )

    purpose: Mapped[str] = mapped_column(
        String(24),
        server_default="LOGIN_OTP",
        default="LOGIN_OTP",
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now() + interval '120 seconds'"),
        nullable=False,
    )

    consumed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship(
        back_populates="challenges",
    )
