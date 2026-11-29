"""Unit tests for TOTP verification and step matching (TV1)."""

import pytest

from app.modules.totp import match_totp_step, verify_totp


@pytest.mark.skip(reason="TODO (TV1): implement after totp.py is complete")
def test_match_totp_step_exact_and_window():
    """Kiểm tra match_totp_step với window=0 (mặc định Core) và window=1 (±1 bước)."""
    assert callable(match_totp_step)
    assert callable(verify_totp)


@pytest.mark.skip(reason="TODO (TV1): implement after totp.py is complete")
def test_match_totp_step_zero_is_valid():
    """Kiểm tra time-step 0 trả về `0` (không nhầm với `None` hoặc falsy)."""


@pytest.mark.skip(reason="TODO (TV1): implement after totp.py is complete")
def test_match_totp_step_invalid_format_and_mismatch():
    """Kiểm tra OTP sai độ dài, ký tự không phải số, khoảng trắng hoặc ngoài cửa sổ window."""
