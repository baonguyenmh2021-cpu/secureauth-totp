import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional
from sqlalchemy import BigInteger, CHAR, CheckConstraint, DateTime, ForeignKey, Identity, Index, String, UniqueConstraint, desc, func
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base

if TYPE_CHECKING:
    from app.database.models.user import User

class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (
        UniqueConstraint("request_id", "attempt_type", name="uq_attempt_request_type"),
        CheckConstraint(
            "identifier_digest IS NULL OR identifier_digest ~ '^[0-9a-f]{64}$'",
            name="ck_attempt_identifier",
        ),
        CheckConstraint("attempt_type IN ('PASSWORD', 'OTP', 'ENROLLMENT')", name="ck_attempt_type"),
        CheckConstraint("outcome IN ('SUCCESS', 'FAILED', 'BLOCKED')", name="ck_attempt_outcome"),
        Index("ix_attempt_user_type_time", "user_id", "attempt_type", desc("attempted_at")),
        Index("ix_attempt_ip_type_time", "ip_address", "attempt_type", desc("attempted_at")),
        Index("ix_attempt_identifier_time", "identifier_digest", desc("attempted_at")),
        Index("ix_attempt_time", "attempted_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    identifier_digest: Mapped[Optional[str]] = mapped_column(CHAR(64), nullable=True)
    attempt_type: Mapped[str] = mapped_column(String(24), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped[Optional["User"]] = relationship(back_populates="login_attempts")