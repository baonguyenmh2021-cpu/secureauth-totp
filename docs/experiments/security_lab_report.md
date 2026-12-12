# Security Lab Report – TOTP Guessing, Rate Limiting, Clock Drift & Replay

## Cập nhật tích hợp BE-03 — 04/12/2026

- Baseline develop: `7601afc`.
- Nguồn TV5: `383e392`; Group D commit `22e082a`.
- Tích hợp trực tiếp trên `feature/security-lab`.
- Bảo toàn Authentication B10, TOTP BE-01 và Two-Factor BE-02.
- Adapter/logger sử dụng contract B10; Group D giữ 5 GET APIs.
- Targeted regression: 527 passed, 1 warning, 185.01s.
- Full regression: 1093 passed, 1 warning, 208.92s.
- Số test bổ sung: 99.
- DB kiểm thử: secureauth_test, role secureauth_app.

Các đoạn bàn giao trước BE-03 là minh chứng lịch sử.
Interface adapter/audit trong phần đồng bộ TV2-TV5 cũ
không thay thế contract D10 v0.9.

Kết quả trên là QA tích hợp, không phải số liệu measured Group E.
Activation Guard tiếp tục CLOSED; owner review còn chờ.

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D28 |
| Owner | TV5 – Đặng Nhật Thanh |
| Reviewer | TV1, TV2, TV4, TV6 |
| Phiên bản | 0.7 – 04/12/2026 |
| Trạng thái | **A/B/C và phần D đã hoàn thành trong phạm vi lab; TV3 đã đồng ý schema; còn rollout gate và số liệu thực nghiệm E** |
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
| B10 | Startup Login/Setup và Enable/Disable service đã QA; cập nhật 04/12 đã nối HTTP verify-login TV2 với adapter thật. Gate HTTP Enable giữ đóng chờ review rollout |

Files triển khai: `schemas.py` chứa policy/key/decision; `repository.py` upsert/lock và attempt; `defenses/rate_limiter.py` xử lý policy/HMAC/IP; `service.py` cung cấp SecurityAdapter. `security_logger.py` có audit allowlist tối thiểu để Auth/2FA chạy thật; công việc logging đầy đủ nhóm C còn tiếp tục.

`main.py` khởi tạo adapter từ `SECURITY_IDENTIFIER_HMAC_KEY` tại lifespan; thiếu key thì Auth fail closed, key sai làm startup thất bại với lỗi an toàn. Key local đã được tạo một lần trong `.env` được Git ignore; `.env.example` chỉ có hướng dẫn/placeholder. Khởi động local với `--no-proxy-headers`. Không đổi DDL hoặc tự mở gate `two_factor_activation_ready`.

Kết quả: **266 PASS**, gồm 16 test nhóm A, 28 limiter, 10 tích hợp adapter thật và 212 regression Auth/2FA. Có 1 cảnh báo deprecation TestClient/httpx từ dependencies hiện có; không nâng phiên bản trong nhiệm vụ này. `.venv` thiếu email-validator đã được bổ sung đúng pin 2.4.0; pip check đạt.

Kiểm chứng chính: 12 request cạnh tranh row ban đầu chỉ 5 checked/account; 36 request qua nhiều account chỉ 30 checked/IP; process Python mới vẫn thấy block; giờ được đọc sau khi chờ lock (xác nhận qua pg_blocking_pids); rollback savepoint cho phép ghi lại ENROLLMENT FAILED sau staged SUCCESS. HTTP password login trả 429 có header/body Retry-After bằng nhau và không cấp cookie. Test Disable dùng TOTP session evidence tổng hợp trong DB, không chứng minh route verify-login đã chạy.

Bằng chứng: `evidence/security_lab/group_b_rate_limiter.txt`, có command, UTC, base commit/dirty state và SHA256 mã đã kiểm thử. Đây là acceptance/regression, chưa phải measured experiment trước/sau.

Lệnh đã chạy từ `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/security_lab/ tests/integration/test_auth_service.py tests/integration/test_auth_http.py tests/test_two_factor_setup.py tests/test_two_factor_verify.py tests/integration/test_two_factor_flow.py -q --tb=short
```

Ghi nhận ban đầu ngày 03/12: B10 còn chờ TV2 nối OTP-login. **Cập nhật 04/12:** mã đã merge và adapter/logger TV5 đã được đồng bộ; xem mục Đồng bộ TV2 và TV5 bên dưới. Gate HTTP Enable chưa tự mở. Các GET Security và thực nghiệm thuộc nhóm D/E.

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

### Bàn giao mã nhóm D ngày 03/12/2026

| Mã | Trạng thái triển khai và kiểm thử độc lập |
|---|---|
| D01 | PASS: history đúng user, limit 20/max 100, cursor ổn định với timestamp trùng/bản ghi mới; từ chối cursor sai/của user khác/đã xóa |
| D02 | PASS: 7 ngày UTC với ranh giới chính xác; PASSWORD/OTP FAILED riêng, loại ENROLLMENT; BLOCKED distinct UUID; loại user NULL/khác |
| D03 | PASS: ba GET cố định rate-limit/clock-drift/replay đọc artifact fixture hợp lệ; không nhận query path/user_id hoặc chạy lab từ HTTP |
| D04 | PASS: session/challenge, expiry/revocation, trạng thái 2FA, late expiry; xác nhận lock wait thật bằng pg_blocking_pids rồi kiểm lại revocation |
| D05 | PASS: thiếu artifact 404, lỗi DB/file/schema 503 an toàn; từ chối extra fields, duplicate key, nonfinite, quá 1 MiB; không sinh dữ liệu đo |
| D06 | Hoàn thành: schema/OpenAPI đã QA; TV3 đã review và đồng ý theo xác nhận người dùng ngày 04/12; contract hiện hành D10 v0.8 |
| D07 | Hoàn thành: router đăng ký trong main.py/OpenAPI; GET Security được kiểm bằng session từ HTTP OTP-login thật; API lab chỉ đọc artifact cố định đã xuất |

**Rà soát và chạy lại phần D ngày 04/12/2026:** Đối chiếu D01–D07 trong `Nhiem_vu/dsach_nvu.docx` với code/contract hiện hành: đã đáp ứng yêu cầu backend/lab. Chạy lại 82 case D cùng 1 case HTTP OTP-login → GET Security history/statistics → logout, kết quả **83 PASS, 1 warning trong 65.48 giây**. DB cases chỉ dùng secureauth_test và schema QA riêng; artifact là fixture synthetic trong thư mục tạm. Không phát hiện lỗi cần sửa mã ở lượt rà soát này.

Evidence mới: `evidence/security_lab/group_d_recheck_20261204.txt`, gồm đối chiếu từng yêu cầu, lệnh/output thật, UTC, base commit và SHA256 nguồn. D06 hoàn thành dựa trên xác nhận TV3 đồng ý của người dùng; không suy ra approval từ test tự động. Chưa có số liệu E không chặn hoàn thành D: D03 chỉ đọc kết quả đã xuất, D05 quy định trả 404 khi chưa có. Gate HTTP Enable/review rollout không thuộc yêu cầu D01–D07.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/security_lab/test_security_read_api.py tests/security_lab/test_otp_login_integration.py::test_http_verify_session_reads_security_and_logout -q --tb=short
```

Tệp mã: `backend/app/modules/security_lab/{schemas,repository,service,router}.py` và `backend/app/main.py`. Schema trả trường public rõ ràng; query thừa/lặp bị từ chối. History không xuất raw IP, identifier digest, request UUID hoặc user_id. API lab giới hạn file 1 MiB, rows tối đa 10000, từ chối extra fields/duplicate JSON keys/nonfinite numbers. Contract chi tiết và đường dẫn ba artifact cố định tại [D10 phần API đọc](../architecture/security_api.md#4-api-đọc).

**Đã thêm `backend/tests/security_lab/test_security_read_api.py`: 82 case đạt ở lần chạy riêng, 1 warning, 109.79 giây.** DB chỉ là `secureauth_test`, role `secureauth_app`, schema `qa_tv5_<uuid>` riêng theo fixture A; có guard chặn kết nối application engine trong module test D. Artifact fixture nằm trong `tmp_path`, không ghi vào `data/experiments/` và không phải số liệu thí nghiệm E. GET được kiểm tra không thay đổi số lượng 7 bảng nghiệp vụ hoặc gia hạn session.

**Hồi quy cuối: 408 PASS, 1 warning trong 349.74 giây**, gồm 82 case D và 326 case A/B/C cùng Auth/2FA. Lần này ca GET không mutation có kiểm cả bảng limiter. Warning Starlette TestClient/httpx hiện có; không đổi dependency. Các regression TV2/TV4 dùng fixture `qa_connection` của TV6: cũng chỉ `secureauth_test`, schema `qa_v3_<uuid>`, rollback DDL/data. Minh chứng: `evidence/security_lab/group_d_security_api.txt`, có output thật, UTC, môi trường DB đã xác nhận, base commit/dirty state và SHA256 nguồn.

Lệnh hồi quy chạy từ `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/security_lab/ tests/integration/test_auth_service.py tests/integration/test_auth_http.py tests/test_two_factor_setup.py tests/test_two_factor_verify.py tests/integration/test_two_factor_flow.py -q --tb=short
```

Ở lần nghiệm thu D ngày 03/12, TOTP session được dựng bằng evidence synthetic. Cập nhật 04/12 bên dưới đã kiểm thêm session phát hành từ HTTP OTP-login thật. D06 đã hoàn thành sau xác nhận TV3 đồng ý; gate Enable chưa mở. Mã HTTP verify-otp của TV2 và DDL không bị TV5 sửa. Sau kiểm thử, Git đã ghi nhận mã/evidence TV5 trong commit `22e082a`; base commit/dirty state trong evidence phản ánh thời điểm chạy trước commit này.

Các đoạn bàn giao A/B/C/D ngày 02–03/12 phía trên mô tả trạng thái tại thời điểm nghiệm thu; cập nhật sau merge TV2 bên dưới thay thế các ghi chú còn chờ mã OTP-login. Evidence cũ được giữ nguyên, không sửa hash hoặc kết quả lịch sử.

### Đồng bộ TV2 và TV5 ngày 04/12/2026 (snapshot lịch sử trước BE-03)

Base commit sau merge `origin/feature/auth-backend`: `ed24712`. TV2 đã thêm verify OTP bằng TV4, consume challenge và cấp TOTP session trong cùng transaction. TV5 chỉ sửa adapter/logger cùng test/tài liệu; không thay luồng nghiệp vụ TV2 hoặc DDL.

- `check_otp` nhận scope="OTP" mặc định, tương thích cả caller cũ và LoginOtpSecurityPort mới; scope khác bị từ chối.
- `record_otp(user_id=None)` chỉ nhận OTP FAILED/BLOCKED, dùng đúng admission đã có; lookup không xác định vẫn chỉ tính IP. Giữ helper `record_invalid_challenge` cũ.
- OTP_SUCCESS chuẩn hóa thành OTP_VERIFIED, không trùng LOGIN_SUCCESS; OTP_FAILED phân loại thành invalid OTP, replay hoặc invalid challenge theo reason. Allowlist trường/tổ hợp và dedup vẫn giữ.
- Test mới `test_otp_login_integration.py` dùng AuthService/TwoFactorService/SecurityAdapter thật, credential synthetic mã hóa và DB test riêng. Có HTTP verify → me → GET Security → logout bằng session cấp từ OTP thật, thay cho chỉ dựng evidence session trực tiếp.

B10 đã có đủ code TV2 để tích hợp. Gate HTTP Enable vẫn đóng trong lượt đồng bộ này; review rollout trước khi mở. D07 đã kiểm chứng session từ OTP thật trong lab; D06 đã được TV3 đồng ý. Chưa tạo số liệu thực nghiệm E hoặc tự push thay đổi.

**Xác nhận review ngày 04/12/2026:** Người dùng thông báo TV3 đã review và đồng ý schema/API phần D. Ghi nhận D06 hoàn thành; D01–D07 đã hoàn thành trong phạm vi backend/lab theo contract hiện hành. Chưa coi thông báo review là kết quả kiểm thử giao diện frontend hoặc phê duyệt mở gate HTTP Enable.

**Kết quả sau merge: 460 PASS, 1 warning trong 282.68 giây**, gồm 408 case trước đó, 17 case tích hợp mới với adapter TV5/verifier TV4 thật và 35 case OTP flow từ TV2. DB cases chỉ chạy trên secureauth_test trong schema QA cô lập. Các ca mới xác nhận 5 lần sai/account rồi block, 30 challenge lạ/IP rồi block, challenge/adapter mới không reset counter, rollback khi audit lỗi, cạnh tranh cùng challenge chỉ cấp một session và HTTP verify → đọc Security → logout. Warning Starlette/httpx hiện có; không đổi dependency.

Evidence mới: `evidence/security_lab/group_b_otp_integration.txt` ghi output thật, command, UTC, base commit/dirty state và SHA256 nguồn sau merge. B10 đạt phần tích hợp OTP-login trong lab; mở gate Enable và review rollout vẫn là đầu việc riêng. Evidence 266/326/408 PASS trước đó là các snapshot lịch sử, không thay thế bằng chứng sau merge.

Lệnh chạy từ backend giống bộ hồi quy D, thêm `tests/integration/test_auth_flow.py`; pytest tự thu `tests/security_lab/test_otp_login_integration.py` trong thư mục security_lab.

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

## 4. Environment & Provenance Record (Measured Pre-Commit Run)

> Lưu ý provenance: Các số liệu dưới đây được đo trực tiếp trên working tree nhánh `develop` (trước commit, `dirty=true`) tại commit gốc `71250b4aeab706b11e0c6206a0e21fb2715808c6`. Sau khi chủ dự án duyệt và commit mã nguồn, cần chạy lại `backend/scripts/run_security_experiments.py` và `scripts/export_research_evidence.py` trên source sạch để sinh bộ artifact cuối với `dirty=false`.

| Field | Actual value |
|---|---|
| Commit base / Working tree | `71250b4aeab706b11e0c6206a0e21fb2715808c6` (`backend_dirty=true`, `backend_patch_sha256=ad41847bdd8a9d6b9dbdc5ef05f8058ae7d09bf5e2d28dd35ad57ee6903157c3`) |
| Measured at UTC | `2026-12-12T05:32:16Z` (`export_research_evidence.py`) / `2026-12-12T05:32:12Z` (`run_security_experiments.py`, `run_id=4f613e65064a4b479fa783ee48bc28ff`) |
| OS / Runtime | Windows 10 \| Python `3.11.9` |
| Database Target | `PostgreSQL 18.6` (`secureauth_test`, role `secureauth_app`, schema cô lập `qa_tv5_*`) |
| Website TOTP Profile | `SHA1` \| `6 digits` \| `period=30s` \| `T0=0` \| `window=1` (runtime) |
| Artifact CSV/JSON chính | `data/experiments/experiment_summary.json`, `rate_limit_results.csv`, `clock_drift_results.csv`, `replay_results.csv`, `*.json` |
| Báo cáo chứng cứ 20 trang | [research_evidence.md](../report/research_evidence.md) |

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

### 5.4 Kết quả đo theo từng cấp độ (`EXP-01`)

| Cấp độ thực nghiệm | Nguồn | Tổng thử | Qua Verifier | Bị chặn | Tỷ lệ chặn | Độ trễ p95 (ms) | Ghi chú đo thực tế |
|---|---|---:|---:|---:|---:|---:|---|
| Simulation (không phòng thủ) | `simulation` | 20 | 20 | 0 | 0.0% | — | Đối chứng cô lập không có `RateLimiter` |
| Component (`RateLimiter` cô lập) | `measured_component` | 20 | 5 | 15 | 75.0% | 0.0272 / 0.0309 | Microbenchmark component bộ nhớ (`export_research_evidence.py` / `run_security_experiments.py`) |
| HTTP + PostgreSQL (`TestClient`) | `measured_http_db` | 20 | 5 (`401`) | 15 (`429`) | 75.0% | 352.868 (mean 263.083) | `Retry-After=60s`; sau cooldown `+61s` xác minh OTP hợp lệ đạt `HTTP 200`; scope `PASSWORD` & IP threshold `30` độc lập |

- Phân biệt nguồn: độ trễ `~0.03 ms` là component microbenchmark trong RAM; độ trễ `263.083 ms` mean / `352.868 ms` p95 phản ánh luồng đầy đủ `FastAPI` + PostgreSQL row locks (`RateLimitState` -> `User` -> `TotpCredential` -> `AuthChallenge`) + Fernet decryption.
- Biểu đồ: `evidence/security_lab/charts/rate_limit_comparison.svg` & `.png`.

## 6. Experiment B – Clock Drift

### 6.1 Theory
`T = floor((UnixTime - T0) / X)`, website `X=30s`, `T0=0`. Window lớn hơn có thể chấp nhận drift nhiều hơn nhưng làm tăng số time-step được xét. Không chỉnh đồng hồ Windows; truyền timestamp giả lập vào Core.

### 6.2 Thiết kế ma trận nâng cấp (`EXP-02`, 195 tổ hợp)
- Mốc thời gian gốc chia hết chu kỳ 30s: `BASE_PERIOD_START = 1800000000`.
- 5 vị trí trong chu kỳ 30s: `0s` (đầu chu kỳ), `1s` (sát sau ranh giới), `15s` (giữa chu kỳ), `28s` (sát trước ranh giới), `29s` (cuối chu kỳ).
- 13 độ lệch (offset = Client − Server): `-90, -75, -60, -45, -30, -15, 0, +15, +30, +45, +60, +75, +90` giây.
- 3 validation windows được so sánh trong lab: `W0`, `W1` (profile runtime website), `W2`.
- Tổng tổ hợp đo: `5 × 13 × 3 = 195` trường hợp (`data/experiments/clock_drift_results.csv`, chi tiết đầy đủ `server_timestamp`, `client_timestamp`, `period_position_s`, `offset_s`, `server_step`, `client_step`, `window`, `matched_step`, `accepted`).

### 6.3 Kết quả tổng hợp theo cửa sổ (`EXP-02`)

| Window | Tổng thử | Accepted | Rejected | Tỷ lệ chấp nhận trên lưới thử | Độ lệch chấp nhận (trên 5 vị trí) |
|---|---:|---:|---:|---:|---|
| `W0` (±0 step) | 65 | 10 | 55 | 15.38% | `0s` (5/5), `-15s` (3/5 tại pos 15/28/29s), `+15s` (2/5 tại pos 0/1s) |
| `W1` (±1 step — Runtime) | 65 | 30 | 35 | 46.15% | `-30..+30s` (5/5), `-45s` (3/5), `+45s` (2/5) |
| `W2` (±2 steps) | 65 | 50 | 15 | 76.92% | `-60..+60s` (5/5), `-75s` (3/5), `+75s` (2/5); `±90s` từ chối hoàn toàn (0/5) |

- **Trade-off & Cảnh báo khoa học:** Tăng cửa sổ từ `W0 -> W1 -> W2` mở rộng dung sai lệch đồng hồ (tăng số offset biên được chấp nhận), nhưng đồng thời mở rộng tập mã OTP hợp lệ đồng thời từ `1` lên `3` (`W1`) và `5` (`W2`) time-step, làm tăng cơ hội cho tấn công online/relay nếu không có rate limit. **Không suy diễn tỷ lệ `15.38% / 46.15% / 76.92%` trên lưới `-90s..+90s` thành tỷ lệ chấp nhận chung của người dùng thực tế**, vì phân bố clock skew thực tế tập trung quanh `0s` khi bật NTP.
- Biểu đồ: `evidence/security_lab/charts/clock_drift_heatmap.svg/.png` và `clock_drift_window_comparison.svg/.png`.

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

### 7.2 Kết quả phân tách 3 cấp độ (`EXP-03`)

| Cấp độ | Kịch bản kiểm chứng | Tổng thử | Accepted | Rejected | DB / State nhất quán? | Chi tiết quan sát |
|---|---|---:|---:|---:|---|---|
| 1. In-memory simulation | Tuần tự (`sequential`) | 10 | 1 | 9 | N/A (RAM lock) | `replay_experiment.run()` |
| 1. In-memory simulation | Đồng thời (`concurrent`) | 10 | 1 | 9 | N/A (RAM lock) | `replay_experiment.run()` |
| 2. PostgreSQL Repo (`Barrier(4)`) | 4 threads cùng step 100 | 4 | 1 | 3 | Có (`step=100`) | `CredentialRepository.lock_for_user` + `consume_login_step` |
| 3. HTTP Integration | Tái sử dụng OTP Enrollment tại Login (cùng step) | 1 | 0 | 1 | Có | Trả `HTTP 401 INVALID_OTP`, log `OTP_REPLAY_REJECTED` |
| 3. HTTP Integration | Gửi lại Challenge đã tiêu thụ (anonymous replay) | 1 | 0 | 1 | Có | Trả `HTTP 401 INVALID_CHALLENGE` |
| 3. HTTP Integration | Gửi lại OTP step đã tiêu thụ ở challenge mới | 1 | 0 | 1 | Có | Trả `HTTP 401 INVALID_OTP` |
| 3. HTTP Integration | 2 request đồng thời trên cùng Challenge (`Barrier(2)`) | 2 | 1 | 1 | Có (`1` session) | HTTP statuses `[200, 401]`, duy nhất 1 `AuthSession` |
| 3. HTTP Integration | Sự cố ghi `security_logs` (`audit_outage_rollback`) | 1 | 0 | 1 | Có (`0` session, step giữ nguyên) | Trả `HTTP 503 SERVICE_UNAVAILABLE`, challenge chưa consume |

Biểu đồ: `evidence/security_lab/charts/replay_protection_levels.svg` & `.png`. Artifact chi tiết: `evidence/security_lab/replay/exp03_replay_evidence.json`.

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

## 9. Results summary & Provenance

Các kết quả định lượng đã được đo thực tế trên `develop` trước commit (`dirty=true`, commit gốc `71250b4aeab706b11e0c6206a0e21fb2715808c6`), xuất đồng bộ sang `data/experiments/*.csv`, `data/experiments/*.json`, `evidence/security_lab/*` và tổng hợp đầy đủ kèm danh mục >= 20 test case truy vết trong [docs/report/research_evidence.md](../report/research_evidence.md). Sau khi chủ dự án duyệt commit, chạy lại `backend/scripts/run_security_experiments.py` và `scripts/export_research_evidence.py` trên HEAD sạch để ghi nhận artifact cuối `dirty=false`.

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
