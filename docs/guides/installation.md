# Installation & Local Development Guide

> **Cập nhật BE-04 — 05/12/2026 (ICT):** bổ sung yêu cầu cấu hình security keys. Hướng dẫn Foundation bên dưới vẫn là draft; không coi đây là xác nhận clean-clone hoặc deployment.

### Cấu hình bảo mật bổ sung

- Giữ `backend/.env` local, không ghi đè nếu đã cấu hình. Xem `backend/.env.example` để biết hướng dẫn tạo key cho môi trường mới; dùng `backend/.venv` hiện có.
- `TOTP_ENCRYPTION_KEY`: Fernet canonical Base64URL, 32 byte key material; `SECURITY_IDENTIFIER_HMAC_KEY`: Base64URL canonical của 32 byte độc lập (có thể bỏ padding theo validator TV5). Sinh riêng bằng CSPRNG cho môi trường mới; giữ ổn định qua restart. Không gửi key, QR, token hay mật khẩu lên chat/Git.
- Không tự thay key cũ: rotation cần kế hoạch migration/review của owner. Key Fernet hiện tại hợp lệ không chứng minh giải mã được tất cả credential lịch sử.
- Runtime DB `secureauth_app`, QA DB `secureauth_test`, role đã xác minh `secureauth_app`; không chạy migration/stamp hoặc tạo lại DB chỉ để chạy readiness. TV6 Database Acceptance là BE-05 riêng.
- `/api/health` báo ứng dụng đang chạy; `/api/health/db` chỉ kiểm kết nối cơ bản, không chứng minh schema acceptance. Không có env switch mở Activation Guard. Enable vẫn bị chặn khi chưa có quyết định rollout.

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D22 |
| Owner | Nhóm + TV6 |
| Reviewer | TV2, TV3, TV6 |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – dựa trên README Foundation; cần xác minh clean-clone và từng máy** |
| Phạm vi | Windows 11, local development |

> Hướng dẫn dùng README Foundation làm nguồn. Không giả định nghiệp vụ, 7 bảng, migration hoặc mọi test đã sẵn sàng. Trước lệnh có thể thay đổi dữ liệu, xác minh repository/branch/database và làm theo TV6.

## 1. Yêu cầu môi trường

| Thành phần | Baseline nguồn | Cách xác minh |
|---|---|---|
| Windows | Windows 11 | `winver` |
| Git | Git for Windows | `git --version` |
| Python | 3.11.9 | `py -3.11 --version` |
| Node.js/npm | 24.15.0 / 11.12.1 | `node --version`, `npm.cmd --version` |
| PostgreSQL | 18.6 | `psql --version`, service status |
| Backend | FastAPI/Uvicorn, SQLAlchemy, psycopg, Pydantic, pytest | `requirements*.txt` |
| Frontend | React + TypeScript + Vite | `package.json`/lockfile |
| Tools | VS Code; pgAdmin 4 optional | – |

Version là baseline trong README tại thời điểm bàn giao, không phải yêu cầu cài bản mới nhất. Đọc manifest/lockfile trên branch thực tế trước khi cài hoặc nâng cấp.

## 2. Clone repository (chỉ clone một lần)

```powershell
git clone -b develop https://github.com/baonguyenmh2021-cpu/secureauth-totp.git
cd secureauth-totp
code .
git branch --show-current
git status --short
```

Nếu đã có repo:
```powershell
git status --short
git fetch origin
git switch develop
git pull --ff-only origin develop
```

Chỉ switch/pull khi đã xử lý thay đổi local chưa commit. Nếu `develop` local chưa tồn tại:
```powershell
git switch --track origin/develop
```

Nếu branch/permission khác dự kiến, dừng và xác minh quyền GitHub; không reset/force push.

## 3. Backend setup

Từ repository root:
```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
```

Không sao chép `.venv` từ máy khác. Lệnh constraints theo README; nếu file không tồn tại trong branch, dừng và hỏi TV6 thay vì tự tạo hoặc nâng package.

## 4. PostgreSQL local

Kiểm tra service (tên ví dụ từ TV6 V3):
```powershell
Get-Service postgresql-x64-18
```

Kiểm tra client (điều chỉnh path thực tế):
```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" --version
& "C:\Program Files\PostgreSQL\18\bin\pg_isready.exe" -h localhost -p 5432
```

README đề xuất DB `secureauth_dev` và `secureauth_test`, runtime role `secureauth_app` không phải superuser. Chỉ tạo role/database nếu chưa tồn tại và sau khi kiểm tra dữ liệu hiện có. Không chạy `DROP DATABASE`, không xóa schema cũ, không chạy SQL V2 trên DB có dữ liệu.

Kiểm tra trước trong `psql` bằng `\\du` và `\\l`. Chỉ khi role chưa tồn tại mới tạo:

```sql
CREATE ROLE secureauth_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
```

Đặt password tại prompt `psql` (không ghi password vào script hoặc history):
```text
\\password secureauth_app
```

Chỉ tạo database nếu chưa tồn tại:
```sql
CREATE DATABASE secureauth_dev OWNER secureauth_app;
CREATE DATABASE secureauth_test OWNER secureauth_app;
```

Nếu role/database đã có, không chạy lại lệnh tạo; kiểm tra owner/privileges trước. README Foundation dùng cùng role local cho hai DB, đây là baseline development, không phải mô hình production.

Placeholder:
```dotenv
DB_HOST=localhost
DB_PORT=5432
DB_USER=secureauth_app
DB_PASSWORD=<local-password>
DB_NAME=secureauth_dev
TEST_DB_NAME=secureauth_test
```

Test DB phải tách dev DB. README Foundation ghi hai database local baseline có thể cùng owner role `secureauth_app`; đây không phải mô hình phân quyền production. Test fixture phải xác minh target DB trước cleanup. Không gửi password hoặc URL chứa password vào chat/commit.

## 5. Environment variables

Từ `backend/`, nếu chưa có `.env`:
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

README Foundation ghi baseline:
```dotenv
APP_NAME=SecureAuth-TOTP
APP_VERSION=0.1.0
APP_ENV=development
DB_HOST=localhost
DB_PORT=5432
DB_USER=secureauth_app
DB_PASSWORD=<local-password>
DB_NAME=secureauth_dev
TEST_DB_NAME=secureauth_test
```

Các key bảo mật như `TOTP_ENCRYPTION_KEY` hoặc `AUTH_IDENTIFIER_HMAC_KEY` chỉ cấu hình theo contract TV4/TV5/TV6 đã duyệt. Không tự tạo key mới mỗi lần chạy; không commit key.

## 6. Database migration – chỉ khi TV6 đã duyệt

HANDOFF ghi schema V2 và DB-REV-01–04 cần đồng bộ; chưa xác nhận migration đã áp dụng. Không chạy migration chỉ vì Alembic đã cài. Chỉ thực hiện sau khi TV6 cung cấp revision đã review, xác nhận target DB và hướng dẫn backup:
```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Không dùng `Base.metadata.create_all()` thay migration khi nhóm đã chốt Alembic. Không chạy downgrade trên DB có dữ liệu cần giữ. Nếu migration/config không rõ, dừng và liên hệ TV6.

## 7. Frontend setup

Terminal mới tại repository root:
```powershell
cd frontend
npm.cmd ci
```

`npm ci` dùng lockfile đã commit. Chỉ dùng `npm.cmd install` khi thay dependencies và được TV3 review. Không commit `node_modules/` hoặc `dist/`.

## 8. Khởi động local

Terminal 1 – Backend:
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 – Frontend:
```powershell
cd frontend
npm.cmd run dev
```

| URL | Mục đích |
|---|---|
| `http://localhost:5173/` | Frontend dev |
| `http://127.0.0.1:8000/docs` | Swagger |
| `http://127.0.0.1:8000/api/health` | Backend health |
| `http://127.0.0.1:8000/api/health/db` | Database health |
| `http://localhost:5173/api/health` | Health qua Vite proxy nếu proxy cấu hình |

Vite proxy chỉ dùng development. Production host/reverse proxy/HTTPS chưa được chốt.

## 9. Smoke checks

Backend:
```powershell
.\.venv\Scripts\python.exe -m pip check
```

Frontend – chỉ chạy scripts có trong `package.json`:
```powershell
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

Health endpoint 200 chỉ chứng minh health route phản hồi; không chứng minh Register/Login/2FA/Replay/Rate Limit hoạt động. Test nghiệp vụ theo D26.

## 10. Troubleshooting

| Hiện tượng | Kiểm tra an toàn |
|---|---|
| PowerShell chặn `npm` | Dùng `npm.cmd`; không cần tắt Execution Policy |
| `not a git repository` | Kiểm tra terminal ở đúng repo root |
| Permission denied | Kiểm tra GitHub account/collaborator |
| DB connection refused | PostgreSQL service, host/port |
| Password authentication failed | Kiểm tra local `.env`; không gửi password |
| DB health 503 | DB URL, role, DB, logs đã lọc; không kết luận PostgreSQL toàn máy lỗi |
| Port 5173/8000 đang dùng | Xác định process đúng trước khi dừng |
| Vite proxy lỗi | Kiểm tra `vite.config.*`, backend host/port rồi restart Vite |
| `pip check` lỗi | Đối chiếu manifest/constraints với TV6 |
| `npm ci` lockfile mismatch | TV3 review; không xóa lockfile tùy tiện |
| Migration thất bại | Dừng, lưu log đã lọc, báo TV6; không tự chạy lại trên DB thật |

## 11. Security checklist
- [ ] `.env` local không được track.
- [ ] Không password, OTP, Secret, QR thật, raw token hoặc encryption key trong Git.
- [ ] Không commit `.venv`, `node_modules`, `dist`, log/dump nhạy cảm.
- [ ] DB dev/test tách biệt; test runner xác minh DB target.
- [ ] Chỉ chạy migration đã review trên đúng DB.
- [ ] Lab dùng synthetic data trong môi trường nhóm sở hữu.

## 12. Nguồn
- `README.md` Foundation, mục 1–20.
- `HANDOFF_SecureAuth_Tai_lieu_chung.md`, mục 4–5.
- `TV6_Truc_SecureAuth_Ban_giao_v3.docx`, TV6 Database/GitHub Workflow.
- `PROJECT_STRUCTURE.md` V3, mục 7–9.
