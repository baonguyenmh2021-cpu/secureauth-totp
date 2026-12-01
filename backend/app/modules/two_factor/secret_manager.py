"""TV4: canonical, unpadded Base32 encoding for the 160-bit website secret."""
from __future__ import annotations

import base64
import binascii
import secrets
import re

SECRET_BYTES = 20
SECRET_LENGTH = 32
_PATTERN = re.compile(r"[A-Z2-7]{32}", re.ASCII)


def encode_secret(raw_secret: bytes) -> str:
    """Encode exactly 20 raw bytes; never log the returned secret."""
    if not isinstance(raw_secret, bytes) or len(raw_secret) != SECRET_BYTES:
        raise ValueError("expected a 20-byte TOTP secret")
    return base64.b32encode(raw_secret).decode("ascii")


def decode_secret(secret: str) -> bytes:
    """Decode only the canonical website profile; no silent normalization."""
    if not isinstance(secret, str) or _PATTERN.fullmatch(secret) is None:
        raise ValueError("invalid Base32 TOTP secret")
    try:
        raw = base64.b32decode(secret, casefold=False)
    except (ValueError, binascii.Error):
        raise ValueError("invalid Base32 TOTP secret") from None
    if len(raw) != SECRET_BYTES or encode_secret(raw) != secret:
        raise ValueError("invalid Base32 TOTP secret")
    return raw


def generate_secret() -> str:
    """Generate an independent CSPRNG secret per enrollment."""
    return encode_secret(secrets.token_bytes(SECRET_BYTES))
