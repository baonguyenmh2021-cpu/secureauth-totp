"""TV4: replay policy for the shared enrollment/login credential counter.

A policy check alone is NOT atomic replay protection. The repository must also
conditionally update the locked credential in the caller's transaction.
"""
from dataclasses import dataclass
from typing import Literal

MAX_DB_STEP = (1 << 63) - 1  # PostgreSQL signed BIGINT, not HOTP's uint64


def validate_step(step: int) -> None:
    if type(step) is not int or not 0 <= step <= MAX_DB_STEP:
        raise ValueError("invalid database TOTP step")


def is_new_step(matched_step: int, last_used_time_step: int) -> bool:
    """ENABLED credentials must already have a consumed enrollment step."""
    validate_step(matched_step)
    validate_step(last_used_time_step)
    return matched_step > last_used_time_step


LoginOtpStatus = Literal["VERIFIED", "INVALID_OTP", "AMBIGUOUS", "REPLAY", "INVALID_CHALLENGE"]


@dataclass(frozen=True, slots=True)
class LoginOtpResult:
    status: LoginOtpStatus
    matched_step: int | None = None

    def __post_init__(self) -> None:
        if self.status == "VERIFIED":
            validate_step(self.matched_step)
        elif self.status not in ("INVALID_OTP", "AMBIGUOUS", "REPLAY", "INVALID_CHALLENGE") or self.matched_step is not None:
            raise ValueError("invalid OTP verification result")
