"""Unit tests for HOTP Core (TV1 — RFC 4226)."""

import pytest

from app.modules.totp import dynamic_truncate, generate_hotp


@pytest.mark.skip(reason="TODO (TV1): implement after hotp.py is complete")
def test_rfc4226_all_10_vectors():
    """Kiểm thử 10 test vector chuẩn RFC 4226 Appendix D (counter 0..9, 6 digits, SHA-1)."""
    assert callable(generate_hotp)
    assert callable(dynamic_truncate)


@pytest.mark.skip(reason="TODO (TV1): implement after hotp.py is complete")
def test_hotp_leading_zeros_and_digits():
    """Đảm bảo OTP luôn giữ đủ độ dài `digits` kể cả khi có số 0 ở đầu."""


@pytest.mark.skip(reason="TODO (TV1): implement after hotp.py is complete")
def test_hotp_invalid_inputs():
    """Kiểm tra lỗi đầu vào không hợp lệ (secret rỗng, counter âm, digits/algorithm sai)."""
