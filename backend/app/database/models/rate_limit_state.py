
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    FetchedValue,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class RateLimitState(Base):
    __tablename__ = "rate_limit_states"

    __table_args__ = (
        CheckConstraint(
            "scope IN ('PASSWORD', 'OTP', 'ENROLLMENT')",
            name="ck_rate_scope",
        ),
        CheckConstraint(
            "scope_key ~ '^(user|identifier|ip):.+$'",
            name="ck_rate_key",
        ),
        CheckConstraint(
            "failed_count >= 0",
            name="ck_rate_count",
        ),
        CheckConstraint(
            "(failed_count = 0 AND window_started_at IS NULL) "
            "OR (failed_count > 0 AND window_started_at IS NOT NULL)",
            name="ck_rate_window",
        ),
        CheckConstraint(
            "blocked_until IS NULL OR "
            "(failed_count > 0 AND window_started_at IS NOT NULL "
            "AND blocked_until >= window_started_at)",
            name="ck_rate_block",
        ),
        Index("ix_rate_updated", "updated_at"),
    )

    scope: Mapped[str] = mapped_column(
        String(24),
        primary_key=True,
    )

    scope_key: Mapped[str] = mapped_column(
        String(128),
        primary_key=True,
    )

    failed_count: Mapped[int] = mapped_column(
        Integer,
        server_default="0",
        default=0,
        nullable=False,
    )

    window_started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    blocked_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        server_onupdate=FetchedValue(),
        nullable=False,
    )
