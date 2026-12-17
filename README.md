# SecureAuth-TOTP – ĐT16

Hệ thống web xác thực hai yếu tố (Two-Factor Authentication – 2FA) sử dụng mã **TOTP theo chuẩn RFC 6238**, tích hợp QR Code Authenticator, phòng thủ Rate Limiting & Replay Protection trên PostgreSQL và Security Lab phục vụ đồ án cuối kỳ môn **An toàn Thông tin (ĐT16)**.

---

## 1. Thông tin dự án & Trạng thái hiện tại

- **Tên hệ thống:** SecureAuth-TOTP
- **Repository:** https://github.com/baonguyenmh2021-cpu/secureauth-totp
- **Nhánh tích hợp chính:** `develop`
- **Mục tiêu:** Tự cài đặt thuật toán HOTP/TOTP theo RFC 4226 & RFC 6238 (không dùng `pyotp`), xây dựng ứng dụng web đăng ký/đăng nhập/bật-tắt 2FA qua QR Code, và thực nghiệm định lượng Rate Limiting, Clock Drift, Replay Protection cùng Threat Model.
- **Trạng thái nghiệm thu:** Đã hoàn thiện tích hợp, Final QA & Code Freeze trên `develop` (Source Commit `4377f57`, Clean-Tree Evidence `1fa1234`, `dirty=false`):
  - Backend: **1210/1210 PASS** (1 lệnh `pytest tests` duy nhất trên `secureauth_test`), `verify_baseline.py` PASS (`7` bảng / `55` cột).
  - Frontend: `tsc --noEmit` PASS, `oxlint` 0 lỗi, `Vitest` **29/29 PASS**, `vite build` PASS; Browser E2E cô lập **9/9 luồng PASS** (kèm 12 ảnh UI đã che QR/secret).
  - Còn lại trước nộp bài: kiểm thử quét QR bằng điện thoại Authenticator thật (`MANUAL / PENDING`) và hoàn thiện `BaoCao.pdf`, `Slide.pdf`/`Slide.pptx`, video demo `<= 5 phút`.

---

## 2. Công nghệ và môi trường chuẩn

| Thành phần | Phiên bản / công nghệ đang sử dụng |
|---|---|
| Python | 3.11.9 |
| FastAPI / Uvicorn | 0.165.0 / 0.54.0 |
| PostgreSQL | 18.6 (`secureauth_app` runtime, `secureauth_test` QA cô lập) |
| SQLAlchemy / psycopg / Alembic | 2.1.9 / 3.3.9 / 1.20.1 |
| Pydantic / pydantic-settings | 2.14.4 / 2.16.3 |
| Password hashing | `pwdlib[argon2]` 0.4.2 |
| Cryptography & QR Code | `cryptography` 50.0.2 (Fernet), `qrcode` 8.2, `pillow` 13.0.0 |
| Backend testing | `pytest` 9.2.0, `httpx` 0.29.0 |
| Node.js / npm | 24.15.0 / 11.12.1 |
| Frontend | React, TypeScript, Vite 8.3.8, Axios, React Router, Lucide React, Recharts |
| Frontend testing / lint | Vitest 5.1.2, Testing Library, Oxlint |

> Toàn bộ dependencies được cố định trong [backend/requirements.txt](backend/requirements.txt), [backend/requirements-lock.txt](backend/requirements-lock.txt), [frontend/package.json](frontend/package.json) và [frontend/package-lock.json](frontend/package-lock.json). Không tự ý nâng phiên bản dependencies khi chưa trao đổi với nhóm.

---

## 3. Kiến trúc nền tảng

```text
Browser / React + TypeScript + Vite SPA
            |
            | Axios (/api/* + X-CSRF-Guard: 1 + HttpOnly cookie)
            v
Vite dev server proxy (http://localhost:5173 -> http://127.0.0.1:8000)
            |
            v
FastAPI Modular Monolith (127.0.0.1:8000)
   ├── totp          (RFC 4226/6238 thuần Python, constant-time, AMBIGUOUS guard)
   ├── auth          (Argon2id, LOGIN_OTP challenge 120s, session tuyệt đối 8h)
   ├── qrcode        (otpauth:// URI + QR PNG data URL một lần)
   ├── two_factor    (Fernet secret, Enrollment/Disable, monotonic step replay, ActivationGuard)
   └── security_lab  (RateLimiter 3 scopes, SecurityLogger allowlist, EXP-01..03)
            |
            | SQLAlchemy Session + psycopg (SELECT ... FOR UPDATE ordered locking)
            v
PostgreSQL 18.6 (localhost:5432: secureauth_app / secureauth_test)
```

Frontend không kết nối trực tiếp PostgreSQL, không giữ `secret`, `OTP`, `challenge_id` hay `session token` trong `localStorage`/`sessionStorage`. Cấu hình Vite Proxy chỉ dành cho phát triển local; môi trường production bắt buộc HTTPS, origin chính xác và cookie `__Host-secureauth_session`.

---

## 4. Cấu trúc dự án

Cây đầy đủ từng tệp xem tại [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md). Tóm tắt các thành phần chính:

```text
secureauth-totp/
├── backend/
│   ├── app/
│   │   ├── core/                        # config.py, dependencies.py, security.py, activation_readiness.py
│   │   ├── database/                    # base.py, connection.py, session.py, models/ (7 bảng)
│   │   ├── modules/                     # totp/, auth/, qrcode/, two_factor/, security_lab/
│   │   └── main.py                      # Entrypoint FastAPI & lifespan fail-closed
│   ├── alembic/                         # env.py, script.py.mako, versions/0001_schema_v3.py
│   ├── sql/                             # README.md, schema/secureauth_schema_v3_app.sql, check/check_schema.sql
│   ├── scripts/                         # verify_baseline.py, run_security_experiments.py
│   ├── tests/                           # 13 module tests + integration/ (9) + security_lab/ (9) = 1210 tests
│   ├── .env.example                     # Mẫu cấu hình (TOTP_ACTIVATION_APPROVED=false)
│   ├── requirements.txt & requirements-lock.txt
├── frontend/
│   ├── public/favicon.svg
│   ├── src/
│   │   ├── components/                  # auth/, charts/, common/, security/
│   │   ├── contexts/                    # AuthContext.tsx (authQueueRef + operationRef)
│   │   ├── hooks/ & layouts/ & routes/  # useAuth, useCountdown, AuthLayout, DashboardLayout, ProtectedRoute
│   │   ├── pages/                       # Register, Login, VerifyOTP, Dashboard, SecuritySettings, TwoFactorSetup, LoginHistory, SecurityLab, NotFound
│   │   ├── services/                    # apiClient.ts, apiErrors.ts, authApi.ts, totpApi.ts, securityApi.ts
│   │   └── tests/                       # 11 file test Vitest + setup.ts (29 tests)
│   ├── package.json, package-lock.json, tsconfig.json, vite.config.ts, .oxlintrc.json
├── scripts/
│   ├── start_local.py                   # Preflight check & khởi động/dừng 1 lệnh Backend + Frontend
│   ├── export_research_evidence.py      # Xuất đồng bộ JSON API, CSV, summary & biểu đồ SVG/PNG
│   └── prepare_submission.py            # Đóng gói sạch phục vụ nộp bài (loại .env/.venv/node_modules)
├── docs/                                # theory/, architecture/, database/, diagrams/, experiments/, guides/, reviews/, threat_model/, report/handoff/
├── data/                                # test_vectors/ (RFC 4226/6238), experiments/ (JSON & CSV)
├── evidence/                            # frontend/screenshots/ (12 PNG đã che QR), security_lab/ (charts SVG/PNG & JSON), totp_vectors/
└── README.md & PROJECT_STRUCTURE.md
```

---

## 5. Phân công nhóm

| Thành viên | Phạm vi phụ trách | Branch |
|---|---|---|
| TV1 (Trần Quốc Trường) | TOTP Core (`hotp.py`, `totp.py`, RFC vectors) | `feature/totp-core` |
| TV2 (Trần Thị Bảo Nguyên) | Authentication Backend & HTTP Boundary | `feature/auth-backend` |
| TV3 (Giao Giao) | Frontend React/TypeScript SPA | `feature/frontend` |
| TV4 (Thanh Việt) | 2FA Lifecycle, Fernet Encryption & QR Integration | `feature/2fa-integration` |
| TV5 (Đăng Nhật Thanh) | Security Lab, Rate Limiter, Logger & Experiments | `feature/security-lab` |
| TV6 (Trúc) | Database Schema V3, Alembic, Integration & QA | `feature/database-setup` |

---

## 6. Yêu cầu trước khi bắt đầu

Cài đặt Git for Windows, Python `3.11.x`, Node.js/npm và PostgreSQL `18` (pgAdmin 4 tùy chọn). Kiểm tra trên **CMD** hoặc **PowerShell**:

```cmd
git --version
py -3.11 --version
node --version
npm.cmd --version
"C:\Program Files\PostgreSQL\18\bin\psql.exe" --version
"C:\Program Files\PostgreSQL\18\bin\pg_isready.exe" -h localhost -p 5432
```

> Nếu PowerShell chặn `npm`, hãy dùng `npm.cmd` và `npx.cmd`. Không cần tắt bảo vệ Execution Policy của hệ thống.

---

## 7. Clone repository & Đồng bộ nhánh

```cmd
git clone -b develop https://github.com/baonguyenmh2021-cpu/secureauth-totp.git
cd secureauth-totp
git branch --show-current
```

Khi đã clone sẵn, luôn kiểm tra `git status --short` trước khi `git fetch origin` và `git pull --ff-only origin develop`.

---

## 8. Cài đặt Backend & Frontend

### 8.1. Backend (`backend/`)

```cmd
cd backend
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements-lock.txt
.venv\Scripts\python.exe -m pip check
```

Kết quả mong đợi của `pip check`: `No broken requirements found.`

### 8.2. Frontend (`frontend/`)

```cmd
cd frontend
npm.cmd ci
```

Không dùng `npm install` trừ khi chủ động cập nhật dependencies cùng với `package-lock.json`. Không commit `.venv/` hoặc `node_modules/`.

---

## 9. Chuẩn bị PostgreSQL & Khởi tạo Schema V3

Mở **psql** bằng tài khoản quản trị `postgres`:

```cmd
"C:\Program Files\PostgreSQL\18\bin\psql.exe" -h localhost -p 5432 -U postgres -d postgres
```

Kiểm tra role và database hiện có (`\du`, `\l`). Chỉ tạo nếu chưa tồn tại:

```sql
CREATE ROLE secureauth_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
\password secureauth_app

CREATE DATABASE secureauth_app OWNER secureauth_app;
CREATE DATABASE secureauth_test OWNER secureauth_app;
```

Khởi tạo schema ứng dụng (`secureauth_app`) **một lần duy nhất trên database trống** theo hướng dẫn tại [backend/sql/README.md](backend/sql/README.md) và [docs/guides/installation.md](docs/guides/installation.md):

1. Mở [backend/sql/schema/secureauth_schema_v3_app.sql](backend/sql/schema/secureauth_schema_v3_app.sql) trong pgAdmin (hoặc `psql`) tại database `secureauth_app` bằng tài khoản `postgres`.
2. Kiểm tra đối chiếu schema với `verify_baseline.py` từ `backend/`:

```cmd
.venv\Scripts\python.exe scripts\verify_baseline.py
```

Kết quả mong đợi: `BASELINE SCHEMA MATCH: PASS` (`7` bảng, `55` cột, `87` constraints, `28` indexes, `3` triggers, `1` function, `5` sequences). **Không drop, truncate hoặc chạy migration đè lên database đang chứa dữ liệu.** Database `secureauth_test` được các suite pytest sử dụng tự động theo cơ chế cô lập từng schema tạm `qa_tv5_*`.

---

## 10. Cấu hình biến môi trường (`backend/.env`)

Từ `backend/`, tạo bản sao local nếu chưa có:

```cmd
if not exist .env copy .env.example .env
```

Điền thông tin thực tế chỉ trên máy cá nhân (không commit `backend/.env`):

```dotenv
APP_NAME=SecureAuth-TOTP
APP_VERSION=0.1.0
APP_ENV=development
DB_HOST=localhost
DB_PORT=5432
DB_USER=secureauth_app
DB_PASSWORD=YOUR_LOCAL_PASSWORD
DB_NAME=secureauth_app
TEST_DB_NAME=secureauth_test

# Hai khóa 32-byte URL-safe Base64 ĐỘC LẬP NHAU (sinh một lần bằng cryptography.fernet / secrets)
TOTP_ENCRYPTION_KEY=YOUR_FERNET_KEY
SECURITY_IDENTIFIER_HMAC_KEY=YOUR_32_BYTE_BASE64URL_KEY

# Chỉ bật true tại .env local khi cần test kích hoạt 2FA (/api/2fa/enable) trong development;
# Luôn giữ false trong backend/.env.example
TOTP_ACTIVATION_APPROVED=true
```

Sinh nhanh hai khóa độc lập không trùng nhau:

```cmd
.venv\Scripts\python.exe -c "import base64, secrets; from cryptography.fernet import Fernet; print('TOTP_ENCRYPTION_KEY=' + Fernet.generate_key().decode()); print('SECURITY_IDENTIFIER_HMAC_KEY=' + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))"
```

---

## 11. Khởi động hệ thống

### Cách 1: Một lệnh từ thư mục gốc (Khuyến nghị)

```powershell
backend\.venv\Scripts\python.exe scripts/start_local.py --check-only
backend\.venv\Scripts\python.exe scripts/start_local.py
```

Script tự kiểm tra `Python`, `.venv`, `.env` (không tự tạo/ghi đè `.env`), `node_modules`, PostgreSQL TCP `5432`, `pip check`, `alembic heads`, sau đó khởi chạy đồng thời Backend & Frontend và dọn sạch cả cây tiến trình khi nhấn `Ctrl + C`.

### Cách 2: Mở 2 Terminal thủ công

- **Terminal 1 (`backend/`):** `.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` *(giữ `--no-proxy-headers` mặc định để không tin giả mạo `X-Forwarded-For`)*
- **Terminal 2 (`frontend/`):** `npm.cmd run dev`

| Địa chỉ | Chức năng |
|---|---|
| http://localhost:5173/ | Giao diện chính SecureAuth-TOTP (`/register`, `/login`, `/verify-otp`, `/dashboard`, `/security`, `/security/setup`, `/security/login-history`, `/security/lab`) |
| http://127.0.0.1:8000/docs | Swagger UI OpenAPI |
| http://127.0.0.1:8000/api/health | Health check ứng dụng Backend |
| http://127.0.0.1:8000/api/health/db | Health check kết nối PostgreSQL |

---

## 12. Kiểm thử, Thực nghiệm & Đóng gói nộp bài

### 12.1. Chạy Full Regression (`QA-01`)

```powershell
# Toàn bộ Backend suite trong 1 lệnh duy nhất (trên secureauth_test cô lập)
cd backend
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe scripts\verify_baseline.py
.\.venv\Scripts\python.exe -m pytest tests --tb=short -ra

# Toàn bộ Frontend checks (từ frontend/)
cd ..\frontend
npm.cmd run typecheck
npm.cmd run lint
npx.cmd vitest run
npm.cmd run build
```

Kết quả kiểm chứng mới nhất trên clean tree (`4377f57` / `1fa1234`):
- Backend `pytest tests`: **`1210 passed, 1 warning in 404.66s (0:06:44)`** (`0 failed`, `0 skipped`, `0 deselected`).
- Frontend `Vitest`: **`29 passed` (`11` test files, `22.75s`)**, `oxlint`: `0 warnings, 0 errors`, `vite build`: PASS.

### 12.2. Xuất minh chứng thực nghiệm & Đóng gói bàn giao

```powershell
# Chạy thực nghiệm đồng bộ EXP-01..03 và RFC vectors -> xuất JSON, CSV, summary & SVG/PNG
backend\.venv\Scripts\python.exe scripts/export_research_evidence.py

# Đóng gói thư mục nộp bài sạch (tự loại bỏ .env, .venv, node_modules, cache)
backend\.venv\Scripts\python.exe scripts/prepare_submission.py --overwrite
```

Chi tiết quy trình demo và kiểm thử điện thoại thật (`MANUAL / PENDING`) xem tại [docs/guides/demo_guide.md](docs/guides/demo_guide.md) và [docs/guides/submission_guide.md](docs/guides/submission_guide.md).

---

## 13. Quy trình Git & Quy tắc An toàn Repository

- **Nhánh:** `feature/*` / `fix/*` / `docs/*` → Pull Request → `develop` → nghiệm thu toàn bộ → `main`. Không force push, không `git reset --hard`, không merge vào `main` khi chưa chốt nghiệm thu.
- **Tuyệt đối không commit:** `backend/.env`, mật khẩu DB, `TOTP_ENCRYPTION_KEY`, `SECURITY_IDENTIFIER_HMAC_KEY`, QR Code chứa secret thật, session token, `.venv/`, `node_modules/`, `__pycache__/`, `dist/`.
- **Kiểm tra an toàn trước khi stage/commit:**

```cmd
git status --short
git diff --check
git ls-files -- backend/.env backend/.venv frontend/node_modules frontend/dist
```

---

## 14. Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| PowerShell chặn `npm` / `npx` | Dùng `npm.cmd` và `npx.cmd` hoặc dùng CMD |
| Database connection refused | Kiểm tra PostgreSQL Windows service (`postgresql-x64-18`) và port `5432` |
| Backend báo `503` khi `/api/2fa/enable` | Đảm bảo `APP_ENV=development`, 2 khóa hợp lệ độc lập nhau và `TOTP_ACTIVATION_APPROVED=true` trong `backend/.env` local |
| Không tạo được challenge / lỗi `SECURITY_IDENTIFIER_HMAC_KEY` | Sinh hai khóa Base64URL 32-byte tách biệt trong `backend/.env` (mục 10) |
| Cổng `8000` hoặc `5173` đang bận | Dừng phiên cũ hoặc dùng `Ctrl + C` để `start_local.py` thu hồi cả cây tiến trình |

---

## 15. Tài liệu & Liên kết nhanh

- Kiến trúc thư mục & phân công: [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md)
- Tổng hợp số liệu & chứng cứ báo cáo ĐT16: [docs/report/research_evidence.md](docs/report/research_evidence.md)
- Thư mục biên soạn báo cáo 20 trang (`01`..`10`): [docs/report/handoff/01_project_overview.md](docs/report/handoff/01_project_overview.md)
- Threat Model & Trust Boundaries: [docs/threat_model/threat_model.md](docs/threat_model/threat_model.md)
- Đặc tả API & CSDL: [docs/guides/api_contract.md](docs/guides/api_contract.md) · [docs/database/data_dictionary.md](docs/database/data_dictionary.md)
- Cài đặt, Kiểm thử, Demo & Nộp bài: [installation.md](docs/guides/installation.md) · [testing_guide.md](docs/guides/testing_guide.md) · [demo_guide.md](docs/guides/demo_guide.md) · [submission_guide.md](docs/guides/submission_guide.md)
- Báo cáo Security Lab chi tiết: [docs/experiments/security_lab_report.md](docs/experiments/security_lab_report.md)
- Chuẩn RFC gốc: [RFC 4226 (HOTP)](https://www.rfc-editor.org/rfc/rfc4226) · [RFC 6238 (TOTP)](https://www.rfc-editor.org/rfc/rfc6238)
