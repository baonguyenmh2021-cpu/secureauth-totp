# SecureAuth-TOTP — Hướng dẫn Database TV6 (SQL First V3)

Trạng thái: bản bàn giao kỹ thuật dự thảo. Nhánh `feature/database-setup`.

## 1. Cài đặt cho thành viên

- Python 3.11.9, PostgreSQL 18.6, pgAdmin 4 hoặc psql.
- Từ `backend`, tạo `.venv` bằng `py -3.11 -m venv .venv`, cài `.venv\Scripts\python.exe -m pip install -r requirements-lock.txt`.
- Trên PostgreSQL cục bộ, quản trị viên tạo role LOGIN `secureauth_app` không SUPERUSER, đặt mật khẩu riêng qua giao diện quản trị; tạo hai database riêng `secureauth_app` (ứng dụng) và `secureauth_test` (QA). Cấp quyền CONNECT cần thiết và CREATE trên database QA cho role ứng dụng để test tạo schema tạm. Không thay đổi database đang có dữ liệu hoặc dùng chung nếu chưa được phép.
- Tạo `backend/.env` với thông số dưới đây; không commit file này. Mật khẩu do từng thành viên tự thiết lập.

```dotenv
APP_ENV=development
DB_HOST=localhost
DB_PORT=5432
DB_USER=secureauth_app
DB_PASSWORD=YOUR_LOCAL_PASSWORD
DB_NAME=secureauth_app
TEST_DB_NAME=secureauth_test
```

Sau khi DB-01 được duyệt, mở Query Tool trong database `secureauth_app` bằng `postgres`, xác minh `SELECT current_database(), current_user;` và database chưa có schema nghiệp vụ. Chạy toàn bộ `sql/schema/secureauth_schema_v3_app.sql` đúng một lần. Script tạo bảng bằng role ứng dụng; không chạy lại trên DB đã khởi tạo. Không dùng `Base.metadata.create_all()`.

## 2. Kiểm tra (CMD, từ backend)

```bat
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -c "from app.database.connection import check_database_connection; assert check_database_connection()"
psql -h localhost -p 5432 -U secureauth_app -d secureauth_app -v ON_ERROR_STOP=1 -P pager=off -f "sql\check\check_schema.sql"
.venv\Scripts\python.exe -m pytest tests/integration/test_database.py tests/integration/test_concurrency.py -v --tb=short
.venv\Scripts\python.exe -m alembic heads
.venv\Scripts\python.exe scripts\verify_baseline.py
```

Các test ghi dữ liệu chỉ chạy trên `secureauth_test` với schema QA riêng; không đổi guard để chạy trên database ứng dụng. Bộ baseline so sánh catalog DB app với schema tạo từ DDL revision trong DB test rồi rollback schema QA.

## 3. Alembic

Revision `0001_schema_v3` là baseline SQL-first. BE-05 xác nhận cả `secureauth_app` và `secureauth_test` đã có 7 bảng, chưa có `public.alembic_version`, current revision NONE. Runtime fingerprint khớp frozen DDL; QA public mới được xác nhận inventory bảng, không phải toàn bộ fingerprint.

**Không chạy `upgrade head` trên hai database hiện hữu; không stamp trong BE-05.** Stamp có thể tạo/cập nhật bảng lịch sử migration nhưng không chạy DDL revision. Chỉ xem xét stamp sau khi TV6/DB-01 phê duyệt, xác minh lại đúng DB/role/revision và fingerprint, có backup cùng phương án phục hồi đã review. Fresh upgrade end-to-end phải được kiểm thử trên database trống, cô lập và được phép; không xóa các bảng QA hiện hữu để tạo môi trường trống. Downgrade baseline bị chặn. Không dùng `Base.metadata.create_all()`.

## 4. Contract liên module

- TV2: User, AuthChallenge, AuthSession; tạo session mật khẩu với auth_challenge_id NULL, session OTP có ID challenge cùng user; consume và issue session trong cùng transaction, không tái dùng token hoặc step. Kiểm tra trạng thái và TTL trong service. REV-02 đang chờ phê duyệt chính thức.
- TV4: TotpCredential; missing row tương đương DISABLED. Không lưu secret gốc. Cập nhật lifecycle, kiểm tra hết hạn enrollment và replay trong transaction.
- TV5: LoginAttempt, SecurityLog, RateLimitState; dùng UUID request, unique request_id + attempt_type, không lưu dữ liệu bí mật trong log; cập nhật counter nguyên tử. Scope ENROLLMENT đã có trong DDL, chính sách dùng scope còn chờ TV4/TV5 thống nhất.
- TV6 quản lý models/DDL, connection/session và tài liệu schema. Không tự sửa schema liên module. Service quản lý transaction; repository/get_db không tự commit.

## 5. Bằng chứng hiện tại (01/12/2026)

- User cung cấp log: kết nối app, 7 bảng, tên cột ORM khớp; READ COMMITTED, session factory, mapper và config PASS.
- Schema check: 55 cột, 48 constraints dự kiến, 14 index khai báo riêng, 3 trigger PASS; bốn REV có định nghĩa vật lý đúng như log.
- Người triển khai xác nhận 12 integration + 5 concurrency = 17 PASS; chưa có log chi tiết từng test trong bàn giao này.
- Baseline: 7 tables, 55 columns, 87 constraints, 28 indexes, 3 triggers, 1 function, 5 sequences; tất cả PASS theo log.
- Alembic heads/history nhận 0001_schema_v3. Current trống tại lần kiểm tra gần nhất: chưa có bằng chứng stamp thành công.
- Còn lại: owner approval DB-01/REV-02/03, baseline stamp, kiểm tra fresh migration riêng, cập nhật ERD ảnh nếu cần, review Git/PR; test service/API tích hợp không thuộc 17 bài test DB.
- Không gửi .env, mật khẩu, token, secret hoặc dữ liệu người dùng lên GitHub.

## 6. Cập nhật nghiệm thu kỹ thuật BE-05 (05/12/2026 ICT)

- Baseline `da6e8e9bd85f126e6ad3334fba9cc22cf0a7737e`; worktree TV6, branch `feature/database-setup`.
- PostgreSQL 18.6, Python 3.11.9, READ COMMITTED; timezone Asia/Bangkok; runtime và QA đúng DB/role. `pip check` PASS.
- SQL V3: 25 frozen DDL statements khớp theo thứ tự; ORM/physical: 7 bảng, 55 cột, 5 identity, 18 TIMESTAMPTZ, kiểu dữ liệu/nullability/PK PASS. Runtime baseline fingerprint: 87 constraints, 28 indexes, 3 triggers, 1 function, 5 sequences PASS.
- `connection.py`: bỏ 24 dòng khai báo trùng, giữ Engine READ COMMITTED, pool 5 + overflow 10, timeout 30s, pre-ping True, echo False. `get_db` không tự commit; rollback/close và trả kết nối PASS.
- Database integration 12/12 và concurrency 5/5: 17 passed trong 10.52s. Full regression: 1185 collected (9.74s), 1185 passed, 1 warning (361.75s). Warning Starlette TestClient httpx/httpx2 đã biết; không đổi dependency.
- QA schema inventory trước/sau full regression 0/0; catalog public runtime/QA không đổi; không suy ra nội dung dữ liệu không đổi từ inventory. Không chạy migration/stamp.
- Audit quyền: CRUD 7/7, sequence inventory 5/5, không có privileged membership hoặc PUBLIC table/sequence grant trong phạm vi kiểm tra. Runtime không sở hữu database nhưng có CREATE trên public, sở hữu 7 bảng/5 sequences và TRUNCATE 7 bảng. Runtime/QA dùng chung login role. Bốn findings DB-F01–04 còn OPEN; hardening chưa được duyệt.
- Trạng thái: technical QA PASS; formal owner approval, DB-01/REV-02/03, migration adoption, fresh migration, backup/restore và rollout vẫn PENDING. Activation Guard CLOSED theo policy BE-04; không có thay đổi mở guard trong BE-05.

Xem [TV6 BE-05 review](../../docs/reviews/TV6_BE05_REVIEW.md) và [regression evidence](../../evidence/be05/be05_regression_20261205.md). Mục 5 là bằng chứng lịch sử 01/12, không thay thế kết quả BE-05.
