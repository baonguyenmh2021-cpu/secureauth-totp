
"""
Unit tests for SecureAuth-TOTP security utilities.

These tests do not require PostgreSQL, FastAPI,
Frontend, or other project modules.
"""

import base64
import hashlib
import re

import pytest
from pwdlib import exceptions

from app.core.security import (
    hash_password,
    verify_password,
    verify_dummy_password,
    generate_secure_token,
    digest_token,
)


TEST_PASSWORD = "SecureAuth-Test-Password-2026"


@pytest.fixture(scope="module")
def stored_hash():
    return hash_password(TEST_PASSWORD)


# ============================================================
# 1. Password Hashing
# ============================================================

def test_hash_password_uses_argon2id(stored_hash):
    assert stored_hash.startswith("$argon2id$")
    assert stored_hash != TEST_PASSWORD


def test_hash_password_uses_unique_salt():
    first_hash = hash_password(TEST_PASSWORD)
    second_hash = hash_password(TEST_PASSWORD)

    assert first_hash != second_hash

    assert verify_password(TEST_PASSWORD, first_hash)
    assert verify_password(TEST_PASSWORD, second_hash)


# ============================================================
# 2. Password Verification
# ============================================================

def test_verify_password_accepts_correct_password(stored_hash):
    assert verify_password(
        TEST_PASSWORD,
        stored_hash,
    ) is True


def test_verify_password_rejects_wrong_password(stored_hash):
    assert verify_password(
        TEST_PASSWORD + "-wrong",
        stored_hash,
    ) is False


def test_verify_password_rejects_unsupported_hash():
    with pytest.raises(ValueError):
        verify_password(
            TEST_PASSWORD,
            "invalid-hash",
        )


def test_verify_password_rejects_corrupted_argon2id_hash():
    with pytest.raises((
        exceptions.UnknownHashError,
        exceptions.HashVerificationError,
    )):
        verify_password(
            TEST_PASSWORD,
            "$argon2id$invalid",
        )


def test_password_preserves_whitespace():
    password = "  SecureAuth-Test-Password  "
    password_hash = hash_password(password)

    assert verify_password(password, password_hash)
    assert not verify_password(
        password.strip(),
        password_hash,
    )


def test_password_supports_unicode():
    password = "Mật khẩu thử nghiệm SecureAuth"
    password_hash = hash_password(password)

    assert verify_password(password, password_hash)


def test_password_is_case_sensitive(stored_hash):
    assert not verify_password(
        TEST_PASSWORD.lower(),
        stored_hash,
    )


# ============================================================
# 3. Dummy Password Verification
# ============================================================

def test_verify_dummy_password_returns_none():
    result = verify_dummy_password(TEST_PASSWORD)

    assert result is None


def test_password_functions_reject_non_string():
    with pytest.raises(TypeError):
        hash_password(123)

    with pytest.raises(TypeError):
        verify_password(123, "hash")

    with pytest.raises(TypeError):
        verify_password("password", 123)

    with pytest.raises(TypeError):
        verify_dummy_password(123)


# ============================================================
# 4. Secure Token Generation
# ============================================================

def test_generate_secure_token_format():
    token = generate_secure_token()

    assert len(token) == 43

    assert re.fullmatch(
        r"[A-Za-z0-9_-]{43}",
        token,
    )


def test_generate_secure_token_contains_32_bytes():
    token = generate_secure_token()

    decoded = base64.urlsafe_b64decode(
        token + "=" * (-len(token) % 4)
    )

    assert len(decoded) == 32


def test_generate_secure_tokens_are_distinct():
    tokens = {
        generate_secure_token()
        for _ in range(100)
    }

    assert len(tokens) == 100


# ============================================================
# 5. SHA-256 Token Digest
# ============================================================

def test_digest_token_matches_sha256():
    token = generate_secure_token()

    expected = hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()

    result = digest_token(token)

    assert result == expected
    assert len(result) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", result)


def test_digest_token_is_deterministic():
    token = generate_secure_token()

    assert digest_token(token) == digest_token(token)


def test_digest_token_differs_for_distinct_tokens():
    first_token = generate_secure_token()
    second_token = generate_secure_token()

    assert digest_token(first_token) != digest_token(second_token)


def test_digest_token_rejects_non_ascii():
    with pytest.raises(ValueError):
        digest_token("token-đặc-biệt")


def test_digest_token_rejects_non_string():
    with pytest.raises(TypeError):
        digest_token(123)
