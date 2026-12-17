# 02. Cơ sở Lý thuyết HOTP, TOTP & Mật mã Ứng dụng

## 1. Cơ chế HMAC (Keyed-Hash Message Authentication Code)

HMAC kết hợp khóa bí mật dùng chung $K$ với hàm băm mật mã $H$ (SHA-1, SHA-256 hoặc SHA-512) để sinh thẻ xác thực thông điệp xác định:

$$\operatorname{HMAC}(K, m) = H\big((K' \oplus \text{opad}) \,\parallel\, H((K' \oplus \text{ipad}) \,\parallel\, m)\big)$$

Trong hệ thống SecureAuth-TOTP, `hmac.digest(secret, message, algorithm)` của thư viện chuẩn Python được gọi trực tiếp để tính HMAC-SHA1 (mặc định runtime tương thích Authenticator) và HMAC-SHA256 / HMAC-SHA512 (đối chiếu vector RFC 6238). HMAC là hàm một chiều theo nghĩa không thể khôi phục $K$ từ digest; tuy nhiên OTP sau khi rút gọn còn 6 chữ số thập phân ($10^6$ giá trị) nên buộc phải có lớp chống đoán trực tuyến (`Rate Limiting`).

## 2. Thuật toán HOTP (RFC 4226)

HOTP sinh OTP dựa trên khóa bí mật $K$ và bộ đếm sự kiện không âm 64-bit $C \in [0, 2^{64}-1]$:

$$\operatorname{HOTP}(K, C) = \operatorname{DT}\big(\operatorname{HMAC}(K, C_{8})\big) \bmod 10^{d}$$

Quy trình cài đặt trong [`hotp.py`](../../../backend/app/modules/totp/hotp.py):

1. Biểu diễn $C$ thành chuỗi 8 byte big-endian ($C_8 = \text{counter.to\_bytes}(8, \text{"big"})$).
2. Tính chuỗi byte băm HMAC $D$.
3. **Dynamic Truncation ($\operatorname{DT}$):**
   - Lấy 4 bit thấp của byte cuối cùng làm chỉ số lệch: $\text{offset} = D[-1] \mathbin{\&} \text{0x0F} \in [0, 15]$.
   - Trích xuất 4 byte big-endian tại $D[\text{offset} : \text{offset}+4]$ và xóa bit dấu cao nhất (`& 0x7FFFFFFF`) để thu số nguyên không dấu 31-bit.
4. Chia lấy dư cho $10^d$ ($d \in \{6, 8\}$) và đệm số `0` bên trái cho đủ $d$ ký tự (`zfill(digits)`).

### Ví dụ tính toán kiểm chứng chuẩn RFC 4226 (`C = 0`)

- **Khóa thử công khai (ASCII):** `"12345678901234567890"` (chỉ dùng cho test vector, cấm dùng cho tài khoản).
- **Counter:** `C = 0` → `C8 = 0x0000000000000000`.
- **HMAC-SHA1:** `cc93cf18508d94934c64b65d8ba7667fb7cde4b0`.
- **Offset:** nibble thấp của `0xb0` là `0` → 4 byte là `cc93cf18` → bỏ bit dấu `& 0x7fffffff` được `0x4c93cf18 = 1.284.755.224`.
- **Modulo $10^6$:** `1284755224 mod 1000000 = 755224` (khớp vector `0` của RFC 4226 Appendix D).

## 3. Thuật toán TOTP (RFC 6238)

TOTP mở rộng HOTP bằng cách thay bộ đếm sự kiện $C$ bởi chỉ số bước thời gian (*time-step*) $T$:

$$T = \left\lfloor \frac{\text{UnixTime} - T_0}{X} \right\rfloor, \qquad \operatorname{TOTP}(K, t) = \operatorname{HOTP}(K, T)$$

Trong đó:
- $T_0 = 0$ (mốc Unix epoch); $X = 30\text{ s}$ (chu kỳ mỗi mã OTP).
- Phép chia lấy phần nguyên `(math.floor(now) - t0) // period` trong [`calculate_time_step()`](../../../backend/app/modules/totp/totp.py#L59-L76) dùng số học nguyên nhằm tránh sai số dấu phẩy động khi timestamp lớn (ví dụ vector `20000000000` có step `666666666`).

### Cửa sổ sai lệch (`window`) & Trạng thái `AMBIGUOUS`

Khi xác minh mã trên server, [`match_totp()`](../../../backend/app/modules/totp/totp.py#L86-L114) quét toàn bộ các step ứng viên $s \in [\max(0, T - w), T + w]$ với $w \in \{0, 1, 2\}$ (runtime website khóa ở $w = 1$, tương ứng tối đa 3 mã hợp lệ tại một thời điểm) và so sánh từng mã bằng `hmac.compare_digest`:

- Đúng duy nhất 1 step $s$ → `TOTPMatchStatus.MATCHED` (`matched_step = s`, kể cả `s = 0`).
- Không khớp step nào hoặc chuỗi OTP sai định dạng → `TOTPMatchStatus.NO_MATCH`.
- Nếu có từ 2 step khác nhau trong cửa sổ cùng sinh ra một OTP trùng giá trị ($s_1 \ne s_2$) → trả **`TOTPMatchStatus.AMBIGUOUS`** (fail-closed) vì không thể xác định đơn trị step nào cần ghi nhận cho `last_used_time_step` chống replay.

## 4. Chính sách lưu khóa & Hashing bổ trợ

- **Băm mật khẩu người dùng:** Argon2id thông qua `pwdlib[argon2]` (`PasswordHash.recommended()`), giữ nguyên ký tự khoảng trắng và Unicode; dùng `verify_dummy_password()` khi user không tồn tại ([security.py](../../../backend/app/core/security.py#L38-L88)).
- **Mã hóa Secret TOTP khi lưu DB:** Secret 160-bit Base32 được mã hóa đối xứng chuẩn Fernet (AES-128-CBC + HMAC-SHA256) qua `TOTP_ENCRYPTION_KEY`; không dùng thuật toán băm một chiều vì backend cần giải mã để kiểm tra TOTP khi đăng nhập.
- **Lưu trữ Token an toàn:** Raw challenge/session token 32-byte chỉ truyền qua phản hồi một lần / cookie `HttpOnly`; CSDL chỉ lưu SHA-256 hex (`char(64)`).

## 5. Tài liệu nguồn trực tiếp trong Repository

- [docs/theory/totp_core.md](../../theory/totp_core.md) — Đặc tả toán học HOTP/TOTP & ví dụ tính tay RFC 4226.
- [docs/theory/totp_security.md](../../theory/totp_security.md) — Cơ sở lý thuyết tấn công dò mã, lệch đồng hồ và replay.
- [data/test_vectors/rfc4226_vectors.json](../../../data/test_vectors/rfc4226_vectors.json) & [rfc6238_vectors.json](../../../data/test_vectors/rfc6238_vectors.json).
