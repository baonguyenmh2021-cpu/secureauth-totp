> **Cập nhật đồng bộ Schema V3 (`develop`):**
> Tài liệu D14 dưới đây đã được đối chiếu với `backend/sql/schema/secureauth_schema_v3_app.sql`, `backend/alembic/versions/0001_schema_v3.py`, 7 SQLAlchemy ORM models trong `backend/app/database/models/` và kiểm tra catalog qua `backend/scripts/verify_baseline.py` + `tests/integration/test_database.py` (7 bảng, 55 cột, DB-REV-01..04 đã triển khai đầy đủ trong V3). Việc phê duyệt rollout production và tối thiểu hóa quyền role DB vẫn là hạng mục quản trị riêng.

# SecureAuth-TOTP – Data Dictionary

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D14 |
| Owner | TV6 – Trúc |
| Reviewer | TV2 (users/challenge/session), TV4 (credential), TV5 (attempt/log/rate) |
| Phiên bản | 1.0 – Đồng bộ V3 Baseline |
| Trạng thái | **Đồng bộ với `secureauth_schema_v3_app.sql` & `0001_schema_v3.py` (7 bảng / 55 cột; DB-REV-01..04 đã triển khai)** |
| Nguồn | `backend/sql/schema/secureauth_schema_v3_app.sql`, `0001_schema_v3.py`, TV2 DEC-AUTH, HANDOFF |

> D14 mô tả chính xác 7 bảng thực tế trong baseline V3 (`secureauth_app` / `secureauth_test`). Không tự ý chạy migration/stamp trên DB đang có bảng khi chưa có quyết định của owner.

## 1. Quy ước chung

- Database PostgreSQL; thời gian dùng `timestamptz`, quy ước UTC.
- Không lưu Password bản rõ, OTP, TOTP Secret bản rõ, QR URI, raw Challenge token, raw Session token hoặc encryption key.
- `encrypted_secret` là ciphertext có thể giải mã trong Backend, không trả ra API.
- `token_digest` là SHA-256 hex của token ngẫu nhiên, không phải raw token.
- Status/enum values phải có CHECK constraints hoặc enum strategy được TV6 duyệt.
- `created_at`, `updated_at`, `expires_at`, `revoked_at`, `consumed_at` tuân thủ UTC và transaction contract.
- Tên cột/type ở đây là target theo nguồn V2/TV2/TV6; TV6 cần đối chiếu SQL/ORM trước migration.

## 2. Tổng quan bảy bảng

| Table | Owner nghiệp vụ | Mục đích | Quan hệ |
|---|---|---|---|
| `users` | TV2 | Tài khoản và password hash | Parent của các bảng có user_id |
| `totp_credentials` | TV4 | Secret ciphertext, lifecycle và Replay state | 1 user – 0..1 credential |
| `auth_challenges` | TV2 | OTP Login Challenge và lifecycle | 1 user – N challenge |
| `sessions` | TV2 | Session token digest và Challenge evidence | 1 user – N session; tối đa 1 session/challenge |
| `login_attempts` | TV2/TV5 | Từng lần thử xác thực | Nullable user; request/type |
| `security_logs` | TV2/TV4/TV5 | Security events đã lọc | Nullable user |
| `rate_limit_states` | TV5 | Counter/block state bền vững | PK scope/scope_key; không bắt buộc FK |

## 3. `users`

| Column | PostgreSQL type | Null | Key/default | Ý nghĩa / rule |
|---|---|---|---|---|
| `id` | BIGINT | NO | PK, identity | ID nội bộ; JSON trả decimal string theo DEC-AUTH-61 |
| `username` | VARCHAR(50) | NO | UNIQUE | Trim/lowercase; 3–50 ASCII `[a-z0-9_]` sau chuẩn hóa |
| `email` | VARCHAR(254) | NO | UNIQUE | Trim/lowercase theo policy; chưa xác minh ownership |
| `password_hash` | TEXT | NO | – | Argon2id qua `pwdlib[argon2]`; không lưu raw password |
| `role` | VARCHAR(20) | NO | `user` | `user`/`admin`; Client không set role khi Register |
| `created_at` | TIMESTAMPTZ | NO | `now()` | UTC timestamp tạo |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | Cập nhật theo trigger/application policy TV6 duyệt |

Constraints target: `username ~ '^[a-z0-9_]{3,50}$'`; email khác rỗng và bằng `lower(btrim(email))`; password_hash khác rỗng; role in (`user`,`admin`); unique username/email. TV2/TV6 xác nhận collision sau normalization.

## 4. `totp_credentials`

| Column | Type | Null | Key/default | Ý nghĩa / rule |
|---|---|---|---|---|
| `id` | BIGINT | NO | PK, identity | ID credential |
| `user_id` | BIGINT | NO | FK + UNIQUE | Tối đa một credential/user |
| `status` | VARCHAR(16) | NO | `DISABLED` | `DISABLED`, `PENDING`, `ENABLED` |
| `encrypted_secret` | TEXT | YES | NULL | Secret Base32 đã mã hóa; không trả API |
| `digits` | INTEGER | NO | 6 | Website 6 digits |
| `period` | INTEGER | NO | 30 | 30 giây |
| `algorithm` | VARCHAR(16) | NO | SHA1 | Website HMAC-SHA1 |
| `pending_expires_at` | TIMESTAMPTZ | YES | NULL | Hạn enrollment khi PENDING |
| `last_used_time_step` | BIGINT | YES | NULL | Matched step đã tiêu thụ gần nhất; 0 hợp lệ |
| `verified_at` | TIMESTAMPTZ | YES | NULL | Thời điểm credential được Enable |
| `created_at` | TIMESTAMPTZ | NO | now() | Tạo row |
| `updated_at` | TIMESTAMPTZ | NO | now() | Cập nhật row |

Lifecycle CHECK target:

| Status | encrypted_secret | pending_expires_at | last_used_time_step | verified_at |
|---|---|---|---|---|
| DISABLED | NULL | NULL | NULL | NULL |
| PENDING | NOT NULL | NOT NULL | NULL | NULL |
| ENABLED | NOT NULL | NULL | NOT NULL (có thể 0) | NOT NULL |

CHECK target từ SQL V2: status chỉ DISABLED/PENDING/ENABLED; website params cố định digits=6, period=30, algorithm=SHA1; `last_used_time_step >= 0` khi không NULL; encrypted_secret nếu có phải khác rỗng; lifecycle phải khớp bảng trên. `user_id` FK cascade là target SQL V2; retention/audit khi xóa user cần nhóm xác nhận. `last_used_time_step` tăng đơn điệu theo Replay policy; không reset step để bypass Replay.

## 5. `auth_challenges`

| Column | Type | Null | Key/default | Ý nghĩa / rule |
|---|---|---|---|---|
| `id` | BIGINT | NO | PK, identity | Internal ID; không trả Client |
| `user_id` | BIGINT | NO | FK users | Chủ Challenge |
| `token_digest` | CHAR(64) | NO | UNIQUE | SHA-256 hex của 32-byte random Base64URL token |
| `purpose` | VARCHAR(24) | NO | LOGIN_OTP | P0 hiện tại LOGIN_OTP |
| `created_at` | TIMESTAMPTZ | NO | explicit UTC | Mốc tạo |
| `expires_at` | TIMESTAMPTZ | NO | explicit UTC | TTL 120s theo DEC-AUTH-20; không gia hạn |
| `consumed_at` | TIMESTAMPTZ | YES | NULL | Consume thành công |
| `revoked_at` | TIMESTAMPTZ | YES | NULL | Revoke |

Constraints target:
- `token_digest` là 64 lowercase hex chars.
- `expires_at > created_at`.
- `consumed_at` và `revoked_at` phải tuân theo terminal-state rule đã chốt.
- Unique `(id,user_id)` làm target composite FK từ Session.
- **DB-REV-01:** partial unique index một Challenge open/User: `WHERE consumed_at IS NULL AND revoked_at IS NULL`. Challenge hết hạn nhưng chưa terminal vẫn tính open; TV2 revoke row open cũ trước khi tạo mới.
- CHECK target từ SQL V2: digest 64 lowercase hex; purpose chỉ LOGIN_OTP; `expires_at > created_at`; `consumed_at` nếu có phải từ created_at đến trước expires_at; `revoked_at` không trước created_at; consumed và revoked không thể cùng có giá trị. Application vẫn kiểm tra purpose, TTL, user, consumed/revoked và thời điểm cấp Session. Index không thay business validation.

## 6. `sessions`

| Column | Type | Null | Key/default | Ý nghĩa / rule |
|---|---|---|---|---|
| `token_digest` | CHAR(64) | NO | PK | SHA-256 hex của Session token 32 random bytes |
| `user_id` | BIGINT | NO | FK users | Chủ Session |
| `auth_challenge_id` | BIGINT | YES | UNIQUE + composite FK | NULL cho PASSWORD evidence; non-NULL cho TOTP evidence |
| `created_at` | TIMESTAMPTZ | NO | explicit UTC | Thời điểm cấp Session |
| `expires_at` | TIMESTAMPTZ | NO | explicit UTC | Absolute TTL 8h theo DEC-AUTH-37 |
| `revoked_at` | TIMESTAMPTZ | YES | NULL | Revoke hiện tại hoặc revoke-all |

**DB-REV-02:**
1. Bỏ cột lưu `auth_level` trực tiếp; DEC-AUTH-35 phương án B.
2. `auth_challenge_id` nullable và unique; mỗi Challenge tối đa một Session.
3. Composite FK `(auth_challenge_id,user_id)` → `auth_challenges(id,user_id)` ngăn Session liên kết Challenge user khác.
4. Không dùng `ON DELETE SET NULL`, vì sẽ xóa bằng chứng phân biệt TOTP Session.
5. Auth level được suy ra ở Backend từ evidence: NULL Challenge → PASSWORD; non-NULL phải tham chiếu Challenge cùng user, purpose LOGIN_OTP, `consumed_at` có giá trị, `consumed_at < expires_at`, `consumed_at <= sessions.created_at`, và Challenge không revoked. Không kiểm tra `now() < challenge.expires_at` cho một Challenge đã consume hợp lệ: Challenge hết TTL sau consume không tự làm TOTP Session hết hạn. Kết hợp trạng thái Credential hiện tại; mâu thuẫn evidence → fail closed.
6. Không tự downgrade hoặc tự suy ra evidence cho Session legacy khi migration. TV6/TV2 phải chốt xử lý dữ liệu cũ. CHECK target: token_digest 64 lowercase hex; `expires_at > created_at`; `revoked_at` nếu có không trước created_at.

## 7. `login_attempts`

| Column | Type | Null | Key/default | Ý nghĩa / rule |
|---|---|---|---|---|
| `id` | BIGINT | NO | PK, identity | ID record |
| `user_id` | BIGINT | YES | FK users, SET NULL target | NULL nếu chưa xác định user hoặc user bị xóa |
| `identifier_digest` | CHAR(64) | YES | – | HMAC/keyed digest của normalized identifier; không lưu raw input |
| `attempt_type` | VARCHAR(24) | NO | – | PASSWORD / OTP / ENROLLMENT |
| `outcome` | VARCHAR(24) | NO | – | SUCCESS / FAILED / BLOCKED |
| `ip_address` | INET | YES | – | IP theo trusted-proxy policy |
| `request_id` | UUID | NO | – | Request correlation ID |
| `attempted_at` | TIMESTAMPTZ | NO | now() | UTC timestamp |

**DB-REV-04:** `UNIQUE(request_id, attempt_type)`. Không giữ UNIQUE(request_id) đơn lẻ. CHECK target: identifier_digest NULL hoặc 64 lowercase hex; attempt_type chỉ PASSWORD/OTP/ENROLLMENT; outcome chỉ SUCCESS/FAILED/BLOCKED. IP/index cần cân nhắc retention và privacy.

## 8. `security_logs`

| Column | Type | Null | Key/default | Ý nghĩa / rule |
|---|---|---|---|---|
| `id` | BIGINT | NO | PK, identity | ID event |
| `user_id` | BIGINT | YES | FK users, SET NULL target | NULL khi không xác định hoặc user bị xóa |
| `event_type` | VARCHAR(64) | NO | – | Mã event uppercase an toàn |
| `outcome` | VARCHAR(24) | NO | – | SUCCESS / FAILED / BLOCKED / INFO |
| `reason` | VARCHAR(100) | YES | – | Reason code an toàn, không stack trace |
| `ip_address` | INET | YES | – | IP nếu policy cho phép |
| `request_id` | UUID | YES | – | Correlation ID |
| `created_at` | TIMESTAMPTZ | NO | now() | UTC timestamp |

CHECK target từ SQL V2: event_type theo `^[A-Z][A-Z0-9_]{0,63}$`; outcome SUCCESS/FAILED/BLOCKED/INFO; reason NULL hoặc uppercase code pattern. Events và attempts là hai bảng khác nhau. Event taxonomy cần TV5/TV2 xác nhận; không log password, OTP, secret, QR URI, raw token, encryption key hoặc raw request body. Retention/access policy chưa có trong nguồn hiện tại.

## 9. `rate_limit_states`

| Column | Type | Null | Key/default | Ý nghĩa / rule |
|---|---|---|---|---|
| `scope` | VARCHAR(24) | NO | PK part | PASSWORD / OTP / ENROLLMENT (DB-REV-03) |
| `scope_key` | VARCHAR(128) | NO | PK part | `user:<id>`, `identifier:<keyed_digest>`, `ip:<canonical_ip>` |
| `failed_count` | INTEGER | NO | 0 | Failed attempts trong window |
| `window_started_at` | TIMESTAMPTZ | YES | NULL | Bắt đầu fixed window |
| `blocked_until` | TIMESTAMPTZ | YES | NULL | Hết thời gian block |
| `updated_at` | TIMESTAMPTZ | NO | now() | Cập nhật state |

Composite PK `(scope,scope_key)`. CHECK target: scope PASSWORD/OTP/ENROLLMENT (DB-REV-03); scope_key theo `^(user|identifier|ip):.+$`; failed_count không âm; count=0 thì window_started_at NULL, count>0 thì window_started_at NOT NULL; blocked_until nếu có phải đi cùng count/window hợp lệ. Không bắt buộc FK vì anonymous identifier/IP keys. Threshold/reset chờ TV5.

## 10. Quan hệ và xóa dữ liệu

| Parent | Child | Cardinality | Delete target từ SQL V2 | Cần xác nhận |
|---|---|---|---|---|
| users | totp_credentials | 1 : 0..1 | CASCADE | Audit retention khi xóa user |
| users | auth_challenges | 1 : N | CASCADE | Revoke/cleanup order |
| users | sessions | 1 : N | CASCADE | Session evidence và Challenge FK |
| users | login_attempts | 1 : N nullable | SET NULL | Retention policy |
| users | security_logs | 1 : N nullable | SET NULL | Retention policy |
| auth_challenges | sessions | 1 : 0..1 | NO ACTION / RESTRICT target | Giữ evidence; xóa Session trước Challenge |
| rate_limit_states | – | – | no FK | Key namespace do service quản lý |

Chính sách xóa cuối cần TV6 + TV2/TV4/TV5 review. Không suy ra từ ERD rằng xóa User luôn an toàn với audit retention.

## 11. Index, trigger và baseline V3 đã triển khai

Schema SQL-first V3 (`backend/sql/schema/secureauth_schema_v3_app.sql`) và Alembic revision `0001_schema_v3` đã triển khai đầy đủ 7 bảng (55 cột), 14 explicit indexes (gồm partial unique index `uq_auth_challenges_open_user` cho `DB-REV-01`), 3 triggers `updated_at`, composite FK `sessions.(auth_challenge_id, user_id)` (`DB-REV-02`), scope/key CHECK (`DB-REV-03`), và `UNIQUE(request_id, attempt_type)` (`DB-REV-04`). Baseline catalog check (`verify_baseline.py`) xác nhận 87 catalog constraints, 28 catalog indexes, 3 triggers, 1 function và 5 sequences trên PostgreSQL 18.6.

`updated_at` trigger/function được quản lý tập trung từ DDL SQL V3 + `0001_schema_v3.py`, không dùng `Base.metadata.create_all()`.

## 12. Checklist đối chiếu V3 & QA

- [x] TV2 semantics: User, Challenge partial unique open user (`DB-REV-01`), Session composite FK evidence (`DB-REV-02`).
- [x] TV4 semantics: Credential lifecycle (`DISABLED`/`PENDING`/`ENABLED`), `encrypted_secret`, `last_used_time_step >= 0`.
- [x] TV5 semantics: Rate limit scopes `PASSWORD`/`OTP`/`ENROLLMENT` (`DB-REV-03`), `attempt`/`security_logs` (`DB-REV-04`), canonical IP.
- [x] TV6 DDL V3 & ORM parity kiểm chứng trên PostgreSQL `secureauth_test` với connection/Session độc lập (không dùng SQLite).

## 13. Nguồn
- `backend/sql/schema/secureauth_schema_v3_app.sql` & `backend/sql/check/check_schema.sql`.
- `backend/alembic/versions/0001_schema_v3.py` & `backend/scripts/verify_baseline.py`.
- `docs/reviews/TV6_BE05_REVIEW.md` & `evidence/be05/be05_regression_20261205.md`.

## 14. ERD

![D12 – Entity Relationship Diagram](erd.png)

D12 thể hiện 7 bảng logic và các quan hệ chính. Các ghi chú DB-REV-01–04 là target thiết kế; partial index/CHECK/FK thực tế phải được TV6 xác nhận trong PostgreSQL migration.
