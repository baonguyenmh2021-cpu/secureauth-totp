import uuid
from typing import TYPE_CHECKING, Optional
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, String, desc
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.database.models.user import User

class SecurityLog(Base, CreatedAtMixin):
    __tablename__ = "security_logs"
    __table_args__ = (
        CheckConstraint("event_type ~ '^[A-Z][A-Z0-9_]{0,63}$'", name="ck_log_event"),
        CheckConstraint("outcome IN ('SUCCESS', 'FAILED', 'BLOCKED', 'INFO')", name="ck_log_outcome"),
        CheckConstraint("reason IS NULL OR reason ~ '^[A-Z][A-Z0-9_]{0,99}$'", name="ck_log_reason"),
        Index("ix_security_user_event_time", "user_id", "event_type", desc("created_at")),
        Index("ix_security_ip_event_time", "ip_address", "event_type", desc("created_at")),
        Index("ix_security_request", "request_id"),
        Index("ix_security_time", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    request_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)

    user: Mapped[Optional["User"]] = relationship(back_populates="security_logs")