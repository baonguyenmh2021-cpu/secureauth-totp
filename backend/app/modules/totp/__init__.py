"""Public interface for the TOTP Core module (TV1).

Author: TV1 - Trần Quốc Trường
"""

from app.modules.totp.hotp import dynamic_truncate, generate_hotp
from app.modules.totp.totp import (
    TOTPMatchResult,
    TOTPMatchStatus,
    calculate_time_step,
    generate_totp,
    match_totp,
    match_totp_step,
    verify_totp,
)

__all__ = [
    "TOTPMatchResult",
    "TOTPMatchStatus",
    "calculate_time_step",
    "dynamic_truncate",
    "generate_hotp",
    "generate_totp",
    "match_totp",
    "match_totp_step",
    "verify_totp",
]
