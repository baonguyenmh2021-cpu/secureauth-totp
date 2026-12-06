"""HOTP core (RFC 4226); SHA-256/512 support for RFC 6238.

Author: TV1 - Trần Quốc Trường
"""
from __future__ import annotations

import hmac

DEFAULT_DIGITS = 6
DEFAULT_ALGORITHM = "sha1"
SUPPORTED_ALGORITHMS = ("sha1", "sha256", "sha512")
MAX_COUNTER = (1 << 64) - 1


def _validate_profile(secret: bytes, digits: int, algorithm: str) -> None:
    if not isinstance(secret, bytes) or not secret:
        raise ValueError("secret must be non-empty bytes")
    if type(digits) is not int or digits not in (6, 8):
        raise ValueError("digits must be 6 or 8")
    if not isinstance(algorithm, str) or algorithm not in SUPPORTED_ALGORITHMS:
        raise ValueError("unsupported HMAC algorithm")


def dynamic_truncate(hmac_digest: bytes) -> int:
    """Extract the unsigned 31-bit value using the digest's last nibble."""
    if not isinstance(hmac_digest, bytes) or len(hmac_digest) not in (20, 32, 64):
        raise ValueError("expected a SHA-1/256/512 digest")
    offset = hmac_digest[-1] & 0x0F
    return int.from_bytes(hmac_digest[offset:offset + 4], "big") & 0x7FFFFFFF


def generate_hotp(secret: bytes, counter: int, digits: int = DEFAULT_DIGITS,
                  algorithm: str = DEFAULT_ALGORITHM) -> str:
    """Generate a fixed-width decimal OTP from an unsigned 64-bit counter."""
    _validate_profile(secret, digits, algorithm)
    if type(counter) is not int or not 0 <= counter <= MAX_COUNTER:
        raise ValueError("counter must be an unsigned 64-bit integer")
    digest = hmac.digest(secret, counter.to_bytes(8, "big"), algorithm)
    return str(dynamic_truncate(digest) % (10 ** digits)).zfill(digits)
