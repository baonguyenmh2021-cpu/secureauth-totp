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

Revision `0001_schema_v3` là baseline. Nếu schema đã tạo thủ công và baseline verification PASS, chỉ sau khi DB-01 được duyệt và revision hiện tại không có giá trị khác, chạy:

```bat
.venv\Scripts\python.exe -m alembic -x target=app stamp 0001_schema_v3
.venv\Scripts\python.exe -m alembic -x target=app current
```

Không chạy `upgrade head` trên schema V3 đã tạo thủ công nhưng chưa stamp. Stamp chỉ ghi nhận lịch sử; không thực thi DDL revision. Không dùng downgrade ban đầu để xóa dữ liệu. Fresh migration upgrade chưa được nghiệm thu riêng.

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
