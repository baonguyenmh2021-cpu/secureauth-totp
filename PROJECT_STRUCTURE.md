# SecureAuth-TOTP — Kiến trúc thư mục tổng thể V4

**Đề tài ĐT16:** Xác thực hai yếu tố bằng TOTP — An toàn thông tin  
**Repository:** https://github.com/baonguyenmh2021-cpu/secureauth-totp  
**Phiên bản:** V4.0-RC1 — Architecture Reconciliation  
**Ngày:** 01/12/2026  
**Trạng thái:** Dự thảo chuẩn hóa theo phương án B được người điều phối chọn; chờ trưởng nhóm và owner duyệt PR. Không phải xác nhận toàn hệ thống đã nghiệm thu.

> Giữ V3 làm nền, bổ sung các đường dẫn triển khai thực tế có giá trị, không đổi tên module nghiệp vụ hoặc xóa code đã test. Cây dưới đây là **cấu trúc đích**, không phải ảnh chụp một nhánh. Cột trạng thái trong mục 10 phân biệt GitHub, kết quả local do người triển khai báo cáo và công việc dự kiến. Chỉ khóa kiến trúc sau khi PR tài liệu được review. Không tạo file rỗng để chạy theo cây.

## Mục lục

1. Phân công và nguyên tắc kiến trúc
2. Cấu trúc thư mục FULL
3. Kiến trúc và luồng liên kết
4. Trách nhiệm và hợp đồng liên module
5. Database và API
6. Quyết định kỹ thuật dùng chung
7. Git, tích hợp và Architecture Freeze
8. Chạy dự án và kiểm thử
9. Danh mục 28 tài liệu
10. Trạng thái thực tế và điều kiện nghiệm thu
11. Nhật ký thay đổi V3 → V4 và nguồn đối chiếu

## 1. Phân công và nguyên tắc kiến trúc

| TV | Họ tên | Vai trò | Nhánh |
|---|---|---|---|
| TV1 | Trần Quốc Trường | TOTP Core Developer | `feature/totp-core` |
| TV2 | Trần Thị Bảo Nguyên | Backend Authentication Developer | `feature/auth-backend` |
| TV3 | Giao Giao | Frontend Developer | `feature/frontend` |
| TV4 | Thanh Việt | 2FA & QR Integration Developer | `feature/2fa-integration` |
| TV5 | Đăng Nhật Thanh | Security Lab & Security Testing Developer | `feature/security-lab` |
| TV6 | Trúc | Database, Integration & QA Developer | `feature/database-setup` |

**Monorepo + Modular Monolith + Layered Architecture**: một repository; FastAPI là một ứng dụng Backend, React/Vite/TypeScript là Frontend độc lập; PostgreSQL dùng chung. Không chia thành microservices. Module nghiệp vụ không tự tạo bảng hay thay đổi cấu trúc module khác. Hợp đồng public do owner quản lý; transaction do lớp service nghiệp vụ điều phối.

## 2. Cấu trúc thư mục FULL

Quy ước: `TVn` là owner chính, file con kế thừa owner; `[+]` là bổ sung V4; `[P]` là dự kiến/chưa bắt buộc tạo; `[L]` là local, không commit; `[R]` là đường dẫn đang giữ để review, không tạo lại nếu chưa có. File không đánh dấu vẫn là đường dẫn đích, không đồng nghĩa đã có code. Chỉ các đường dẫn ở mục 2 hoặc thay đổi được duyệt mới được sử dụng trong ZIP mới. `.gitkeep` hiện có được giữ tới khi owner xác nhận không cần nữa.

```text
secureauth-totp/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                          # TV2; TV6 review; đăng ký router chung
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py                    # TV6
│   │   │   ├── activation_readiness.py      # [+] TV4/TV6 activation readiness guard
│   │   │   ├── security.py                  # TV2: password/token utilities
│   │   │   └── dependencies.py              # TV2: request/session/auth guards
│   │   ├── database/                        # TV6
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── connection.py
│   │   │   ├── session.py
│   │   │   └── models/
│   │   │       ├── __init__.py
│   │   │       ├── user.py
│   │   │       ├── totp_credential.py
│   │   │       ├── auth_challenge.py
│   │   │       ├── login_attempt.py
│   │   │       ├── security_log.py
│   │   │       ├── session.py
│   │   │       └── rate_limit_state.py
│   │   └── modules/
│   │       ├── __init__.py
│   │       ├── totp/                        # TV1
│   │       │   ├── __init__.py
│   │       │   ├── hotp.py
│   │       │   └── totp.py
│   │       ├── auth/                        # TV2
│   │       │   ├── __init__.py
│   │       │   ├── router.py
│   │       │   ├── service.py
│   │       │   ├── schemas.py
│   │       │   ├── repository.py
│   │       │   ├── session_service.py
│   │       │   └── challenge_service.py
│   │       ├── qrcode/                      # TV4
│   │       │   ├── __init__.py
│   │       │   ├── uri_builder.py
│   │       │   └── qr_generator.py
│   │       ├── two_factor/                  # TV4
│   │       │   ├── __init__.py
│   │       │   ├── router.py
│   │       │   ├── service.py
│   │       │   ├── schemas.py
│   │       │   ├── repository.py
│   │       │   ├── secret_manager.py
│   │       │   ├── encryption.py
│   │       │   └── replay_protection.py
│   │       └── security_lab/                # TV5
│   │           ├── __init__.py
│   │           ├── router.py
│   │           ├── service.py
│   │           ├── schemas.py
│   │           ├── repository.py
│   │           ├── defenses/
│   │           │   ├── __init__.py
│   │           │   ├── rate_limiter.py
│   │           │   └── security_logger.py
│   │           ├── experiments/
│   │           │   ├── __init__.py
│   │           │   ├── otp_guessing_simulation.py
│   │           │   ├── clock_drift_experiment.py
│   │           │   └── replay_experiment.py
│   │           └── analysis/
│   │               ├── __init__.py
│   │               ├── metrics.py
│   │               └── result_exporter.py
│   ├── alembic/                             # TV6
│   │   ├── versions/
│   │   │   └── 0001_schema_v3.py            # [+] baseline đang có
│   │   ├── env.py
│   │   ├── script.py.mako                   # template Alembic tiêu chuẩn đã khôi phục
│   │   └── README                           # [P] chỉ tạo khi có hướng dẫn riêng hữu ích
│   ├── sql/                                 # [+] TV6, SQL First
│   │   ├── README.md
│   │   ├── schema/
│   │   │   └── secureauth_schema_v3_app.sql
│   │   └── check/
│   │       └── check_schema.sql
│   ├── scripts/                             # [+] TV6
│   │   └── verify_baseline.py
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── conftest.py                      # TV6 [P] fixture chung (không cần khi mỗi file test tự cô lập)
│   │   ├── test_hotp.py                     # TV1
│   │   ├── test_totp.py                     # TV1
│   │   ├── test_totp_verify.py              # TV1
│   │   ├── test_activation_readiness.py     # [+] TV4/TV6: activation readiness unit tests
│   │   ├── test_password.py                 # TV2
│   │   ├── test_auth_schemas.py             # [+] TV2
│   │   ├── test_secret_manager.py           # TV4
│   │   ├── test_secret_encryption.py        # TV4
│   │   ├── test_otpauth_uri.py              # TV4
│   │   ├── test_qr_generator.py             # TV4
│   │   ├── test_two_factor_setup.py         # TV4
│   │   ├── test_two_factor_verify.py        # TV4
│   │   ├── test_otp_replay.py               # TV4
│   │   ├── security_lab/                    # [+] TV5: test phòng thủ & lab hiện có
│   │   │   ├── __init__.py
│   │   │   ├── conftest.py
│   │   │   ├── lab_support.py
│   │   │   ├── test_activation_lifecycle.py
│   │   │   ├── test_rate_limiter.py
│   │   │   ├── test_security_logging.py
│   │   │   ├── test_security_read_api.py
│   │   │   ├── test_auth_security.py
│   │   │   ├── test_otp_login_integration.py
│   │   │   ├── test_lab_environment.py
│   │   │   ├── test_group_e_experiments.py  # clock drift, rate limit component & replay simulation
│   │   │   └── test_group_e_v2.py           # metrics, export roundtrip & PostgreSQL replay concurrency
│   │   └── integration/                     # TV6 điều phối; owner theo file
│   │       ├── __init__.py
│   │       ├── test_activation_startup.py   # [+] TV6/TV4: activation fail-closed startup tests
│   │       ├── test_database.py              # TV6 (schema, constraints, triggers, session rollback)
│   │       ├── test_concurrency.py           # TV6 (DB & workflow concurrency)
│   │       ├── test_auth_repository.py       # [+] TV2
│   │       ├── test_auth_token_services.py   # [+] TV2
│   │       ├── test_auth_service.py          # [+] TV2
│   │       ├── test_auth_http.py             # [+] TV2
│   │       ├── test_auth_flow.py             # TV6 + TV2/TV4/TV5
│   │       └── test_two_factor_flow.py       # TV6 + TV4
│   ├── .venv/                               # [L]
│   ├── .env                                 # [L]
│   ├── .env.example                         # TV6
│   ├── alembic.ini                          # TV6
│   ├── pytest.ini                           # TV6 [P]
│   ├── requirements.txt                     # TV6 quản lý, các TV đề xuất
│   └── requirements-lock.txt                # [+] TV6
├── frontend/                                # TV3
│   ├── public/
│   │   └── favicon.svg                      # [P]
│   ├── src/
│   │   ├── assets/
│   │   │   └── charts/
│   │   │       ├── LoginActivityChart.tsx
│   │   │       ├── RateLimitChart.tsx
│   │   │       ├── ClockDriftChart.tsx
│   │   │       └── ReplayProtectionChart.tsx
│   │   ├── layouts/
│   │   │   ├── AuthLayout.tsx
│   │   │   └── DashboardLayout.tsx
│   │   ├── pages/
│   │   │   ├── Login/LoginPage.tsx
│   │   │   ├── Register/RegisterPage.tsx
│   │   │   ├── VerifyOTP/VerifyOTPPage.tsx
│   │   │   ├── TwoFactorSetup/TwoFactorSetupPage.tsx
│   │   │   ├── SecuritySettings/SecuritySettingsPage.tsx
│   │   │   ├── Dashboard/DashboardPage.tsx
│   │   │   ├── LoginHistory/LoginHistoryPage.tsx
│   │   │   ├── SecurityLab/SecurityLabPage.tsx
│   │   │   └── NotFound/NotFoundPage.tsx
│   │   ├── services/
│   │   │   ├── apiClient.ts
│   │   │   ├── apiErrors.ts
│   │   │   ├── authApi.ts
│   │   │   ├── totpApi.ts
│   │   │   └── securityApi.ts
│   │   ├── contexts/
│   │   │   ├── AuthContext.tsx
│   │   │   └── authContextValue.ts
│   │   ├── hooks/
│   │   │   ├── useAuth.ts
│   │   │   └── useCountdown.ts
│   │   ├── routes/
│   │   │   └── ProtectedRoute.tsx
│   │   ├── types/
│   │   │   ├── auth.types.ts
│   │   │   ├── totp.types.ts
│   │   │   └── security.types.ts
│   │   ├── tests/
│   │   │   ├── setup.ts
│   │   │   ├── App.test.tsx
│   │   │   ├── AuthContext.test.tsx
│   │   │   ├── LoginPage.test.tsx
│   │   │   ├── LoginHistoryPage.test.tsx
│   │   │   ├── RegisterPage.test.tsx
│   │   │   ├── SecurityLabPage.test.tsx
│   │   │   ├── SecuritySettingsPage.test.tsx
│   │   │   ├── VerifyOTPPage.test.tsx
│   │   │   ├── TwoFactorSetupPage.test.tsx
│   │   │   ├── ProtectedRoute.test.tsx
│   │   │   └── useCountdown.test.tsx
│   │   ├── App.tsx
│   │   ├── App.css
│   │   ├── main.tsx
│   │   ├── index.css
│   │   └── vite-env.d.ts
│   ├── node_modules/                        # [L]
│   ├── dist/                                # [L]
│   ├── .env                                 # [L], không chứa secret
│   ├── .gitignore
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.ts
│   ├── .oxlintrc.json                       # cấu hình lint hiện dùng
│   └── tsconfig.json
├── docs/                                    # 28 tài liệu đích, không tính .gitkeep
│   ├── theory/
│   │   ├── totp_core.md                     # TV1
│   │   └── totp_security.md                 # TV5
│   ├── architecture/
│   │   ├── system_architecture.md           # TV6 + cả nhóm
│   │   ├── authentication_api.md            # TV2
│   │   ├── authentication_requirements.md   # [+] TV2
│   │   ├── authentication_sequence.md       # [+] TV2
│   │   ├── authentication_design_review.md  # [+] TV2
│   │   ├── frontend.md                      # TV3
│   │   ├── two_factor_api.md                # TV4
│   │   ├── security_api.md                  # TV5
│   │   └── integration.md                   # TV6
│   ├── database/                            # TV6
│   │   ├── erd.png
│   │   ├── erd.dbml
│   │   └── data_dictionary.md
│   ├── experiments/                         # TV5
│   │   └── security_lab_report.md
│   ├── diagrams/                            # cả nhóm, owner mục 9
│   │   ├── use_case.png                     # + .mmd
│   │   ├── system_architecture.png          # + .mmd
│   │   ├── authentication_flow.png          # + .mmd
│   │   ├── two_factor_setup_flow.png        # + .mmd
│   │   ├── totp_algorithm_flow.png          # + .mmd
│   │   ├── rate_limiting_flow.png           # + .mmd
│   │   ├── replay_protection_flow.png       # + .svg, .mmd
│   │   ├── threat_model_boundaries.png      # + .svg, .mmd
│   │   └── git_workflow.png
│   ├── threat_model/
│   │   └── threat_model.md
│   ├── report/
│   │   └── research_evidence.md
│   └── guides/
│       ├── installation.md
│       ├── git_workflow.md
│       ├── technical_decisions.md
│       ├── api_contract.md
│       ├── testing_guide.md
│       ├── demo_guide.md
│       └── submission_guide.md
├── scripts/
│   ├── start_local.py                       # kiểm tra prerequisites & khởi động local 1 lệnh
│   ├── export_research_evidence.py          # xuất CSV/JSON/SVG/PNG thực nghiệm đã lọc
│   └── prepare_submission.py                # đóng gói nộp bài ĐT16 sạch không chứa .env/cache
├── data/
│   ├── test_vectors/                        # TV1; chỉ vector RFC công khai
│   │   ├── rfc4226_vectors.json
│   │   └── rfc6238_vectors.json
│   └── experiments/                         # TV5; đích V3 được giữ
│       ├── rate_limit_results.json
│       ├── clock_drift_results.json
│       ├── replay_results.json
│       ├── rate_limit_results.csv
│       ├── clock_drift_results.csv
│       ├── replay_results.csv
│       └── experiment_summary.json
├── evidence/                                # chỉ minh chứng đã lọc bí mật
│   ├── totp_vectors/                        # TV1
│   │   ├── rfc4226_test_results.txt
│   │   └── rfc6238_test_results.txt
│   ├── authentication/                      # TV2
│   │   ├── swagger/
│   │   └── test_results/
│   ├── frontend/                            # TV3
│   │   ├── screenshots/
│   │   └── test_results/
│   ├── two_factor/                          # TV4
│   │   ├── authenticator/
│   │   ├── qr_setup/
│   │   └── test_results/
│   ├── security_lab/                        # TV5
│   │   ├── rate_limiting/
│   │   ├── clock_drift/
│   │   ├── replay/
│   │   └── charts/
│   └── integration/                         # TV6
│       ├── database/
│       ├── integration_tests/
│       └── final_demo/
├── .github/                                 # trưởng nhóm + TV6 [P]
│   ├── workflows/
│   │   ├── backend-ci.yml
│   │   └── frontend-ci.yml
│   ├── ISSUE_TEMPLATE/
│   │   └── bug_report.md
│   └── PULL_REQUEST_TEMPLATE.md
├── .gitignore                               # trưởng nhóm + TV6
├── README.md                                # trưởng nhóm + TV6
├── PROJECT_STRUCTURE.md                     # trưởng nhóm + TV6
└── CHANGELOG.md                             # [P] khi cần
```

### 2.1. Đường dẫn chuyển tiếp, không phải module mới

- `data/demo/.gitkeep`, `docs/report/.gitkeep`, `docs/threat_model/.gitkeep` được giữ trong giai đoạn chuyển tiếp; có thể dọn ở PR cuối khi toàn bộ tài liệu đã duyệt.
- Các placeholder 0 byte ở giai đoạn dựng khung đã được dọn dẹp và thay bằng artifact/test thực tế:
  - 9 file test placeholder 0 byte trước đây (`test_auth_register.py`, `test_auth_login.py`, `test_auth_session.py`, `test_clock_drift.py`, `test_replay_security.py`, `integration/conftest.py`, `test_migration.py`, `test_security_flow.py`, `test_full_workflow.py`) không chứa mã nguồn test; test nghiệp vụ thực tế đã được đặt tại `test_auth_schemas.py`, `integration/test_auth_*.py`, `integration/test_auth_flow.py`, `integration/test_database.py`, `integration/test_concurrency.py`, `security_lab/test_group_e_*.py`, `security_lab/test_otp_login_integration.py` và `security_lab/test_auth_security.py`.
  - Frontend sử dụng stylesheet hợp nhất (`src/App.css`, `src/index.css`) và `.oxlintrc.json` thay cho các file `.module.css`, `eslint.config.js`, `src/mocks/*`, `frontend/.env.example` và SVG/PNG scaffold rỗng đã xóa; dữ liệu thí nghiệm hợp nhất về `data/experiments/*.json` (bỏ thư mục `data/demo/experiments/` rỗng).

## 3. Kiến trúc và luồng liên kết

```mermaid
flowchart TD
 U[Browser] --> FE[TV3 React + Vite]
 FE -->|REST /api| A[FastAPI main.py - TV2]
 A --> AUTH[TV2 Auth]
 A --> MFA[TV4 Two Factor]
 A --> SEC[TV5 Security History / Results]
 AUTH --> MFA
 AUTH --> DEF[TV5 Defenses]
 MFA --> DEF
 MFA --> QR[TV4 QR]
 MFA --> CORE[TV1 HOTP / TOTP]
 AUTH --> DBL[TV6 ORM / Session]
 MFA --> DBL
 DEF --> DBL
 SEC --> DBL
 DBL --> PG[(secureauth_app)]
 LAB[TV5 Lab cô lập] --> CORE
 LAB --> QA[(secureauth_test nếu cần)]
 LAB --> OUT[CSV / JSON đã lọc]
 SEC --> OUT
```

### 3.1. Backend theo tầng

| Tầng | Trách nhiệm | Không được làm |
|---|---|---|
| Router | HTTP, guard, schema, mã lỗi, cookie | Tự hash/verify OTP hoặc ghi DB ngoài service |
| Service | Nghiệp vụ, phân quyền, transaction và phối hợp adapter | Cấp token trước commit; bỏ qua phòng thủ |
| Repository | Truy vấn, lock tường minh, flush khi cần | Commit, rollback toàn transaction thay caller |
| Models/DB | Mapping, constraint, pool, session | Tự quyết nghiệp vụ xác thực |
| Core TOTP | HMAC, HOTP, TOTP, matched step | Phụ thuộc DB, FastAPI, cookie hoặc QR |

### 3.2. Luồng xác thực đích

Register → Login bằng Username/Password → nếu TOTP chưa bật: PASSWORD Session; nếu ENABLED: OTP_REQUIRED Challenge 120s (không cấp Session) → Verify OTP → TV4 giải mã và gọi TV1, kiểm replay → consume step + challenge + session + mandatory logs trong một transaction → commit → cookie → Me/Logout. Setup/Enable/Disable 2FA yêu cầu đúng re-auth theo contract; thay đổi trạng thái/secret thu hồi Session và Challenge liên quan. Các lỗi dự kiến như mật khẩu/OTP sai lưu counter và audit rồi trả lỗi; lỗi hệ thống rollback nghiệp vụ và fail closed.

## 4. Trách nhiệm và hợp đồng liên module

| Owner | Đầu ra và consumer | Ranh giới |
|---|---|---|
| TV1 | `generate_hotp`, `generate_totp`, `match_totp_step` cho TV4/TV5 | Secret bytes, OTP str, giờ truyền được khi test, từ chối match mơ hồ; step 0 hợp lệ; không tự chống replay |
| TV2 | Auth 5 endpoints, Password/Session/Challenge, Dependencies cho TV3/4/5 | Không viết thay Core, QR, limiter; Verify OTP do TV2 sở hữu nhưng cần TV4 |
| TV3 | UI và HTTP client same-origin, typed API, auth state | Không lưu token/secret/password vào Web Storage; không tự xác minh OTP hoặc quyền |
| TV4 | OTPAuth URI, QR, secret/encryption, enrollment, verify/replay | Không tự cấp login Session; trả kết quả verify/replay theo contract TV2 |
| TV5 | Rate limiter, logger, history/statistics, lab result | Admission nguyên tử, logs đã lọc, lab tách hệ thống thật; không bypass phòng thủ |
| TV6 | Models, SQL, migration, fixture, integration QA | Một Base/engine/session; không tự sửa nghiệp vụ owner khác |

Interface cụ thể của TV4/TV5 phải được đối chiếu với code Sprint TV2 trước khi triển khai. Không tự chốt chữ ký hàm chỉ từ tên trong tài liệu. Khóa theo thứ tự: Rate Limit keys cố định → User → Credential → Challenge → Session. Đọc trước để xác định key không thay recheck dưới khóa. Dùng thời gian server sau khi chờ khóa; lưu UTC qua TIMESTAMPTZ. Challenge hết TTL sau khi consume hợp lệ không tự làm Session TOTP hết hạn.

### 4.1. File chia sẻ cần review

| File | Owner chính | Reviewer/consumer |
|---|---|---|
| `app/main.py` | TV2 | TV6; TV4/TV5 đề xuất đăng ký router |
| `app/core/config.py`, `.env.example`, `requirements*.txt` | TV6 | TV1/2/4/5 gửi yêu cầu; không xóa dependency của nhau |
| `app/core/dependencies.py` | TV2 | TV4/TV5 |
| `app/database/`, `sql/`, `alembic/`, `scripts/verify_baseline.py` | TV6 | TV2/4/5 review contract/schema |
| Fixture integration dùng chung | TV6 | Fixture cô lập được khai báo trực tiếp trong từng file test tích hợp (chống trỏ nhầm DB dev) |
| `frontend/package*.json`, Vite/TS config | TV3 | TV6 khi QA |
| `PROJECT_STRUCTURE.md`, `README.md`, `.gitignore`, `.github/` | Trưởng nhóm + TV6 | cả nhóm review |

## 5. Database và API

### 5.1. Database V3 (đã triển khai nền tảng, phê duyệt nghiệp vụ còn mở)

| Bảng | Model | Trách nhiệm |
|---|---|---|
| users | user.py | Tài khoản, role, password hash |
| totp_credentials | totp_credential.py | Secret ciphertext, lifecycle, replay step |
| auth_challenges | auth_challenge.py | Digest, purpose, expiry, consume/revoke |
| sessions | session.py | Session digest, user, expiry, revoke, challenge evidence |
| login_attempts | login_attempt.py | Attempt type, outcome, request ID |
| security_logs | security_log.py | Audit/event metadata đã lọc |
| rate_limit_states | rate_limit_state.py | Scope/key, counter/window/block |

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

ERD logic rút gọn; cột, khóa và kiểu dữ liệu chuẩn phải theo SQL V3 và Data Dictionary, không suy ra DDL từ sơ đồ. 7 bảng/55 cột; schema check có 48 constraints dự kiến, 14 explicit indexes, 3 triggers; baseline catalog check có 87 constraints, 28 indexes, 3 triggers, 1 function, 5 sequences (hai phạm vi đếm khác nhau).

- REV-01: unique partial một challenge chưa consume/revoke trên mỗi user; revoke cả challenge hết hạn chưa terminal trước khi tạo mới, trong transaction có khóa.
- REV-02: session PASSWORD có `auth_challenge_id` NULL, session TOTP tham chiếu challenge cùng user bằng composite FK và unique; không lưu `auth_level` trực tiếp. Service phải xác minh consume hợp lệ và bằng chứng TOTP; không dùng FK làm thay nghiệp vụ. Giữ evidence khi session tham chiếu.
- REV-03: DDL có PASSWORD, OTP, ENROLLMENT; policy scope và ngưỡng cụ thể cần TV4/5 xác nhận.
- REV-04: unique `(request_id, attempt_type)`.

DB-01 và phê duyệt owner liên quan REV-02/03 chưa có bằng chứng. Merge code nền không tương đương chấp thuận nghiệp vụ hoặc migration production. Không sửa 0001 đã áp dụng; revision mới cần TV6 review.

### 5.2. API contract Auth (TV2, theo DEC-AUTH và D25)

| Method | Endpoint | Input | Success |
|---|---|---|---|
| POST | `/api/auth/register` | username, email, password | 201 id, username, email; không tự login |
| POST | `/api/auth/login` | username, password | 200 AUTHENTICATED + cookie hoặc OTP_REQUIRED + challenge_id/expires_in |
| POST | `/api/auth/verify-otp` | challenge_id, otp (str) | 200 AUTHENTICATED + cookie TOTP; chưa kích hoạt thực tế |
| GET | `/api/auth/me` | cookie | 200 id, username, email, role, two_factor_enabled, auth_level |
| POST | `/api/auth/logout` | `{}` + cookie nếu có | 204, revoke current session, clear cookie, idempotent |

Register/Login/Verify với session hợp lệ: 409 ALREADY_AUTHENTICATED theo contract; kiểm guard trước validation và context sau validation. User ID decimal string. Raw session token chỉ qua cookie; Challenge token trong React memory, không localStorage/URL/log. Response `Cache-Control: no-store`, `X-Request-ID` UUID do server tạo. POST guard: exact Origin allowlist + `X-CSRF-Guard: 1` → 403; Content-Type JSON → 415; schema → 422. Không echo body, password, OTP, secret, token hoặc stack trace.

| HTTP | Error code chính |
|---|---|
| 401 | INVALID_CREDENTIALS, INVALID_OTP, INVALID_CHALLENGE, UNAUTHENTICATED |
| 403 | CSRF_REJECTED, FORBIDDEN |
| 409 | ACCOUNT_CONFLICT, ALREADY_AUTHENTICATED |
| 415 | UNSUPPORTED_MEDIA_TYPE |
| 422 | VALIDATION_ERROR (errors list đã lọc) |
| 429 | RATE_LIMITED (retry_after + Retry-After) |
| 500/503 | INTERNAL_SERVER_ERROR / SERVICE_UNAVAILABLE |

### 5.3. API TV4/TV5 (đích dự thảo, chưa owner sign-off)

| Method | Endpoint | Input/chức năng | Owner |
|---|---|---|---|
| POST | `/api/2fa/setup` | Session + Password re-auth → PENDING, QR | TV4 |
| POST | `/api/2fa/enable` | Session + Password + OTP → ENABLED; reauth sau revoke | TV4 |
| GET | `/api/2fa/status` | Session → enabled/status, không secret | TV4 |
| POST | `/api/2fa/cancel-setup` | Session + `{}` → hủy pending | TV4 |
| POST | `/api/2fa/disable` | Session TOTP + Password + OTP mới → DISABLED; revoke | TV4 |
| GET | `/api/security/history` | History current user | TV5 |
| GET | `/api/security/statistics` | Statistics current user | TV5 |
| GET | `/api/security/rate-limit/status` | Optional; cần duyệt | TV5 |
| GET | `/api/lab/results/rate-limit` | Kết quả đã lọc, chỉ đọc | TV5 |
| GET | `/api/lab/results/clock-drift` | Kết quả đã lọc, chỉ đọc | TV5 |
| GET | `/api/lab/results/replay` | Kết quả đã lọc, chỉ đọc | TV5 |

Không có API Browser chạy lab nhắm mục tiêu tùy ý hoặc tắt defense. `source=simulation/measured` phân biệt mô phỏng/đo thực; measured cần run_id, commit, UTC time, cấu hình. Không coi giá trị mẫu là kết quả thực nghiệm. Chi tiết response/error TV4/5 theo tài liệu owner sau duyệt, D25 phải cập nhật đồng thời.

## 6. Quyết định kỹ thuật dùng chung

| Chủ đề | Baseline áp dụng/đích |
|---|---|
| Runtime | Python 3.11.9; FastAPI, Uvicorn; React Vite TypeScript; PostgreSQL 18.6 local đã dùng |
| ORM | SQLAlchemy 2.x, psycopg 3, Alembic; READ COMMITTED; một Session/request |
| Database | `secureauth_app` ứng dụng, `secureauth_test` QA riêng; role local `secureauth_app` không SUPERUSER; không dùng dev/test lẫn nhau |
| Pool | Code TV6 khai báo pool_size=5, max_overflow=10 (tối đa 15/engine); develop hiện có hai khai báo Engine và hai định nghĩa check_database_connection. TV6 cần hợp nhất, review mục tiêu pool 2–10 cũ trước nghiệm thu |
| Password | Argon2id qua pwdlib; Register 15–128, Login 1–128; không trim/sửa password |
| Username/Email | Username 3–50 ASCII chữ/số/_ trim/lowercase; Email normalize, max 254; Login chỉ Username |
| Challenge/Session | 32 random bytes Base64URL 43 ký tự; SHA-256 digest; 120s / 8h tuyệt đối; nhiều Session/User |
| Cookie | Dev local HTTP `secureauth_session`; HTTPS `__Host-secureauth_session`; HttpOnly, SameSite=Lax, Path=/, không Domain; Secure production |
| TOTP | SHA1, 6 ASCII digits dạng str, period 30s, T0=0, window ±1 website; Core mặc định window=0; RFC vectors SHA1/256/512, 8 digits |
| Secret | secrets/Base32, Fernet đề xuất TV4; key ngoài DB, key management/rotation còn mở |
| Enrollment | TTL 300s là baseline TV4 chờ xác nhận; replay chung theo Credential |
| Rate limit | PASSWORD/OTP/ENROLLMENT độc lập; đề xuất password 5 lần sai/60s, block 60s, account/IP; ngưỡng IP và policy reset cần TV5 duyệt |
| Local HTTP | `http://localhost:5173` Vite proxy `/api` → `http://127.0.0.1:8000`; exact Origin; HTTPS production |
| Test | pytest, httpx; isolated QA schema/DB; Frontend runner theo package.json; test doubles không dùng trong app thật |
| Git | feature → PR develop → PR main; cập nhật develop vào feature giữ commit riêng, không force push |

## 7. Git, tích hợp và Architecture Freeze

```mermaid
flowchart TD
 A[TV6 DB foundation] --> C[TV2 Auth foundation]
 B[TV1 TOTP Core] --> D[TV4 2FA]
 A --> D
 A --> E[TV5 Defense foundation]
 C --> F[Auth + 2FA + Defense integration]
 D --> F
 E --> F
 F --> G[TV3 Frontend API]
 F --> H[TV5 Lab evidence]
 H --> G
 G --> I[TV6 + cả nhóm QA]
 I --> J[PR develop vào main]
```

Trình tự triển khai có thể song song, không chờ một TV hoàn tất toàn bộ mới bắt đầu TV khác. TV2 hoàn thiện nền tảng Sprint 04/05/06, sau đó TV1 core và TV5 defense/TV4 integration theo phụ thuộc; Auth Verify OTP phải tích hợp thật trước nghiệm thu. TV3 có thể làm UI độc lập theo contract nhưng không phát hành mock. Tích hợp PR từng phần; không merge import không tồn tại hoặc tắt phòng thủ để demo.

### 7.1. Đồng bộ nhánh trên Windows CMD

Tại worktree đúng nhánh, lưu/commit công việc trước khi merge, kiểm tra `git status --short`. Nếu switch thất bại, dừng. Không chuyển sang nhánh đang checkout ở worktree khác.

```bat
git worktree list
git branch --show-current
git status --short
git fetch origin
```

Ví dụ đang đúng nhánh TV2 và working tree sạch:

```bat
git merge --no-edit origin/feature/auth-backend && git merge --no-edit origin/develop
git rev-list --left-right --count HEAD...origin/develop
git status --short
```

Behind=0 chứng minh có lịch sử develop, không chứng minh nội dung không bị sửa/xóa hoặc tests đạt. Review diff và chạy test trước `git push -u origin feature/auth-backend`. PR base develop, compare feature. Không force push, không reset --hard tùy tiện. Conflict: đối chiếu hai phiên bản và owner, không chọn ours/theirs hàng loạt.

### 7.2. Quy tắc thay đổi cấu trúc (áp dụng sau duyệt V4)

1. Owner đề xuất đường dẫn, lý do, phạm vi, consumer, migration nếu có; ghi trạng thái đề xuất trong PR trước khi thay đổi.
2. Giữ nguyên cây V4 nếu không có nhu cầu. Không tạo mới module, file, test, folder tài liệu hoặc dependency ngoài danh mục chỉ vì tiện tạo ZIP.
3. Mỗi ZIP: danh sách file, owner, trạng thái ADD/MODIFY, nguồn baseline, test command, rủi ro ghi đè; chỉ chứa file cần thay đổi. Kiểm tra tên/path trước giải nén. Không đóng gói .env, .venv, secrets, dump, cache, node_modules.
4. Không đổi tên contract/module hoặc di chuyển file có test PASS nếu không có lợi ích rõ và test hồi quy. Các file Vite scaffold thực tế và docs legacy được kiểm kê trước khi thay đổi.
5. Trưởng nhóm + TV6 duyệt thay đổi shared; owner khác xác nhận interface ảnh hưởng; cập nhật PROJECT_STRUCTURE, API Contract, test và hướng dẫn đồng thời.
6. Chỉ coi V4 là baseline khóa sau PR review/merge. Mọi thay đổi sau đó qua PR, ghi revision nhỏ (V4.1...).

## 8. Chạy dự án và kiểm thử

### 8.1. Backend/DB (CMD từ backend)

Dùng venv đã có; chỉ cài dependency khi cần. TV6 kiểm tra requirements và lockfile tương thích. Tạo `.env` từ `.env.example`, điền mật khẩu local riêng, không gửi vào chat hoặc Git. `DB_NAME=secureauth_app`, `TEST_DB_NAME=secureauth_test`. Kiểm tra DB/role đúng trước mọi thao tác.

```bat
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m alembic heads
.venv\Scripts\python.exe -m alembic -x target=app current
.venv\Scripts\python.exe scripts\verify_baseline.py
```

SQL First: chỉ khởi tạo bằng `sql/schema/secureauth_schema_v3_app.sql` một lần trên DB ứng dụng mới, chưa có bảng, sau duyệt DB-01. Không chạy lại script trên DB đã tạo bảng; không dùng `Base.metadata.create_all()`. Nếu schema app đã tạo thủ công, baseline match PASS và DB-01 được duyệt, TV6 mới được stamp revision `0001_schema_v3` (current phải trống hoặc được review). Stamp không chạy DDL. **Không chạy `upgrade head` trên app đã có bảng nhưng chưa stamp.** Fresh migration test riêng cần môi trường test sạch được TV6 xác nhận, không làm trên `secureauth_app` hoặc test DB đang dùng có dữ liệu. Hướng dẫn chính xác ở `backend/sql/README.md`.

```bat
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Swagger `/docs`, health `/api/health` và `/api/health/db` là nền tảng, không chứng minh Auth hoàn chỉnh. Sprint 04 chưa có log test; POST Auth vẫn phải đáp ứng Origin/CSRF, không nới guard vì Swagger.

### 8.2. Kiểm thử theo owner

Từ `backend/`, dùng tiền tố `.venv\Scripts\python.exe -m pytest -q` với các file đã có nội dung:

| TV | Target |
|---|---|
| TV1 | `tests/test_hotp.py tests/test_totp.py tests/test_totp_verify.py` |
| TV2 cũ | `tests/test_password.py tests/test_auth_schemas.py` |
| TV2 Sprint 01–03 | `tests/integration/test_auth_repository.py tests/integration/test_auth_token_services.py tests/integration/test_auth_service.py` |
| TV2 Sprint 04 | `tests/integration/test_auth_http.py` (chỉ sau khi lưu file; chưa nghiệm thu) |
| TV4 | Các file test TV4 tại `tests/` mục 2, chạy khi đã triển khai |
| TV5 | `tests/security_lab/` (kiểm tra collect, không coi placeholder là PASS) |
| TV6 | `tests/integration/test_database.py tests/integration/test_concurrency.py` |
| QA chung | `tests/integration/` và toàn suite khi fixture/test DB an toàn; kiểm tra số tests collect |

Các test DB ghi dữ liệu chỉ được chạy trên `secureauth_test` tách biệt; fixture của TV6 dùng schema QA riêng và rollback; không nới guard. 272 test TV2 đã PASS theo log Sprint 03, 17 test TV6 được xác nhận PASS; không cộng thành kết quả một lần chạy chung vì chưa chạy cùng suite. Sprint 04 kỳ vọng 21 test mới nhưng chưa có bằng chứng collect/run. Các placeholder 0 byte hoặc `no tests collected` không đạt nghiệm thu.

### 8.3. Frontend

Từ `frontend/`, nếu package-lock đồng bộ dùng `npm.cmd ci`; chạy `npm.cmd run dev`, `npm.cmd run build`, test theo script thực tế trong package.json. Giữ cấu hình Vite proxy, TypeScript và FE lockfile đang dùng, không chạy lại create-vite. Không chứa key backend trong `.env` frontend.

### 8.4. Ignore và minh chứng

Giữ `.gitignore` hiện có, review bổ sung `__pycache__/`, `*.py[cod]`, `.venv/`, `.pytest_cache/`, `.coverage`, `htmlcov/`, `node_modules/`, `dist/`, `.vite/`, `.env`, `.env.*`, `!.env.example`, `.idea/`, `.vscode/`, `.DS_Store`, `Thumbs.db`, `*.log`, `logs/`, `*.sqlite*`, `*.dump`, `*.backup`, `secrets/`, `*.pem`, `*.key` khi cần. Không bỏ track lockfile, migration hoặc `.env.example`. Không commit secret, token, QR thật, log chưa lọc, dump dữ liệu cá nhân. Ignore không xóa bí mật đã tracked; nếu lộ phải thu hồi/đổi khóa theo nhóm.

## 9. Danh mục 28 tài liệu đích

Nguồn: V3 có 25 file; kế hoạch tài liệu 30/11 bổ sung 3 Markdown Auth. Tổng 19 Markdown + 8 PNG + 1 DBML. Danh mục này không tính README gốc, PROJECT_STRUCTURE hay SQL README. Owner phối hợp dưới đây là phân công điều phối đề xuất, giữ owner nghiệp vụ V3. Chưa xác nhận chất lượng từng file ở nhánh docs.

| STT | Đường dẫn dưới docs/ | Owner chính / review |
|---:|---|---|
| 1 | theory/totp_core.md | TV1 |
| 2 | theory/totp_security.md | TV5, TV1 |
| 3 | architecture/system_architecture.md | TV6 + cả nhóm |
| 4 | architecture/authentication_api.md | TV2 |
| 5 | architecture/authentication_requirements.md | TV2 |
| 6 | architecture/authentication_sequence.md | TV2, TV4/5/6 |
| 7 | architecture/authentication_design_review.md | TV2, TV4/5/6 |
| 8 | architecture/frontend.md | TV3 |
| 9 | architecture/two_factor_api.md | TV4, TV2 |
| 10 | architecture/security_api.md | TV5, TV2/4 |
| 11 | architecture/integration.md | TV6 + cả nhóm |
| 12 | database/erd.png | TV6 |
| 13 | database/erd.dbml | TV6 |
| 14 | database/data_dictionary.md | TV6 |
| 15 | experiments/security_lab_report.md | TV5 |
| 16 | diagrams/use_case.png | trưởng nhóm + cả nhóm |
| 17 | diagrams/system_architecture.png | TV6 + cả nhóm |
| 18 | diagrams/authentication_flow.png | TV2 |
| 19 | diagrams/two_factor_setup_flow.png | TV4 |
| 20 | diagrams/totp_algorithm_flow.png | TV1 |
| 21 | diagrams/rate_limiting_flow.png | TV5 |
| 22 | diagrams/git_workflow.png | trưởng nhóm + TV6 |
| 23 | guides/installation.md | TV6, TV3 |
| 24 | guides/git_workflow.md | trưởng nhóm + TV6 |
| 25 | guides/technical_decisions.md | trưởng nhóm + cả nhóm |
| 26 | guides/api_contract.md | TV2/4/5, TV3/6 review |
| 27 | guides/testing_guide.md | TV6 + cả nhóm |
| 28 | guides/demo_guide.md | trưởng nhóm + cả nhóm |

Nhánh `docs/full-documentation-v1` được thấy có danh mục 28 đường dẫn, nhưng đang behind 7 commit tại thời điểm kiểm tra. Data Dictionary trên develop là V3 đã đối chiếu baseline; bản trên nhánh docs là D14 draft dựa SQL V2 và REV-01–04. DBML trên nhánh docs và TV5 có cùng blob, vẫn ghi target draft từ V2. Không merge mù hoặc lấy DDL/dictionary cũ đè lên V3. TV6 đối chiếu `data_dictionary.md`, DBML và ảnh ERD với DDL thật; TV2/4/5 đối chiếu API trước PR. Không khẳng định ảnh PNG hợp lệ chỉ vì Git liệt kê file.

## 10. Trạng thái thực tế và điều kiện nghiệm thu

### 10.1. Snapshot GitHub (01/12/2026)

Base develop `ce34c3af480031ba3a0895c07f423b111bd019ad`.

| Nhánh | Ahead | Behind | Nhận xét tại thời điểm kiểm tra |
|---|---:|---:|---|
| feature/totp-core | 2 | 0 | Core, test/vector và evidence có file; chưa chạy lại test |
| feature/auth-backend | 5 | 0 | Remote có security/schemas và test cũ; nhiều file Auth còn rỗng; Sprint 01–03 ở local |
| feature/frontend | 4 | 0 | Nhiều scaffold TSX/CSS còn rỗng; chưa kiểm tra build |
| feature/2fa-integration | 2 | 0 | Skeleton QR/2FA, chưa nghiệm thu code |
| feature/security-lab | 4 | 0 | Skeleton defense/test/lab, có tài liệu; ERD DBML có nội dung tại nhánh này, chưa review |
| feature/database-setup | 0 | 0 | Nền Database đã merge develop |
| docs/full-documentation-v1 | 1 | 7 | Tài liệu cần cập nhật/review trước merge |

### 10.2. Bằng chứng và blockers theo TV

| TV | Đã có bằng chứng | Chưa đạt/việc tiếp theo |
|---|---|---|
| TV1 | Remote có hotp.py, totp.py, 3 test file, vectors/evidence | Review thuật toán, 10 RFC4226 + 18 RFC6238 vectors đầy đủ, boundary/window/step 0/ambiguity; không đánh PASS từ tên evidence |
| TV2 | Local log 227 + 11 + 15 + 19 = 272 PASS; file test Sprint 01–03 xuất hiện untracked; remote đã đồng bộ develop | Lưu/kiểm tra Sprint 04, 21 tests kỳ vọng; commit code riêng sau review; nối adapter TV5 thật, Verify OTP TV1/4, security/full flow, không cấp token nếu thiếu defense |
| TV3 | Remote có scaffold TypeScript | Hoàn thiện UI, API types, session state, build/test; review App.tsx thay đổi trên TV2 trước PR |
| TV4 | Remote có module skeleton | Secret/QR/encryption, reauth, lifecycle, match/replay nguyên tử; xác nhận API/contract |
| TV5 | Remote có skeleton defense/lab và test | Limiter/logger thật, chính sách IP/account, scopes, đo thực nghiệm, đường dẫn data chuẩn, test concurrency |
| TV6 | 7 bảng/55 cột, 7 Models; 12 integration + 5 concurrency PASS do người triển khai xác nhận; baseline PASS theo log; đã merge | DB-01/REV-02/03 owner review; erd.dbml/template vẫn rỗng trên develop; connection.py khai báo Engine hai lần; fresh migration, stamp, pool policy, full flow và clean clone/run |

### 10.3. Gate trước release

- [ ] V4 PR được trưởng nhóm/owner review; đối chiếu cây thật và trạng thái file; không tạo placeholder hàng loạt.
- [ ] DB-01/REV-02/03 được xác nhận; DBML/ERD/template, fresh migration và stamp đúng điều kiện.
- [ ] TV2/4/5 contract adapter + error/cookie/CSRF được TV3 xác nhận; TV1 core đạt RFC tests.
- [ ] Auth Verify OTP hoạt động với replay/lock/counter/log thật; token không phát trước commit; không dùng test double runtime.
- [ ] Backend suite collect/run đầy đủ trên test DB; Frontend build/test, clean clone/run.
- [ ] Demo Register → Login → Setup QR → Enable → Login lại → Verify OTP → Dashboard → Logout; các nhánh lỗi và authorization.
- [ ] Minh chứng thí nghiệm thật, dữ liệu đã lọc; không nhầm simulation với measured.
- [ ] PR develop → main sau nghiệm thu; tag/commit bản demo xác định được.

## 11. Nhật ký thay đổi V3 → V4 và nguồn đối chiếu

| ID | Thay đổi | Owner | Trạng thái |
|---|---|---|---|
| ARC-01 | Giữ module và tên file nghiệp vụ V3 | cả nhóm | Phương án B đã chọn |
| ARC-02 | Thêm SQL First, verify script, revision, lockfile | TV6 | Code đã merge; cập nhật kiến trúc chờ PR |
| ARC-03 | Thêm 5 Auth test path; phân rõ TV2 vs TV6 | TV2/6 | 4 file đã dùng (schemas + Sprint 01–03); Sprint 04 chờ local |
| ARC-04 | Giữ test TV5 dưới tests/security_lab | TV5 | Remote có skeleton; chờ owner duyệt V4 |
| ARC-05 | Chuẩn hóa data/experiments, không tự di chuyển | TV5 | Chờ kiểm kê/PR |
| ARC-06 | 28 docs, 3 Auth docs bổ sung | TV2/6 + nhóm | Nhánh docs cần reconcile |
| ARC-07 | Sửa mô tả Login, cookie, errors, 2FA, scope, DB/Migration | TV2/4/5/6 | Auth đã chốt TV2; phần liên module pending |
| ARC-08 | Freeze & manifest ZIP, quản lý thay đổi qua PR | trưởng nhóm + TV6 | Chờ duyệt |

Nguồn đối chiếu:

- `PROJECT_STRUCTURE.md` V3 trên develop (blob `6f0a0e7cad949288ddcaa8679e540f34fcdd9605`), 28/11/2026: https://github.com/baonguyenmh2021-cpu/secureauth-totp/blob/develop/PROJECT_STRUCTURE.md
- GitHub compare develop với 6 feature branches và `docs/full-documentation-v1`, kiểm tra ngày 01/12/2026. Snapshot có thể thay đổi.
- `backend/sql/README.md`, `backend/alembic/env.py`, Schema V3, models và các log DB QA/Alembic được người triển khai cung cấp.
- `authentication_requirements.md` (DEC-AUTH-01–54), `KE_HOACH_28_TAI_LIEU.md` (tóm tắt DEC-AUTH-01–100), `system_architecture.md`, `api_contract.md` nhánh security-lab (DRAFT, Auth TV2 confirmed; TV4/5 pending).
- Log local TV2: danh sách `git ls-files`, untracked test files, kết quả 272 tests. Chưa có `git status --short` đầy đủ hoặc nội dung mọi file local, chưa có kết quả Sprint 04; không tuyên bố code local đã lên GitHub.

**Quản lý V4:** Trưởng nhóm và TV6 duyệt, cập nhật tài liệu chung; mỗi TV chịu trách nhiệm thay đổi trong phạm vi của mình. Bản này không thay thế API Contract, Data Dictionary hoặc quyết định chính thức của owner.
