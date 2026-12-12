# SecureAuth-TOTP — Kiến trúc thư mục & Trạng thái hệ thống

- **Đề tài ĐT16:** Xác thực hai yếu tố bằng TOTP theo RFC 6238 — An toàn thông tin
- **Repository:** https://github.com/baonguyenmh2021-cpu/secureauth-totp
- **Nhánh tích hợp:** `develop`
- **Ngày đối chiếu:** 12/12/2026
- **Trạng thái:** Đã hoàn thiện tích hợp, Final QA & Code Freeze trên `develop` (Source Commit `4377f57` / Clean-Tree Evidence `1fa1234`); còn nghiệm thu quét QR điện thoại thật (`MANUAL / PENDING`) và hoàn thiện `BaoCao.pdf` / `Slide` / `DemoVideo` trước khi merge vào `main`.

> Tài liệu này phản ánh **đúng 100% cấu trúc tệp và thư mục thực tế** đang có trong repository (`git ls-files`), không liệt kê file/thư mục ảo hoặc placeholder đã xóa. Mọi thông số kiểm thử và thực nghiệm đều truy vết trực tiếp tới [docs/report/research_evidence.md](docs/report/research_evidence.md).

## Mục lục

1. Phân công và nguyên tắc kiến trúc
2. Cấu trúc thư mục thực tế (Synced with Repository)
3. Kiến trúc và luồng liên kết
4. Trách nhiệm và hợp đồng liên module
5. Database V3 và API thực tế
6. Quyết định kỹ thuật dùng chung
7. Git, tích hợp và Code Freeze
8. Chạy dự án và kiểm thử
9. Danh mục tài liệu & minh chứng trong repository
10. Trạng thái nghiệm thu và điều kiện chốt release
11. Nhật ký thay đổi V3 → Code Freeze

---

## 1. Phân công và nguyên tắc kiến trúc

| TV | Họ tên | Vai trò chính | Phạm vi phụ trách |
|---|---|---|---|
| TV1 | Trần Quốc Trường | TOTP Core Developer | `backend/app/modules/totp/`, RFC 4226/6238 vectors |
| TV2 | Trần Thị Bảo Nguyên | Backend Auth Developer | `backend/app/modules/auth/`, `core/security.py`, `core/dependencies.py` |
| TV3 | Giao Giao | Frontend Developer | `frontend/` (React, TypeScript, Vite, Vitest) |
| TV4 | Thanh Việt | 2FA & QR Integration Developer | `backend/app/modules/two_factor/`, `qrcode/`, `activation_readiness.py` |
| TV5 | Đăng Nhật Thanh | Security Lab & Testing Developer | `backend/app/modules/security_lab/`, `data/experiments/`, `evidence/security_lab/` |
| TV6 | Trúc | Database, Integration & QA Developer | `backend/app/database/`, `sql/`, `alembic/`, `tests/integration/` |

**Monorepo + Modular Monolith + Layered Architecture:** một repository; FastAPI là ứng dụng Backend duy nhất chia 5 module nghiệp vụ (`totp`, `auth`, `qrcode`, `two_factor`, `security_lab`), React/Vite/TypeScript là Frontend SPA độc lập, và PostgreSQL 18.6 (`secureauth_app` / `secureauth_test`) lưu trữ dữ liệu dùng chung. Frontend không kết nối trực tiếp PostgreSQL.

---

## 2. Cấu trúc thư mục thực tế

Quy ước: `[L]` là tệp/thư mục chỉ tồn tại local (đã ignore trong `.gitignore`, không commit lên GitHub).

```text
secureauth-totp/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                                  # Entrypoint FastAPI, lifespan (SecurityAdapter + ActivationGuard), routers
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── activation_readiness.py              # Guard chỉ bật /api/2fa/enable ở APP_ENV=development khi duyệt
│   │   │   ├── config.py                            # Settings đọc backend/.env (SecretStr cho mật khẩu và khóa)
│   │   │   ├── dependencies.py                      # AuthHttpPolicy, Origin/cookie policy, ASGI peer IP
│   │   │   └── security.py                          # Argon2id (pwdlib), verify_dummy_password, CSPRNG token & SHA-256
│   │   ├── database/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── connection.py
│   │   │   ├── session.py
│   │   │   └── models/
│   │   │       ├── __init__.py
│   │   │       ├── auth_challenge.py
│   │   │       ├── login_attempt.py
│   │   │       ├── rate_limit_state.py
│   │   │       ├── security_log.py
│   │   │       ├── session.py
│   │   │       ├── totp_credential.py
│   │   │       └── user.py
│   │   └── modules/
│   │       ├── __init__.py
│   │       ├── totp/                                # TV1
│   │       │   ├── __init__.py
│   │       │   ├── hotp.py
│   │       │   └── totp.py
│   │       ├── auth/                                # TV2
│   │       │   ├── __init__.py
│   │       │   ├── challenge_service.py
│   │       │   ├── repository.py
│   │       │   ├── router.py
│   │       │   ├── schemas.py
│   │       │   ├── service.py
│   │       │   └── session_service.py
│   │       ├── qrcode/                              # TV4
│   │       │   ├── __init__.py
│   │       │   ├── qr_generator.py
│   │       │   └── uri_builder.py
│   │       ├── two_factor/                          # TV4
│   │       │   ├── __init__.py
│   │       │   ├── encryption.py
│   │       │   ├── replay_protection.py
│   │       │   ├── repository.py
│   │       │   ├── router.py
│   │       │   ├── schemas.py
│   │       │   ├── secret_manager.py
│   │       │   └── service.py
│   │       └── security_lab/                        # TV5
│   │           ├── __init__.py
│   │           ├── repository.py
│   │           ├── router.py
│   │           ├── schemas.py
│   │           ├── service.py
│   │           ├── analysis/
│   │           │   ├── __init__.py
│   │           │   ├── metrics.py
│   │           │   └── result_exporter.py
│   │           ├── defenses/
│   │           │   ├── __init__.py
│   │           │   ├── rate_limiter.py
│   │           │   └── security_logger.py
│   │           └── experiments/
│   │               ├── __init__.py
│   │               ├── clock_drift_experiment.py
│   │               ├── otp_guessing_simulation.py
│   │               └── replay_experiment.py
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       └── 0001_schema_v3.py
│   ├── sql/
│   │   ├── README.md
│   │   ├── check/
│   │   │   └── check_schema.sql
│   │   └── schema/
│   │       └── secureauth_schema_v3_app.sql
│   ├── scripts/
│   │   ├── run_security_experiments.py              # Provenance & xuất JSON API cho Security Lab
│   │   └── verify_baseline.py                       # Đối chiếu 7 bảng / 55 cột / 87 constraints / 28 indexes
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_activation_readiness.py
│   │   ├── test_auth_schemas.py
│   │   ├── test_hotp.py
│   │   ├── test_otp_replay.py
│   │   ├── test_otpauth_uri.py
│   │   ├── test_password.py
│   │   ├── test_qr_generator.py
│   │   ├── test_secret_encryption.py
│   │   ├── test_secret_manager.py
│   │   ├── test_totp.py
│   │   ├── test_totp_verify.py
│   │   ├── test_two_factor_setup.py
│   │   ├── test_two_factor_verify.py
│   │   ├── integration/
│   │   │   ├── __init__.py
│   │   │   ├── test_activation_startup.py
│   │   │   ├── test_auth_flow.py
│   │   │   ├── test_auth_http.py
│   │   │   ├── test_auth_repository.py
│   │   │   ├── test_auth_service.py
│   │   │   ├── test_auth_token_services.py
│   │   │   ├── test_concurrency.py
│   │   │   ├── test_database.py
│   │   │   └── test_two_factor_flow.py
│   │   └── security_lab/
│   │       ├── __init__.py
│   │       ├── conftest.py
│   │       ├── lab_support.py
│   │       ├── test_activation_lifecycle.py
│   │       ├── test_auth_security.py
│   │       ├── test_group_e_experiments.py
│   │       ├── test_group_e_v2.py
│   │       ├── test_lab_environment.py
│   │       ├── test_otp_login_integration.py
│   │       ├── test_rate_limiter.py
│   │       ├── test_security_logging.py
│   │       └── test_security_read_api.py
│   ├── .env                                         # [L] cấu hình DB & khóa local, không commit
│   ├── .env.example                                 # Template cấu hình (TOTP_ACTIVATION_APPROVED=false)
│   ├── .venv/                                       # [L] Python 3.11.9 virtualenv
│   ├── alembic.ini
│   ├── requirements.txt
│   └── requirements-lock.txt
├── frontend/
│   ├── public/
│   │   └── favicon.svg
│   ├── src/
│   │   ├── App.css
│   │   ├── App.tsx
│   │   ├── index.css
│   │   ├── main.tsx
│   │   ├── vite-env.d.ts
│   │   ├── components/
│   │   │   ├── auth/
│   │   │   │   ├── LoginForm.tsx
│   │   │   │   ├── OTPInput.tsx
│   │   │   │   ├── PasswordInput.tsx
│   │   │   │   └── RegisterForm.tsx
│   │   │   ├── charts/
│   │   │   │   ├── ClockDriftChart.tsx
│   │   │   │   ├── LoginActivityChart.tsx
│   │   │   │   ├── RateLimitChart.tsx
│   │   │   │   └── ReplayProtectionChart.tsx
│   │   │   ├── common/
│   │   │   │   ├── ConfirmDialog.tsx
│   │   │   │   ├── EmptyState.tsx
│   │   │   │   ├── ErrorMessage.tsx
│   │   │   │   └── LoadingSpinner.tsx
│   │   │   └── security/
│   │   │       ├── QRCodeDisplay.tsx
│   │   │       ├── SecurityEventTable.tsx
│   │   │       └── TwoFactorStatus.tsx
│   │   ├── contexts/
│   │   │   ├── AuthContext.tsx                      # Tuần tự hóa authQueueRef + operationRef + không dùng Web Storage
│   │   │   └── authContextValue.ts
│   │   ├── hooks/
│   │   │   ├── useAuth.ts
│   │   │   └── useCountdown.ts
│   │   ├── layouts/
│   │   │   ├── AuthLayout.tsx
│   │   │   └── DashboardLayout.tsx
│   │   ├── pages/
│   │   │   ├── Dashboard/DashboardPage.tsx
│   │   │   ├── Login/LoginPage.tsx
│   │   │   ├── LoginHistory/LoginHistoryPage.tsx
│   │   │   ├── NotFound/NotFoundPage.tsx
│   │   │   ├── Register/RegisterPage.tsx
│   │   │   ├── SecurityLab/SecurityLabPage.tsx
│   │   │   ├── SecuritySettings/SecuritySettingsPage.tsx
│   │   │   ├── TwoFactorSetup/TwoFactorSetupPage.tsx
│   │   │   └── VerifyOTP/VerifyOTPPage.tsx
│   │   ├── routes/
│   │   │   └── ProtectedRoute.tsx
│   │   ├── services/
│   │   │   ├── apiClient.ts
│   │   │   ├── apiErrors.ts
│   │   │   ├── authApi.ts
│   │   │   ├── securityApi.ts
│   │   │   └── totpApi.ts
│   │   ├── tests/
│   │   │   ├── App.test.tsx
│   │   │   ├── AuthContext.test.tsx
│   │   │   ├── LoginHistoryPage.test.tsx
│   │   │   ├── LoginPage.test.tsx
│   │   │   ├── ProtectedRoute.test.tsx
│   │   │   ├── RegisterPage.test.tsx
│   │   │   ├── SecurityLabPage.test.tsx
│   │   │   ├── SecuritySettingsPage.test.tsx
│   │   │   ├── TwoFactorSetupPage.test.tsx
│   │   │   ├── VerifyOTPPage.test.tsx
│   │   │   ├── setup.ts
│   │   │   └── useCountdown.test.tsx
│   │   └── types/
│   │       ├── auth.types.ts
│   │       ├── security.types.ts
│   │       └── totp.types.ts
│   ├── dist/                                        # [L] build production Vite
│   ├── node_modules/                                # [L]
│   ├── .gitignore
│   ├── .oxlintrc.json
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── README.md
│   ├── tsconfig.json
│   └── vite.config.ts
├── docs/
│   ├── architecture/
│   │   ├── authentication_api.md
│   │   ├── authentication_design_review.md
│   │   ├── authentication_requirements.md
│   │   ├── authentication_sequence.md
│   │   ├── frontend.md
│   │   ├── integration.md
│   │   ├── security_api.md
│   │   ├── system_architecture.md
│   │   └── two_factor_api.md
│   ├── database/
│   │   ├── data_dictionary.md
│   │   ├── erd.dbml
│   │   └── erd.png
│   ├── diagrams/
│   │   ├── authentication_flow.mmd
│   │   ├── authentication_flow.png
│   │   ├── git_workflow.png
│   │   ├── rate_limiting_flow.mmd
│   │   ├── rate_limiting_flow.png
│   │   ├── replay_protection_flow.mmd
│   │   ├── replay_protection_flow.png
│   │   ├── replay_protection_flow.svg
│   │   ├── system_architecture.mmd
│   │   ├── system_architecture.png
│   │   ├── threat_model_boundaries.mmd
│   │   ├── threat_model_boundaries.png
│   │   ├── threat_model_boundaries.svg
│   │   ├── totp_algorithm_flow.mmd
│   │   ├── totp_algorithm_flow.png
│   │   ├── two_factor_setup_flow.mmd
│   │   ├── two_factor_setup_flow.png
│   │   ├── use_case.mmd
│   │   └── use_case.png
│   ├── experiments/
│   │   ├── group_e_acceptance_20261206.md
│   │   ├── group_e_v2_notes.md
│   │   └── security_lab_report.md
│   ├── guides/
│   │   ├── api_contract.md
│   │   ├── demo_guide.md
│   │   ├── git_workflow.md
│   │   ├── installation.md
│   │   ├── submission_guide.md
│   │   ├── technical_decisions.md
│   │   └── testing_guide.md
│   ├── report/
│   │   ├── .gitkeep
│   │   ├── research_evidence.md                     # Báo cáo tổng hợp số liệu & chứng cứ ĐT16
│   │   └── handoff/                                 # 10 tài liệu chuyên đề biên soạn báo cáo 20 trang
│   │       ├── 01_project_overview.md
│   │       ├── 02_theoretical_background.md
│   │       ├── 03_system_design.md
│   │       ├── 04_implementation.md
│   │       ├── 05_testing_results.md
│   │       ├── 06_threat_model.md
│   │       ├── 07_limitations.md
│   │       ├── 08_references.md
│   │       ├── 09_figures_index.md
│   │       └── 10_release_status.md
│   ├── reviews/
│   │   ├── TV1_REVIEW.md
│   │   ├── TV2_BE04_REVIEW.md
│   │   ├── TV4_BE02_REVIEW.md
│   │   ├── TV5_BE03_REVIEW.md
│   │   ├── TV5_BE07_REVIEW.md
│   │   └── TV6_BE05_REVIEW.md
│   ├── theory/
│   │   ├── totp_core.md
│   │   └── totp_security.md
│   └── threat_model/
│       ├── .gitkeep
│       └── threat_model.md
├── scripts/
│   ├── export_research_evidence.py                  # Xuất thống nhất JSON API + CSV + summary + biểu đồ SVG/PNG
│   ├── prepare_submission.py                        # Đóng gói thư mục nộp bài sạch (không .env/.venv/node_modules)
│   └── start_local.py                               # Preflight check & khởi chạy/dừng đồng thời Backend + Frontend
├── data/
│   ├── demo/
│   │   └── .gitkeep
│   ├── experiments/
│   │   ├── clock_drift_results.csv
│   │   ├── clock_drift_results.json
│   │   ├── experiment_summary.json
│   │   ├── rate_limit_results.csv
│   │   ├── rate_limit_results.json
│   │   ├── replay_results.csv
│   │   └── replay_results.json
│   └── test_vectors/
│       ├── rfc4226_vectors.json
│       └── rfc6238_vectors.json
├── evidence/
│   ├── attack_tests/
│   │   └── .gitkeep
│   ├── be02/
│   │   └── be02_regression_20261204.md
│   ├── be03/
│   │   └── be03_regression_20261204.md
│   ├── be04/
│   │   └── be04_regression_20261205.md
│   ├── be05/
│   │   └── be05_regression_20261205.md
│   ├── frontend/
│   │   └── screenshots/
│   │       ├── 01_register.png
│   │       ├── 02_login.png
│   │       ├── 03_dashboard.png
│   │       ├── 04_security_settings.png
│   │       ├── 05_totp_setup.png                    # QR đã được che trước khi lưu ảnh
│   │       ├── 06_verify_otp.png
│   │       ├── 07_login_history.png
│   │       ├── 08_security_lab_overview.png
│   │       ├── 09_rate_limiting.png
│   │       ├── 10_clock_drift.png
│   │       ├── 11_replay_protection.png
│   │       └── 12_logout.png
│   ├── screenshots/
│   │   └── .gitkeep
│   ├── security_lab/
│   │   ├── group_a_environment.txt
│   │   ├── group_b_otp_integration.txt
│   │   ├── group_b_rate_limiter.txt
│   │   ├── group_b_recheck_20261204.txt
│   │   ├── group_c_security_logging.txt
│   │   ├── group_d_recheck_20261204.txt
│   │   ├── group_d_security_api.txt
│   │   ├── group_e_experiments_20261206.md
│   │   ├── group_e_final_provenance_20261206.md
│   │   ├── group_e_frontend_acceptance_20261206.md
│   │   ├── group_e_postgresql_replay_20261206.md
│   │   ├── group_e_regression_20261206.md
│   │   ├── charts/
│   │   │   ├── clock_drift_heatmap.png
│   │   │   ├── clock_drift_heatmap.svg
│   │   │   ├── clock_drift_window_comparison.png
│   │   │   ├── clock_drift_window_comparison.svg
│   │   │   ├── rate_limit_comparison.png
│   │   │   ├── rate_limit_comparison.svg
│   │   │   ├── replay_protection_levels.png
│   │   │   └── replay_protection_levels.svg
│   │   ├── clock_drift/
│   │   │   └── exp02_clock_drift_evidence.json
│   │   ├── rate_limiting/
│   │   │   └── exp01_rate_limit_evidence.json
│   │   └── replay/
│   │       └── exp03_replay_evidence.json
│   └── totp_vectors/
│       ├── rfc4226_test_results.txt
│       ├── rfc6238_test_results.txt
│       ├── rfc_vectors_verified_latest.json
│       └── tv1_independent_review_20261204.md
├── .github/
│   └── workflows/
│       └── frontend-ci.yml
├── .gitignore
├── PROJECT_STRUCTURE.md
└── README.md
```

### 2.1. Ghi chú dọn dẹp & tệp chuyển tiếp

- Các thư mục giữ chỗ chuyển tiếp còn được bảo toàn gồm `data/demo/.gitkeep`, `docs/report/.gitkeep`, `docs/threat_model/.gitkeep`, `evidence/attack_tests/.gitkeep`, `evidence/screenshots/.gitkeep`.
- 9 tệp test placeholder 0 byte giai đoạn dựng khung (`test_auth_register.py`, `test_auth_login.py`, `test_auth_session.py`, `test_clock_drift.py`, `test_replay_security.py`, `integration/conftest.py`, `test_migration.py`, `test_security_flow.py`, `test_full_workflow.py`) đã được xóa; test nghiệp vụ thật đặt trong `test_auth_schemas.py`, `tests/integration/`, và `tests/security_lab/`.
- Frontend hợp nhất stylesheet về `src/App.css`, `src/index.css` và dùng `.oxlintrc.json` thay cho các file `.module.css`, `eslint.config.js`, `src/mocks/*`, `frontend/.env.example` đã loại bỏ; phụ thuộc `python-multipart` dư thừa cũng đã được gỡ khỏi `backend/requirements.txt` và `backend/requirements-lock.txt`.

---

## 3. Kiến trúc và luồng liên kết

```mermaid
flowchart TD
 U[Browser] --> FE[TV3 React + Vite SPA]
 FE -->|REST /api/*| A[FastAPI main.py - TV2]
 A --> AUTH[TV2 Auth]
 A --> MFA[TV4 Two Factor]
 A --> SEC[TV5 Security History / Lab Results]
 AUTH --> MFA
 AUTH --> DEF[TV5 SecurityAdapter / RateLimiter]
 MFA --> DEF
 MFA --> QR[TV4 QR Helper]
 MFA --> CORE[TV1 HOTP / TOTP Core]
 AUTH --> DBL[TV6 ORM / Session]
 MFA --> DBL
 DEF --> DBL
 SEC --> DBL
 DBL --> PG[(PostgreSQL: secureauth_app)]
 LAB[TV5 Lab & export_research_evidence.py] --> CORE
 LAB --> QA[(PostgreSQL cô lập: secureauth_test / qa_tv5_*)]
 LAB --> OUT[CSV / JSON / SVG / PNG đã lọc]
 SEC -->|read_lab_artifact| OUT
```

### 3.1. Backend theo tầng

| Tầng | Trách nhiệm | Nguyên tắc ranh giới |
|---|---|---|
| Router | `AuthRoute` guard (`Origin`, `X-CSRF-Guard: 1`, `Content-Type`), schema, cookie `HttpOnly` | Không tự verify password/OTP hoặc truy vấn SQL trực tiếp |
| Service | Nghiệp vụ xác thực, transaction root, savepoint cho lỗi nghiệp vụ, phối hợp `SecurityAdapter` | Không cấp token trước `COMMIT`; lỗi hệ thống/audit rollback toàn bộ (`503`) |
| Repository | Truy vấn SQLAlchemy, khóa `SELECT ... FOR UPDATE` theo thứ tự xác định, `flush()` | Không tự `commit()`/`rollback()` thay service |
| Models / DB | 7 ORM models SQLAlchemy, schema SQL-first V3, constraints & trigger `updated_at` | Không chứa logic xác thực ứng dụng |
| Core TOTP | `generate_hotp`, `generate_totp`, `match_totp`, `match_totp_step`, `verify_totp` | Thuần Python (`hmac`), không phụ thuộc DB/HTTP/QR; từ chối `AMBIGUOUS` |

### 3.2. Luồng xác thực đang hoạt động

Register (không auto-login) → Login (Username + Argon2id + `dummy_verify`) → nếu 2FA chưa bật: cấp session `PASSWORD` (cookie `HttpOnly`, TTL tuyệt đối `8h`); nếu `ENABLED`: phát hành `LOGIN_OTP` challenge một lần (TTL `120s`, giữ trong React memory) → Verify OTP (`/api/auth/verify-otp`) → `TwoFactorService` giải mã Fernet & gọi `match_totp(window=1)`, kiểm tra `matched_step > last_used_time_step` → tiêu thụ step + challenge + tạo session + ghi `login_attempts` / `security_logs` trong cùng transaction → `commit()` → cấp cookie `TOTP`. Kích hoạt/hủy 2FA (`/api/2fa/enable`, `/api/2fa/disable`) thu hồi ngay toàn bộ session & challenge mở (`reauthentication_required=true`).

---

## 4. Trách nhiệm và hợp đồng liên module

| Owner | Đầu ra & Giao diện chính | Bất biến bảo mật đã áp dụng |
|---|---|---|
| TV1 | `generate_hotp`, `generate_totp`, `match_totp`, `match_totp_step`, `verify_totp` | Step `0` hợp lệ; chấp nhận `sha1`/`SHA1` đồng nhất; trả `AMBIGUOUS` khi nhiều step cùng khớp |
| TV2 | 5 endpoint `/api/auth/*`, `AuthService`, `ChallengeService`, `SessionService`, `dependencies.py` | Cookie chỉ cấp sau commit; dùng ASGI peer IP (`request.client.host`), không tin `X-Forwarded-For` |
| TV3 | SPA React/TS (`AuthContext.tsx` với `authQueueRef` + `operationRef`), Typed API, `ClockDriftChart.tsx` | Zero Web Storage (`localStorage`/`sessionStorage` trống); chặn double-submit; đọc `Retry-After` |
| TV4 | 5 endpoint `/api/2fa/*`, `TwoFactorService`, `SecretManager`, `encryption.py`, `replay_protection.py`, `qrcode/` | Secret Fernet tại nghỉ; QR `Cache-Control: no-store`; `ActivationGuard` khóa ngoài `development` |
| TV5 | `RateLimiter`, `SecurityLogger`, `SecurityAdapter`, 5 GET `/api/security/*` & `/api/lab/results/*`, `export_research_evidence.py` | 3 scope độc lập (`PASSWORD`/`OTP`/`ENROLLMENT`); ngưỡng 5/60/60 account & 30/60/60 IP; log dùng allowlist |
| TV6 | 7 models, `secureauth_schema_v3_app.sql`, `0001_schema_v3.py`, `verify_baseline.py`, `tests/integration/` | Thứ tự lock chuẩn: `RateLimitState (sorted) -> User -> TotpCredential -> AuthChallenge -> AuthSession -> advisory lock` |

### 4.1. File chia sẻ trọng yếu

| File | Vai trò | Lưu ý chỉnh sửa |
|---|---|---|
| `backend/app/main.py` | Lifespan & router wiring | Khởi tạo fail-closed `auth_security` & `activation_readiness` |
| `backend/app/core/config.py`, `requirements*.txt` | Env settings & lockfile | Giữ `TOTP_ACTIVATION_APPROVED=false` trong `.env.example` |
| `backend/app/core/dependencies.py` | Auth HTTP policy & peer IP | Không tự bật parsing forwarding headers thiếu proxy allowlist |
| `backend/sql/*`, `alembic/*`, `scripts/verify_baseline.py` | Schema V3 | Đạt `BASELINE SCHEMA MATCH: PASS` (7 bảng / 55 cột / 87 constraints / 28 indexes / 3 triggers) |
| `scripts/start_local.py`, `scripts/prepare_submission.py`, `scripts/export_research_evidence.py` | Công cụ vận hành & xuất chứng cứ | Không ghi đè `.env`, không đụng `secureauth_app`, xuất chứng cứ đồng bộ 1 phiên đo |

---

## 5. Database V3 và API thực tế

### 5.1. Database V3 (Đã xác minh catalog với `verify_baseline.py`)

| Bảng | Model ORM | Vai trò | Ràng buộc chính |
|---|---|---|---|
| `users` | `user.py` | Tài khoản & `password_hash` Argon2id | `UNIQUE(username)`, `UNIQUE(email)`, CHECK regex username & email |
| `totp_credentials` | `totp_credential.py` | Secret ciphertext Fernet, vòng đời, replay step | `UNIQUE(user_id)`, `ck_totp_lifecycle` (`DISABLED`/`PENDING`/`ENABLED`), `SHA1/6/30` |
| `auth_challenges` | `auth_challenge.py` | Challenge `LOGIN_OTP` SHA-256 (TTL `120s`) | **DB-REV-01** partial unique mở/user, `UNIQUE(id, user_id)` |
| `sessions` | `session.py` | Session SHA-256 (TTL tuyệt đối `8h`) | **DB-REV-02** composite FK `(auth_challenge_id, user_id)`, `UNIQUE(auth_challenge_id)` |
| `login_attempts` | `login_attempt.py` | Nhật ký từng lần thử (`SUCCESS`/`FAILED`/`BLOCKED`) | **DB-REV-04** `UNIQUE(request_id, attempt_type)` |
| `security_logs` | `security_log.py` | Audit event an toàn (allowlist `event_type`/`reason`) | Advisory lock chống ghi trùng trong writer |
| `rate_limit_states` | `rate_limit_state.py` | Bộ đếm/khóa bền vững (`scope`, `scope_key`) | **DB-REV-03** `scope IN ('PASSWORD','OTP','ENROLLMENT')` |

```mermaid
erDiagram
 users ||--o| totp_credentials : has
 users ||--o{ auth_challenges : has
 users ||--o{ sessions : has
 auth_challenges o|--o| sessions : evidence
 users o|--o{ login_attempts : records
 users o|--o{ security_logs : records
 rate_limit_states { string scope PK
 string scope_key PK }
```

### 5.2. API Endpoints hiện hành (Chi tiết xem `docs/guides/api_contract.md`)

- **Auth (`/api/auth`):** `POST /register`, `POST /login`, `POST /verify-otp`, `GET /me`, `POST /logout`
- **Two-Factor (`/api/2fa`):** `POST /setup`, `POST /enable`, `GET /status`, `POST /cancel-setup`, `POST /disable`
- **Security & Lab (`/api`):** `GET /security/history`, `GET /security/statistics`, `GET /lab/results/rate-limit`, `GET /lab/results/clock-drift`, `GET /lab/results/replay`
- **System Health:** `GET /api/health`, `GET /api/health/db`

---

## 6. Quyết định kỹ thuật dùng chung

| Chủ đề | Cấu hình đang vận hành |
|---|---|
| Runtime | Python `3.11.9`, FastAPI `0.165.0`, Uvicorn `0.54.0`, PostgreSQL `18.6`, Node.js `24.15.0`, Vite `8.3.8` |
| ORM & Pool | SQLAlchemy `2.1.9`, psycopg `3.3.9`, Alembic `1.20.1`, mức cô lập `READ COMMITTED` |
| Database | `secureauth_app` (ứng dụng runtime), `secureauth_test` (QA cô lập bằng schema tạm `qa_tv5_*`), role non-superuser `secureauth_app` |
| Password & Token | Argon2id (`pwdlib[argon2] 0.4.2`, 15–128 ký tự lúc đăng ký); token 32-byte Base64URL (`43` ký tự), lưu DB bằng SHA-256 hex (`char(64)`) |
| Cookie & CSRF | Dev HTTP `secureauth_session`, Prod HTTPS `__Host-secureauth_session`; `HttpOnly`, `SameSite=Lax`, `Origin` exact + `X-CSRF-Guard: 1` |
| TOTP & Replay | `HMAC-SHA1`, `6` digits, `period=30s`, `T0=0`, `window=1` runtime (`W0..W2` ở Lab); `matched_step > last_used_time_step` dưới khóa `FOR UPDATE` |
| Rate Limit | Account/Identifier `5` lỗi/`60s` block `60s`; IP `30` lỗi/`60s` block `60s`; tách độc lập `PASSWORD` / `OTP` / `ENROLLMENT` |

---

## 7. Git, tích hợp và Code Freeze

- Nhánh làm việc nhóm dùng `feature/*` / `fix/*` / `docs/*` → PR vào `develop` → review & chạy regression → merge `develop` vào `main`. Không force push hoặc `git reset --hard` trên nhánh dùng chung.
- Quy tắc provenance: chạy lại [scripts/export_research_evidence.py](scripts/export_research_evidence.py) trên clean tree sau khi commit source để thu artifact `dirty=false` và `patch_sha256=null`, không sửa thủ công trường `dirty`/`commit`/`patch_sha256`.

---

## 8. Chạy dự án và kiểm thử

### 8.1. Khởi chạy hệ thống local (1 lệnh từ thư mục gốc)

```powershell
backend\.venv\Scripts\python.exe scripts/start_local.py --check-only
backend\.venv\Scripts\python.exe scripts/start_local.py
```

### 8.2. Kiểm thử toàn hệ thống

```powershell
# Backend (từ thư mục backend/, chạy trên secureauth_test cô lập)
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe scripts\verify_baseline.py
.\.venv\Scripts\python.exe -m pytest tests --tb=short -ra

# Frontend (từ thư mục frontend/)
npm.cmd run typecheck
npm.cmd run lint
npx.cmd vitest run
npm.cmd run build
```

### 8.3. Xuất minh chứng & Đóng gói nộp bài

```powershell
# Xuất đồng bộ JSON API, CSV, summary & 4 biểu đồ SVG/PNG
backend\.venv\Scripts\python.exe scripts/export_research_evidence.py

# Đóng gói thư mục nộp bài sạch (không .env, .venv, node_modules, cache)
backend\.venv\Scripts\python.exe scripts/prepare_submission.py --overwrite
```

---

## 9. Danh mục tài liệu & minh chứng trong repository

- **Tài liệu thiết kế & lý thuyết (`docs/`):**
  - `theory/`: `totp_core.md`, `totp_security.md`
  - `architecture/`: `system_architecture.md`, `authentication_api.md`, `authentication_requirements.md`, `authentication_sequence.md`, `authentication_design_review.md`, `frontend.md`, `two_factor_api.md`, `security_api.md`, `integration.md`
  - `database/`: `erd.png`, `erd.dbml`, `data_dictionary.md`
  - `experiments/`: `security_lab_report.md`, `group_e_acceptance_20261206.md`, `group_e_v2_notes.md`
  - `threat_model/`: `threat_model.md`
  - `diagrams/`: 8 nguồn `.mmd` + 9 ảnh `.png` + 2 ảnh `.svg` (`replay_protection_flow.svg`, `threat_model_boundaries.svg`)
  - `reviews/`: 6 báo cáo review độc lập `TV1..TV6`
  - `guides/`: `installation.md`, `git_workflow.md`, `technical_decisions.md`, `api_contract.md`, `testing_guide.md`, `demo_guide.md`, `submission_guide.md`
  - `report/`: `research_evidence.md` và 10 tệp chuyên đề `handoff/01_project_overview.md` .. `10_release_status.md`
- **Dữ liệu & Minh chứng (`data/`, `evidence/`):**
  - `data/test_vectors/`: `rfc4226_vectors.json`, `rfc6238_vectors.json`
  - `data/experiments/`: 3 JSON API (`rate_limit_results.json`, `clock_drift_results.json`, `replay_results.json`), 3 CSV chi tiết, `experiment_summary.json`
  - `evidence/frontend/screenshots/`: 12 ảnh chụp giao diện thực tế (`01_register.png` .. `12_logout.png`, đã che QR secret)
  - `evidence/security_lab/charts/`: 4 biểu đồ SVG/PNG (`rate_limit_comparison`, `clock_drift_heatmap`, `clock_drift_window_comparison`, `replay_protection_levels`)

---

## 10. Trạng thái nghiệm thu và điều kiện chốt release

- [x] **TOTP Core:** 10/10 vector RFC 4226 & 18/18 vector RFC 6238 PASS; nhất quán `algorithm` và chặn `AMBIGUOUS`.
- [x] **Full Backend Regression (`1fa1234` / `4377f57`):** `1210 passed, 1 warning in 404.66s` trên `secureauth_test`, `verify_baseline.py` PASS, `pip check` PASS, `alembic heads` = `0001_schema_v3`.
- [x] **Full Frontend Regression:** `typecheck` PASS, `oxlint` 0 warning/0 error (`55` files), `Vitest` `29/29` PASS, `vite build` PASS.
- [x] **Clean-Tree Provenance:** `run_id = 1e7e86e9d6f2449d93e749b750123706` đo trên Source Commit `4377f57` với `dirty=false`, `patch_sha256=null`.
- [x] **Browser E2E (Chrome profile cô lập):** 9/9 luồng UI PASS + `12/12` ảnh đã che secret; layout mobile `390x844` overflow `0 px`.
- [ ] **`MANUAL / PENDING` — Điện thoại Authenticator thật:** Chủ dự án/nhóm quét QR bằng Google/Microsoft Authenticator vật lý khi chạy `start_local.py` (không dùng ảnh thử nghiệm tự động thay thế).
- [ ] **`INCOMPLETE` — Sản phẩm trình bày nộp bài:** Bổ sung `BaoCao.pdf`, `Slide.pdf`/`Slide.pptx`, và video demo `<= 5 phút` vào thư mục đầu ra của `scripts/prepare_submission.py`.
- [ ] **Merge `develop -> main`:** Đối chiếu commit PR #18 trên `main` trước khi merge phát hành chính thức.

---

## 11. Nhật ký thay đổi V3 → Code Freeze

| Giai đoạn | Thay đổi chính | Trạng thái |
|---|---|---|
| V3 → V4 | Giữ module nghiệp vụ V3, bổ sung SQL First, `0001_schema_v3`, `verify_baseline.py`, `requirements-lock.txt` | Hoàn tất & nghiệm thu |
| GS-07 / BE-08 / FE-08 | Dọn 9 test placeholder 0 byte & `python-multipart`; đồng nhất `totp.py`; tuần tự hóa `AuthContext` (`authQueueRef`) & regression tests | Hoàn tất (`46c3166`, `1002550`) |
| EXP-01..03 & DOC-01..02 | Nâng cấp Clock Drift `195` dòng đa vị trí, bổ sung HTTP EXP-01/03 tests, xuất CSV/JSON/SVG/PNG & `docs/report/handoff/` | Hoàn tất (`f4b39bb`, `cd7d99b`) |
| Source Freeze & Clean Evidence | Thêm `scripts/start_local.py` + `prepare_submission.py`; tái sinh toàn bộ artifact `dirty=false` trên Source Commit `4377f57` | Hoàn tất trên `develop` (`4377f57`, `1fa1234`) |
