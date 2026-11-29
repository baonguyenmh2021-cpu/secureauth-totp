# TOTP Core — Lý thuyết và Hợp đồng Module (TV1)

**Phụ trách:** TV1 — Trần Quốc Trường (`feature/totp-core`)  
**Module:** `backend/app/modules/totp/`

> Tài liệu khung (skeleton). Bổ sung chi tiết công thức, luồng xử lý và kết quả kiểm chứng sau khi hoàn thiện cài đặt.

## 1. Tổng quan HOTP (RFC 4226)

- Công thức tổng quát: `HOTP(K, C) = Truncate(HMAC-SHA-1(K, C)) mod 10^d`
- Biểu diễn counter `C` dạng 8-byte big-endian unsigned integer.
- Cơ chế Dynamic Truncation (mục 5.3 RFC 4226) và che bit dấu (`0x7fffffff`).

## 2. Tổng quan TOTP (RFC 6238)

- Công thức time-step: `T = floor((CurrentUnixTime - T0) / X)`
- Công thức TOTP: `TOTP = HOTP(K, T)`
- Cấu hình cho hệ thống website: HMAC-SHA1, 6 chữ số, `period = 30s`, `T0 = 0`, `window = ±1` (Core mặc định `window = 0`).
- Hỗ trợ kiểm thử RFC 6238 với SHA-1, SHA-256, SHA-512 và 8 chữ số.

## 3. Hợp đồng API nội bộ (TV1 → TV4 / TV5)

| Hàm | Tham số chính | Giá trị trả về | Ghi chú |
|---|---|---|---|
| `generate_hotp` | `secret: bytes, counter: int, digits: int = 6, algorithm: str = "sha1"` | `str` | Giữ đủ số 0 ở đầu |
| `generate_totp` | `secret: bytes, timestamp=None, period=30, digits=6, t0=0, algorithm="sha1"` | `str` | Cho phép truyền `timestamp` khi test |
| `match_totp_step` | `secret: bytes, otp: str, ..., window=0` | `int \| None` | Kiểm tra `step is not None` vì `0` là step hợp lệ |
| `verify_totp` | Tương tự `match_totp_step` | `bool` | Wrapper boolean |

## 4. Kiểm chứng Test Vectors

- 10 test vector chuẩn RFC 4226 (Appendix D) → `data/test_vectors/rfc4226_vectors.json`
- 18 test vector chuẩn RFC 6238 (Appendix B) → `data/test_vectors/rfc6238_vectors.json`
- Minh chứng kết quả chạy test → `evidence/totp_vectors/`
