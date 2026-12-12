# 01. Tổng quan Dự án SecureAuth-TOTP (ĐT16)

## 1. Thông tin chung & Mục tiêu đề tài

- **Tên hệ thống:** SecureAuth-TOTP
- **Mã đề tài:** ĐT16 — Xác thực hai yếu tố bằng TOTP theo RFC 6238 (Đồ án cuối kỳ môn An toàn Thông tin)
- **Repository:** `https://github.com/baonguyenmh2021-cpu/secureauth-totp` (nhánh tích hợp `develop`)
- **Mục tiêu cốt lõi:**
  1. **Tự triển khai lõi HOTP/TOTP chuẩn RFC 4226 & RFC 6238:** Cài đặt đầy đủ hàm tạo OTP, tính toán time-step 64-bit, Dynamic Truncation, đối chiếu nhiều step theo cửa sổ `window`, so sánh hằng thời gian (`hmac.compare_digest`) và xử lý trạng thái `AMBIGUOUS` fail-closed bằng Python chuẩn (`hmac`, không dùng `pyotp`).
  2. **Xây dựng ứng dụng Web xác thực 2FA hoàn chỉnh:** Đăng ký, đăng nhập mật khẩu (Argon2id), tạo phiên bảo vệ bằng `HttpOnly` session cookie, đăng ký kích hoạt TOTP qua QR Code với ứng dụng Authenticator, xác minh OTP bước 2 và thu hồi session khi bật/tắt 2FA.
  3. **Xây dựng Security Lab & Thực nghiệm khoa học:** Mô phỏng và đo lường trên PostgreSQL + HTTP đối với 3 bài toán an toàn trọng tâm: giới hạn tần suất (`Rate Limiting`), sai lệch đồng hồ (`Clock Drift`), và chống dùng lại mã (`Replay Protection`), kèm đánh giá mô hình mối đe dọa (Threat Model).

## 2. Phạm vi & Ranh giới hệ thống

- **Kiến trúc:** Monorepo + Modular Monolith + Layered Architecture (`React/TypeScript/Vite` ↔ `FastAPI` ↔ `PostgreSQL 18.6`).
- **Trong phạm vi ĐT16:**
  - Module Backend: `totp`, `auth`, `qrcode`, `two_factor`, `security_lab` (xem [PROJECT_STRUCTURE.md](../../../PROJECT_STRUCTURE.md)).
  - Frontend SPA: `/register`, `/login`, `/verify-otp`, `/dashboard`, `/security`, `/security/setup`, `/security/login-history`, `/security/lab`.
  - Schema SQL-first V3 (7 bảng, 55 cột) và bộ kiểm thử đơn vị, tích hợp PostgreSQL/concurrency, Security Lab và Vitest UI.
- **Ngoài phạm vi sản phẩm thương mại:** Khôi phục tài khoản qua email/SMS, WebAuthn/FIDO2, OAuth2/SSO, backup recovery codes, triển khai TLS/HA nhiều node ngoài môi trường localhost QA.

## 3. Các tính năng đã cài đặt & cơ chế bảo vệ chính

| Nhóm chức năng | Mô tả thực tế trong mã nguồn | Nguồn đối chiếu |
|---|---|---|
| **TOTP Core (TV1)** | `generate_hotp`, `generate_totp`, `match_totp`, `match_totp_step`, `verify_totp`; đối chiếu 10/10 RFC 4226 & 18/18 RFC 6238 | [hotp.py](../../../backend/app/modules/totp/hotp.py), [totp.py](../../../backend/app/modules/totp/totp.py) |
| **Authentication (TV2)** | Đăng ký không auto-login; login Argon2id + `dummy_verify`; challenge `LOGIN_OTP` TTL 120s; session cookie `HttpOnly`/`SameSite=Lax` TTL tuyệt đối 8h; guard `Origin` + `X-CSRF-Guard: 1` | [auth/router.py](../../../backend/app/modules/auth/router.py), [security.py](../../../backend/app/core/security.py), [dependencies.py](../../../backend/app/core/dependencies.py) |
| **Frontend SPA (TV3)** | `AuthProvider` tuần tự hóa qua `authQueueRef`, hủy phản hồi `/me` lỗi thời (`operationRef`), chặn double-submit bằng `useRef`, hiển thị `retry_after` 429, không lưu Web Storage | [AuthContext.tsx](../../../frontend/src/contexts/AuthContext.tsx), [apiClient.ts](../../../frontend/src/services/apiClient.ts) |
| **2FA & QR (TV4)** | Sinh secret 160-bit Base32 CSPRNG, mã hóa Fernet tại nghỉ, URI `otpauth://` + QR PNG một lần (`Cache-Control: no-store`), `ActivationGuard` trong `development`, thu hồi session khi bật/tắt 2FA | [two_factor/service.py](../../../backend/app/modules/two_factor/service.py), [two_factor/schemas.py](../../../backend/app/modules/two_factor/schemas.py) |
| **Security Lab & Defenses (TV5)** | `SecurityAdapter` khóa DB bền vững (5/60/60 account, 30/60/60 IP trên 3 scope độc lập `PASSWORD`/`OTP`/`ENROLLMENT`), HMAC-SHA256 định danh, `security_logs` allowlist & advisory lock, API đọc `/api/security/*` và `/api/lab/results/*` | [security_lab/service.py](../../../backend/app/modules/security_lab/service.py), [security_lab/router.py](../../../backend/app/modules/security_lab/router.py), [security_lab/schemas.py](../../../backend/app/modules/security_lab/schemas.py) |
| **Database V3 (TV6)** | 7 bảng PostgreSQL với partial unique index (`DB-REV-01`), composite FK (`DB-REV-02`), scope `ENROLLMENT` (`DB-REV-03`), idempotent `login_attempts` (`DB-REV-04`), 3 trigger `updated_at` | [secureauth_schema_v3_app.sql](../../../backend/sql/schema/secureauth_schema_v3_app.sql), [0001_schema_v3.py](../../../backend/alembic/versions/0001_schema_v3.py), [data_dictionary.md](../../database/data_dictionary.md) |
