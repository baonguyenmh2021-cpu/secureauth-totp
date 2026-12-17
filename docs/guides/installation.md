# Installation & Local Development Guide

> **Cập nhật BE-05 — 05/12/2026 (ICT):** sửa hướng dẫn DB theo SQL-first V3 và trạng thái migration thực tế. Technical QA PASS; chưa nghiệm thu clean-clone, deployment, hardening hoặc migration adoption.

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
| Phiên bản | 1.0 – Cập nhật theo baseline hiện tại |
| Trạng thái | **Cập nhật theo codebase `develop`; hỗ trợ preflight/launch một lệnh (`scripts/start_local.py`)** |
| Phạm vi | Windows 11, local development & QA cô lập |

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

Kiểm tra service và client (điều chỉnh path nếu cần):

```powershell
Get-Service postgresql-x64-18
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" --version
& "C:\Program Files\PostgreSQL\18\bin\pg_isready.exe" -h localhost -p 5432
```

Baseline V3 hiện hành: runtime `secureauth_app`, QA `secureauth_test`, login role `secureauth_app` (NOSUPERUSER, NOCREATEDB, NOCREATEROLE). Tên `secureauth_dev` thuộc Foundation cũ, không phải target runtime BE-05. Hai DB hiện hữu không cần tạo lại. Với máy mới, TV6/quản trị viên kiểm tra role, DB, ownership và cấp quyền theo [hướng dẫn SQL-first V3](../../backend/sql/README.md) sau khi được phép. Không tự đổi owner, GRANT/REVOKE, xóa DB hoặc chạy SQL khởi tạo trên schema đã có bảng.

BE-05 xác nhận runtime role không sở hữu database, nhưng sở hữu bảng nghiệp vụ và có CREATE trên public; QA dùng chung login role, có CREATE trên test DB. Đây là cấu hình development hiện tại, chưa đạt mô hình least privilege hoàn chỉnh. Hardening cần owner review riêng. Test fixture phải xác minh target DB/role trước khi tạo hoặc cleanup schema QA.

## 5. Environment variables

Từ `backend/`, chỉ tạo `.env` nếu chưa tồn tại:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Đối chiếu `.env.example` trên branch thực tế. Cấu hình DB V3 (placeholder, không phải mật khẩu thật):

```dotenv
DB_HOST=localhost
DB_PORT=5432
DB_USER=secureauth_app
DB_PASSWORD=YOUR_LOCAL_PASSWORD
DB_NAME=secureauth_app
TEST_DB_NAME=secureauth_test
```

Security keys hiện hành: `TOTP_ENCRYPTION_KEY` và `SECURITY_IDENTIFIER_HMAC_KEY`, theo mục cấu hình bảo mật BE-04 phía trên. Không thay key đã sử dụng, không tự mở Activation Guard và không gửi `.env`, URL chứa password, OTP, QR, token hoặc secret lên Git/chat.

## 6. Database migration – chỉ khi TV6 đã duyệt

BE-05: runtime fingerprint khớp `0001_schema_v3`, revision graph có một revision; cả runtime và QA có 7 bảng nhưng chưa có `alembic_version`. Không chạy `upgrade head` trên hai DB này. QA public table inventory khớp không đồng nghĩa full fingerprint khớp.

Có thể đọc revision graph bằng `python -m alembic heads` từ backend với Python trong `.venv`. Kiểm tra baseline theo quy trình TV6: xác minh target/role, đọc runtime catalog và tạo schema QA tạm có rollback trên `secureauth_test` khi được phép. Không dùng `Base.metadata.create_all()`.

Stamp, fresh migration, backup/restore và thay đổi ownership chỉ thực hiện sau review/phê duyệt tương ứng; không xóa bảng QA hiện hữu để kiểm thử fresh migration. Xem [TV6 BE-05 review](../reviews/TV6_BE05_REVIEW.md). BE-05 technical QA không thay thế clean-clone, deployment hoặc formal owner approval.

## 7. Frontend setup

Terminal mới tại repository root:
```powershell
cd frontend
npm.cmd ci
```

`npm ci` dùng lockfile đã commit. Chỉ dùng `npm.cmd install` khi thay dependencies và được TV3 review. Không commit `node_modules/` hoặc `dist/`.

## 8. Khởi động local

### Cách 1 (Khuyến nghị): Khởi động một lệnh kèm kiểm tra prerequisites

Từ repository root, kiểm tra môi trường mà không sửa cấu hình hay đụng dữ liệu DB:
```powershell
backend\.venv\Scripts\python.exe scripts/start_local.py --check-only
```

Khởi động đồng thời Backend (`uvicorn` không bật `--proxy-headers` để giữ nguyên ASGI peer IP) và Frontend (`vite`):
```powershell
backend\.venv\Scripts\python.exe scripts/start_local.py
```

Script không tạo hoặc ghi đè `backend/.env` và không chạy migration/DDL trên database hiện có.

### Cách 2: Chạy thủ công hai Terminal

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
