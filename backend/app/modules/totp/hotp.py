"""HOTP (HMAC-Based One-Time Password) core implementation — RFC 4226.

Module độc lập thuộc TV1 (TOTP Core), không phụ thuộc FastAPI hay Database.
"""

from __future__ import annotations

DEFAULT_DIGITS = 6
DEFAULT_ALGORITHM = "sha1"
SUPPORTED_ALGORITHMS = ("sha1", "sha256", "sha512")


def dynamic_truncate(hmac_digest: bytes) -> int:
    """Thực hiện Dynamic Truncation theo RFC 4226 mục 5.3.

    Args:
        hmac_digest: Chuỗi byte kết quả HMAC (SHA-1/SHA-256/SHA-512).

    Returns:
        Số nguyên 31-bit không dấu sau khi trích xuất động.
    """
    raise NotImplementedError("TODO (TV1): implement dynamic_truncate per RFC 4226")


def generate_hotp(
    secret: bytes,
    counter: int,
    digits: int = DEFAULT_DIGITS,
    algorithm: str = DEFAULT_ALGORITHM,
) -> str:
    """Sinh mã HOTP theo RFC 4226.

    Args:
        secret: Khóa bí mật dạng bytes.
        counter: Giá trị bộ đếm 64-bit không âm (int >= 0).
        digits: Số chữ số OTP (mặc định 6; RFC test vectors dùng 6 hoặc 8).
        algorithm: Thuật toán băm HMAC ("sha1", "sha256", "sha512").

    Returns:
        Chuỗi OTP có độ dài `digits` (giữ các số 0 ở đầu).
    """
    raise NotImplementedError("TODO (TV1): implement generate_hotp per RFC 4226")
