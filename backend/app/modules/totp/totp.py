"""TOTP (Time-Based One-Time Password) core implementation — RFC 6238.

Module độc lập thuộc TV1 (TOTP Core), không phụ thuộc FastAPI hay Database.
Hợp đồng tích hợp TV1 -> TV4/TV5:
- Nhận `secret: bytes`, `otp: str`, hỗ trợ truyền `timestamp` trong kiểm thử.
- `match_totp_step()` trả `int | None` (kiểm tra `step is not None` vì 0 là step hợp lệ).
- Mặc định tại Core: `period=30`, `digits=6`, `t0=0`, `algorithm="sha1"`, `window=0`.
"""

from __future__ import annotations

from app.modules.totp.hotp import DEFAULT_ALGORITHM, DEFAULT_DIGITS

DEFAULT_PERIOD = 30
DEFAULT_T0 = 0
DEFAULT_WINDOW = 0


def calculate_time_step(
    timestamp: int | float | None = None,
    period: int = DEFAULT_PERIOD,
    t0: int = DEFAULT_T0,
) -> int:
    """Tính time-step T = floor((timestamp - t0) / period) theo RFC 6238.

    Args:
        timestamp: Unix timestamp (giây). Nếu None thì dùng thời gian hiện tại.
        period: Độ dài bước thời gian X (giây), mặc định 30.
        t0: Thời điểm mốc T0 (giây), mặc định 0.

    Returns:
        Giá trị time-step nguyên không âm.
    """
    raise NotImplementedError("TODO (TV1): implement calculate_time_step per RFC 6238")


def generate_totp(
    secret: bytes,
    timestamp: int | float | None = None,
    period: int = DEFAULT_PERIOD,
    digits: int = DEFAULT_DIGITS,
    t0: int = DEFAULT_T0,
    algorithm: str = DEFAULT_ALGORITHM,
) -> str:
    """Sinh mã TOTP tại thời điểm `timestamp` theo RFC 6238.

    Args:
        secret: Khóa bí mật dạng bytes.
        timestamp: Unix timestamp (giây). Nếu None thì lấy thời gian hiện tại.
        period: Bước thời gian X (giây), mặc định 30.
        digits: Số chữ số OTP, mặc định 6.
        t0: Thời điểm mốc T0 (giây), mặc định 0.
        algorithm: Thuật toán băm HMAC ("sha1", "sha256", "sha512").

    Returns:
        Chuỗi OTP có độ dài `digits` (giữ các số 0 ở đầu).
    """
    raise NotImplementedError("TODO (TV1): implement generate_totp per RFC 6238")


def match_totp_step(
    secret: bytes,
    otp: str,
    timestamp: int | float | None = None,
    period: int = DEFAULT_PERIOD,
    digits: int = DEFAULT_DIGITS,
    t0: int = DEFAULT_T0,
    algorithm: str = DEFAULT_ALGORITHM,
    window: int = DEFAULT_WINDOW,
) -> int | None:
    """Xác minh mã TOTP trong khoảng [T - window, T + window] và trả về step khớp.

    Args:
        secret: Khóa bí mật dạng bytes.
        otp: Chuỗi mã OTP cần kiểm tra (không trim/biến đổi ngầm sai quy tắc).
        timestamp: Unix timestamp (giây). Nếu None thì lấy thời gian hiện tại.
        period: Bước thời gian X (giây), mặc định 30.
        digits: Số chữ số OTP, mặc định 6.
        t0: Thời điểm mốc T0 (giây), mặc định 0.
        algorithm: Thuật toán băm HMAC ("sha1", "sha256", "sha512").
        window: Độ lệch bước thời gian cho phép (mặc định 0 tại Core; website dùng 1).

    Returns:
        `int` (time-step khớp, có thể bằng 0) nếu hợp lệ; `None` nếu không khớp.
    """
    raise NotImplementedError("TODO (TV1): implement match_totp_step with constant-time compare")


def verify_totp(
    secret: bytes,
    otp: str,
    timestamp: int | float | None = None,
    period: int = DEFAULT_PERIOD,
    digits: int = DEFAULT_DIGITS,
    t0: int = DEFAULT_T0,
    algorithm: str = DEFAULT_ALGORITHM,
    window: int = DEFAULT_WINDOW,
) -> bool:
    """Wrapper boolean cho `match_totp_step(...) is not None`."""
    return (
        match_totp_step(
            secret=secret,
            otp=otp,
            timestamp=timestamp,
            period=period,
            digits=digits,
            t0=t0,
            algorithm=algorithm,
            window=window,
        )
        is not None
    )
