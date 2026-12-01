"""TV4: authenticated encryption of Base32 secrets, with injected key material.

The caller must provide the persistent TOTP_ENCRYPTION_KEY via trusted backend
configuration. No key generation on restart, fallback, database access or logging.
"""
from __future__ import annotations

import base64
import binascii

from cryptography.fernet import Fernet, InvalidToken

from app.modules.two_factor.secret_manager import decode_secret


class SecretEncryptionError(RuntimeError):
    """Configuration/encryption/decryption failure; never a wrong OTP result."""


def _cipher(key: str | bytes) -> Fernet:
    try:
        if isinstance(key, str):
            key = key.encode("ascii")
        if not isinstance(key, bytes) or len(key) != 44:
            raise ValueError
        raw = base64.b64decode(key, altchars=b"-_", validate=True)
        if len(raw) != 32 or base64.urlsafe_b64encode(raw) != key:
            raise ValueError
        return Fernet(key)
    except (ValueError, TypeError, UnicodeError, binascii.Error):
        raise SecretEncryptionError("invalid TOTP encryption configuration") from None


def encrypt_secret(secret: str, key: str | bytes) -> str:
    """Return authenticated ASCII ciphertext for the Text database column."""
    decode_secret(secret)
    return _cipher(key).encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_secret(ciphertext: str, key: str | bytes) -> str:
    """Authenticate ciphertext, decode and revalidate the website secret."""
    cipher = _cipher(key)
    if not isinstance(ciphertext, str) or not ciphertext or len(ciphertext) > 512:
        raise SecretEncryptionError("unable to decrypt TOTP secret")
    try:
        token = ciphertext.encode("ascii")
        # Require canonical token encoding, not ignored suffixes or whitespace.
        decoded_token = base64.b64decode(token, altchars=b"-_", validate=True)
        if base64.urlsafe_b64encode(decoded_token) != token:
            raise ValueError
        secret = cipher.decrypt(token).decode("ascii")
        decode_secret(secret)
        return secret
    except (InvalidToken, ValueError, UnicodeError, binascii.Error):
        raise SecretEncryptionError("unable to decrypt TOTP secret") from None
