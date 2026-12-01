
"""
Security utilities for SecureAuth-TOTP.

Responsibilities:
- Password hashing and verification using Argon2id.
- Dummy password verification for nonexistent accounts.
- Cryptographically secure token generation.
- SHA-256 token digest generation.

This module is independent of the database layer.
"""

import base64
import hashlib
import secrets

from pwdlib import PasswordHash


# ============================================================
# 1. Password Hashing Configuration
# ============================================================

_password_hasher = PasswordHash.recommended()

# Generate one dummy Argon2id hash when this module is loaded.
# Reuse it for login attempts involving nonexistent accounts.
_dummy_password_hash = _password_hasher.hash(
    secrets.token_urlsafe(32)
)


# ============================================================
# 2. Password Utilities
# ============================================================

def hash_password(password: str) -> str:
    """
    Hash a password using the recommended Argon2id algorithm.

    The original password is preserved exactly.
    No trimming, lowercasing, or normalization is performed.
    """
    if not isinstance(password, str):
        raise TypeError("password must be a string")

    return _password_hasher.hash(password)


def verify_password(
    password: str,
    password_hash: str,
) -> bool:
    """
    Verify a password against its stored Argon2id hash.

    Return False for an incorrect password.
    Raise an exception for an invalid or unsupported hash.
    """
    if not isinstance(password, str):
        raise TypeError("password must be a string")

    if not isinstance(password_hash, str):
        raise TypeError("password_hash must be a string")

    if not password_hash.startswith("$argon2id$"):
        raise ValueError("Unsupported password hash")

    return _password_hasher.verify(
        password,
        password_hash,
    )

def verify_dummy_password(password: str) -> None:
    """
    Perform dummy password verification for nonexistent users.

    This function never returns an authentication result.
    """
    if not isinstance(password, str):
        raise TypeError("password must be a string")

    _password_hasher.verify(
        password,
        _dummy_password_hash,
    )


# ============================================================
# 3. Secure Token Utilities
# ============================================================

def generate_secure_token() -> str:
    """
    Generate a cryptographically secure random token.

    - 32 random bytes.
    - Base64URL encoding.
    - No padding.
    - 43 characters.
    """
    random_bytes = secrets.token_bytes(32)

    token = base64.urlsafe_b64encode(
        random_bytes
    ).rstrip(b"=")

    return token.decode("ascii")


def digest_token(token: str) -> str:
    """
    Generate a SHA-256 hexadecimal digest of a token.

    Returns 64 lowercase hexadecimal characters.
    """
    if not isinstance(token, str):
        raise TypeError("token must be a string")

    try:
        token_bytes = token.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(
            "token must contain ASCII characters"
        ) from exc

    return hashlib.sha256(
        token_bytes
    ).hexdigest()
