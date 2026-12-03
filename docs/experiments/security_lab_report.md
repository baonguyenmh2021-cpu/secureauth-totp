# Security Lab Report – TOTP Guessing, Rate Limiting, Clock Drift & Replay

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D28 |
| Owner | TV5 – Đặng Nhật Thanh |
| Reviewer | TV1, TV2, TV4, TV6 |
| Phiên bản | 0.3 – 03/12/2026 |
| Trạng thái | **Đã nghiệm thu môi trường A, limiter B và logging C; chưa có số liệu thí nghiệm đối chứng** |
| Phụ thuộc | D01, D02, D09–D11, D13–D14, D20, D26 |

**Cập nhật protocol 02/12/2026:** Policy/interface TV5 đã chốt tại [D10 v0.2](../architecture/security_api.md#quyết-định-tv5-ngày-02122026). Report vẫn chưa có kết quả đo. Account/identifier 5 lần sai/60s, block 60s; IP bổ sung 30 lần sai/60s, block 60s. Đây là tham số đồ án, không phải ngưỡng RFC/OWASP bắt buộc. Kết quả mới ghi `data/experiments/`, evidence tại `evidence/security_lab/`; test tại `backend/tests/security_lab/` theo V4.

> Đây là report template và protocol dựa trên bàn giao TV5. Không điền kết quả đo, biểu đồ hoặc kết luận thực nghiệm khi chưa chạy. Chỉ dùng lab do nhóm sở hữu, tài khoản/Secret giả và Database test riêng.

## 1. Mục tiêu và câu hỏi nghiên cứu

### Bàn giao nhóm A ngày 02/12/2026

- [x] A01: Review TH-01–TH-10 tại D02 với Core/Auth/2FA/models.
- [x] A02: Chốt limiter 5/60/60 account và 30/60/60 IP tại D10.
- [x] A03: Chốt lần sai đạt ngưỡng vẫn verify; request sau nhận 429; không kéo dài block.
- [x] A04: Chốt operation/scope, Disable và invalid challenge IP-only.
- [x] A05: Chốt port Auth/2FA và chữ ký bổ sung TV2 tại D10; tích hợp runtime thuộc nhóm B.
- [x] A06: Có FakeClock, synthetic identity, fixture PostgreSQL riêng; nghiệm thu bằng test_lab_environment.py.
- [x] A07: Chốt đường dẫn, lệnh chạy và protocol tái lập bên dưới.

Fixture: `fake_clock`, `lab_identity`, `lab_db` trong `backend/tests/security_lab/conftest.py`; helper test-only tại `lab_support.py`. Mỗi DB test tạo schema `qa_tv5_<uuid>` từ DDL V3, bỏ GRANT/ROLE/app guard và chuyển mọi object public sang schema riêng. Schema được commit để worker dùng connection/Session riêng nhìn thấy nhau, rồi dọn đúng schema sau test. Các guard kiểm database, role, schema owner và tên schema trước thao tác; không sửa DDL gốc.

Đường dẫn: tests tại `backend/tests/security_lab/`; kết quả thí nghiệm tại `data/experiments/`; bằng chứng tại `evidence/security_lab/`. Chỉ tạo artifact khi có nội dung; giữ các placeholder cũ trong `data/demo/experiments/`.

Chạy từ `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/security_lab/test_lab_environment.py -v --tb=short
```

Unit test dùng FakeClock; fixture PostgreSQL dùng clock thật của DB, không monkeypatch giờ hệ thống. Sau này concurrency dùng `lab_db.session()` riêng cho từng worker. Thí nghiệm đối chứng giữ cùng input/time/config, reset fixture mỗi run, tối thiểu 3 lần. Biến độc lập: limiter bật trong defended harness, offset và window; biến phụ thuộc: checked/blocked/accepted, latency, recovery và false rejection. Không có công tắc tắt defense app chính.

Bằng chứng nghiệm thu môi trường nhóm A: `evidence/security_lab/group_a_environment.txt`: **16 PASS**, Python 3.11.9, pytest 9.2.0, PostgreSQL test thật; kèm UTC, base commit, dirty state và SHA256 các fixture/DDL đã kiểm thử. Kết quả này chỉ xác nhận fixture/guard/clock; không phải kết quả limiter, replay hay 63 case drift.

Câu hỏi chính ĐT16: **Mã OTP sáu số chống được những tấn công nào và không chống được những tấn công nào?**

### Bàn giao nhóm B ngày 03/12/2026

| Mã | Kết quả |
|---|---|
| B01–B02 | Key account/user/IP chuẩn hóa; HMAC-SHA256 có key 32 byte bền vững, cấu hình SecretStr |
| B03–B04 | Upsert + row lock theo cùng thứ tự scope/key; xử lý race row chưa tồn tại |
| B05–B06 | Admission trước verifier; ngưỡng/window/cooldown/reset và Retry-After theo D10 |
| B07 | Challenge/request/IP mới và restart không reset account; success không reset shared IP |
| B08–B09 | Adapter đủ port Auth/2FA, OTP/IP-only; cùng Session/transaction, hỗ trợ savepoint rollback |
| B10 | Startup đã nối adapter cho Login/Setup; Enable/Disable service test PASS. HTTP verify-login còn chờ TV2, activation gate giữ đóng |

Files triển khai: `schemas.py` chứa policy/key/decision; `repository.py` upsert/lock và attempt; `defenses/rate_limiter.py` xử lý policy/HMAC/IP; `service.py` cung cấp SecurityAdapter. `security_logger.py` có audit allowlist tối thiểu để Auth/2FA chạy thật; công việc logging đầy đủ nhóm C còn tiếp tục.

`main.py` khởi tạo adapter từ `SECURITY_IDENTIFIER_HMAC_KEY` tại lifespan; thiếu key thì Auth fail closed, key sai làm startup thất bại với lỗi an toàn. Key local đã được tạo một lần trong `.env` được Git ignore; `.env.example` chỉ có hướng dẫn/placeholder. Khởi động local với `--no-proxy-headers`. Không đổi DDL hoặc tự mở gate `two_factor_activation_ready`.

Kết quả: **266 PASS**, gồm 16 test nhóm A, 28 limiter, 10 tích hợp adapter thật và 212 regression Auth/2FA. Có 1 cảnh báo deprecation TestClient/httpx từ dependencies hiện có; không nâng phiên bản trong nhiệm vụ này. `.venv` thiếu email-validator đã được bổ sung đúng pin 2.4.0; pip check đạt.

Kiểm chứng chính: 12 request cạnh tranh row ban đầu chỉ 5 checked/account; 36 request qua nhiều account chỉ 30 checked/IP; process Python mới vẫn thấy block; giờ được đọc sau khi chờ lock (xác nhận qua pg_blocking_pids); rollback savepoint cho phép ghi lại ENROLLMENT FAILED sau staged SUCCESS. HTTP password login trả 429 có header/body Retry-After bằng nhau và không cấp cookie. Test Disable dùng TOTP session evidence tổng hợp trong DB, không chứng minh route verify-login đã chạy.

Bằng chứng: `evidence/security_lab/group_b_rate_limiter.txt`, có command, UTC, base commit/dirty state và SHA256 mã đã kiểm thử. Đây là acceptance/regression, chưa phải measured experiment trước/sau.

Lệnh đã chạy từ `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/security_lab/ tests/integration/test_auth_service.py tests/integration/test_auth_http.py tests/test_two_factor_setup.py tests/test_two_factor_verify.py tests/integration/test_two_factor_flow.py -q --tb=short
```

Còn lại tại điểm tích hợp B10: TV2 nối `check_otp`/`record_otp`/`record_invalid_challenge` vào transaction verify-login cùng replay/challenge/session/audit; sau QA mới mở gate HTTP Enable. Các GET Security và thực nghiệm thuộc nhóm D/E, chưa triển khai trong nhóm B.

### Bàn giao nhóm C ngày 03/12/2026

| Mã | Kết quả triển khai |
|---|---|
| C01 | Canonical event/outcome/reason có cặp hợp lệ; map alias rõ ngữ cảnh, từ chối tên rate-limit/OTP success mơ hồ |
| C02 | LoginAttempt riêng SecurityLog; record context dùng cùng UUID server và UTC, IP chuẩn hóa |
| C03 | Attempt unique theo request/type; audit lock transaction theo request UUID và kiểm canonical event chống trùng; hỗ trợ savepoint |
| C04 | Chữ ký writer chỉ có trường cho phép; validate identity/time/peer/digest trước ghi DB |
| C05 | Test canary tổng hợp cho injection, body/metadata, dữ liệu bí mật và log/HTTP error không phản chiếu input |
| C06 | Writer không commit; lỗi INSERT audit thật khiến Auth rollback counter/attempt/session, trả lỗi an toàn |
| C07 | IP backend-only, API policy không xuất IP/digest; retention 30 ngày có preview mặc định, batch và rollback |

Mã thay đổi: `defenses/security_logger.py` (taxonomy, validation, duplicate lock), `repository.py` (attempt validation và retention queries), `service.py` (audit/admission context và maintenance entry point), `tests/security_lab/test_security_logging.py` (acceptance nhóm C). Giữ nguyên chữ ký record_event và schema TV6.

`prune_security_logs` chỉ được kiểm thử trong schema QA. Chưa xóa log DB ứng dụng, chưa tạo lịch maintenance, chưa đổi quyền database. Caller maintenance dùng Session/transaction riêng; preview bằng dry_run=True, execute bằng dry_run=False, commit/rollback do caller. API Security nhóm D và verify-login TV2 vẫn chưa triển khai; không coi test logging là kiểm thử hai phần này.

Kết quả nhóm C: **326 PASS trong 180.90s**, gồm 60 test logging mới và 266 test môi trường/limiter/Auth/2FA trước đó chạy cùng suite. Có 1 warning deprecation TestClient/httpx từ dependencies hiện có. HTTP test xác nhận request ID client bị bỏ qua, forwarded header không thay peer IP, audit outage trả 503 an toàn và không cấp cookie. Canary tổng hợp không xuất hiện trong persisted audit, error response hoặc captured application logs.

Minh chứng: `evidence/security_lab/group_c_security_logging.txt`, kèm lệnh, UTC, base commit/dirty state và SHA256 nguồn. Bộ test gọi đúng command regression của nhóm B và tự thu thêm test_security_logging.py. Đây là acceptance/regression, không phải số liệu thí nghiệm đối chứng.

Mục tiêu:
1. Mô tả rủi ro OTP guessing khi server cho phép quá nhiều lần thử.
2. Đánh giá Rate Limiting theo số request được xác minh/bị block trong cùng điều kiện synthetic.
3. Khảo sát Clock Drift và Validation Window ảnh hưởng khả năng chấp nhận OTP hợp lệ.
4. Kiểm tra Replay Protection tuần tự và đồng thời.
5. Phân tích giới hạn: TOTP không tự bảo vệ khỏi phishing/real-time relay, malware, Secret theft, session theft hoặc server compromise.

## 2. Phạm vi và điều kiện an toàn

- Environment: local lab do nhóm sở hữu; không chạy vào website/tài khoản bên ngoài.
- Identity: synthetic users; không dùng email/password/Secret thật.
- Database: `secureauth_test` hoặc test DB cô lập TV6 xác nhận; không dùng `secureauth_dev` cho destructive experiment.
- Network: không nhận URL/IP/host mục tiêu từ request; không tạo scanner/credential-stuffing tool.
- Defense: app chính luôn giữ Rate Limiting, Replay Protection, CSRF và Session checks bật.
- Baseline “before defense” chỉ mô phỏng trong harness riêng, không tắt defense app chính.
- Evidence không có raw OTP, Secret, QR URI, token, password hoặc DB dump nhạy cảm.

## 3. Threat Model tóm tắt

| Threat | Asset | Precondition | Impact | Mitigation / owner |
|---|---|---|---|---|
| OTP guessing | OTP endpoint | Có thể gửi nhiều lần thử | Xác suất đoán tăng theo số lần | Rate Limiting; TV5/TV2/TV6 |
| Replay | Credential/auth flow | OTP đã accept có thể gửi lại cùng step | Reuse OTP hợp lệ | `last_used_time_step` atomic; TV4/TV6 |
| Clock drift | Availability/OTP validation | Client/server clock lệch | False reject hoặc acceptance window rộng | Window giới hạn, đồng bộ giờ; TV1/TV5 |
| Secret leakage | TOTP credential | Secret/QR/log/backup lộ | Attacker sinh OTP | Encryption at rest, no-store/no-log; TV4/5/6 |
| 2FA bypass | Challenge/Session | Challenge bị coi như Session hoặc protected API bỏ qua 2FA | Unauthorized access | Challenge separation, Session evidence; TV2/TV5 |
| Session misuse | Session cookie/token | Cookie/token bị đánh cắp hoặc không revoke | Session hijack | HttpOnly/SameSite/Secure, DB check, revoke; TV2 |
| Information leakage | Logs/API | Raw input/secret/exception lộ | Recon/credential exposure | Safe event/reason codes; TV2/5/6 |

Đây là threat model định tính, không phải kết luận lỗ hổng đã tái hiện.

## 4. Environment record – điền sau khi chạy

| Field | Actual value |
|---|---|
| Run ID | `[điền]` |
| Scenario | `[rate-limit / clock-drift / replay]` |
| Commit SHA | `[điền]` |
| Branch/tag | `[điền]` |
| Run date/time UTC | `[điền]` |
| OS | `[điền]` |
| Python/package versions | `[điền]` |
| PostgreSQL version / DB target | `[điền; xác nhận test DB]` |
| TOTP profile | `[algorithm/digits/period/T0/window]` |
| Iterations | `[điền]` |
| Test fixture identity | `[synthetic identifier only]` |

## 5. Experiment A – OTP Guessing và Rate Limiting

### 5.1 Hypothesis
Cùng một tập synthetic requests trong harness, Rate Limiting server-side làm giảm số lần request được chuyển tới OTP verifier so với baseline harness không giới hạn. Không suy luận rằng toàn bộ rủi ro OTP đã bị loại bỏ.

### 5.2 Protocol
1. Dùng cùng synthetic fixture, tổng request sai, time source và lab config.
2. Chạy baseline trong harness cô lập (không thay đổi defense app chính).
3. Reset test state giữa các run bằng fixture an toàn.
4. Chạy defended harness với policy được TV5 xác nhận.
5. Lặp ít nhất 3 run độc lập theo đề xuất TV5; ghi commit/config/UTC time.
6. Không dùng số minh họa 100 requests/5 checked/95 blocked làm actual.

### 5.3 Policy fields

| Parameter | Value | Status |
|---|---|---|
| Scope | PASSWORD / OTP / ENROLLMENT | Scope split DEC-AUTH-47/75 |
| Failure threshold | Account 5; IP 30 | Chốt TV5 theo D10 v0.2 |
| Observation window | 60s từ lần sai đầu | Chốt; kiểm block trước hết window |
| Block duration | 60s từ lần sai đạt ngưỡng | Request đang block không kéo dài cooldown |
| IP policy | Canonical ASGI peer; local --no-proxy-headers | Không tin forwarding header client |
| Reset policy | Success reset account trong scope đã verify | Không reset shared IP/scope khác/challenge mới |

### 5.4 Results table – intentionally blank

| Run ID | Mode | Total | Checked | Blocked | Accepted | Mean latency ms | p95 ms | Recovery s | Commit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| | Baseline harness | | | | | | | | |
| | Defended harness | | | | | | | | |

Không điền số giả. Block rate = `blocked / total`, phải ghi denominator.

## 6. Experiment B – Clock Drift

### 6.1 Theory
`T = floor((UnixTime - T0) / X)`, website `X=30s`, `T0=0`. Window lớn hơn có thể chấp nhận drift nhiều hơn nhưng làm tăng số time-step được xét. Không chỉnh đồng hồ Windows; truyền timestamp giả lập vào Core.

### 6.2 Matrix từ TV5 V3
- Server time base: `300 + position_in_step`.
- Position: 0, 10, 29 giây.
- Client drift: −60, −30, −15, 0, +15, +30, +60 giây.
- Window: 0, 1, 2.
- Tổng tổ hợp dự kiến: 3 × 7 × 3 = 63.

Đây là số case dự kiến, không phải số case đã chạy. Mỗi case ghi `server_timestamp`, `client_timestamp`, `offset`, `server_step`, `client_step`, `window`, `matched_step`, `accepted`. OTP có thể trùng ngẫu nhiên giữa steps; nếu xảy ra phải ghi rõ, không suy luận sai.

### 6.3 Results table – intentionally blank

| Server position s | Drift s | Window | Server step | Client step | Matched step | Accepted | Run ID |
|---:|---:|---:|---:|---:|---:|---|---|
| | | | | | | | |

### 6.4 Analysis prompts
- Window 0/1/2 chấp nhận drift nào ở từng position?
- False rejection với user hợp lệ thay đổi thế nào?
- Số time-step có thể được chấp nhận tăng ra sao?
- Có OTP trùng giữa hai step không?
- Kết quả phụ thuộc clock source/test fixture không?

## 7. Experiment C – Replay Protection

### 7.1 Protocol
1. Dùng Credential synthetic ENABLED trong test DB.
2. Tạo OTP test ứng với một `matched_step`.
3. Gửi verify lần đầu.
4. Gửi lại cùng OTP/step tuần tự.
5. Gửi hai request đồng thời bằng hai PostgreSQL connections/DB Sessions độc lập.
6. Ghi accepted/rejected, Session count, `last_used_time_step`, transaction outcome; không log OTP/Secret.

### 7.2 Results table – intentionally blank

| Case ID | Mode | Attempts | Accepted | Rejected | Session count | DB state consistent? | Run ID |
|---|---|---:|---:|---:|---:|---|---|
| REPLAY-SEQ | Sequential | | | | | | |
| REPLAY-CONC | Concurrent | | | | | | |

Expected design property: cùng Credential/step tối đa một lần consume thành công. Actual phải xác minh bằng PostgreSQL test.

## 8. Metrics and definitions

| Metric | Definition | Notes |
|---|---|---|
| total | Tổng synthetic requests | Ghi phạm vi |
| checked | Requests thực sự qua verifier | Không đồng nghĩa accepted |
| blocked | Requests bị limiter từ chối trước verifier | Ghi HTTP/status |
| accepted | Requests được xác minh và xử lý thành công | Không phải tổng OTP đúng nếu transaction rollback |
| block_rate | blocked / total | Ghi denominator |
| mean_latency | Trung bình latency | ms, ghi số mẫu |
| p95_latency | Nearest-rank: sorted[ceil(0.95*n)-1] | ms; n=0 thì null; đo monotonic clock |
| recovery_time | Thời gian tới khi thử lại được | s |
| drift_acceptance | Accepted cases / valid cases | Trong ma trận xác định |

## 9. Results summary – chỉ điền sau measured runs

**Không có kết quả thực nghiệm nào được điền trong phiên tạo package này.** Sau khi chạy, ghi Run IDs, commit SHA, bảng raw đã lọc, summary, biểu đồ, ngoại lệ, lỗi môi trường, khác biệt simulation/measured và hạn chế tái lập.

## 10. Threat-to-mitigation discussion

- Rate Limiting giảm số lần thử trực tuyến; không bảo vệ khi Secret/Session bị đánh cắp.
- Replay Protection ngăn reuse step đã tiêu thụ trên server; không ngăn attacker sử dụng OTP trước nạn nhân trong real-time phishing/relay nếu không có phishing-resistant binding.
- Clock synchronization/window cân bằng usability và exposure; window rộng làm tăng tập giá trị được chấp nhận.
- Secret encryption bảo vệ dữ liệu lưu trữ ở mức phù hợp; compromise application/key vẫn có thể làm lộ Secret.
- TOTP là yếu tố sở hữu Secret trên Authenticator; không tự bảo vệ browser session/cookie sau Login.

## 11. Safety checklist
- [ ] Tất cả tài khoản/Secret là synthetic.
- [ ] DB target xác minh là test DB.
- [ ] Không có URL/IP mục tiêu ngoài lab.
- [ ] Defense app chính vẫn bật.
- [ ] Clock giả lập bằng parameter, không đổi OS time.
- [ ] Raw OTP/Secret/token/QR/password không ở logs/results.
- [ ] Mỗi measured run có run ID, commit, config, UTC timestamp.
- [ ] Không dùng số minh họa làm kết quả.

## 12. Sources
- `TV5_Dang_Nhat_Thanh_SecureAuth_Ban_giao_v3.docx`, Threat Model, Rate Limiting, Clock Drift, Replay, Metrics.
- `TV6_01_Nhan_xet_va_thiet_ke_Database_V2_Workflow.docx`, WF01–WF03.
- `TV2_Bai_03_Authentication_Design.docx`, DEC-AUTH-47/73–90/97–100.
- RFC 4226: https://www.rfc-editor.org/rfc/rfc4226
- RFC 6238: https://www.rfc-editor.org/rfc/rfc6238
- OWASP Authentication: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
- OWASP Logging: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
