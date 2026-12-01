"""TOTP core (RFC 6238). No database, HTTP, or replay state. TV1."""
from __future__ import annotations

import hmac
import math
import time

from app.modules.totp.hotp import (
    DEFAULT_ALGORITHM, DEFAULT_DIGITS, MAX_COUNTER, _validate_profile, generate_hotp,
)

DEFAULT_PERIOD = 30
DEFAULT_T0 = 0
DEFAULT_WINDOW = 0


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


def match_totp_step(secret: bytes, otp: str, timestamp: int | float | None = None,
                    period: int = DEFAULT_PERIOD, digits: int = DEFAULT_DIGITS,
                    t0: int = DEFAULT_T0, algorithm: str = DEFAULT_ALGORITHM,
                    window: int = DEFAULT_WINDOW) -> int | None:
    """Return the unique matching step, or None for malformed/missing/ambiguous match.

    Callers must test `is not None` because step zero is valid. The window is
    trusted server configuration (0, 1 or 2), never a client parameter. Replay
    prevention and the distinct typed ambiguity result are integration concerns.
    """
    _validate_profile(secret, digits, algorithm)
    if type(window) is not int or window not in (0, 1, 2):
        raise ValueError("window must be 0, 1 or 2")
    step = calculate_time_step(timestamp, period, t0)
    if not isinstance(otp, str) or len(otp) != digits or not otp.isascii() or not otp.isdecimal():
        return None
    matches: list[int] = []
    for candidate in range(max(0, step - window), min(MAX_COUNTER, step + window) + 1):
        expected = generate_hotp(secret, candidate, digits, algorithm)
        if hmac.compare_digest(otp, expected):
            matches.append(candidate)
    return matches[0] if len(matches) == 1 else None


def verify_totp(secret: bytes, otp: str, timestamp: int | float | None = None,
                period: int = DEFAULT_PERIOD, digits: int = DEFAULT_DIGITS,
                t0: int = DEFAULT_T0, algorithm: str = DEFAULT_ALGORITHM,
                window: int = DEFAULT_WINDOW) -> bool:
    """Boolean wrapper; a matching step of zero is a success."""
    return match_totp_step(secret, otp, timestamp, period, digits, t0, algorithm, window) is not None
