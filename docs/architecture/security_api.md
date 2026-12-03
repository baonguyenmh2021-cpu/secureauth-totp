# Security API, Rate Limiting & Logging Contract

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D10 |
| Owner | TV5 – Đặng Nhật Thanh |
| Phiên bản | 0.4 – 03/12/2026 |
| Trạng thái | Limiter/adapter/logging đã triển khai; regression 326 PASS; HTTP verify-login/API Security còn chờ tích hợp |
| Phối hợp | TV2 Auth, TV4 2FA, TV6 Database, TV3 Frontend |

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

Giữ chữ ký hiện có của AuthSecurityPort/LifecycleSecurityPort. Hai method bổ sung nhận cùng db/context; check_otp nhận user_id, trả PasswordGate; record_invalid_challenge nhận outcome. Không duy trì thêm public interface begin_attempt/finish_attempt song song.

Chữ ký bổ sung đã chốt cho bước tích hợp TV2 (chưa phải implementation):

```python
def check_otp(self, db: Session, *, user_id: int | None,
              context: RequestContext) -> PasswordGate: ...

def record_invalid_challenge(self, db: Session, *, context: RequestContext,
                             outcome: Literal["FAILED", "BLOCKED"]) -> None: ...
```

`record_invalid_challenge` cần admission IP-only của `check_otp(user_id=None)` trong cùng transaction. Challenge lỗi trả INVALID_CHALLENGE hoặc RATE_LIMITED; không có outcome SUCCESS. Scope re-auth: setup dùng PASSWORD, enable dùng PASSWORD + ENROLLMENT, disable dùng PASSWORD + OTP; status/cancel không tiêu thụ lượt verify.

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
- RATE_LIMIT_TRIGGERED/RATE_LIMIT_BLOCKED và OTP_SUCCESS thiếu ngữ cảnh nghiệp vụ nên bị từ chối; caller phải gửi canonical event theo operation. Thêm UNAUTHORIZED_ACCESS FAILED với reason UNAUTHENTICATED/FORBIDDEN cho API bảo vệ ở nhóm D.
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

## 5. Thực nghiệm và nghiệm thu

- Baseline/defended dùng cùng input/fake clock, ít nhất 3 run độc lập; app chính giữ defenses. Drift: positions 0/10/29 × offsets −60/−30/−15/0/15/30/60 × windows 0/1/2. Replay concurrency dùng PostgreSQL connections/Sessions riêng.
- Core int/None được báo MATCHED/NO_UNIQUE_MATCH; chỉ tách NO_MATCH/AMBIGUOUS khi TV1 có typed result. App giữ SHA1/6 digits/30s/T0=0/window ±1.
- simulation cho mô hình/mock; measured phải nêu tầng component thật, run_id, full commit, UTC time, config, iterations. Dirty tree kèm dirty=true/patch hash. Latency dùng monotonic; p95 nearest-rank; chưa đo hoặc mẫu số 0 dùng null. Export atomic, raw/summary khớp và không chứa bí mật.
- [x] Triển khai limiter/adapter, HMAC và audit tối thiểu phục vụ Auth/2FA.
- [x] Test ngưỡng, cooldown, scope, process restart, initial-row race, concurrency, canonical IP và rollback.
- [x] Nối startup adapter; tích hợp service Login/Setup/Enable/Disable, kiểm late expiry/audit failure.
- [ ] TV2 nối HTTP verify-login và QA trước khi mở activation gate; kiểm proxy deployment và phân quyền API đọc khi triển khai.
- [ ] Xuất ba scenario, evidence thật và báo cáo; review liên module trước merge.

Nguồn: [RFC 6238 §5.2](https://www.rfc-editor.org/rfc/rfc6238.html#section-5.2), [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#login-throttling), [OWASP Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#data-to-exclude); PROJECT_STRUCTURE V4 và port Auth/2FA hiện có.
