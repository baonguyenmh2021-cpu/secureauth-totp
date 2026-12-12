# Tổng hợp Minh chứng & Số liệu Thực nghiệm (Research Evidence — ĐT16)

> Tài liệu phục vụ viết báo cáo đồ án cuối kỳ môn An toàn Thông tin (10–20 trang), đề tài **ĐT16: Xác thực hai yếu tố bằng TOTP theo RFC 6238**. Mọi số liệu dưới đây đều được trích xuất từ mã nguồn và các lần chạy kiểm thử/đo đạc thực tế trên nhánh `develop` (trước commit).

---

## 1. Provenance & Môi trường thực nghiệm

| Thuộc tính | Giá trị thực tế ghi nhận |
|---|---|
| **Nhánh Git & Commit gốc** | `develop` @ `71250b4aeab706b11e0c6206a0e21fb2715808c6` |
| **Trạng thái Working Tree** | `dirty=true` (`backend_patch_sha256`: `3bfe2e0ab0cd842a457bb5974813efd1b4a437d6514d1dbae57819762a169383`; `combined_source_sha256` gồm `backend`, `data/test_vectors`, `scripts`: `a0dcc32b73bd6181bae32a35256e1c4fb8295948efb9b6f3c7d9230d64d470b4`) |
| **Phiên đo thống nhất (`run_id`)** | `51f5f85cf51d4597a9b74ed83d586b24` @ `2026-12-12T06:06:23.279017+00:00` (UTC) — dùng chung cho mọi JSON API, CSV, summary & biểu đồ |
| **Gói Handoff báo cáo** | [docs/report/handoff/](handoff/01_project_overview.md) (10 tệp chuyên đề `01`..`10`) |
| **Hệ điều hành & Python** | Windows 10 \| Python `3.11.9` |
| **Backend Stack** | FastAPI `0.165.0`, Uvicorn `0.54.0`, SQLAlchemy `2.1.9`, psycopg `3.3.9`, Alembic `1.20.1`, Pydantic `2.14.4`, `pwdlib[argon2]` `0.4.2`, `cryptography` `50.0.2`, `qrcode` `8.2` |
| **Database** | PostgreSQL `18.6` (`secureauth_app` runtime / `secureauth_test` QA cô lập theo schema `qa_tv5_*`) |
| **Frontend Stack** | React + TypeScript, Vite `8.3.8`, Vitest `5.1.2`, Testing Library, Oxlint |
| **Lưu ý trước nghiệm thu cuối** | Do hiện tại dừng trước commit (`dirty=true`), sau khi chủ dự án duyệt và commit mã nguồn, cần chạy lại `backend/scripts/run_security_experiments.py` và `scripts/export_research_evidence.py` trên source sạch để sinh bộ artifact `dirty=false`. |

---

## 2. Cấu hình thuật toán và thông số hệ thống

| Nhóm tham số | Giá trị áp dụng trên hệ thống | Nguồn cấu hình trong mã nguồn |
|---|---|---|
| **Hồ sơ TOTP website (Runtime)** | HMAC-`SHA1`, `6` chữ số, chu kỳ `X = 30s`, `T0 = 0`, `window = 1` (`±1` bước) | `app/modules/totp/totp.py`, `app/modules/two_factor/service.py` |
| **TOTP Core Unit Vectors** | Hỗ trợ `sha1` / `SHA1`, `sha256` / `SHA256`, `sha512` / `SHA512`; `6` hoặc `8` chữ số; `window ∈ {0, 1, 2}` | `app/modules/totp/hotp.py`, `totp.py` |
| **Rate Limiting Policy** | Tài khoản/Identifier: `5` lần sai / `60s`, chặn `60s`; IP: `30` lần sai / `60s`, chặn `60s` | `app/modules/security_lab/schemas.py`, `defenses/rate_limiter.py` |
| **Rate Limit Scopes** | Độc lập hoàn toàn: `PASSWORD`, `OTP`, `ENROLLMENT` | `app/modules/security_lab/service.py` |
| **Token & TTL Policy** | Challenge `LOGIN_OTP`: `120s`; QR Enrollment (`PENDING`): `300s`; Session (`HttpOnly`, `SameSite=Lax`): `8 giờ` tuyệt đối | `challenge_service.py`, `two_factor/service.py`, `session_service.py`, `core/dependencies.py` |
| **Mật khẩu & Mã hóa** | Argon2id (+ `dummy_verify` chống user enumeration); Fernet AES-CBC+HMAC (`TOTP_ENCRYPTION_KEY`); HMAC key riêng (`SECURITY_IDENTIFIER_HMAC_KEY`) | `core/security.py`, `two_factor/encryption.py`, `activation_readiness.py` |

---

## 3. Kết quả kiểm thử RFC Test Vectors (TV1)

Nguồn trích xuất thực tế: [rfc_vectors_verified_latest.json](../../evidence/totp_vectors/rfc_vectors_verified_latest.json) và suite [test_hotp.py](../../backend/tests/test_hotp.py) / [test_totp.py](../../backend/tests/test_totp.py).

### 3.1 RFC 4226 Appendix D — 10 HOTP Test Vectors (`SHA-1`, 6 digits, khóa công khai ASCII `"12345678901234567890"`)

| Counter | Expected (RFC 4226) | Actual (`generate_hotp`) | Kết quả |
|---:|:---:|:---:|:---:|
| `0` | `755224` | `755224` | PASS |
| `1` | `287082` | `287082` | PASS |
| `2` | `359152` | `359152` | PASS |
| `3` | `969429` | `969429` | PASS |
| `4` | `338314` | `338314` | PASS |
| `5` | `254676` | `254676` | PASS |
| `6` | `287922` | `287922` | PASS |
| `7` | `162583` | `162583` | PASS |
| `8` | `399871` | `399871` | PASS |
| `9` | `520489` | `520489` | PASS |

**Tổng kết RFC 4226:** **10/10 PASS**.

### 3.2 RFC 6238 Appendix B — 18 TOTP Test Vectors (`period=30s`, `T0=0`, 8 digits)

| Unix Timestamp (s) | Time-Step `T` | Thuật toán | Expected (RFC 6238) | Actual (`generate_totp` & `match_totp`) | Kết quả |
|---:|---:|:---:|:---:|:---:|:---:|
| `59` | `1` | `SHA1` | `94287082` | `94287082` | PASS |
| `59` | `1` | `SHA256` | `46119246` | `46119246` | PASS |
| `59` | `1` | `SHA512` | `90693936` | `90693936` | PASS |
| `1111111109` | `37037036` | `SHA1` | `07081804` | `07081804` | PASS |
| `1111111109` | `37037036` | `SHA256` | `68084774` | `68084774` | PASS |
| `1111111109` | `37037036` | `SHA512` | `25091201` | `25091201` | PASS |
| `1111111111` | `37037037` | `SHA1` | `14050471` | `14050471` | PASS |
| `1111111111` | `37037037` | `SHA256` | `67062674` | `67062674` | PASS |
| `1111111111` | `37037037` | `SHA512` | `99943326` | `99943326` | PASS |
| `1234567890` | `41152263` | `SHA1` | `89005924` | `89005924` | PASS |
| `1234567890` | `41152263` | `SHA256` | `91819424` | `91819424` | PASS |
| `1234567890` | `41152263` | `SHA512` | `93441116` | `93441116` | PASS |
| `2000000000` | `66666666` | `SHA1` | `69279037` | `69279037` | PASS |
| `2000000000` | `66666666` | `SHA256` | `90698825` | `90698825` | PASS |
| `2000000000` | `66666666` | `SHA512` | `38618901` | `38618901` | PASS |
| `20000000000` | `666666666` | `SHA1` | `65353130` | `65353130` | PASS |
| `20000000000` | `666666666` | `SHA256` | `77737706` | `77737706` | PASS |
| `20000000000` | `666666666` | `SHA512` | `47863826` | `47863826` | PASS |

**Tổng kết RFC 6238:** **18/18 PASS** (kiểm chứng đầy đủ `07081804` leading zero và timestamp lớn `20000000000` không bị tràn 32-bit).

---

## 4. Bảng 24 ca kiểm thử tiêu biểu có truy vết mã nguồn

| Mã ca | Nhóm / Thành phần | Mô tả tình huống kiểm thử | Tệp & hàm test truy vết trực tiếp | Kết quả kỳ vọng / đã kiểm chứng |
|---|---|---|---|---|
| `TC-01` | TV1 HOTP Core | Đối chiếu 10 vector chuẩn RFC 4226 Appendix D & Dynamic Truncation | `backend/tests/test_hotp.py::test_rfc4226`, `test_dynamic_truncate_rfc` | Khớp 10/10 mã 6 chữ số |
| `TC-02` | TV1 TOTP Core | Đối chiếu 18 vector chuẩn RFC 6238 (SHA1/256/512) & ranh giới step 0, 29s/30s, 64-bit | `backend/tests/test_totp.py::test_rfc6238`, `test_boundaries` | Khớp 18/18 mã 8 chữ số |
| `TC-03` | TV1 Verify / Casing | Đồng nhất chữ hoa/thường `sha1`/`SHA1`/`SHA256` giữa `match_totp`, `match_totp_step`, `verify_totp` và từ chối `AMBIGUOUS` | `backend/tests/test_totp_verify.py::test_totp_step_and_verify_accept_algorithm_casing_consistently`, `test_match_totp_real_cryptographic_ambiguous_collision` | Nhất quán fail-closed; từ chối `AMBIGUOUS` & thuật toán ngoài allowlist |
| `TC-04` | TV2 Password & Token | Argon2id giữ nguyên Unicode/khoảng trắng, `dummy_verify` khi thiếu user, token 43 ký tự Base64URL + SHA-256 | `backend/tests/test_password.py::test_password_preserves_whitespace`, `test_verify_dummy_password_returns_none`, `test_digest_token_matches_sha256` | Không trim password, digest đúng 64 hex |
| `TC-05` | TV2 HTTP Auth Guard | Thứ tự guard HTTP: Origin/CSRF `403` trước Media Type `415` trước Schema `422`, không echo password | `backend/tests/integration/test_auth_http.py::test_csrf_before_media_and_schema`, `test_extra_field_and_password_not_echoed` | Từ chối `403` -> `415` -> `422` đúng thứ tự |
| `TC-06` | TV2 Auth Session & Cookie | Đăng ký không auto-login, `OTP_REQUIRED` không cấp cookie, session không sliding TTL, logout chỉ revoke session hiện tại | `backend/tests/integration/test_auth_http.py::test_register_no_auto_login`, `test_otp_required_never_sets_session_cookie`, `test_logout_revokes_only_presented_session` | Cookie chỉ cấp sau commit, logout thu hồi đúng session |
| `TC-07` | TV4 Secret & Fernet | Mã hóa/giải mã Fernet ngẫu nhiên hóa IV, từ chối sai key, ciphertext bị sửa hoặc non-canonical | `backend/tests/test_secret_encryption.py::test_randomized_ciphertext`, `test_tampered_ciphertext`, `test_reject_noncanonical_token` | Fail-closed qua `SecretEncryptionError` |
| `TC-08` | TV4 2FA Setup & Audit Rollback | Thiết lập QR tạo `PENDING`, lỗi audit log rollback toàn bộ không tạo credential | `backend/tests/test_two_factor_setup.py::test_setup_creates_or_reuses_pending`, `test_audit_failure_rolls_back_setup` | Transaction rollback sạch khi audit lỗi |
| `TC-09` | TV4 Lifecycle Enable/Disable | Kích hoạt 2FA tiêu thụ enrollment step và thu hồi mọi session/challenge mở; tắt 2FA đòi hỏi fresh step OTP | `backend/tests/test_two_factor_verify.py::test_enable_consumes_enrollment_step_and_revokes`, `test_disable_requires_enabled_and_new_otp` | `last_used_time_step` cập nhật đúng; session cũ bị thu hồi |
| `TC-10` | TV4 Startup Activation Guard | Chặn `/api/2fa/enable` (`503`) ngoài `development` hoặc khi `TOTP_ACTIVATION_APPROVED=false`, hoặc thiếu/trùng key | `backend/tests/integration/test_activation_startup.py::test_enable_blocked_before_service`, `test_local_rollout_policy`, `test_client_cannot_override_activation` | Client/header giả không thể mở activation guard |
| `TC-11` | TV5 Rate Limiter Policy | Chặn sau 5 lần sai (`429 Retry-After`), giữ trạng thái bền vững qua process mới, success reset tài khoản không reset shared IP | `backend/tests/security_lab/test_rate_limiter.py::test_fifth_failure_then_block_cooldown_and_retry_ceiling`, `test_persisted_block_is_visible_from_fresh_python_process` | Chặn trước verifier và phục hồi đúng sau cooldown |
| `TC-12` | TV5 Anti-Spoofing & HMAC IP | Từ chối header `X-Forwarded-For` dạng chuỗi giả mạo và tách key HMAC bằng `decode_identifier_key` | `backend/tests/security_lab/test_rate_limiter.py::test_ip_spoofing_is_not_an_ip`, `test_key_decoding_normalization_and_domain_separation` | Chỉ chấp nhận địa chỉ IP ASGI peer hợp lệ |
| `TC-13` | TV5 HTTP 429 Cooldown Recovery | Sau 5 OTP sai (`401`), lần 6 trả `429` + `Retry-After`, hết cooldown `+61s` OTP hợp lệ trả `200` + cookie | `backend/tests/security_lab/test_otp_login_integration.py::test_http_otp_rate_limit_429_cooldown_and_recovery` | Khớp header `Retry-After` và khôi phục hợp lệ sau chặn |
| `TC-14` | TV5 Independent Rate Scopes | Chặn scope `OTP` không khóa `PASSWORD`; `ENROLLMENT` độc lập; IP khác vượt 30 lần thử chặn độc lập | `backend/tests/security_lab/test_otp_login_integration.py::test_http_rate_limit_scopes_and_ip_threshold_independent` | 3 scope (`PASSWORD`/`OTP`/`ENROLLMENT`) và các IP tách biệt |
| `TC-15` | TV5 Security Audit & Outage | Chặn trùng event trên cùng UUID bằng advisory lock, lọc canary secret, audit insert lỗi rollback mọi session/attempt | `backend/tests/security_lab/test_security_logging.py::test_concurrent_same_uuid_and_event_only_one_insert`, `test_real_audit_insert_outage_rolls_back_auth_without_secret_echo` | Không có secret trong logs và rollback atomic |
| `TC-16` | TV5 Read APIs Security | `/api/security/history` pagination ổn định, `/statistics` đếm đúng 7 ngày UTC, 3 GET lab chỉ đọc JSON tĩnh an toàn | `backend/tests/security_lab/test_security_read_api.py::test_history_stable_ties_new_insert_and_no_cross_user_data`, `test_gets_do_not_mutate_records_or_extend_session` | Không lộ dữ liệu user chéo và GET thuần read-only |
| `TC-17` | TV5 Lab EXP-02 Clock Drift | Đánh giá `195` tổ hợp (`5` vị trí × `13` offsets × `3` windows) tại ranh giới 30s | `backend/tests/security_lab/test_group_e_experiments.py::test_clock_drift_component` | `W0=10/65`, `W1=30/65`, `W2=50/65`; lệch biên `±15s` phụ thuộc vị trí chu kỳ |
| `TC-18` | TV5/TV4 EXP-03 Enrollment Replay HTTP | OTP vừa dùng ở `/api/2fa/enable` bị từ chối `401` (`OTP_REPLAY_REJECTED`) ở login cùng step; step sau thành công | `backend/tests/security_lab/test_otp_login_integration.py::test_http_enrollment_otp_rejected_at_login_until_next_step` | Enrollment OTP không thể dùng lại cho bước Login |
| `TC-19` | TV6 DB Schema & Revisions V3 | Kiểm tra 7 bảng, 55 cột, `DB-REV-01` partial unique, `DB-REV-02` composite FK, `DB-REV-03/04`, 3 triggers `updated_at` | `backend/tests/integration/test_database.py::test_rev01_open_challenge_and_expired_challenge`, `test_rev02_password_and_totp_session`, `test_all_three_update_triggers` | Schema DB thật thực thi đầy đủ mọi constraint & trigger |
| `TC-20` | TV6 PostgreSQL Concurrency | Nhiều connection song song chỉ cấp tối đa 1 challenge mở, 1 OTP consume, 1 session/challenge, không lost update limiter | `backend/tests/integration/test_concurrency.py::test_con02_consume_challenge_once`, `test_con03_reject_same_totp_step`, `test_con04_one_session_per_challenge`, `test_con05_no_lost_rate_limit_increment` | Row-level locking đảm bảo đúng bất biến cạnh tranh |
| `TC-21` | TV6 Auth-HTTP Concurrent Session | Hai luồng đồng thời verify cùng một `challenge_id` qua service/adapter thật chỉ cấp 1 `TOTPAuthenticated` và 1 session | `backend/tests/integration/test_auth_flow.py::test_concurrent_same_challenge_only_one_session`, `tests/security_lab/test_otp_login_integration.py::test_http_verify_otp_audit_outage_leaves_no_replay_or_session` | Tối đa 1 session được tạo; rollback 503 khi audit sập |
| `TC-22` | TV3 Frontend Auth Concurrency | Bỏ qua `/me` cũ đến sau `login`; tuần tự hóa `logout` sau `refreshSession`/`login` đang chạy; không dùng Web Storage | `frontend/src/tests/AuthContext.test.tsx` (`discards a stale /me...`, `serializes logout behind an in-flight refreshSession...`, `serializes concurrent login followed by logout...`) | State React và thứ tự HTTP nhất quán; `localStorage`/`sessionStorage` trống |
| `TC-23` | TV3 Frontend OTP & 429 UX | Refresh `/verify-otp` quay về `/login`; redirect `INVALID_CHALLENGE` giữ thông báo; hiển thị `retry_after` 429 & chặn double-submit | `frontend/src/tests/VerifyOTPPage.test.tsx`, `frontend/src/tests/LoginPage.test.tsx` | Không rò challenge sau refresh; hiện đúng giây thử lại |
| `TC-24` | TV3 Frontend 2FA & Lab UI | Thu hồi session khi bật/tắt 2FA dẫn về `/login`; dọn QR khi hết hạn/rời trang; hiển thị bảng & biểu đồ Clock Drift nhiều vị trí | `frontend/src/tests/TwoFactorSetupPage.test.tsx`, `frontend/src/tests/SecuritySettingsPage.test.tsx`, `frontend/src/tests/SecurityLabPage.test.tsx` | QR biến mất sạch; đồ thị và tỷ lệ từng cửa sổ khớp artifact |

---

## 5. Kết quả thực nghiệm bảo mật (EXP-01, EXP-02, EXP-03)

### 5.1 EXP-01 — Thử đoán OTP & Rate Limiting

- **Cơ sở lý thuyết (Theoretical):** Không gian OTP 6 chữ số có $10^6 = 1.000.000$ tổ hợp; với `window = 1` (±1 bước) tại một thời điểm có tối đa `3` mã hợp lệ trên `1.000.000` (xác suất đoán trúng ngẫu nhiên mỗi lần thử $\le 3 / 10^6$). Nếu không giới hạn tốc độ, kẻ tấn công gửi 100.000+ request trong một cửa sổ 30–90 giây sẽ nâng xác suất thành công đáng kể.
- **Đối chứng thực nghiệm (Simulation vs Component vs HTTP + PostgreSQL):**

| Cấp độ đo | Nguồn (`source`) | Tổng yêu cầu | Qua Verifier | Bị chặn | Tỷ lệ chặn | Độ trễ đo được | Kết quả xác minh bổ sung |
|---|---|---:|---:|---:|---:|---|---|
| Simulation không phòng thủ | `simulation` | 20 | 20 | 0 | 0.0% | — | Đối chứng cô lập không có `RateLimiter` |
| Component (`RateLimiter`) | `measured_component` | 20 | 5 | 15 | 75.0% | `p95 = 0.0322 ms` (cùng run `51f5f85cf51d4597a9b74ed83d586b24` với JSON & CSV) | Microbenchmark trong bộ nhớ, không phải HTTP/DB |
| **HTTP + PostgreSQL (`TestClient`)** | `measured_http_db` | 20 | 5 (`401`) | 15 (`429`) | **75.0%** | `mean = 321.776 ms`, **`p95 = 353.251 ms`** | `Retry-After: 60`; hết cooldown `+61s` thử OTP hợp lệ trả `HTTP 200`; `PASSWORD` scope vẫn `200` khi `OTP` đang bị khóa; IP khác đạt ngưỡng `30` cũng bị chặn `429` |

Biểu đồ đối chiếu: [rate_limit_comparison.png](../../evidence/security_lab/charts/rate_limit_comparison.png) ([SVG](../../evidence/security_lab/charts/rate_limit_comparison.svg)), dữ liệu thô: [rate_limit_results.csv](../../data/experiments/rate_limit_results.csv).

### 5.2 EXP-02 — Clock Drift & Validation Window

- **Thiết kế lưới thử (`195` trường hợp):** Hồ sơ website `SHA1`, `6 digits`, `period = 30s`, `T0 = 0`; mốc gốc `BASE_PERIOD_START = 1800000000`; `5` vị trí trong chu kỳ (`0s` đầu, `1s` sát ranh giới dưới, `15s` giữa, `28s` sát ranh giới trên, `29s` cuối chu kỳ) × `13` offset (`-90s..+90s` bước `15s`) × `3` validation window (`W0`, `W1`, `W2`).

| Window | Số bước kiểm tra `[T-w, T+w]` | Tổng thử | Accepted | Rejected | Tỷ lệ chấp nhận trên lưới thử | Phân tích chấp nhận theo độ lệch & biên 30s |
|---:|:---:|---:|---:|---:|---:|---|
| **`W0`** | 1 bước | 65 | 10 | 55 | 15.38% | Nhận `0s` (`5/5`); `-15s` chỉ nhận `3/5` (khi server ở 15/28/29s); `+15s` chỉ nhận `2/5` (ở 0/1s) |
| **`W1` (Runtime)** | 3 bước | 65 | 30 | 35 | 46.15% | Nhận ổn định `-30s..+30s` (`5/5`); `-45s` nhận `3/5` và `+45s` nhận `2/5` |
| **`W2`** | 5 bước | 65 | 50 | 15 | 76.92% | Nhận ổn định `-60s..+60s` (`5/5`); `-75s` nhận `3/5` và `+75s` nhận `2/5`; `±90s` luôn từ chối (`0/5`) |

- **Heatmap ma trận (Accepted / Total trên 5 vị trí chu kỳ 30s):**

| Window \ Offset | -90s | -75s | -60s | -45s | -30s | -15s | 0s | +15s | +30s | +45s | +60s | +75s | +90s |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **W0** | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 3/5 | **5/5** | 2/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| **W1** | 0/5 | 0/5 | 0/5 | 3/5 | **5/5** | **5/5** | **5/5** | **5/5** | **5/5** | 2/5 | 0/5 | 0/5 | 0/5 |
| **W2** | 0/5 | 3/5 | **5/5** | **5/5** | **5/5** | **5/5** | **5/5** | **5/5** | **5/5** | **5/5** | **5/5** | 2/5 | 0/5 |

- **Phân tích Trade-off & Lưu ý khoa học:** Mở rộng cửa sổ từ `W0` -> `W1` -> `W2` làm giảm tỷ lệ từ chối giả do lệch đồng hồ ở biên chu kỳ, nhưng mở rộng tập OTP hợp lệ từ `1` lên `3` và `5` bước đồng thời. Vì vậy runtime giữ cố định **`window = 1`**. **Không được suy diễn tỷ lệ trên lưới offset tổng hợp `-90s..+90s` thành tỷ lệ chấp nhận của người dùng thực tế ngoài đời thực** (vốn đồng bộ NTP lệch < vài giây).

Biểu đồ: [clock_drift_heatmap.png](../../evidence/security_lab/charts/clock_drift_heatmap.png), [clock_drift_window_comparison.png](../../evidence/security_lab/charts/clock_drift_window_comparison.png); chi tiết 195 dòng: [clock_drift_results.csv](../../data/experiments/clock_drift_results.csv).

### 5.3 EXP-03 — Replay Protection trên 3 cấp độ tách biệt

| Cấp độ kiểm thử | Kịch bản | Số thử | Accepted | Rejected | Bất biến trạng thái đã xác minh |
|---|---|---:|---:|---:|---|
| **1. In-memory simulation** | Tuần tự (`replay_experiment.py`) | 10 | 1 | 9 | Khóa mutex bộ nhớ `ReplayProtection` |
| **1. In-memory simulation** | Đồng thời (`replay_experiment.py`) | 10 | 1 | 9 | Khóa mutex bộ nhớ `ReplayProtection` |
| **2. PostgreSQL Repo concurrency** | 4 luồng `Barrier(4)` consume step `100` | 4 | 1 | 3 | `last_used_time_step = 100` bền vững trong `totp_credentials` |
| **3. HTTP Auth + 2FA integration** | Dùng lại OTP Enrollment tại Login (cùng step) | 1 | 0 | 1 | `HTTP 401 INVALID_OTP`, `OTP_REPLAY_REJECTED`, challenge chưa consume |
| **3. HTTP Auth + 2FA integration** | Tái sử dụng Challenge đã tiêu thụ | 1 | 0 | 1 | `HTTP 401 INVALID_CHALLENGE` |
| **3. HTTP Auth + 2FA integration** | Tái sử dụng OTP step cũ với challenge mới | 1 | 0 | 1 | `HTTP 401 INVALID_OTP` |
| **3. HTTP Auth + 2FA integration** | 2 HTTP request song song cùng Challenge (`Barrier(2)`) | 2 | 1 | 1 | HTTP statuses `[200, 401]`, duy nhất `1` `AuthSession` được tạo |
| **3. HTTP Auth + 2FA integration** | Lỗi chèn `security_logs` khi verify HTTP (`audit outage`) | 1 | 0 | 1 | `HTTP 503 SERVICE_UNAVAILABLE`, `last_used_time_step` & challenge giữ nguyên, `0` session |

Biểu đồ: [replay_protection_levels.png](../../evidence/security_lab/charts/replay_protection_levels.png); dữ liệu CSV: [replay_results.csv](../../data/experiments/replay_results.csv); chi tiết JSON: [exp03_replay_evidence.json](../../evidence/security_lab/replay/exp03_replay_evidence.json).

---

## 6. Bảng Mối đe dọa — Biện pháp phòng thủ & Giới hạn còn lại

*(Chi tiết kiến trúc ranh giới tin cậy xem [docs/threat_model/threat_model.md](../threat_model/threat_model.md) và [threat_model_boundaries.png](../diagrams/threat_model_boundaries.png))*

| Mã | Mối đe dọa | Biện pháp phòng thủ trong hệ thống | Hạn chế / Rủi ro còn lại |
|---|---|---|---|
| `TH-01` | Dò mã OTP 6 chữ số trực tuyến | `RateLimiter` khóa PostgreSQL: 5/60/60 account, 30/60/60 IP, HTTP `429 Retry-After` | Tấn công phân tán quy mô lớn qua nhiều IP chậm dưới ngưỡng hoặc lộ secret |
| `TH-02` | Replay OTP & Race condition | `TotpCredential` `FOR UPDATE` (`step > last_used_time_step`), `consumed_at`, `UNIQUE(auth_challenge_id)` | Nếu attacker chặn và gửi OTP *trước* nạn nhân trong cùng step, server không phân biệt được |
| `TH-03` | Lệch đồng hồ (Clock Drift) | `window = 1` ở runtime, tách riêng khỏi 8-digit RFC vector | Đồng hồ thiết bị lệch > ±60s bị từ chối ở `W1`; khuyến nghị bật NTP |
| `TH-04` | Lộ TOTP Secret / Token | Fernet encryption at rest; DB chỉ lưu SHA-256 `token_digest`; không lưu Web Storage; `no-store` | Lộ toàn bộ server/key `TOTP_ENCRYPTION_KEY` có thể giải mã ciphertext |
| `TH-05` | CSRF / Origin & IP Spoofing | Exact `Origin` + `X-CSRF-Guard: 1`; `HttpOnly`, `SameSite=Lax`, `__Host-` HTTPS prod; ASGI peer IP | Chưa thiết lập danh sách reverse proxy tin cậy cho môi trường deploy nhiều lớp |
| `TH-06` | Phishing thời gian thực (AiTM) | 2FA + Origin guard chỉ giảm lỗi thu thập đơn giản | **Không chống được Real-time Phishing/AiTM** — cần FIDO2/WebAuthn để gắn Origin mật mã học |
| `TH-07` | Transaction partial commit | Savepoint cho expected failure + full root rollback khi DB/audit lỗi | Mất kết nối ngay thời điểm DB commit (`commit indeterminate`) fail-closed, không auto-retry |

---

## 7. Kết quả Hồi quy Toàn hệ thống, Tái lập & Browser E2E (`QA-01` / `QA-02`)

Đợt kiểm thử chốt `Final QA` được chạy trên nhánh `develop` (`71250b4aeab706b11e0c6206a0e21fb2715808c6`, `dirty=true`) với toàn bộ Backend chạy **trong một lệnh `pytest tests` duy nhất** (không gộp kết quả nhiều đợt gây trùng test).

### 7.1. Bảng tổng hợp kiểm thử toàn hệ thống

| Phạm vi (`Scope`) | Lệnh / Quy trình kiểm tra | PASS | FAIL | SKIPPED | DESELECTED | BLOCKED | Warning | Ghi chú thực tế |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Dependency integrity | `python -m pip check` | 1 | 0 | 0 | 0 | 0 | 0 | `No broken requirements found.` |
| Alembic head check | `python -m alembic heads` | 1 | 0 | 0 | 0 | 0 | 0 | `0001_schema_v3 (head)` |
| Baseline schema verify | `python scripts/verify_baseline.py` | 1 | 0 | 0 | 0 | 0 | 0 | `BASELINE SCHEMA MATCH: PASS` (7 tables, 55 cols, 87 constraints, 28 indexes, 3 triggers, 1 function, 5 sequences) |
| **Unified Backend pytest** | `pytest tests --tb=short -ra` (toàn bộ `tests/`) | **1210** | 0 | 0 | 0 | 0 | 1 | **`collected 1210 items`**, `1210 passed, 1 warning in 414.76s (0:06:54)`; `1 StarletteDeprecationWarning` (`httpx2`) |
| Reproducibility & `start_local` | Lockfile alignment (`46` specs), `npm ls` (`17` pkgs), empty schema `qa_repro_f47aa08d` (7/55), `start_local.py` start+stop | 1 | 0 | 0 | 0 | 0 | 0 | `health/db/frontend` đạt `200`, `clean_exit_code=0`, nhả cổng `8000` & `5173`; `.venv` cũ vẫn còn wheel dư `python-multipart` chưa gỡ |
| Frontend TypeScript check | `npm.cmd run typecheck` | 1 | 0 | 0 | 0 | 0 | 0 | `tsc --noEmit` đạt (0 errors) |
| Frontend Oxlint | `npm.cmd run lint` | 1 | 0 | 0 | 0 | 0 | 0 | `Found 0 warnings and 0 errors.` (`55` files / `104` rules, `151ms`) |
| Frontend Vitest | `npx.cmd vitest run` | **29** | 0 | 0 | 0 | 0 | 0 | `Test Files 11 passed (11)`, `Tests 29 passed (29)` trong `22.72s` |
| Frontend Production Build | `npm.cmd run build` | 1 | 0 | 0 | 0 | 0 | 0 | `2873 modules transformed`, built in `4.34s` |
| Isolated Browser E2E (`Chrome CDP`) | Profile Chrome cô lập + schema tạm `qa_tv5_*` trên `secureauth_test` | 9 | 0 | 0 | 0 | 0 | 0 | 9 luồng PASS (`register`, `login`, `dashboard`, `security_settings`, `2fa_setup_cancel`, `verify_otp_synthetic`, `login_history`, `security_lab`, `logout`); `0` console/http errors; Web Storage trống; mobile `390x844` `overflow=0px`; xuất 12 PNG đã che QR/secret |

### 7.2. Trạng thái `QA-02` & Nghiệm thu Điện thoại Authenticator

- **Browser E2E tự động trên profile Chrome cô lập:** Đạt PASS cho toàn bộ luồng giao diện và xuất 12 ảnh màn hình tại `evidence/frontend/screenshots/` (`01_register.png` .. `12_logout.png`), trong đó `05_totp_setup.png` đã che khối QR trước khi chụp và luồng `06_verify_otp.png` chạy bằng secret thử nghiệm trên schema `qa_tv5_*` cô lập của `secureauth_test`.
- **Thao tác điện thoại Authenticator thật (QR scan & OTP thực tế):** **`MANUAL / PENDING`** — Kiểm thử trình duyệt dùng secret thử nghiệm không được tính là nghiệm thu thiết bị thật; chủ dự án cần kiểm thử thủ công bước quét QR bằng Google/Microsoft Authenticator theo checklist trong [docs/report/handoff/10_release_status.md](handoff/10_release_status.md).

---

## 8. Hạn chế thực nghiệm & Hạng mục chưa xác minh (`MANUAL / PENDING`)

1. **Quét QR bằng ứng dụng Authenticator trên điện thoại vật lý (`MANUAL / PENDING`):** Quy trình quét QR bằng camera điện thoại thật -> kích hoạt 2FA -> đăng nhập 2 bước -> tắt 2FA cần chủ dự án tự thực hiện và ghi nhận kết quả trước khi nộp.
2. **Dữ liệu thí nghiệm ở trạng thái tiền commit (`dirty=true`):** `experiment_summary.json` và 3 JSON Lab hiện phản ánh trạng thái working tree trước commit (`combined_source_sha256` gồm cả `scripts/` và `data/test_vectors/`). Sau khi chủ dự án duyệt và commit source, cần chạy lại `scripts/export_research_evidence.py` trên clean tree để thu artifact `dirty=false`.
3. **Môi trường localhost / TestClient:** Latency `mean=321.776 ms` / `p95=353.251 ms` phản ánh luồng FastAPI + PostgreSQL TestClient trên máy Windows local; không đại diện cho hạ tầng production nhiều worker qua TLS/internet.
4. **Activation Guard & Clean-clone thực tế:** Activation Guard cố ý giới hạn trong `APP_ENV=development` (`TOTP_ACTIVATION_APPROVED=true` chỉ ở `.env` local, `.env.example` giữ `false`). Ngoài ra, kiểm thử tái lập trên máy chưa chạy tải mới toàn bộ wheel từ PyPI/npm (clean-clone từ repo mới trên máy trống vẫn thuộc danh mục nghiệm thu bàn giao).
5. **Tài liệu nộp bài cuối (`INCOMPLETE` ở dry-run kỹ thuật):** `BaoCao.pdf`, `Slide.pdf`/`Slide.pptx` và video demo `<= 5 phút` là đầu ra do nhóm biên tập từ bộ `docs/report/handoff/` và gói chứng cứ này (`scripts/prepare_submission.py`).

---

## 9. Danh mục đường dẫn minh chứng, dữ liệu & biểu đồ

- **Dữ liệu JSON API Security Lab:** `data/experiments/rate_limit_results.json`, `clock_drift_results.json`, `replay_results.json`
- **Dữ liệu CSV & Tóm tắt báo cáo:** `data/experiments/rate_limit_results.csv`, `clock_drift_results.csv`, `replay_results.csv`, `experiment_summary.json`
- **RFC Vectors:** `data/test_vectors/rfc4226_vectors.json`, `rfc6238_vectors.json`, `evidence/totp_vectors/rfc_vectors_verified_latest.json`
- **Biểu đồ PNG/SVG cho Word:** `evidence/security_lab/charts/rate_limit_comparison.*`, `clock_drift_heatmap.*`, `clock_drift_window_comparison.*`, `replay_protection_levels.*`
- **Bằng chứng chi tiết theo nhóm:** `evidence/security_lab/rate_limiting/exp01_rate_limit_evidence.json`, `clock_drift/exp02_clock_drift_evidence.json`, `replay/exp03_replay_evidence.json`
- **Sơ đồ hệ thống (Source + PNG/SVG):** `docs/diagrams/*.mmd`, `docs/diagrams/*.png`, `docs/diagrams/replay_protection_flow.svg`, `docs/diagrams/threat_model_boundaries.svg`, `docs/database/erd.dbml`, `docs/database/erd.png`
