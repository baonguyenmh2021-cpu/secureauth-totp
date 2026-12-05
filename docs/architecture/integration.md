> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# Module Integration & Handover Contract

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D11 |
| Owner | TV6 – Trúc, phối hợp cả nhóm |
| Reviewer | TV1–TV5 |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – tổng hợp hợp đồng liên module; chờ owner xác nhận** |
| Phụ thuộc | D01–D10, D13–D14, D24–D26, PROJECT_STRUCTURE V3, Excel V2 |

## 1. Mục tiêu và trạng thái thông tin

D11 điều phối giao nhận giữa sáu module, tránh việc mỗi thành viên tự định nghĩa interface khác nhau nhưng không thay owner quyết định nghiệp vụ.

- **TV2 confirmed:** quyết định/contract TV2 đã chốt đến DEC-AUTH-100.
- **Source baseline:** nội dung trong bàn giao TV1/3/4/5/6 V3; có thể còn là đề xuất.
- **Pending owner confirmation:** interface/policy liên module chưa có bằng chứng owner nhận.
- **Implemented/Tested:** chỉ ghi sau khi có commit, PR và log test thực tế. Package này không tuyên bố trạng thái đó.

## 2. Ownership Matrix

| TV | Thành viên | Module / target path | Đầu ra | Không làm thay |
|---|---|---|---|---|
| TV1 | Trần Quốc Trường | `backend/app/modules/totp/` | HOTP/TOTP, RFC 4226/6238 vectors, matched step | QR, Credential DB, Replay policy, Auth API |
| TV2 | Trần Thị Bảo Nguyên | `backend/app/modules/auth/`, `core/security.py`, `core/dependencies.py` | 5 Auth APIs, Password, Challenge, Session, Me, Logout, Authorization | Không viết lại Core/QR/DB models |
| TV3 | Giao Giao | `frontend/` | Register/Login/OTP/QR UI, Dashboard, API integration, FE tests | Không verify OTP, truy cập DB hoặc quyết định quyền |
| TV4 | Thanh Việt | `backend/app/modules/qrcode/`, `two_factor/` | Secret, encryption, QR, setup/enable/status/cancel/disable, verify/replay | Không sở hữu `/api/auth/verify-otp`, không cấp Login Session |
| TV5 | Đăng Nhật Thanh | `backend/app/modules/security_lab/` | Rate Limiting, logging, threat model, lab, metrics, results | Không tắt phòng thủ app chính, không nhắm hệ thống ngoài |
| TV6 | Trúc | `backend/app/database/`, `alembic/`, `tests/integration/` | 7 models, migration, DB fixtures, integration/QA, ERD/dictionary | Không tự sửa nghiệp vụ module khác |

## 3. Interface Handover Register

| ID | Provider → Consumer | Contract / output | Status |
|---|---|---|---|
| IF-AUTH-01 | TV1 → TV4/TV5 | HOTP/TOTP Core, typed match result, timestamp/window | Pending TV1/TV4 sign-off |
| IF-AUTH-02 | TV4 → TV2 | Verify & Replay nhận Credential đã khóa; không commit/cấp Session | Target DEC-AUTH-74; TV4 xác nhận |
| IF-AUTH-03 | TV5 → TV2/TV4 | Atomic Rate Limit admission/outcome | Pending reconcile interface |
| IF-AUTH-04 | TV5 → TV2/TV4 | Attempt + Security Event logging, no duplicate/no commit | Pending event taxonomy |
| IF-AUTH-05 | TV6 → TV2/TV4/TV5 | Models, DB Session, migrations, constraints | Pending DB-REV-01–04 |
| IF-AUTH-06 | TV2 → TV4 | Password hash/verify/dummy verify, re-auth | TV2 design; TV4 confirm consumption |
| IF-AUTH-07 | TV2 → TV4/TV5 | Session, Challenge, Authorization, Request context | TV2 design; consumer review |
| IF-AUTH-08 | TV2 → TV3 | 5 Auth APIs, schemas, Cookie, CSRF, errors | TV2 baseline; TV3 review |
| IF-AUTH-09 | TV2/TV4/TV5 → TV6 | Integration tests, fixtures, PostgreSQL concurrency | Planned; not executed |

## 4. API ownership

| Module | Routes | Owner | Notes |
|---|---|---|---|
| Authentication | `POST /api/auth/register` | TV2 | 201, no auto-login |
| Authentication | `POST /api/auth/login` | TV2 | PASSWORD authenticated hoặc OTP_REQUIRED |
| Authentication | `POST /api/auth/verify-otp` | TV2; calls TV4/TV1/TV5 | TV2 owns Challenge/Session; TV4 Verify/Replay |
| Authentication | `GET /api/auth/me` | TV2 | Session evidence; role/auth_level trong response |
| Authentication | `POST /api/auth/logout` | TV2 | Idempotent 204; revoke current session |
| Two-Factor | `/api/2fa/setup` | TV4 | Draft route; Password re-auth |
| Two-Factor | `/api/2fa/enable` | TV4 | Password + Enrollment OTP |
| Two-Factor | `/api/2fa/status` | TV4 | Không trả Secret/QR |
| Two-Factor | `/api/2fa/cancel-setup` | TV4 | Hủy pending của current user |
| Two-Factor | `/api/2fa/disable` | TV4 | Password + fresh OTP + TOTP session theo HANDOFF; P0/extension cần xác nhận |
| Security | `/api/security/history` | TV5 | Current user only |
| Security | `/api/security/statistics` | TV5 | Current user, UTC period |
| Security | `/api/lab/results/{scenario}` | TV5 | Fixed read-only scenarios; no run endpoint |

Chỉ 5 Auth APIs là contract TV2 đã chốt. TV4/TV5 routes là target từ bàn giao V3, chưa phải endpoint nghiệm thu.

## 5. Database integration gates

Target 7 tables: `users`, `totp_credentials`, `auth_challenges`, `sessions`, `login_attempts`, `security_logs`, `rate_limit_states`.

| Revision | Nội dung | Owner / gate |
|---|---|---|
| DB-REV-01 | Partial UNIQUE một Challenge mở/User; expired nhưng chưa terminal vẫn được tính open | TV6; TV2 revoke open cũ trước insert; concurrent Login test |
| DB-REV-02 | `sessions.auth_challenge_id` nullable + unique + composite FK cùng user; không `SET NULL`; bỏ `auth_level` lưu trực tiếp | TV6 + TV2; migration strategy legacy sessions cần duyệt |
| DB-REV-03 | Scope `ENROLLMENT` trong rate limiter | TV6 + TV5/TV4 |
| DB-REV-04 | `UNIQUE(request_id, attempt_type)` thay UNIQUE request_id riêng | TV6 + TV2/TV5 |

DDL V2 là proposal cũ, chưa có DB-REV-01–04. Không chạy trực tiếp trên DB hiện có; không sửa revision đã áp dụng chung. D13/D14 mô tả target sau revisions, không chứng minh migration đã chạy.

## 6. Transaction boundary và lock order

Isolation target: PostgreSQL READ COMMITTED, SQLAlchemy một Session/request, Autobegin; `get_db` cleanup. Application Service sở hữu commit/rollback. Repository và child services chỉ query/update/flush; không tự commit.

```text
1. Rate Limit keys (sorted by scope, scope_key)
2. User
3. TOTP Credential
4. Auth Challenge
5. Auth Session
```

Pre-read chỉ xác định candidate/key. Sau lock phải refresh/re-read và recheck. Không lấy key mới ngược thứ tự. User là anchor khi Credential chưa tồn tại. Giờ UTC lấy mới sau lock; TTL recheck trước consume.

### 6.1 Transaction ownership

| Use case | Outer transaction owner | Supporting modules |
|---|---|---|
| Register/Login/Verify OTP/Me/Logout | TV2 | TV4 Verify/Replay trong Verify OTP; TV5 limiter/log; TV6 DB |
| Setup/Enable/Cancel/Disable 2FA | TV4 theo HANDOFF; chi tiết service boundary cần chốt với TV6/TV2 | TV1 Core; TV5 limiter/log; TV6 DB; TV2 revoke session/challenge |
| History/Statistics/Lab read | TV5 service theo request DB session | TV6 model/session; TV2 auth context |

Late expiry SAVEPOINT hay staging mutation chưa chốt (DR-08); không tự chọn implementation trong D11.

## 7. End-to-end handover sequence

### 7.1 Register → Password Login
1. TV3 gửi Register.
2. TV2 validate strict schema, CSRF guard, hash Password và ghi User + required event trong transaction.
3. TV6 cung cấp User model/unique constraints.
4. Register thành công không auto-login.
5. Login Password đúng: Credential không có/DISABLED/PENDING → PASSWORD Session; ENABLED → OTP Challenge và OTP_REQUIRED, không cấp full Session.

### 7.2 Setup → Enable → TOTP Login
1. TV3 gọi Setup; TV4 re-auth Password, sinh/encrypt Secret, tạo PENDING và QR no-store.
2. TV3 hiển thị QR; user scan Authenticator.
3. TV3 gửi Password + OTP Enrollment; TV4 gọi TV1, kiểm unique match/replay và chuyển ENABLED.
4. TV4 phối hợp TV2 revoke mọi Session/open Challenge theo DEC-AUTH-40; transaction cần nguyên tử.
5. User Login lại; TV2 trả OTP_REQUIRED.
6. Verify OTP: TV2 limiter + lock order; TV4 decrypt/verify/replay; TV2 consume Challenge + tạo Session + logs; cookie chỉ sau commit.

### 7.3 Security/Lab
1. TV5 tạo run trong lab cô lập với synthetic data.
2. Ghi config, run_id, commit, UTC time, iterations.
3. TV5 tính metrics, xuất CSV/JSON đã lọc.
4. TV3 chỉ đọc endpoint fixed scenario và phân biệt `simulation`/`measured`.
5. Nếu chưa có kết quả, UI hiển thị “Chưa có dữ liệu”; không tự điền số minh họa.

## 8. Integration test plan – chưa chạy

| ID | Kịch bản | Phối hợp | Expected |
|---|---|---|---|
| INT-01 | Register → Login → Me → Logout | TV2/3/6 | Cookie sau commit; Logout revoke current |
| INT-02 | Setup → Enable → re-login → Verify OTP | TV1/2/3/4/6 | 2FA không bypass |
| INT-03 | OTP sai và limiter | TV2/4/5/6 | Counter/log commit theo contract |
| INT-04 | Replay tuần tự | TV1/4/5/6 | Step đã dùng bị từ chối |
| INT-05 | Hai request cùng Challenge | TV2/4/6 | Tối đa một TOTP Session |
| INT-06 | Session INSERT lỗi sau Verify | TV2/4/6 | Rollback success mutations; không Cookie |
| INT-07 | Enable/Disable khi Session tồn tại | TV2/4/6 | Revoke-all trong cùng transaction |
| INT-08 | Concurrent limiter keys | TV2/4/5/6 | Không lost update/overshoot |
| INT-09 | CSRF/Role/Ownership | TV2/3/5 | Deny by default |
| INT-10 | FE API contract | TV2/3/4/5 | Mapping state/error chính xác |
| INT-11 | Late Challenge expiry | TV2/4/6 | Không commit step/session/consume khi hết hạn |
| INT-12 | DB outage/ambiguous commit | TV2/4/6 | Fail closed; không tự retry/cấp cookie |

Đây là test plan, chưa chạy trong package này.

## 9. Handover checklist
- [ ] TV1 bàn giao Core interface, RFC vectors và log test thật.
- [ ] TV2 bàn giao 5 Auth APIs, schemas/errors/cookie/CSRF và tests.
- [ ] TV3 bàn giao UI/API integration, build và frontend tests.
- [ ] TV4 bàn giao Secret/QR/2FA/replay API và evidence đã che Secret.
- [ ] TV5 bàn giao policy, limiter/logger, lab isolation và measured results có provenance.
- [ ] TV6 bàn giao DB revisions, models/migrations, PostgreSQL test và integration report.
- [ ] Contract changes được review; không merge API/schema chưa có consumer sign-off.

## 10. Nguồn
- HANDOFF_SecureAuth_Tai_lieu_chung.md, mục 2–8.
- PROJECT_STRUCTURE.md V3, mục 1–9.
- Word bàn giao TV1–TV6 V3.
- TV2 Bài 03 Authentication Design, IF-AUTH-01–09, DEC-AUTH-73–100.
- TV6 Database V2 review/workflow và Excel V2.


## 11. Diagram index

| ID | File | Nội dung |
|---|---|---|
| D15 | `../diagrams/use_case.png` | Use cases của Visitor và Authenticated User; Disable còn pending |
| D16 | `../diagrams/system_architecture.png` | Client, FastAPI modules, DB và isolated lab |
| D17 | `../diagrams/authentication_flow.png` | Register/Login/OTP/Session flow |
| D18 | `../diagrams/two_factor_setup_flow.png` | Enrollment QR và Enable lifecycle |
| D19 | `../diagrams/totp_algorithm_flow.png` | HOTP/TOTP Core flow |
| D20 | `../diagrams/rate_limiting_flow.png` | Rate Limit admission/outcome |
| D21 | `../diagrams/git_workflow.png` | Branch/PR/review/release workflow |

![D15 – Use Case Overview](../diagrams/use_case.png)

Các sơ đồ là bản vẽ thiết kế, không phải evidence đã chạy hệ thống.
