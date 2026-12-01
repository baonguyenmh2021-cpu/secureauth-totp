from typing import TYPE_CHECKING, Optional
from sqlalchemy import BigInteger, CheckConstraint, Identity, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin
from sqlalchemy import BigInteger, CheckConstraint, Identity, String, Text

if TYPE_CHECKING:
    from app.database.models.auth_challenge import AuthChallenge
    from app.database.models.login_attempt import LoginAttempt
    from app.database.models.security_log import SecurityLog
    from app.database.models.session import AuthSession
    from app.database.models.totp_credential import TotpCredential

class User(Base, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("username ~ '^[a-z0-9_]{3,50}$'", name="ck_users_username"),
        CheckConstraint("email <> '' AND email = lower(btrim(email))", name="ck_users_email_normalized"),
        CheckConstraint("length(password_hash) > 0", name="ck_users_password_hash"),
        CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False,)
    role: Mapped[str] = mapped_column(String(20), server_default="user", default="user", nullable=False)

    totp_credential: Mapped[Optional["TotpCredential"]] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    challenges: Mapped[list["AuthChallenge"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    login_attempts: Mapped[list["LoginAttempt"]] = relationship(back_populates="user")
    security_logs: Mapped[list["SecurityLog"]] = relationship(back_populates="user")