# Threat Model & Trust Boundaries — SecureAuth-TOTP (ĐT16)

| Thuộc tính | Giá trị |
|---|---|
| Phạm vi | Hệ thống SecureAuth-TOTP trên nhánh `develop` (Auth, 2FA TOTP, Security Lab, PostgreSQL V3, React SPA) |
| Chuẩn tham chiếu | RFC 4226, RFC 6238, OWASP Authentication Cheat Sheet, OWASP Session Management |
| Sơ đồ đi kèm | [threat_model_boundaries.svg](../diagrams/threat_model_boundaries.svg) / [source Mermaid](../diagrams/threat_model_boundaries.mmd) |

## 1. Tài sản cần bảo vệ (Assets)

| ID | Tài sản | Mức nhạy cảm | Nơi lưu / xử lý thực tế trong mã nguồn |
|---|---|---|---|
| A1 | TOTP shared secret (160-bit CSPRNG Base32) | Cực kỳ cao | Chỉ giải mã trong RAM; lưu DB dưới dạng ciphertext Fernet (`totp_credentials.encrypted_secret`) với `TOTP_ENCRYPTION_KEY` |
| A2 | Password người dùng & `password_hash` | Cực kỳ cao | Không lưu/log plaintext; hash Argon2id (`core/security.py`) trong `users.password_hash` |
| A3 | Session token & `LOGIN_OTP` challenge token (32-byte CSPRNG) | Cao | DB chỉ lưu SHA-256 digest (`sessions.token_digest`, `auth_challenges.token_digest`); trình duyệt chỉ giữ session trong `HttpOnly` cookie và challenge trong React memory |
| A4 | Trạng thái chống Replay (`last_used_time_step`, `consumed_at`) | Cao | `totp_credentials.last_used_time_step` và `auth_challenges.consumed_at` khóa `SELECT ... FOR UPDATE` trong PostgreSQL |
| A5 | Encryption Key & Identifier HMAC Key | Cực kỳ cao | Biến môi trường (`backend/.env` local), tách biệt hoàn toàn hai khóa và fail-closed khi thiếu (`activation_readiness.py`) |
| A6 | Audit logs & Rate limit states | Trung bình/Cao | `security_logs` & `login_attempts` chỉ dùng allowlist, không chứa OTP/secret/password/raw token |

## 2. Trust Boundaries (Ranh giới tin cậy)

| Ranh giới | Thành phần hai bên | Kiểm soát bắt buộc tại ranh giới |
|---|---|---|
| **TB1** (Client ↔ Browser) | Authenticator app trên điện thoại ↔ SPA React | Challenge ID giữ trong React state, xóa khỏi state khi refresh/hết hạn/hủy; tuyệt đối không dùng `localStorage`/`sessionStorage`; QR setup chỉ trả một lần khi `setup` với `Cache-Control: no-store` |
| **TB2** (Browser ↔ API HTTP) | SPA / HTTP Client ↔ FastAPI Router Boundary | Kiểm tra `Origin` exact allowlist + header `X-CSRF-Guard: 1` (trả `403 CSRF_REJECTED`); yêu cầu `application/json` (`415`); dùng ASGI peer IP (`request.client.host`) và không tin `X-Forwarded-For`; Production bắt buộc HTTPS + cookie `__Host-secureauth_session` |
| **TB3** (Service ↔ Core Crypto) | `AuthService` / `TwoFactorService` ↔ `totp.py` / `encryption.py` | TOTP Core thuần không đụng DB/HTTP; so sánh OTP hằng thời gian `hmac.compare_digest`; `match_totp()` phát hiện `AMBIGUOUS` và từ chối fail-closed |
| **TB4** (App ↔ PostgreSQL DB) | Services/Adapters ↔ `secureauth_app` / `secureauth_test` | Lấy lock theo thứ tự chuẩn (`RateLimitState -> User -> TotpCredential -> AuthChallenge -> AuthSession -> advisory lock`); ràng buộc `UNIQUE` & partial index; rollback transaction khi lỗi DB/audit để không để lại state rò rỉ |

## 3. Phân tích mối đe dọa (STRIDE) và ánh xạ biện pháp phòng thủ

| Mã đe dọa | Kịch bản tấn công | Mục tiêu | Biện pháp đã cài đặt trong mã nguồn | Giới hạn còn lại (Không giải quyết chỉ bằng TOTP) |
|---|---|---|---|---|
| **T1** Brute-force OTP online | Kẻ tấn công biết password (hoặc đoán challenge) thử liên tiếp 1.000.000 tổ hợp OTP 6 chữ số | A3, Session TOTP | `RateLimiter` PostgreSQL persistent lock: 5 lần sai/60s theo account/identifier và 30 lần/60s theo IP; HTTP `429` + `Retry-After` trước khi gọi Argon2id/TOTP Core (`rate_limiter.py`) | Kẻ tấn công dùng mạng botnet phân tán rất lớn (nhiều IP + chậm hơn chu kỳ block) hoặc thử trực tiếp khi tắt bảo vệ |
| **T2** OTP Replay & Race condition | Gửi lại OTP đã dùng (tại Enrollment hoặc Login trước), hoặc gửi nhiều request song song trên cùng `challenge_id` | A4, A3 | `TotpCredential` `FOR UPDATE` + kiểm tra `matched_step > prior`; tiêu thụ challenge (`consumed_at`); `UNIQUE(auth_challenge_id)` trên `sessions`; đồng bộ trên PostgreSQL bằng 2 connections | Nếu kẻ tấn công chặn và gửi OTP *trước* người dùng hợp pháp (real-time phishing proxy) trong cùng time-step, server không phân biệt được |
| **T3** Password brute-force & User enumeration | Dò mật khẩu hoặc thăm dò tên đăng nhập hợp lệ qua timing/thông báo lỗi | A2, Privacy | Argon2id + `dummy_verify` cho user không tồn tại; mã lỗi `401 INVALID_CREDENTIALS` đồng nhất; scope `PASSWORD` khóa cả `user:<id>` lẫn `identifier:<HMAC>` | Thời gian phản hồi Argon2id có thể thay đổi nhẹ theo tải CPU nếu không giới hạn concurrency mức hạ tầng |
| **T4** CSRF / Origin spoofing / IP spoofing | Website độc hại gửi POST kèm cookie session, hoặc giả mạo `X-Forwarded-For` để né Rate Limit | Session, A4 | Kiểm tra single exact `Origin` + custom header `X-CSRF-Guard: 1`; `SameSite=Lax`, `HttpOnly`; `dependencies.py` chỉ đọc `request.client.host`, cấm `--proxy-headers` tùy tiện | Deployment sau Reverse Proxy tương lai cần cấu hình proxy allowlist chặt trước khi đọc forwarded headers |
| **T5** Tiết lộ Secret / Token / Key | Rò rỉ `otpauth://` URI, secret qua log lỗi, validation response, hoặc `.env`/Web Storage | A1, A3, A5 | Schema 422 không echo input; `SecretStr` ẩn repr; `security_logs` chỉ cho phép allowlist sự kiện; không lưu Web Storage; `ActivationGuard` chặn bật 2FA ngoài `development` | Nếu máy chủ chạy ứng dụng hoặc key `TOTP_ENCRYPTION_KEY` bị chiếm quyền trực tiếp (OS compromise), kẻ tấn công có thể giải mã secret |
| **T6** Transaction bất nhất / Partial Commit | Lỗi ghi audit log hoặc challenge hết hạn muộn giữa chừng vẫn cập nhật `last_used_time_step` hoặc cấp cookie | A4 | Savepoint rollback cho expected failure + full root rollback khi audit/DB outage (`test_auth_flow.py`, `test_otp_login_integration.py`); chỉ `Set-Cookie` sau khi transaction `commit()` | Lỗi mất kết nối mạng đúng thời điểm DB commit (`commit indeterminate`): fail-closed không cấp cookie, nhưng không tự retry để tránh nhân đôi thao tác |
| **T7** Clock Skew vs Security Exposure | Đồng hồ thiết bị lệch quá xa gây từ chối giả, hoặc nới `window` quá rộng làm tăng cửa sổ đoán mã | Availability vs A4 | Runtime khóa `window=1` (±1 time-step), tách riêng khỏi RFC unit vectors; Lab EXP-02 đo rõ trade-off `W0/W1/W2` tại nhiều vị trí chu kỳ 30s | Lệch đồng hồ > ±60s vẫn bị từ chối ở `W1` để giữ ngưỡng an toàn; cần thiết bị người dùng đồng bộ NTP |
| **T8** Real-time Phishing / AiTM | Attacker dựng trang giả mạo nhận username + password + OTP rồi chuyển tiếp ngay tới server thật | Toàn bộ phiên | TOTP + CSRF + cookie chỉ giảm lộ thông thường; không thể chặn chuyển tiếp trực tiếp theo thiết kế RFC 6238 | **Ngoài khả năng của TOTP 6 số** — cần FIDO2/WebAuthn (origin-bound authentication) cho bài toán chống AiTM hoàn toàn |
