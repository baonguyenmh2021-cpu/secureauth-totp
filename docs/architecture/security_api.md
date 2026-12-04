# Security API, Rate Limiting & Logging Contract

> **Cập nhật BE-04 — 05/12/2026 (ICT):** startup readiness đã được tích hợp và qua technical QA (1185 full PASS); D10 v0.9 giữ nguyên contract Security. Các kết quả BE-03 bên dưới là snapshot lịch sử. Chưa có owner sign-off mới, Group E measured artifacts, deployment QA hay activation approval.

### Startup readiness (TV2 phối hợp TV4/TV5)

- Lifespan reset adapter/readiness/guard trước startup; tạo `SecurityAdapter` thật từ HMAC key nếu có, rồi đánh giá canonical Fernet, HMAC và sự khác nhau của raw 32-byte key material. Không sinh hoặc đổi key khi startup.
- HMAC thiếu: không có adapter; HMAC được cung cấp nhưng không hợp lệ: startup thất bại theo hành vi TV5 hiện tại. Fernet thiếu/sai hoặc key material trùng: readiness kỹ thuật không đạt; nếu HMAC hợp lệ, adapter vẫn được khởi tạo. Điều này không đồng nghĩa toàn bộ Auth/2FA bị vô hiệu hóa.
- `technical_ready` chỉ là trạng thái cấu hình và adapter tại runtime, không chứng minh database, QA tổng thể hay giải mã credential lịch sử. `activation_ready` còn cần phê duyệt server-owned; hiện luôn CLOSED vì wiring truyền `False`.
- `finally` reset cả ba state khi shutdown hoặc startup thất bại. Không đưa key/readiness vào Health response. Không thay đổi B10 signatures, counters, logging taxonomy hoặc 5 GET Security/Lab.
- Xem [TV2 BE-04 review](../reviews/TV2_BE04_REVIEW.md).

> **Cập nhật BE-03 — 04/12/2026:** Tích hợp Group D trên
> baseline B10 + BE-01 + BE-02 (`7601afc`).
> Targeted regression: 527 PASS; full regression: 1093 PASS.
> Các kết quả trước BE-03 là snapshot lịch sử.
> Chưa nghiệm thu Group E, deployment hoặc mở activation gate.

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D10 |
| Owner | TV5 – Đặng Nhật Thanh |
| Phiên bản | 0.9 – 04/12/2026 |
| Trạng thái | BE-03 technical QA PASS; owner review pending; activation CLOSED |
| Phối hợp | TV2 Auth, TV4 2FA, TV6 Database, TV3 Frontend |

**Review TV3 ngày 04/12/2026:** Theo xác nhận của người dùng, TV3 đã review và đồng ý schema/API phần D. D06 hoàn thành. Xác nhận này áp dụng contract giao tiếp frontend/backend; không thay thế kiểm thử giao diện frontend, kết quả thực nghiệm E hoặc review mở activation gate.

**Kiểm lại phần D ngày 04/12/2026:** 83 PASS, 1 warning trong 65.48 giây (82 case D + 1 HTTP OTP/session/Security/logout). Đối chiếu D01–D07: đủ yêu cầu backend/lab, không cần sửa mã. Evidence `evidence/security_lab/group_d_recheck_20261204.txt`; chỉ dùng DB test và fixture artifact synthetic. Kết quả đo phần E và rollout gate là công việc riêng.

**QA sau merge 04/12/2026:** 460 PASS, 1 warning trong 282.68 giây trên môi trường DB test (408 trước đó + 17 tích hợp TV2/TV5 thật + 35 OTP flow TV2). Evidence `evidence/security_lab/group_b_otp_integration.txt`. B10 đã đạt tích hợp OTP-login trong lab; gate HTTP Enable vẫn đóng để review rollout. Các số liệu 326/408 trong các mục bàn giao dưới đây là snapshot trước merge.

## Quyết định TV5 ngày 02/12/2026

Áp dụng các quyết định dưới đây thay cho phương án TV5 cũ trong D02/D25/D28 và bàn giao v3. Ngưỡng là lựa chọn của đồ án dựa trên RFC 6238 và OWASP.

| Nội dung | Chốt thực hiện |
|---|---|
| Account/identifier | 5 lần sai trong 60s; chặn 60s từ lần sai thứ 5 |
| IP bổ sung | 30 lần sai trong 60s; chặn 60s khi đạt ngưỡng |
| Scope | PASSWORD, OTP, ENROLLMENT độc lập |
| Enable / Disable | PASSWORD + ENROLLMENT / PASSWORD + OTP |
| Reset | Thành công reset account trong scope; không reset IP dùng chung hoặc bằng challenge mới |
| Khi đang chặn | 429 + Retry-After; không verify, tăng counter hoặc kéo dài block |
| Transaction | PostgreSQL row locks; service nghiệp vụ sở hữu commit/rollback |
| Logging | Attempt riêng event; UUID server; không ghi dữ liệu xác thực bí mật |
| Lab | DB test riêng; 3 run đối chứng; drift 63 tổ hợp; replay tuần tự/đồng thời |
| Đầu ra | tests/security_lab/, data/experiments/, evidence/security_lab/ |

## 1. Rate limiter

- Window `[first_failure, first_failure + 60s)`. Lần sai đạt ngưỡng vẫn trả lỗi xác thực; lần tiếp theo trong block trả 429. Kiểm active block trước hết window; hết block/window thì reset theo policy.
- Account và IP đều phải được phép. SUCCESS chỉ reset account thuộc scope đã verify; đổi IP, logout, restart hoặc challenge mới không xóa account state. Lỗi hệ thống không tính là sai xác thực.
- `Retry-After = max(1, ceil(max(active_blocked_until) - now))`; body/header bằng nhau. Allowed gate có retry_after=None.
- PASSWORD dùng `identifier:<HMAC-SHA256>` từ username chuẩn hóa Auth, kể cả user chưa tồn tại; OTP/ENROLLMENT dùng `user:<id>`. Mỗi scope bổ sung `ip:<canonical_ip>`.
- HMAC input là UTF-8 `secureauth:identifier:v1:` nối username; key `SECURITY_IDENTIFIER_HMAC_KEY` gồm 32 random bytes mã hóa Base64URL, bền vững và độc lập Fernet. Thiếu/sai key thì fail closed; rotation phải giữ được counter/block đang hiệu lực.
- IP lấy ASGI peer; chuẩn hóa IPv4-mapped IPv6 về IPv4. Local chạy `--no-proxy-headers`; forwarded headers chỉ dùng khi có allowlist proxy và test spoofing.
- Challenge không hợp lệ dùng OTP IP-only, ghi OTP attempt user_id=NULL; không tin user ID client hoặc bổ sung user key sau lock.

## 2. Adapter và transaction

Adapter tại `security_lab/service.py`, dùng limiter/logger/repository TV5 và các port Auth/2FA hiện có:

| Method | Trách nhiệm |
|---|---|
| check_password | Khóa/kiểm PASSWORD identifier + IP, trả PasswordGate |
| record_password | Cập nhật state và ghi PASSWORD attempt |
| check_reauth | Khóa hợp PASSWORD + scope OTP/ENROLLMENT, trả ReauthGates |
| record_otp | Cập nhật state và ghi OTP/ENROLLMENT attempt |
| record_event | Ghi audit theo allowlist |
| check_otp | Bổ sung cho TV2 login OTP; user_id=None chỉ kiểm IP |
| record_invalid_challenge | Bổ sung cho TV2; cập nhật OTP IP-only và attempt |

Giữ contract B10 của AuthSecurityPort, LifecycleSecurityPort và LoginOtpSecurityPort. check_otp chỉ nhận user_id và context; scope OTP được xác định nội bộ, không nhận tham số scope.

Chữ ký adapter hiện đã triển khai cho TV2:

```python
def check_otp(self, db: Session, *, user_id: int | None,
              context: RequestContext) -> PasswordGate: ...

def record_invalid_challenge(self, db: Session, *, context: RequestContext,
                             outcome: Literal["FAILED", "BLOCKED"]) -> None: ...
```

`record_invalid_challenge` cần admission IP-only của `check_otp(user_id=None)` trong cùng transaction. Challenge lỗi trả INVALID_CHALLENGE hoặc RATE_LIMITED; không có outcome SUCCESS. Scope re-auth: setup dùng PASSWORD, enable dùng PASSWORD + ENROLLMENT, disable dùng PASSWORD + OTP; status/cancel không tiêu thụ lượt verify.

Challenge chưa xác định sử dụng `record_invalid_challenge()` sau admission IP-only. `record_otp()` yêu cầu user_id hợp lệ. Nếu account đã xác định biến mất sau admission, AuthService rollback root transaction qua `_OtpAdmissionLost`; không đổi admission hoặc ghi stale FK.

Deduplicate/sort keys theo `(scope, scope_key)`; với từng key, upsert rồi SELECT FOR UPDATE theo cùng thứ tự. Khóa chung: RateLimit → User → Credential → Challenge → Session. Lấy giờ UTC mới bằng clock_timestamp() sau lock, giữ khóa tới outer commit/rollback. Admission context gắn transaction + request UUID; record phải có admission, không tăng counter hai lần cho cùng request/type; dọn context cuối transaction.

Re-auth khóa cả hai scope trước; password blocked/sai chỉ ghi PASSWORD outcome, không tính OTP chưa chạy là failed. Password thành công mới xử lý OTP gate/verifier. Failure nghiệp vụ commit counter/log; lỗi hệ thống rollback; commit bất định không auto retry/cấp cookie. Adapter/repository không tự commit/rollback/close Session.

Replay dùng chung credential last_used_time_step, chỉ nhận step mới hơn. TV2/TV4 bảo đảm step, challenge, session và audit nhất quán; kiểm tra expiry sau lock và trước hoàn tất, rollback success mutation một phần khi lỗi muộn.

## 3. Security logging

- Attempt: PASSWORD/OTP/ENROLLMENT; outcome SUCCESS/FAILED/BLOCKED; unique `(request_id, attempt_type)`.
- Event bám code: REGISTER_SUCCESS/FAILED; PASSWORD_SUCCESS/FAILED/BLOCKED; OTP_CHALLENGE_ISSUED; CHALLENGE_REJECTED; OTP_VERIFICATION_FAILED/OTP_REPLAY_REJECTED/OTP_BLOCKED; LOGIN_SUCCESS/LOGOUT_SUCCESS; TWO_FACTOR_SETUP/CANCEL/ENABLE/DISABLE. Tên ghép trong danh sách này viết đầy đủ theo prefix, ví dụ REGISTER_FAILED và TWO_FACTOR_ENABLE.
- record_password/record_otp chỉ ghi attempt; service gọi record_event cho từng semantic event. Tên legacy phải map sang canonical, không phát thêm alias. LOGIN_SUCCESS chỉ được commit cùng session.
- Dùng trường model hiện có, allowlist event/reason phía server. Không ghi password/hash, OTP, secret/ciphertext, QR URI, token/digest token, key, body hoặc exception text.
- Retention local attempt/audit 30 ngày UTC; API không xuất IP/digest. Cleanup triển khai riêng, không xóa limiter state còn hiệu lực.

### Hợp đồng logging nhóm C ngày 03/12/2026

- Writer chỉ nhận user_id nội bộ, UUID server, canonical peer IP, thời gian có timezone và event/outcome/reason theo allowlist cặp hợp lệ. Chuẩn hóa thời gian UTC; không có tham số body/metadata/password/OTP/secret/token.
- Tên cũ LOGIN_FAILED/LOGIN_PASSWORD_FAILED → PASSWORD_FAILED; CHALLENGE_CREATED/OTP_REQUIRED → OTP_CHALLENGE_ISSUED; OTP_FAILED → OTP_VERIFICATION_FAILED; TOTP_ENABLED/2FA_ENABLED → TWO_FACTOR_ENABLE; TOTP_DISABLED/2FA_DISABLED → TWO_FACTOR_DISABLE. CHALLENGE_EXPIRED → CHALLENGE_REJECTED + INVALID_CHALLENGE; reason REPLAY → OTP_REPLAY.
- RATE_LIMIT_TRIGGERED/RATE_LIMIT_BLOCKED thiếu scope vẫn bị từ chối. B10 ghi LOGIN_SUCCESS khi OTP-login thành công; không phát thêm OTP_SUCCESS/OTP_VERIFIED. AuthService ghi trực tiếp CHALLENGE_REJECTED, OTP_VERIFICATION_FAILED, OTP_REPLAY_REJECTED hoặc OTP_BLOCKED theo kết quả nghiệp vụ. AMBIGUOUS trả INVALID_OTP và audit OTP_VERIFICATION_FAILED; không cấp session hoặc consume challenge.
- Mỗi root transaction chỉ có một audit request UUID/IP. Khi có admission, audit phải cùng RequestContext. Attempt giữ unique(request_id,attempt_type); event khác nhau trong cùng request được phép, cùng canonical event bị từ chối.
- Với READ COMMITTED theo engine hiện tại, writer lấy pg_advisory_xact_lock theo SHA256 namespace + request UUID rồi kiểm tra request_id/event_type trước INSERT. Caller giữ thứ tự khóa nghiệp vụ và User anchor; không lấy thêm limiter key sau audit hoặc tái sử dụng UUID cho request khác. Mỗi write lấy lại khóa để an toàn khi savepoint rollback. Root commit/rollback dọn binding; nested rollback không mất context.
- Chống event trùng áp dụng khi mọi writer dùng adapter TV5; không bổ sung UNIQUE DDL hoặc bảo vệ trước SQL ghi trực tiếp ngoài adapter. Lỗi writer phải propagate để outer service rollback; không tự commit hoặc fallback ghi dữ liệu nhạy cảm ra console/file.
- Retention entry point: `prune_security_logs(db, dry_run=True, batch_size=1000)` trong service.py. Chỉ dùng transaction PostgreSQL riêng, không đang admission/audit. Preview mặc định; execute chỉ khi truyền dry_run=False; tối đa batch_size mỗi bảng, batch_size 1–1000, SKIP LOCKED, caller commit/rollback. Chỉ xóa attempt/event có timestamp **nhỏ hơn** DB clock trừ 30 ngày; giữ đúng mốc 30 ngày và mọi limiter state/session/credential/user.
- Chưa tự chạy cleanup trên DB ứng dụng và chưa tạo lịch tự động. TV6 điều phối maintenance và quyền role; backend được đọc audit để xử lý, giao diện chỉ trả event_type/created_at/outcome/reason của user hiện tại khi nhóm D triển khai. Raw IP và identifier digest không xuất qua API lịch sử hoặc lab artifacts.

Tham chiếu: [OWASP Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#data-to-exclude), [PostgreSQL 18 advisory locks](https://www.postgresql.org/docs/18/explicit-locking.html#ADVISORY-LOCKS). Retention 30 ngày là quyết định local của đồ án.

## 4. API đọc

Mọi GET yêu cầu session đầy đủ; user lấy từ session. Lỗi theo Auth: code/message/request_id, X-Request-ID, Cache-Control:no-store.

| GET /api/... | Kết quả |
|---|---|
| security/history | items gồm event_type, created_at, outcome, reason; next_cursor |
| security/statistics | period_days=7, login_success, login_failed, otp_failed, rate_limited |
| lab/results/rate-limit | source, run_id, commit, config, before/after(total,checked,blocked,accepted), p95_ms, measured_at |
| lab/results/clock-drift | source, run_id, commit, config, rows(server_time,client_time,window,matched_step,accepted), measured_at |
| lab/results/replay | source, run_id, commit, config, rows(case_id,attempts,accepted,rejected), measured_at |

History: limit 20, tối đa 100; sort `(created_at DESC,id DESC)`, cursor boundary được kiểm tra và luôn lọc user_id. Input sai trả 422. Statistics dùng `[UTC_now-7days, UTC_now)`: login_success từ LOGIN_SUCCESS event; login_failed từ PASSWORD FAILED attempt; otp_failed từ OTP FAILED (gồm replay, loại ENROLLMENT); rate_limited đếm request UUID có BLOCKED. Không đếm trùng hoặc gán user cho attempt NULL bằng input chưa xác thực.

Lab chỉ đọc ba artifact synthetic cố định; thiếu trả 404 LAB_RESULT_NOT_FOUND, artifact hỏng trả 503. Rate-limit/status để sau MVP.

### Triển khai nhóm D ngày 03/12/2026

Đã thêm 5 GET trong `app/modules/security_lab/router.py` và đăng ký tại `app/main.py`. D01–D05 đã đạt **82 trường hợp kiểm thử độc lập** trên `secureauth_test`; dùng session/tài khoản và artifact synthetic, không gọi DB ứng dụng hoặc tạo kết quả thí nghiệm thật. TV3 đã review và đồng ý schema/API phần D theo xác nhận của người dùng ngày 04/12. Bộ D ngày 03/12 dùng session TOTP tổng hợp; cập nhật 04/12 đã bổ sung HTTP verify-login thật rồi dùng session đó đọc history/statistics và logout, trong bộ 460 PASS nêu đầu tài liệu.

Hồi quy chung đạt **408 PASS, 1 warning trong 349.74 giây** (82 D + 326 trước đó). Minh chứng `evidence/security_lab/group_d_security_api.txt` ghi môi trường, command/output và hash nguồn; toàn bộ DB cases dùng secureauth_test trong schema QA cô lập. Warning Starlette/httpx hiện có không làm test thất bại.

- Dùng cookie theo `AuthHttpPolicy`, kiểm tra SessionService và challenge evidence; challenge token, session hết hạn/revoked hoặc auth_level không khớp trạng thái credential bị từ chối 401. User/admin đều chỉ đọc lịch sử và thống kê của chính mình.
- Khóa theo User → Credential → Session, resolve lại sau khi chờ lock và kiểm expiry sau thao tác đọc. Không cấp/gia hạn session hoặc thay đổi limiter/log trong GET. Cơ chế đồng bộ dựa trên các writer TV2/TV4 tuân thủ cùng thứ tự khóa.
- Query chỉ cho `limit` và `cursor` ở history; các GET khác không nhận query. Từ chối query lặp, tham số lạ (kể cả `user_id`, `path`, `url`) bằng 422 sau khi xác thực. Lỗi validation dùng envelope Auth đã làm sạch; không trả lại input.
- `next_cursor` là chuỗi opaque base64url của boundary `(UTC timestamp,id)`. Boundary phải còn tồn tại và thuộc user hiện tại; cursor sai, của user khác hoặc đã bị retention xóa trả 422. UI bỏ cursor và tải lại trang đầu. Item không trả ID, request UUID, IP, digest hoặc user_id.
- History chỉ xuất taxonomy được logger chấp nhận; gặp event/reason ngoài contract thì fail closed với 503. Thống kê lấy một mốc giờ DB, một câu SQL cho cả bốn bộ đếm để cùng snapshot. `rate_limited` đếm DISTINCT UUID từ cả BLOCKED attempt và event; UUID NULL không được tính. OTP FAILED đã bao gồm replay khi nghiệp vụ ghi attempt FAILED; không cộng replay event lần nữa.
- Response/lỗi đều qua AuthRoute, có `Cache-Control: no-store` và `X-Request-ID` do server tạo. Không nhận request UUID hay IP từ forwarding header của client.

#### Schema kết quả bàn giao cho TV3 và phần E

Ba artifact JSON mới sẽ nằm trong `data/experiments/` tại repository root. API không đọc CSV/placeholder cũ trong `data/demo/experiments/` và không tự chạy lab. Chưa tạo artifact khi chưa có số liệu đo.

| GET suffix | Tệp cố định | Payload riêng |
|---|---|---|
| rate-limit | rate_limit_results.json | before, after, p95_ms |
| clock-drift | clock_drift_results.json | rows gồm server_time, client_time, window, matched_step, accepted |
| replay | replay_results.json | rows gồm case_id, attempts, accepted, rejected |

Schema Pydantic được công bố trong OpenAPI. Mọi object đều từ chối trường ngoài schema; không có trường metadata/body tùy ý.

| Trường chung | Kiểu và ý nghĩa |
|---|---|
| source | `simulation` hoặc `measured` |
| run_id | 1–64 ký tự ASCII chữ/số/gạch dưới/gạch nối; bắt đầu bằng chữ/số |
| commit | Full SHA Git 40 ký tự hex viết thường |
| measured_at | ISO datetime có timezone UTC; dùng cả cho thời điểm tạo simulation |
| component | `simulation`, `core_totp`, `rate_limiter`, `two_factor_service`, `auth_http`; phải khớp source |
| dirty, patch_sha256 | dirty mặc định false; khi true bắt buộc SHA256 patch 64 hex; khi false hash phải null |
| config.profile | algorithm=SHA1, digits=6, period=30, t0=0, window=0..2 |
| config.policy | account_failures=5, ip_failures=30, window_seconds=60, block_seconds=60 |
| config.iterations | Số lượt lặp của cấu hình, integer 1..1000000; ý nghĩa cụ thể ghi trong báo cáo run |

`before`/`after` gồm số nguyên không âm `total`, `checked`, `blocked`, `accepted`; checked+blocked=total, accepted≤checked. Hai mode cùng total, baseline blocked=0. `p95_ms` là latency request của defended harness, số hữu hạn ≥0 hoặc null khi chưa đo; phần E tính nearest-rank. Mỗi artifact mô tả một run; báo cáo phần E tổng hợp tối thiểu 3 run độc lập.

Drift row dùng Unix seconds nguyên không âm; window 0..2; matched_step là integer ≥0 hoặc null, accepted tương ứng với matched_step khác null. Replay case_id là `sequential` hoặc `concurrent`; accepted+rejected=attempts. Tối đa 10000 rows và tối thiểu 1 row mỗi artifact dạng rows.

Reader giới hạn 1 MiB, kiểm file thường, từ chối symlink, JSON trùng key, số không hữu hạn, schema sai và trường thừa. File thiếu trả 404 `LAB_RESULT_NOT_FOUND`; file hỏng/không đọc được trả 503 `SERVICE_UNAVAILABLE`. Không trả nội dung file lỗi hoặc đường dẫn ra client. Phần E phải xuất nguyên tử và chỉ chứa dữ liệu synthetic được phép; reader không chứng nhận tính đúng của phép đo chỉ từ metadata.

UI TV3: 401 yêu cầu đăng nhập lại; 404 lab hiển thị “Chưa có dữ liệu”; history rỗng là `items: []`, `next_cursor: null`; statistics không có dữ liệu trả bốn bộ đếm 0; 503 hiển thị dịch vụ tạm thời chưa sẵn sàng. Không có quyền admin đọc chéo user trong MVP này.

## 5. Thực nghiệm và nghiệm thu

- Baseline/defended dùng cùng input/fake clock, ít nhất 3 run độc lập; app chính giữ defenses. Drift: positions 0/10/29 × offsets −60/−30/−15/0/15/30/60 × windows 0/1/2. Replay concurrency dùng PostgreSQL connections/Sessions riêng.
- Core int/None được báo MATCHED/NO_UNIQUE_MATCH; chỉ tách NO_MATCH/AMBIGUOUS khi TV1 có typed result. App giữ SHA1/6 digits/30s/T0=0/window ±1.
- simulation cho mô hình/mock; measured phải nêu tầng component thật, run_id, full commit, UTC time, config, iterations. Dirty tree kèm dirty=true/patch hash. Latency dùng monotonic; p95 nearest-rank; chưa đo hoặc mẫu số 0 dùng null. Export atomic, raw/summary khớp và không chứa bí mật.
- [x] Triển khai limiter/adapter, HMAC và audit tối thiểu phục vụ Auth/2FA.
- [x] Test ngưỡng, cooldown, scope, process restart, initial-row race, concurrency, canonical IP và rollback.
- [x] Nối startup adapter; tích hợp service Login/Setup/Enable/Disable, kiểm late expiry/audit failure.
- [x] Triển khai 5 GET Security/Lab, public schema và đăng ký router; cập nhật bản bàn giao TV3.
- [x] Kiểm thử độc lập D01–D05: 82 case, gồm phân quyền/cursor/thống kê/artifact/error/session/lock wait.
- [x] TV3 đã review/đồng ý schema nhóm D theo xác nhận người dùng ngày 04/12; session từ HTTP OTP-login TV2 đã được kiểm trong lab.
- [x] TV2 đã cung cấp verify-login/challenge consumption/TOTP session; TV5 đã đồng bộ signature và canonical audit, có test tích hợp adapter thật.
- [ ] Activation gate HTTP Enable vẫn đóng; review rollout/QA trước khi mở. Kiểm proxy deployment khi triển khai.
- [ ] Xuất ba scenario, evidence thật và báo cáo; review liên module trước merge.

Nguồn: [RFC 6238 §5.2](https://www.rfc-editor.org/rfc/rfc6238.html#section-5.2), [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#login-throttling), [OWASP Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#data-to-exclude); PROJECT_STRUCTURE V4 và port Auth/2FA hiện có.
