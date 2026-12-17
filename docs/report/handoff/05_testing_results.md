# 05. Kết quả Kiểm thử & Thực nghiệm Khoa học

> Mọi số liệu bên dưới trích xuất từ lần chạy clean-tree trên nhánh `develop` tại Source Commit `4377f57a04821d817eb896f7d78ba11bf0e62a9a` (`dirty=false`, `run_id = 1e7e86e9d6f2449d93e749b750123706`, `measured_at = 2026-12-12T06:29:41.670135Z`) và nguồn chi tiết [research_evidence.md](../research_evidence.md).

## 1. Tổng hợp Hồi quy Toàn hệ thống (`Final Regression`)

| Hạng mục | Lệnh chạy | Collected | PASS | FAIL | SKIPPED | DESELECTED | Warning | Thời gian |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **Backend unified suite** | `pytest tests --tb=short -ra` (`secureauth_test`) | 1210 | **1210** | 0 | 0 | 0 | 1 | `404.66s (0:06:44)` |
| **Frontend Vitest suite** | `npx.cmd vitest run` | 29 | **29** | 0 | 0 | 0 | 0 | `22.75s` |
| **Frontend Static Checks** | `tsc --noEmit`, `oxlint` (`55` files), `vite build` (`2873` modules) | — | PASS | 0 | — | — | 0 | `build 4.58s`, `oxlint 74ms` |
| **Catalog & Env Preflight** | `pip check`, `alembic heads`, `verify_baseline.py`, empty DDL schema | — | PASS | 0 | — | — | 0 | Schema 7 bảng / 55 cột khớp 100% |
| **Browser E2E (Isolated Chrome)** | CDP trên profile riêng + schema tạm `qa_tv5_*` | 9 luồng | **9** | 0 | 0 | 0 | 0 | `44s`, 12 screenshots, `0` JS/HTTP errors |

*(1 warning duy nhất trong pytest là `StarletteDeprecationWarning` từ `fastapi/testclient.py:1` nhắc dùng `httpx2`.)*

## 2. Kết quả Đối chứng RFC Test Vectors (TV1)

- **RFC 4226 (HOTP, SHA-1, 6 digits, counter `0..9`):** **10/10 PASS** ([rfc4226_vectors.json](../../../data/test_vectors/rfc4226_vectors.json)).
- **RFC 6238 (TOTP, `period=30s`, `T0=0`, 8 digits, SHA1/SHA256/SHA512):** **18/18 PASS** ([rfc6238_vectors.json](../../../data/test_vectors/rfc6238_vectors.json), [rfc_vectors_verified_latest.json](../../../evidence/totp_vectors/rfc_vectors_verified_latest.json)).

## 3. Bảng 24 ca kiểm thử tiêu biểu truy vết tới mã nguồn

| Mã ca | Nhóm | Mô tả kiểm thử | Tệp & test function truy vết | Kết quả |
|---|---|---|---|---|
| `TC-01` | TV1 HOTP | 10 vector RFC 4226 & Dynamic Truncation | `backend/tests/test_hotp.py::test_rfc4226`, `test_dynamic_truncate_rfc` | PASS (10/10) |
| `TC-02` | TV1 TOTP | 18 vector RFC 6238 & boundary 0/29s/30s/64-bit | `backend/tests/test_totp.py::test_rfc6238`, `test_boundaries` | PASS (18/18) |
| `TC-03` | TV1 Verify | Đồng nhất casing `sha1`/`SHA1` giữa `match_totp*`/`verify_totp` & chặn `AMBIGUOUS` | `backend/tests/test_totp_verify.py::test_totp_step_and_verify_accept_algorithm_casing_consistently`, `test_match_totp_real_cryptographic_ambiguous_collision` | PASS |
| `TC-04` | TV2 Security | Argon2id giữ khoảng trắng/Unicode, `dummy_verify`, token SHA-256 64 hex | `backend/tests/test_password.py::test_password_preserves_whitespace`, `test_verify_dummy_password_returns_none` | PASS |
| `TC-05` | TV2 HTTP Guard | Thứ tự từ chối CSRF `403` -> Media `415` -> Schema `422`, không echo password | `backend/tests/integration/test_auth_http.py::test_csrf_before_media_and_schema`, `test_extra_field_and_password_not_echoed` | PASS |
| `TC-06` | TV2 Session | Register không auto-login, `OTP_REQUIRED` không cấp cookie, logout thu hồi phiên | `backend/tests/integration/test_auth_http.py::test_register_no_auto_login`, `test_otp_required_never_sets_session_cookie` | PASS |
| `TC-07` | TV4 Fernet | Ciphertext ngẫu nhiên IV, sai khóa/bị sửa trả `SecretEncryptionError` | `backend/tests/test_secret_encryption.py::test_randomized_ciphertext`, `test_tampered_ciphertext` | PASS |
| `TC-08` | TV4 Setup | Setup `PENDING` và rollback hoàn toàn khi `security_logs` lỗi | `backend/tests/test_two_factor_setup.py::test_setup_creates_or_reuses_pending`, `test_audit_failure_rolls_back_setup` | PASS |
| `TC-09` | TV4 Lifecycle | Enable tiêu thụ enrollment step & thu hồi session; Disable cần OTP bước mới | `backend/tests/test_two_factor_verify.py::test_enable_consumes_enrollment_step_and_revokes`, `test_disable_requires_enabled_and_new_otp` | PASS |
| `TC-10` | TV4 Guard | Chặn `/api/2fa/enable` ngoài `development` hoặc khi `TOTP_ACTIVATION_APPROVED=false` | `backend/tests/integration/test_activation_startup.py::test_enable_blocked_before_service`, `test_client_cannot_override_activation` | PASS |
| `TC-11` | TV5 Rate Limiter | Khóa sau 5 lần sai, bền qua process mới, success không xóa shared IP | `backend/tests/security_lab/test_rate_limiter.py::test_fifth_failure_then_block_cooldown_and_retry_ceiling` | PASS |
| `TC-12` | TV5 Anti-Spoof | Từ chối `X-Forwarded-For` chuỗi giả & domain separation khóa HMAC | `backend/tests/security_lab/test_rate_limiter.py::test_ip_spoofing_is_not_an_ip` | PASS |
| `TC-13` | TV5 HTTP 429 | 5 OTP sai (`401`) -> lần 6 trả `429` + `Retry-After` -> sau `+61s` OTP đúng trả `200` | `backend/tests/security_lab/test_otp_login_integration.py::test_http_otp_rate_limit_429_cooldown_and_recovery` | PASS |
| `TC-14` | TV5 Scope/IP | Chặn `OTP` không khóa `PASSWORD`; `ENROLLMENT` & IP khác ngưỡng 30 độc lập | `backend/tests/security_lab/test_otp_login_integration.py::test_http_rate_limit_scopes_and_ip_threshold_independent` | PASS |
| `TC-15` | TV5 Audit Outage | Advisory lock khử trùng UUID; audit outage rollback mọi state auth/session | `backend/tests/security_lab/test_security_logging.py::test_real_audit_insert_outage_rolls_back_auth_without_secret_echo` | PASS |
| `TC-16` | TV5 Read APIs | Cursor pagination ổn định, thống kê 7 ngày UTC, GET lab thuần read-only | `backend/tests/security_lab/test_security_read_api.py::test_history_stable_ties_new_insert_and_no_cross_user_data` | PASS |
| `TC-17` | TV5 EXP-02 | Lưới `195` điểm (`5` vị trí chu kỳ × `13` offsets × `3` windows) | `backend/tests/security_lab/test_group_e_experiments.py::test_clock_drift_component` | PASS |
| `TC-18` | TV4/TV5 EXP-03 | Enrollment OTP bị chặn `401` tại login cùng step; step sau thành công | `backend/tests/security_lab/test_otp_login_integration.py::test_http_enrollment_otp_rejected_at_login_until_next_step` | PASS |
| `TC-19` | TV6 DB V3 | 7 bảng, 55 cột, `DB-REV-01..04`, composite FK & 3 triggers `updated_at` | `backend/tests/integration/test_database.py::test_rev01_open_challenge_and_expired_challenge`, `test_all_three_update_triggers` | PASS |
| `TC-20` | TV6 Concurrency | Connection song song chỉ cho 1 challenge, 1 OTP consume, 1 session, không lost update | `backend/tests/integration/test_concurrency.py::test_con02..con05` | PASS |
| `TC-21` | TV6 HTTP Race | Verify cùng challenge trên 2 HTTP luồng chỉ tạo 1 session; audit lỗi rollback `503` | `backend/tests/integration/test_auth_flow.py::test_concurrent_same_challenge_only_one_session`, `test_http_verify_otp_audit_outage_leaves_no_replay_or_session` | PASS |
| `TC-22` | TV3 Auth Race | Hủy `/me` cũ sau `login`; tuần tự hóa `logout` sau `refreshSession`/`login` | `frontend/src/tests/AuthContext.test.tsx` | PASS |
| `TC-23` | TV3 OTP & 429 | Refresh `/verify-otp` về `/login`; hiện `retry_after`; chặn double-submit | `frontend/src/tests/VerifyOTPPage.test.tsx`, `LoginPage.test.tsx` | PASS |
| `TC-24` | TV3 2FA & Lab | Thu hồi session khi bật/tắt 2FA; dọn QR khi rời trang; biểu đồ Drift | `frontend/src/tests/TwoFactorSetupPage.test.tsx`, `SecuritySettingsPage.test.tsx`, `SecurityLabPage.test.tsx` | PASS |

## 4. Số liệu Thực nghiệm Chi tiết (`EXP-01`, `EXP-02`, `EXP-03`)

### 4.1. EXP-01 — Rate Limiting (Cùng phiên đo `1e7e86e9d6f2449d93e749b750123706`)

| Cấp độ | Nguồn | Tổng thử | Qua Verifier | Bị chặn | Tỷ lệ chặn | Độ trễ đo | Chi tiết kỹ thuật |
|---|---|---:|---:|---:|---:|---|---|
| Simulation không phòng thủ | `simulation` | 20 | 20 | 0 | 0.0% | — | Đối chứng lý thuyết không giới hạn tốc độ |
| Component (`RateLimiter`) | `measured_component` | 20 | 5 | 15 | 75.0% | `p95 = 0.0504 ms` | Đo component trong bộ nhớ ([rate_limit_results.json](../../../data/experiments/rate_limit_results.json)) |
| **HTTP + PostgreSQL (`TestClient`)** | `measured_http_db` | 20 | 5 (`401`) | 15 (`429`) | **75.0%** | `mean = 357.289 ms`, **`p95 = 422.607 ms`** | `Retry-After=60s`; phục hồi `HTTP 200` sau cooldown; scope `PASSWORD` & ngưỡng IP 30 độc lập |

### 4.2. EXP-02 — Clock Drift (`195` ca = `5` vị trí `0,1,15,28,29s` × `13` offsets `-90..+90s` × `3` windows)

| Window | Số step kiểm | Accepted | Rejected | Tổng | Tỷ lệ trên lưới thử | Hành vi biên 30s |
|---:|---:|---:|---:|---:|---:|---|
| `W0` | 1 | 10 | 55 | 65 | 15.38% | `0s`: 5/5; `-15s`: 3/5; `+15s`: 2/5 |
| `W1` (Runtime) | 3 | 30 | 35 | 65 | 46.15% | Ổn định `-30s..+30s` (5/5); `-45s`: 3/5; `+45s`: 2/5 |
| `W2` | 5 | 50 | 15 | 65 | 76.92% | Ổn định `-60s..+60s` (5/5); `-75s`: 3/5; `+75s`: 2/5 |

### 4.3. EXP-03 — Replay Protection 3 Cấp độ

- **Cấp 1 (In-memory simulation):** Tuần tự `1/10` accepted (`9` rejected); Đồng thời `1/10` accepted (`9` rejected).
- **Cấp 2 (PostgreSQL Repo `Barrier(4)`):** `1/4` accepted ở `step = 100`, `last_used_time_step = 100` bền vững.
- **Cấp 3 (HTTP Auth + 2FA Integration):** Tái sử dụng enrollment OTP trả `401` (`OTP_REPLAY_REJECTED`); challenge đã consume trả `401 INVALID_CHALLENGE`; step cũ trả `401`; 2 luồng HTTP đồng thời trên 1 challenge chỉ tạo `1` session (`[200, 401]`); sự cố chèn `security_logs` trả `503` rollback sạch không tạo session.
