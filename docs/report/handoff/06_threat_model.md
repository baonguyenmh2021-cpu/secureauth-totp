# 06. Mô hình Mối đe dọa (Threat Model) & Biện pháp Phòng thủ

> Tham chiếu trực tiếp tài liệu nguồn [docs/threat_model/threat_model.md](../../threat_model/threat_model.md) và sơ đồ ranh giới tin cậy [threat_model_boundaries.png](../../diagrams/threat_model_boundaries.png) ([SVG](../../diagrams/threat_model_boundaries.svg)).

## 1. Tài sản cần bảo vệ (Assets)

| Mã | Tài sản | Độ nhạy cảm | Cơ chế bảo vệ tại mã nguồn |
|---|---|---|---|
| **A1** | Shared TOTP Secret (160-bit CSPRNG Base32) | Cực cao | Chỉ giải mã trong RAM khi verify/enable/disable; lưu PostgreSQL dạng ciphertext Fernet qua `TOTP_ENCRYPTION_KEY` |
| **A2** | Password & `password_hash` | Cực cao | Argon2id (`pwdlib[argon2]`), không trim/normalize password trước hash; `verify_dummy_password()` chống timing enumeration |
| **A3** | Session Token & `LOGIN_OTP` Challenge Token | Cao | Sinh 32-byte CSPRNG Base64URL; DB chỉ lưu SHA-256 digest (`char(64)`); session đặt trong `HttpOnly` cookie, challenge giữ trong React memory |
| **A4** | Trạng thái chống Replay (`last_used_time_step`, `consumed_at`) | Cao | Khóa `SELECT ... FOR UPDATE` trong transaction PostgreSQL và ràng buộc `UNIQUE(auth_challenge_id)` trên `sessions` |
| **A5** | Encryption Key & Identifier HMAC Key | Cực cao | Biến môi trường tách biệt (`TOTP_ENCRYPTION_KEY` != `SECURITY_IDENTIFIER_HMAC_KEY`), fail-closed khi thiếu ở startup |
| **A6** | `rate_limit_states`, `login_attempts`, `security_logs` | Trung bình/Cao | Allowlist event/reason trong `security_logger.py`, định danh người dùng lạ bằng HMAC-SHA256 |

## 2. Bốn ranh giới tin cậy (Trust Boundaries)

1. **`TB1` (Authenticator App ↔ Browser SPA):** Không dùng `localStorage`/`sessionStorage`; challenge OTP bị xóa khỏi state khi refresh hoặc hết TTL; QR setup có `Cache-Control: no-store` và tự dọn khi hết hạn/rời trang ([TwoFactorSetupPage.tsx](../../../frontend/src/pages/TwoFactorSetup/TwoFactorSetupPage.tsx)).
2. **`TB2` (Browser ↔ FastAPI Edge):** `AuthRoute` kiểm tra chính xác đơn trị `Origin` + `X-CSRF-Guard: 1` (`403 CSRF_REJECTED`) trước parse JSON, bắt buộc `application/json` (`415`), dùng `request.client.host` (cấm tin header `X-Forwarded-For` tùy tiện) và gắn prefix `__Host-` + `Secure` khi `APP_ENV != "development"` ([dependencies.py](../../../backend/app/core/dependencies.py)).
3. **`TB3` (Services ↔ Crypto Core):** Tách riêng module thuần `totp.py`; so sánh bằng `hmac.compare_digest`; `match_totp()` chặn `AMBIGUOUS`; `ActivationGuard` chặn `/api/2fa/enable` ngoài `development` trừ khi bật rõ `TOTP_ACTIVATION_APPROVED=true`.
4. **`TB4` (Backend App ↔ PostgreSQL):** Thứ tự lock xác định (`RateLimitState -> User -> TotpCredential -> AuthChallenge -> AuthSession -> advisory lock`); savepoint rollback cho expected failure và root rollback khi audit/DB sập.

## 3. Ánh xạ Mối đe dọa STRIDE & Biện pháp Phòng thủ

| Mã | Mối đe dọa | Cơ chế tấn công | Biện pháp phòng thủ hiện có | Giới hạn còn lại |
|---|---|---|---|---|
| **T1** | Brute-force OTP online | Thử liên tiếp tổ hợp $10^6$ mã 6 chữ số qua API | `RateLimiter` khóa DB bền vững: 5 lần/60s theo account & 30 lần/60s theo IP trước khi chạy verifier; trả `429 Retry-After` | Tấn công phân tán cực lớn qua nhiều IP dưới ngưỡng 30/60s mỗi IP |
| **T2** | OTP Replay & Race condition | Gửi lại mã enrollment/login đã dùng hoặc gửi song song nhiều request | `matched_step > last_used_time_step` dưới khóa `FOR UPDATE`; tiêu thụ challenge (`consumed_at`); `UNIQUE(auth_challenge_id)` | Nếu attacker đứng giữa chặn và nộp mã *trước* người dùng hợp pháp trong cùng step, server không phân biệt được |
| **T3** | Dò mật khẩu & User Enumeration | Đo thời gian hoặc đọc khác biệt thông báo lỗi giữa user có/không tồn tại | Argon2id + `verify_dummy_password()`; đồng nhất `401 INVALID_CREDENTIALS`; `PASSWORD` limiter khóa cả `user:<id>` và `identifier:<HMAC>` | Độ trễ CPU của Argon2id vẫn cần giới hạn concurrency hạ tầng khi tải cao |
| **T4** | CSRF & IP Spoofing | Giả mạo POST từ site thứ 3 hoặc giả mạo `X-Forwarded-For` | Exact `Origin` + `X-CSRF-Guard: 1`; `SameSite=Lax`, `HttpOnly`; chỉ nhận ASGI `request.client.host` | Deploy sau reverse proxy thật cần cấu hình danh sách proxy tin cậy ở tầng vận hành |
| **T5** | Rò rỉ Secret / Key / Log Injection | Làm lộ `otpauth://` URI, secret qua validation error hoặc chèn ký tự lạ vào log | Validation error `422` không echo input; `SecretStr` ẩn repr; allowlist regex cho `event_type`/`reason` | Nếu server ứng dụng hoặc file key bị chiếm quyền OS trực tiếp, kẻ tấn công có thể giải mã secret |
| **T6** | Partial Commit khi lỗi hệ thống | Challenge hết hạn hoặc ghi log thất bại vẫn để lại step/session sai | Savepoint rollback cho expected failure; root rollback -> `503` khi `security_logs` hoặc DB lỗi | Lỗi đứt kết nối ngay thời điểm DB `COMMIT` (*commit indeterminate*) fail-closed ở phía client |
| **T7** | Lệch đồng hồ (Clock Skew) | Lệch giờ làm user hợp lệ bị từ chối hoặc mở window quá rộng | Runtime khóa `window=1` (±1 bước) cân bằng usability và rủi ro; đo đạc rõ ở Lab `EXP-02` | Lệch > ±60s bị từ chối ở `W1`; yêu cầu thiết bị đồng bộ NTP |
| **T8** | Real-time Phishing (AiTM) | Trang giả thu thập cả mật khẩu lẫn TOTP để forward tức thời | Cảnh báo rõ trong báo cáo — bản chất TOTP dùng chung mã 6 số không gắn ràng buộc Cryptographic Origin | **Ngoài khả năng của RFC 6238 TOTP**; cần nâng cấp FIDO2/WebAuthn để chống AiTM |
