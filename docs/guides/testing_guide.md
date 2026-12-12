# Testing & Evidence Guide

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D26 |
| Owner | TV6 – QA coordination; mỗi TV sở hữu module test |
| Reviewer | TV1–TV5 |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – test plan tổng hợp; không có kết quả test mới được tạo** |

## 1. Nguyên tắc

Rubric PDF ĐT16 yêu cầu báo cáo có ít nhất **10 test cases**, bao gồm trường hợp chuẩn so với vector/chuẩn, trường hợp biên/lỗi và ít nhất một kịch bản tấn công có kết quả trước/sau phòng thủ. D26 tổng hợp các test plan của từng owner để nhóm chọn và trace tối thiểu 10 case vào báo cáo; không coi các test plan dài là đã chạy.

1. Test plan, expected result, mock và actual result là các loại thông tin khác nhau.
2. Chỉ ghi PASS/FAIL sau khi test chạy trên commit và môi trường xác định.
3. Ghi `NOT RUN`, `BLOCKED` hoặc `PLANNED` khi chưa thực hiện.
4. Unit test TOTP có thể chạy không cần PostgreSQL; concurrency/locking cần PostgreSQL thật.
5. Không dùng SQLite để giả lập PostgreSQL row locks, INET, CHECK hoặc migration behavior.
6. Evidence chỉ dùng fixture synthetic; không dùng tài khoản/Secret/OTP thật.
7. Không cộng test plan từ nhiều tài liệu thành tổng test unique vì có thể overlap.

## 2. Test ownership

| TV | Scope | Active test files trên nhánh `develop` |
|---|---|---|
| TV1 | HOTP/TOTP | `test_hotp.py`, `test_totp.py`, `test_totp_verify.py` |
| TV2 | Password/Auth | `test_password.py`, `test_auth_schemas.py`, `integration/test_auth_repository.py`, `integration/test_auth_token_services.py`, `integration/test_auth_service.py`, `integration/test_auth_http.py` |
| TV3 | Frontend | Vitest + Testing Library tại `frontend/src/tests/*.test.tsx` (`App`, `AuthContext`, `LoginPage`, `RegisterPage`, `VerifyOTPPage`, `TwoFactorSetupPage`, `LoginHistoryPage`, `SecurityLabPage`, `ProtectedRoute`, `useCountdown`) |
| TV4 | Secret/QR/2FA/Replay | `test_secret_manager.py`, `test_secret_encryption.py`, `test_otpauth_uri.py`, `test_qr_generator.py`, `test_two_factor_setup.py`, `test_two_factor_verify.py`, `test_otp_replay.py`, `test_activation_readiness.py` |
| TV5 | Security/Rate/Drift/Logging | `security_lab/test_rate_limiter.py`, `security_lab/test_security_logging.py`, `security_lab/test_security_read_api.py`, `security_lab/test_auth_security.py`, `security_lab/test_otp_login_integration.py`, `security_lab/test_group_e_experiments.py`, `security_lab/test_group_e_v2.py`, `security_lab/test_activation_lifecycle.py`, `security_lab/test_lab_environment.py` |
| TV6 | DB/Integration/QA | `integration/test_database.py`, `integration/test_concurrency.py`, `integration/test_auth_flow.py`, `integration/test_two_factor_flow.py`, `integration/test_activation_startup.py` (kèm `scripts/verify_baseline.py` và `alembic heads`) |

> **Phân biệt placeholder V3 cũ và test thực tế:** Các file tên khung V3 ban đầu như `test_auth_register.py`, `test_auth_login.py`, `test_auth_session.py`, `test_clock_drift.py`, `test_replay_security.py`, `integration/conftest.py`, `test_migration.py`, `test_security_flow.py`, `test_full_workflow.py` là placeholder `0 byte` (chưa từng chứa code test) nên đã được dọn bỏ; các test nghiệp vụ thực sự đã được triển khai tập trung trong những file `integration/` và `security_lab/` liệt kê ở bảng trên (`test_auth_schemas.py`, `test_auth_*.py`, `test_group_e_*.py`, `test_auth_security.py`, `test_auth_flow.py`, `test_two_factor_flow.py`, `test_database.py`, `test_concurrency.py`). `test_auth_challenge.py` là tên dự kiến V3 không tách file riêng vì `challenge_service` được test trong `test_auth_token_services.py`, `test_auth_service.py` và `test_auth_flow.py`.

## 3. Test layers

| Layer | Purpose | Database |
|---|---|---|
| Unit | Core algorithm, validators, password/token helpers, URI builder | Không cần DB nếu pure |
| Service/API | Auth, 2FA, limiter, logger, errors | Test DB/controlled dependency |
| Frontend component | Form, state, routing, error mapping | Mock chỉ trong unit/component test |
| DB constraints/migration | PK/FK/UNIQUE/CHECK/index/trigger/migration | PostgreSQL test riêng |
| Concurrency | Rate limit, Challenge consume, Replay step, rollback | PostgreSQL; connection/Session độc lập |
| End-to-end | Register → Setup → Enable → Login OTP → Me → Logout | Full local integration; test accounts |
| Security Lab | Guessing, drift, replay, before/after defense | Isolated harness + synthetic data |

## 4. RFC vector tests – TV1

- RFC 4226 Appendix D: 10 HOTP vectors, public test key `12345678901234567890`, 6 digits.
- RFC 6238 Appendix B: 18 TOTP vectors; SHA-1/SHA-256/SHA-512 dùng test keys tương ứng và 8 digits theo RFC.
- Website profile SHA-1/6/30/T0=0/window ±1 không được nhầm với RFC vectors 8 digits.
- Kiểm tra timestamp lớn `20000000000` để phát hiện giới hạn 32-bit.
- Kiểm tra leading zero, counter/time-step 0, invalid input, negative counter, overflow 64-bit, period/digits/algorithm invalid.

Đây là expected public test vectors, không phải kết quả test vừa chạy trong package này.

## 5. Authentication test plan – TV2

TV2 Design ghi 24 `TC-SCH` (schema/validation) và 16 `TC-TX` (transaction/concurrency). Các test này có thể overlap Excel, không cộng thành tổng test duy nhất.

### 5.1 Schema/validation cases
- Username normalization, ASCII, min/max, extra field, null/missing.
- Email normalize/format/max 254.
- Register Password 15–128; Login Password 1–128; Unicode/whitespace giữ nguyên.
- Role extra field bị từ chối.
- OTP String 6 ASCII digits; leading zero hợp lệ; number/whitespace/letter invalid.
- Challenge Base64URL 43 chars.
- CSRF wrong + body wrong phải 403; guard đúng + media type sai phải 415; schema sai phải 422.
- Validation error không phản chiếu secret/input/raw exception.

### 5.2 Transaction/concurrency – 16 scenarios trong Bài 03

| ID | Scenario | Expected |
|---|---|---|
| TC-TX-01 | Hai Register cùng Username | Tối đa một User |
| TC-TX-02 | Hai Register cùng Email | Tối đa một User |
| TC-TX-03 | Hai Login tạo Challenge | Một open Challenge/User |
| TC-TX-04 | Hai Verify cùng Challenge | Tối đa một TOTP Session |
| TC-TX-05 | Replay cùng OTP step | Từ chối lần sau |
| TC-TX-06 | Challenge hết hạn khi chờ lock | Không cấp Session |
| TC-TX-07 | Concurrent limiter | Không lost update |
| TC-TX-08 | Tạo rate row đồng thời | Không duplicate key race |
| TC-TX-09 | Session INSERT lỗi | Rollback step/consume success mutation |
| TC-TX-10 | Mandatory log write lỗi | Không xác nhận success |
| TC-TX-11 | Password/OTP sai | Counter/log commit theo contract |
| TC-TX-12 | Login đồng thời Enable | Không bypass TOTP |
| TC-TX-13 | Verify đồng thời Disable | Không cấp Session theo state cũ |
| TC-TX-14 | Hai Logout | Idempotent |
| TC-TX-15 | Deadlock/timeout | Không cấp Cookie |
| TC-TX-16 | Commit bất định | Không auto retry/cookie |

Bổ sung coverage late expiry sau lock và rollback partial success mutations theo DR-08/DEC-AUTH-99; không tự tăng số test trong Excel.

## 6. Database test plan – TV6

TV6 Database Workflow có DBT-01…DBT-25:
- DBT-01/02 migration upgrade/downgrade trên DB test trống.
- DBT-03/04 user unique/normalization/role/password hash constraints.
- DBT-05/06 credential FK, unique và lifecycle CHECK.
- DBT-07 TOTP params/step; step 0 hợp lệ.
- DBT-08 challenge digest/expiry/terminal constraints.
- DBT-09 session digest/evidence/expiry.
- DBT-10 attempt request/type/outcome/reason.
- DBT-11 rate state composite PK/count/window/block.
- DBT-12 delete user and retention behavior.
- DBT-13 updated_at trigger/application behavior.
- DBT-14 transaction rollback.
- DBT-15 catalog/index/trigger vs DDL/revision.
- DBT-16…18 concurrency challenge/replay/rate/session failure.
- DBT-19…23 Auth/2FA/Security/Frontend full flows.
- DBT-24 guard chống fixture trỏ nhầm DB dev.
- DBT-25 clean clone/setup/migrate/health.

DBT plan cần cập nhật sau khi TV6 tích hợp DB-REV-01–04; schema V2 chưa phản ánh revisions.

## 7. Security Lab test plan – TV5

| ID | Scenario | Expected |
|---|---|---|
| TC5-01 | OTP sai nhiều lần | Tạm chặn theo policy đã duyệt |
| TC5-02 | Trong/sau block | 429 Retry-After; hết hạn có thể thử lại |
| TC5-03 | Requests đồng thời | Không vượt ngưỡng |
| TC5-04 | Challenge mới/IP khác | Không reset account state |
| TC5-05 | Backend restart | DB state còn hiệu lực |
| TC5-06 | Clock drift 0, ±15, ±30, ±60 | Match theo step/window |
| TC5-07 | Boundary 30s | Test nhiều vị trí chu kỳ |
| TC5-08 | Replay tuần tự/đồng thời | Chỉ một consume |
| TC5-09 | Challenge expired/consumed | Từ chối |
| TC5-10 | Pending gọi protected API | Từ chối |
| TC5-11 | Đọc history user khác | Từ chối |
| TC5-12 | Log content | Không secret/OTP/password/token |
| TC5-13 | Lab isolation | Không ảnh hưởng app chính |
| TC5-14 | CSV/JSON schema | Hợp lệ, provenance rõ |
| TC5-15 | Repeat run | Config/commit/run ID/result thật |

## 8. Lệnh chạy – chỉ khi file/environment sẵn sàng

Backend từ `backend/` (chú ý trên Windows nếu shell chạy trong sandbox chặn loopback localhost/5432, các test PostgreSQL/HTTP cần chạy trong shell có kết nối PostgreSQL local `secureauth_test`):
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_hotp.py tests/test_totp.py tests/test_totp_verify.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_password.py tests/test_auth_schemas.py tests/test_secret_manager.py tests/test_secret_encryption.py tests/test_otpauth_uri.py tests/test_qr_generator.py tests/test_two_factor_setup.py tests/test_two_factor_verify.py tests/test_otp_replay.py tests/test_activation_readiness.py -v
.\.venv\Scripts\python.exe -m pytest tests/security_lab/ -v
.\.venv\Scripts\python.exe -m pytest tests/integration/ -v
```

Frontend từ `frontend/`:
```powershell
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

Chỉ chạy script tồn tại trong `package.json`. Không chạy nếu test file chưa tạo hoặc fixture trỏ sai DB.

## 9. Evidence record template

| Field | Value |
|---|---|
| Test ID | |
| Owner | |
| Commit SHA | |
| Date/time UTC | |
| OS/runtime/dependency versions | |
| Database target (nếu có) | |
| Command / steps | |
| Expected | |
| Actual | |
| Status | PLANNED / NOT RUN / BLOCKED / PASS / FAIL |
| Evidence path (filtered) | |
| Finding / issue | |

Không ghi password/OTP/Secret/raw token. Nếu test fail, giữ log đã lọc và mô tả điều kiện tái lập.

## 10. Gate nghiệm thu
- Unit test module owner đạt.
- DB constraints/migration được TV6 xác nhận trên PostgreSQL test.
- Concurrency dùng nhiều connection/Session độc lập.
- Frontend build/test có log thật.
- Integration flow register→2FA→OTP→me→logout đạt.
- Security Lab có provenance; simulation được gắn nhãn.
- Review findings được đóng/retest; không còn Blocker/Major liên quan.

## 11. Nguồn
- `PROJECT_STRUCTURE.md` V3, mục 8–9.
- Excel V2: `Test_Cases`, `Theo_doi_nhiem_vu`, `Quan_ly_tich_hop`.
- Word bàn giao TV1–TV6 V3.
- TV2 Bài 03: 24 TC-SCH, 16 TC-TX.
- TV6 Database Workflow: DBT-01…25.
