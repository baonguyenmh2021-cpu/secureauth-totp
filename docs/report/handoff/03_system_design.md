# 03. Thiết kế Hệ thống, Sơ đồ Luồng & Cơ sở Dữ liệu

## 1. Kiến trúc tổng thể (Modular Monolith + Layered)

Hệ thống được tổ chức thành một khối monorepo thống nhất ([system_architecture.md](../../architecture/system_architecture.md), [PROJECT_STRUCTURE.md](../../../PROJECT_STRUCTURE.md)):

- **Tầng trình bày (Frontend SPA):** React + TypeScript + Vite (`http://localhost:5173` ở chế độ local dev proxy `/api/*` tới `http://127.0.0.1:8000`). Trình duyệt không kết nối trực tiếp PostgreSQL.
- **Tầng API Boundary & Service (FastAPI Backend):** Chia 5 module nghiệp vụ rõ ràng:
  1. `totp`: lõi RFC 4226/6238 thuần Python, không phụ thuộc DB/HTTP.
  2. `auth`: `AuthRoute` (guard `Origin`, `X-CSRF-Guard: 1`, `Content-Type: application/json`), đăng ký, login, `LOGIN_OTP` challenge, session cookie tuyệt đối 8h.
  3. `qrcode`: dựng `otpauth://` URI (`build_otpauth_uri`) và ảnh QR PNG `data:image/png;base64,...` (`generate_qr_data_url`).
  4. `two_factor`: vòng đời `DISABLED -> PENDING -> ENABLED -> DISABLED`, `ActivationGuard`, mã hóa Fernet, kiểm tra chống replay `is_new_step`.
  5. `security_lab`: `SecurityAdapter` / `RateLimiter`, `security_logger`, `SecurityReadService`, và các module mô phỏng/thực nghiệm EXP-01..03.
- **Tầng lưu trữ (PostgreSQL 18.6):** Schema SQL-first V3 với 7 bảng, 55 cột, 87 constraints, 28 indexes, 3 trigger `updated_at` và 1 hàm trigger `secureauth_v2_touch_updated_at()`.

## 2. Danh mục sơ đồ thiết kế (Mermaid Source + PNG/SVG)

| Sơ đồ | Tệp nguồn chỉnh sửa được | Ảnh nhúng Word / Báo cáo | Nội dung chính |
|---|---|---|---|
| Use Case tổng quát | [use_case.mmd](../../diagrams/use_case.mmd) | [use_case.png](../../diagrams/use_case.png) | Các tác nhân người dùng, quản trị/lab & 8 nhóm ca sử dụng chính |
| Kiến trúc hệ thống | [system_architecture.mmd](../../diagrams/system_architecture.mmd) | [system_architecture.png](../../diagrams/system_architecture.png) | Tương tác Browser ↔ Vite/Edge ↔ FastAPI Modules ↔ PostgreSQL |
| Entity-Relationship (ERD) | [erd.dbml](../../database/erd.dbml) | [erd.png](../../database/erd.png) | Quan hệ khóa ngoại, composite FK `(id, user_id)` & partial unique index |
| Thuật toán TOTP | [totp_algorithm_flow.mmd](../../diagrams/totp_algorithm_flow.mmd) | [totp_algorithm_flow.png](../../diagrams/totp_algorithm_flow.png) | Quy trình sinh & đối chiếu TOTP theo `window`, `DT`, và trạng thái `AMBIGUOUS` |
| Luồng đăng nhập 2FA | [authentication_flow.mmd](../../diagrams/authentication_flow.mmd) | [authentication_flow.png](../../diagrams/authentication_flow.png) | Sequence Password (`PASSWORD` session hoặc `OTP_REQUIRED` challenge) -> `verify-otp` -> `TOTP` session |
| Luồng đăng ký QR 2FA | [two_factor_setup_flow.mmd](../../diagrams/two_factor_setup_flow.mmd) | [two_factor_setup_flow.png](../../diagrams/two_factor_setup_flow.png) | Sequence `/setup` (`PENDING` TTL 300s) -> quét QR -> `/enable` -> thu hồi session cũ |
| Luồng Rate Limiting | [rate_limiting_flow.mmd](../../diagrams/rate_limiting_flow.mmd) | [rate_limiting_flow.png](../../diagrams/rate_limiting_flow.png) | Khóa DB theo thứ tự key -> kiểm tra ngưỡng `5/60/60` account & `30/60/60` IP -> HTTP `429 Retry-After` |
| Luồng Replay Protection | [replay_protection_flow.mmd](../../diagrams/replay_protection_flow.mmd) | [replay_protection_flow.png](../../diagrams/replay_protection_flow.png) / [.svg](../../diagrams/replay_protection_flow.svg) | Khóa hàng theo thứ tự chuẩn, `matched_step > last_used_time_step`, atomic commit hoặc rollback |
| Ranh giới tin cậy (Threat Model) | [threat_model_boundaries.mmd](../../diagrams/threat_model_boundaries.mmd) | [threat_model_boundaries.png](../../diagrams/threat_model_boundaries.png) / [.svg](../../diagrams/threat_model_boundaries.svg) | 4 ranh giới `TB1..TB4` giữa Client/Browser, HTTP Edge, Services/Crypto và PostgreSQL |

## 3. Bảng mô tả 7 bảng Cơ sở Dữ liệu (Schema V3 — 55 cột)

Nguồn đồng bộ trực tiếp: [secureauth_schema_v3_app.sql](../../../backend/sql/schema/secureauth_schema_v3_app.sql), [0001_schema_v3.py](../../../backend/alembic/versions/0001_schema_v3.py) và [data_dictionary.md](../../database/data_dictionary.md).

| # | Tên bảng | Số cột | Khóa chính & Ràng buộc trọng yếu | Vai trò trong kiến trúc 2FA |
|---|---|---:|---|---|
| 1 | `users` | 7 | `id` (PK identity), `UNIQUE(username)`, `UNIQUE(email)`, CHECK regex `[a-z0-9_]{3,50}` & email normalized | Lưu danh tính tài khoản, `password_hash` Argon2id và `role` (`user`/`admin`) |
| 2 | `totp_credentials` | 12 | `id` (PK), `UNIQUE FK user_id`, `ck_totp_lifecycle` (`DISABLED`/`PENDING`/`ENABLED`), `ck_totp_parameters` (`digits=6, period=30, algorithm='SHA1'`), `last_used_time_step >= 0` | Nguồn sự thật duy nhất cho trạng thái 2FA, ciphertext Fernet (`encrypted_secret`), TTL setup 300s và step chống replay |
| 3 | `auth_challenges` | 8 | `id` (PK), `UNIQUE(token_digest)` SHA-256, `UNIQUE(id, user_id)`, **DB-REV-01** partial unique `WHERE consumed_at IS NULL AND revoked_at IS NULL` | Lưu challenge `LOGIN_OTP` dùng một lần (TTL 120s); ngăn hai challenge cùng user mở đồng thời |
| 4 | `sessions` | 6 | `token_digest` (PK SHA-256), `UNIQUE(auth_challenge_id)`, **DB-REV-02** composite FK `(auth_challenge_id, user_id) -> auth_challenges(id, user_id)` | Phân biệt phiên `PASSWORD` (`auth_challenge_id IS NULL`) và `TOTP` (gắn bằng chứng challenge đã tiêu thụ) |
| 5 | `login_attempts` | 8 | `id` (PK), **DB-REV-04** `UNIQUE(request_id, attempt_type)`, CHECK `attempt_type IN ('PASSWORD','OTP','ENROLLMENT')` | Nhật ký từng nỗ lực xác thực (`SUCCESS`/`FAILED`/`BLOCKED`), gắn `identifier_digest` HMAC-SHA256 |
| 6 | `security_logs` | 8 | `id` (PK), CHECK `event_type` & `reason` (`^[A-Z][A-Z0-9_]{0,63/99}$`), `outcome IN ('SUCCESS','FAILED','BLOCKED','INFO')` | Audit sự kiện bảo mật dùng allowlist (cấm phản chiếu secret/OTP), hỗ trợ truy vấn lịch sử người dùng |
| 7 | `rate_limit_states` | 6 | Composite PK `(scope, scope_key)`, **DB-REV-03** `scope IN ('PASSWORD','OTP','ENROLLMENT')`, CHECK `failed_count` & `window_started_at` | Lưu bộ đếm cửa sổ cố định 60s và thời điểm khóa `blocked_until` bền vững qua nhiều tiến trình |

## 4. Hợp đồng giao dịch PostgreSQL & Thứ tự khóa chống Deadlock

Mọi thao tác xác thực và đổi trạng thái 2FA đều khóa hàng theo thứ tự cố định tăng dần để loại trừ deadlock chéo phiên:

$$\text{RateLimitState (sorted keys)} \rightarrow \text{User} \rightarrow \text{TotpCredential} \rightarrow \text{AuthChallenge} \rightarrow \text{AuthSession} \rightarrow \text{SecurityLog advisory lock}$$

Khi sai OTP, challenge hết hạn hoặc setup hết hạn trong transaction, lớp service sử dụng savepoint (`begin_nested()`) để trả lại trạng thái nghiệp vụ sạch trước khi ghi nhận thất bại/audit; nếu chính lớp PostgreSQL hoặc `security_logs` gặp sự cố (`SQLAlchemyError`), toàn bộ root transaction rollback hoàn toàn và API trả `HTTP 503 SERVICE_UNAVAILABLE` (không để lại `last_used_time_step` hay session nửa vời).
