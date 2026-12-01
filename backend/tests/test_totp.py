"""Unit tests for TOTP generation (TV1 — RFC 6238)."""

import pytest

from app.modules.totp import calculate_time_step, generate_totp


@pytest.mark.skip(reason="TODO (TV1): implement after totp.py is complete")
def test_rfc6238_all_18_vectors():
    """Kiểm thử 18 test vector chuẩn RFC 6238 Appendix B (SHA1/SHA256/SHA512, 8 digits)."""
    assert callable(calculate_time_step)
    assert callable(generate_totp)


@pytest.mark.skip(reason="TODO (TV1): implement after totp.py is complete")
def test_totp_step_boundaries():
    """Kiểm tra ranh giới bước thời gian (ví dụ t=0, 29, 30, 59, 60 với period=30)."""


@pytest.mark.skip(reason="TODO (TV1): implement after totp.py is complete")
def test_totp_invalid_inputs():
    """Kiểm tra lỗi đầu vào không hợp lệ (period <= 0, timestamp < t0, secret/algorithm sai)."""
