from datetime import datetime
from typing import TYPE_CHECKING, Optional
from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin
from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Integer, String, Text

if TYPE_CHECKING:
    from app.database.models.user import User

class TotpCredential(Base, TimestampMixin):
    __tablename__ = "totp_credentials"
    __table_args__ = (
        CheckConstraint("status IN ('DISABLED', 'PENDING', 'ENABLED')", name="ck_totp_status"),
        CheckConstraint("digits = 6 AND period = 30 AND algorithm = 'SHA1'", name="ck_totp_parameters"),
        CheckConstraint("last_used_time_step >= 0", name="ck_totp_step"),
        CheckConstraint("encrypted_secret IS NULL OR length(encrypted_secret) > 0", name="ck_totp_secret_nonempty"),
        CheckConstraint(
            """
            (status = 'DISABLED' AND encrypted_secret IS NULL AND pending_expires_at IS NULL
              AND last_used_time_step IS NULL AND verified_at IS NULL)
            OR (status = 'PENDING' AND encrypted_secret IS NOT NULL AND pending_expires_at IS NOT NULL
              AND last_used_time_step IS NULL AND verified_at IS NULL)
            OR (status = 'ENABLED' AND encrypted_secret IS NOT NULL AND pending_expires_at IS NULL
              AND last_used_time_step IS NOT NULL AND verified_at IS NOT NULL)
            """,
            name="ck_totp_lifecycle",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(16), server_default="DISABLED", default="DISABLED", nullable=False)
    encrypted_secret: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    digits: Mapped[int] = mapped_column(Integer, server_default="6", default=6, nullable=False)
    period: Mapped[int] = mapped_column(Integer, server_default="30", default=30, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(16), server_default="SHA1", default="SHA1", nullable=False)
    pending_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_time_step: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="totp_credential")