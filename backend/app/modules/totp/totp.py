"""TOTP core (RFC 6238). No database, HTTP, or replay state.

Author: TV1 - Trần Quốc Trường
Traceability: DT16-01, CORE-02, CORE-03, DEC-AUTH-26..28, DEC-AUTH-73, DR-05
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hmac
import math
import time

from app.modules.totp.hotp import (
    DEFAULT_ALGORITHM, DEFAULT_DIGITS, MAX_COUNTER, _validate_profile, generate_hotp,
)

DEFAULT_PERIOD = 30
DEFAULT_T0 = 0
DEFAULT_WINDOW = 0


class TOTPMatchStatus(str, Enum):
    """Explicit TOTP match outcome per DEC-AUTH-73 / DR-05."""

    MATCHED = "MATCHED"
    NO_MATCH = "NO_MATCH"
    AMBIGUOUS = "AMBIGUOUS"


@dataclass(frozen=True, slots=True)
class TOTPMatchResult:
    """Typed result returned by `match_totp()`.

    Invariants:
    - `MATCHED`: `matched_step` is an `int >= 0` (step `0` is valid).
    - `NO_MATCH` / `AMBIGUOUS`: `matched_step` is `None`.
    """

    status: TOTPMatchStatus
    matched_step: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, TOTPMatchStatus):
            raise ValueError("Invalid TOTP match status")

        if self.status is TOTPMatchStatus.MATCHED:
            if type(self.matched_step) is not int or self.matched_step < 0:
                raise ValueError("MATCHED result requires a non-negative integer matched_step")
        elif self.matched_step is not None:
            raise ValueError("non-MATCHED result must have matched_step=None")

    @property
    def is_matched(self) -> bool:
        """Return True iff the OTP uniquely matched a valid time-step."""
        return self.status is TOTPMatchStatus.MATCHED and self.matched_step is not None


def calculate_time_step(timestamp: int | float | None = None,
                        period: int = DEFAULT_PERIOD, t0: int = DEFAULT_T0) -> int:
    """Return floor((Unix time - T0) / period), without losing integer precision."""
    if type(period) is not int or period <= 0:
        raise ValueError("period must be a positive integer")
    if type(t0) is not int or t0 < 0:
        raise ValueError("t0 must be a non-negative integer")
    now = time.time() if timestamp is None else timestamp
    if type(now) not in (int, float) or (type(now) is float and not math.isfinite(now)):
        raise ValueError("timestamp must be finite Unix seconds")
    if now < t0:
        raise ValueError("timestamp must not precede t0")
    # For integer T0 and period, floor(now) gives the exact same step as now.
    # Avoid float division/rounding at large counter boundaries.
    step = (math.floor(now) - t0) // period
    if step > MAX_COUNTER:
        raise ValueError("time-step exceeds unsigned 64-bit range")
    return step


def generate_totp(secret: bytes, timestamp: int | float | None = None,
                  period: int = DEFAULT_PERIOD, digits: int = DEFAULT_DIGITS,
                  t0: int = DEFAULT_T0, algorithm: str = DEFAULT_ALGORITHM) -> str:
    """Generate HOTP using the current time-step as the counter."""
    return generate_hotp(secret, calculate_time_step(timestamp, period, t0), digits, algorithm)


def match_totp(secret: bytes, otp: str, timestamp: int | float | None = None, *,
               digits: int = DEFAULT_DIGITS, period: int = DEFAULT_PERIOD,
               t0: int = DEFAULT_T0, algorithm: str = DEFAULT_ALGORITHM,
               window: int = DEFAULT_WINDOW) -> TOTPMatchResult:
    """Verify a TOTP code across `[T - window, T + window]` and return a typed result.

    Distinguishes `MATCHED` (unique valid step, including `0`), `NO_MATCH`
    (malformed or unmatched OTP), and `AMBIGUOUS` (multiple steps matched) per
    DEC-AUTH-73 / DR-05. Accepts both lowercase (`sha1`) and uppercase (`SHA1`)
    algorithm names. Always evaluates every candidate step in the window using
    `hmac.compare_digest`.
    """
    normalized_algorithm = algorithm.lower() if isinstance(algorithm, str) else algorithm
    _validate_profile(secret, digits, normalized_algorithm)
    if type(window) is not int or window not in (0, 1, 2):
        raise ValueError("window must be 0, 1 or 2")
    step = calculate_time_step(timestamp, period, t0)
    if not isinstance(otp, str) or len(otp) != digits or not otp.isascii() or not otp.isdecimal():
        return TOTPMatchResult(status=TOTPMatchStatus.NO_MATCH, matched_step=None)
    matches: list[int] = []
    for candidate in range(max(0, step - window), min(MAX_COUNTER, step + window) + 1):
        expected = generate_hotp(secret, candidate, digits, normalized_algorithm)
        if hmac.compare_digest(otp, expected):
            matches.append(candidate)
    if len(matches) == 0:
        return TOTPMatchResult(status=TOTPMatchStatus.NO_MATCH, matched_step=None)
    if len(matches) == 1:
        return TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=matches[0])
    return TOTPMatchResult(status=TOTPMatchStatus.AMBIGUOUS, matched_step=None)


def match_totp_step(secret: bytes, otp: str, timestamp: int | float | None = None,
                    period: int = DEFAULT_PERIOD, digits: int = DEFAULT_DIGITS,
                    t0: int = DEFAULT_T0, algorithm: str = DEFAULT_ALGORITHM,
                    window: int = DEFAULT_WINDOW) -> int | None:
    """Return the unique matching step, or None for malformed/missing/ambiguous match.

    Compatibility wrapper around `match_totp()`. Callers must test `is not None`
    because step zero is valid. Accepts both lowercase (`sha1`) and uppercase
    (`SHA1`) algorithm names consistently with `match_totp()`. Callers that
    need to distinguish `AMBIGUOUS` from `NO_MATCH` (per DEC-AUTH-73 / DR-05)
    should call `match_totp()`.
    """
    result = match_totp(
        secret,
        otp,
        timestamp,
        digits=digits,
        period=period,
        t0=t0,
        algorithm=algorithm,
        window=window,
    )
    return result.matched_step


def verify_totp(secret: bytes, otp: str, timestamp: int | float | None = None,
                period: int = DEFAULT_PERIOD, digits: int = DEFAULT_DIGITS,
                t0: int = DEFAULT_T0, algorithm: str = DEFAULT_ALGORITHM,
                window: int = DEFAULT_WINDOW) -> bool:
    """Boolean wrapper; a matching step of zero is a success."""
    return match_totp_step(secret, otp, timestamp, period, digits, t0, algorithm, window) is not None
