# SecureAuth-TOTP — Data Dictionary V3

**Trạng thái:** bản bàn giao kỹ thuật dự thảo; DB-01 và chính sách REV-02/03 chưa có xác nhận owner đầy đủ.
**Nguồn:** `backend/sql/schema/secureauth_schema_v3_app.sql`; đối chiếu baseline `0001_schema_v3` đã PASS theo log người triển khai.

PostgreSQL 18; schema `public`. Có 7 bảng nghiệp vụ, 55 cột. Bảng `alembic_version` (nếu đã stamp) là bảng quản lý phiên bản, không thuộc 7 bảng nghiệp vụ.

## users (7 cột)
Tài khoản ứng dụng

| Cột | Kiểu PostgreSQL | NULL | Mặc định / identity | Ý nghĩa |
|---|---|---|---|---|
| `id` | `bigint` | Không | GENERATED ALWAYS AS IDENTITY | Khóa chính định danh người dùng |
| `username` | `varchar(50)` | Không | — | Tên đăng nhập chuẩn hóa |
| `email` | `varchar(254)` | Không | — | Email chuẩn hóa |
| `password_hash` | `text` | Không | — | Mật khẩu đã băm, không lưu mật khẩu gốc |
| `role` | `varchar(20)` | Không | 'user' | Vai trò user/admin |
| `created_at` | `timestamptz` | Không | now() | Thời điểm tạo |
| `updated_at` | `timestamptz` | Không | now() | Thời điểm cập nhật do trigger |

## totp_credentials (12 cột)
Thông tin TOTP và vòng đời đăng ký

| Cột | Kiểu PostgreSQL | NULL | Mặc định / identity | Ý nghĩa |
|---|---|---|---|---|
| `id` | `bigint` | Không | GENERATED ALWAYS AS IDENTITY | Khóa chính |
| `user_id` | `bigint` | Không | — | Người dùng sở hữu; tối đa một credential |
| `status` | `varchar(16)` | Không | 'DISABLED' | DISABLED/PENDING/ENABLED |
| `encrypted_secret` | `text` | Có | — | Secret đã mã hóa |
| `digits` | `integer` | Không | 6 | Số chữ số OTP |
| `period` | `integer` | Không | 30 | Chu kỳ TOTP (giây) |
| `algorithm` | `varchar(16)` | Không | 'SHA1' | Thuật toán HMAC |
| `pending_expires_at` | `timestamptz` | Có | — | Hạn đăng ký chờ xác minh |
| `last_used_time_step` | `bigint` | Có | — | Time step đã sử dụng gần nhất; chống replay |
| `verified_at` | `timestamptz` | Có | — | Thời điểm xác minh |
| `created_at` | `timestamptz` | Không | now() | Thời điểm tạo |
| `updated_at` | `timestamptz` | Không | now() | Thời điểm cập nhật do trigger |

## auth_challenges (8 cột)
Challenge xác thực OTP khi đăng nhập

| Cột | Kiểu PostgreSQL | NULL | Mặc định / identity | Ý nghĩa |
|---|---|---|---|---|
| `id` | `bigint` | Không | GENERATED ALWAYS AS IDENTITY | Khóa chính nội bộ, không phải token API |
| `user_id` | `bigint` | Không | — | Người dùng sở hữu |
| `token_digest` | `char(64)` | Không | — | SHA-256 hex digest của token challenge |
| `purpose` | `varchar(24)` | Không | 'LOGIN_OTP' | Mục đích LOGIN_OTP |
| `created_at` | `timestamptz` | Không | now() | Thời điểm tạo |
| `expires_at` | `timestamptz` | Không | (now() + interval '120 seconds') | Thời điểm hết hạn |
| `consumed_at` | `timestamptz` | Có | — | Thời điểm tiêu thụ |
| `revoked_at` | `timestamptz` | Có | — | Thời điểm thu hồi |

## sessions (6 cột)
Phiên đăng nhập và bằng chứng challenge

| Cột | Kiểu PostgreSQL | NULL | Mặc định / identity | Ý nghĩa |
|---|---|---|---|---|
| `token_digest` | `char(64)` | Không | — | SHA-256 hex digest của session token; khóa chính |
| `user_id` | `bigint` | Không | — | Người dùng sở hữu |
| `auth_challenge_id` | `bigint` | Có | — | ID challenge cùng user; NULL cho password session |
| `created_at` | `timestamptz` | Không | now() | Thời điểm tạo |
| `expires_at` | `timestamptz` | Không | (now() + interval '8 hours') | Thời điểm hết hạn |
| `revoked_at` | `timestamptz` | Có | — | Thời điểm thu hồi |

## login_attempts (8 cột)
Lịch sử lần thử xác thực

| Cột | Kiểu PostgreSQL | NULL | Mặc định / identity | Ý nghĩa |
|---|---|---|---|---|
| `id` | `bigint` | Không | GENERATED ALWAYS AS IDENTITY | Khóa chính |
| `user_id` | `bigint` | Có | — | User nếu nhận diện được |
| `identifier_digest` | `char(64)` | Có | — | Digest định danh; ưu tiên HMAC khóa riêng |
| `attempt_type` | `varchar(24)` | Không | — | PASSWORD/OTP/ENROLLMENT |
| `outcome` | `varchar(24)` | Không | — | SUCCESS/FAILED/BLOCKED |
| `ip_address` | `inet` | Có | — | Địa chỉ IP |
| `request_id` | `uuid` | Không | — | UUID request |
| `attempted_at` | `timestamptz` | Không | now() | Thời điểm thử |

## security_logs (8 cột)
Nhật ký sự kiện bảo mật

| Cột | Kiểu PostgreSQL | NULL | Mặc định / identity | Ý nghĩa |
|---|---|---|---|---|
| `id` | `bigint` | Không | GENERATED ALWAYS AS IDENTITY | Khóa chính |
| `user_id` | `bigint` | Có | — | User liên quan nếu có |
| `event_type` | `varchar(64)` | Không | — | Mã sự kiện |
| `outcome` | `varchar(24)` | Không | — | SUCCESS/FAILED/BLOCKED/INFO |
| `reason` | `varchar(100)` | Có | — | Mã lý do nếu có |
| `ip_address` | `inet` | Có | — | Địa chỉ IP |
| `request_id` | `uuid` | Có | — | UUID request nếu có |
| `created_at` | `timestamptz` | Không | now() | Thời điểm tạo |

## rate_limit_states (6 cột)
Trạng thái giới hạn thử xác thực

| Cột | Kiểu PostgreSQL | NULL | Mặc định / identity | Ý nghĩa |
|---|---|---|---|---|
| `scope` | `varchar(24)` | Không | — | PASSWORD/OTP/ENROLLMENT; thành phần PK |
| `scope_key` | `varchar(128)` | Không | — | Khóa phạm vi user:/identifier:/ip:; thành phần PK |
| `failed_count` | `integer` | Không | 0 | Số lần thất bại |
| `window_started_at` | `timestamptz` | Có | — | Bắt đầu cửa sổ đếm |
| `blocked_until` | `timestamptz` | Có | — | Thời điểm hết khóa |
| `updated_at` | `timestamptz` | Không | now() | Thời điểm cập nhật do trigger |

## Ràng buộc liên module

- REV-01: mỗi user có tối đa một challenge chưa consumed/revoked, kể cả challenge đã hết hạn. Service phải thu hồi challenge cũ trong cùng transaction trước khi tạo challenge mới.
- REV-02: `sessions.auth_challenge_id` nullable, UNIQUE; FK composite `(auth_challenge_id,user_id)` tham chiếu `(id,user_id)` của challenge, MATCH SIMPLE, NO ACTION. Service phải kiểm tra tiêu thụ hợp lệ, expiry, purpose và credential state; FK không tự chứng minh OTP đúng. Không xóa challenge đang được session tham chiếu.
- REV-03: phạm vi PASSWORD, OTP, ENROLLMENT; chính sách giới hạn cụ thể và luồng disable cần TV4/TV5 xác nhận.
- REV-04: UNIQUE `(request_id,attempt_type)` trong login_attempts.
- `users`, `totp_credentials`, `rate_limit_states` có BEFORE UPDATE trigger gọi `secureauth_v2_touch_updated_at()` dùng `statement_timestamp()`.
- Xem DDL nguồn để biết đầy đủ tên/biểu thức CHECK và index. DBML chỉ phục vụ sơ đồ, không dùng sinh schema thay DDL.
- Dùng một transaction cho nghiệp vụ liên quan; Repository không tự commit. Không log token, OTP, secret, password hoặc khóa mã hóa.
