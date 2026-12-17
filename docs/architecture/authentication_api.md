> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# SecureAuth-TOTP — Authentication API Contract

**Phiên bản:** 1.1 — 30/11/2026, Draft đồng bộ từ baseline Bài 03.2–03.3 đến DEC-AUTH-100.
**Owner:** TV2; **Reviewer:** TV3/TV4/TV5/TV6; **ID:** D04.

> Revision 1.1: giữ 5 endpoint, 12 classes + 1 union và 24 TC-SCH dự kiến; cập nhật phụ thuộc Bài 03.4–03.8, không thay wire contract.  
**Trạng thái:** Đã chốt thiết kế TV2; chờ xác nhận tích hợp TV3/TV4/TV5/TV6. Chưa nghiệm thu code/test.  
**Đường dẫn repo:** `docs/architecture/authentication_api.md`.

Nguồn nội bộ: `authentication_requirements.md` v1.0 (D05 đồng bộ v1.1) (DEC-01–54, BR, SPEC, UC, AC), `PROJECT_STRUCTURE.md` (mục cấu trúc, hợp đồng tích hợp, API), `secureauth_schema_v2.sql` (DDL đề xuất) và DEC-AUTH-55–72 đã chốt trong Bài 03. Không sửa các nguồn gốc trong lần bàn giao này. Khi xung đột với bản kiến trúc cũ, dùng các quyết định TV2 mới nhất trong phạm vi Authentication; phối hợp owner cập nhật tài liệu chung trước tích hợp.

## 1. Phạm vi và quy ước truyền tải

- Backend FastAPI; Frontend React/TypeScript dùng Vite proxy và Axios base URL `/api`. Development browser origin `http://localhost:5173`, backend `http://127.0.0.1:8000`. Production HTTPS, ưu tiên same-origin.
- Đúng 5 endpoint của TV2, không thêm API 2FA/QR/Lab. TV4 sở hữu API quản lý 2FA, TV5 sở hữu API Security/Lab.
- POST bắt buộc `Content-Type: application/json` (có thể có tham số media type hợp lệ), JSON object, `X-CSRF-Guard: 1` và `Origin` thuộc allowlist chính xác; từ chối Origin thiếu/null/không được phép. Header cố định không phải secret/token CSRF. Không bật CORS tùy tiện. GET `/me` không cần custom CSRF header, không thay đổi trạng thái.
- Mọi response Authentication có `Cache-Control: no-store` và `X-Request-ID` UUID do server tạo; Error body có cùng request_id. Không tin Request ID, IP forwarded hoặc user ID do Client tự khai; xác định IP theo cấu hình trusted proxy đã thống nhất với TV5/TV6.
- JSON dùng snake_case; ID user là chuỗi số thập phân dương (BIGINT phía DB/Python); Client không ép về JS Number. Password, OTP, token không lưu Web Storage hoặc Log. `challenge_id` ngoài API là token opaque, không phải khóa chính số trong DB.
- Chỉ cấp cookie sau commit xác nhận thành công. Không phản chiếu body, stack trace, bí mật hoặc SQL trong lỗi. Không coi 503 là đã logout.

## 2. Danh sách API và quyền truy cập

| API | Method và path | Request | Success | Điều kiện |
|---|---|---|---|---|
| API-AUTH-01 | POST /api/auth/register | RegisterRequest | 201 RegisterResponse | Không có session hợp lệ; CSRF |
| API-AUTH-02 | POST /api/auth/login | LoginRequest | 200 LoginResponse | Không có session hợp lệ; CSRF; PASSWORD limiter |
| API-AUTH-03 | POST /api/auth/verify-otp | VerifyOTPRequest | 200 AuthenticatedResponse | Không có session hợp lệ; CSRF; Challenge và OTP limiter |
| API-AUTH-04 | GET /api/auth/me | Không body/query nghiệp vụ | 200 CurrentUserResponse | Session hợp lệ |
| API-AUTH-05 | POST /api/auth/logout | LogoutRequest | 204, không body | CSRF; session có thể không tồn tại/hết hạn |

OTP_PENDING không phải role hoặc session. Chỉ xác định quyền Verify OTP từ token Challenge hợp lệ. Register/Login không phân biệt Guest và OTP_PENDING nếu không có session hợp lệ. Không dùng UI thay thế backend RBAC.

## 3. Request Schemas

`backend/app/modules/auth/schemas.py`: 4 request classes, 4 success response classes, 4 error classes, 1 Union; Pydantic v2 strict, extra=forbid. Các validator không truy vấn DB. Kiểm tra raw input là string trước chuẩn hóa; không dùng coercion. Các giới hạn tính theo ký tự Python, không theo byte; không cắt ngắn.

| ID / model | Field | Type và validation |
|---|---|---|
| SCH-AUTH-01 RegisterRequest | username | string; trim hai đầu; fullmatch `[A-Za-z0-9_]{3,50}` trước lowercase; lưu lowercase |
| | email | string; trim/lowercase, EmailStr + kiểm tra địa chỉ đơn (không display name), tối đa 254 ký tự sau chuẩn hóa; không xác minh sở hữu/DNS |
| | password | SecretStr; 15–128 ký tự, giữ nguyên Unicode/khoảng trắng; không trim, lowercase, normalize hoặc ép tổ hợp |
| SCH-AUTH-02 LoginRequest | username | như Register |
| | password | SecretStr; 1–128 ký tự; giữ nguyên; không áp lại min 15 |
| SCH-AUTH-03 VerifyOTPRequest | challenge_id | string; fullmatch `[A-Za-z0-9_-]{43}`, không trim; token sinh từ 32 byte ngẫu nhiên, SHA-256 digest lưu DB |
| | otp | string; fullmatch `[0-9]{6}`; không trim/coerce; giữ số 0 đầu |
| SCH-AUTH-04 LogoutRequest | — | bắt buộc JSON object `{}`, không field khác |

Tất cả field liệt kê bắt buộc, không null. `confirm_password` chỉ FE; `role`, `user_id`, `secret`, `timestamp`, `algorithm`, `window` do client gửi không hợp lệ. EmailStr cần email-validator: TV6 kiểm tra/cập nhật dependency trước code. SecretStr chỉ giảm nguy cơ hiển thị vô tình; dùng giá trị gốc đúng tại biên verify/hash, không log. Username kiểm tra ASCII sau trim trước lowercase để không vô tình nhận ký tự Unicode chuyển thành ASCII.

## 4. Success Schemas

| ID / model | Fields |
|---|---|
| SCH-AUTH-05 RegisterResponse | id: str, username: str, email: str |
| SCH-AUTH-06 CurrentUserResponse | id: str, username: str, email: str, role: Literal[user,admin], two_factor_enabled: bool, auth_level: Literal[PASSWORD,TOTP] |
| SCH-AUTH-07 AuthenticatedResponse | status: Literal[AUTHENTICATED], two_factor_required: Literal[False], user: CurrentUserResponse |
| SCH-AUTH-08 OTPRequiredResponse | status: Literal[OTP_REQUIRED], two_factor_required: Literal[True], challenge_id: str (43 Base64URL), expires_in: int (1–120) |
| SCH-AUTH-09 LoginResponse | Annotated[AuthenticatedResponse \| OTPRequiredResponse, Field(discriminator="status")] |

Explicit mapping từ dữ liệu an toàn, `response_model` đúng endpoint; không trả ORM model trực tiếp. Không dùng Response tự tạo để bypass validation. `two_factor_enabled` lấy từ trạng thái Credential; `auth_level` từ bằng chứng phiên. PASSWORD không có challenge FK và chỉ hợp lệ khi trạng thái hiện tại phù hợp; TOTP có Challenge cùng user, LOGIN_OTP, consumed trước expiry và không muộn hơn lúc tạo session, không revoked. Trạng thái/bằng chứng mâu thuẫn → fail closed. Challenge hết TTL sau consume không tự làm session TOTP hết hạn. Không lưu enum auth_level sau DB-REV-02. Login chỉ trả PASSWORD hoặc OTP_REQUIRED; Verify OTP chỉ trả TOTP. Service phải bảo đảm bất biến đó ngoài Schema chung. `expires_in` làm tròn lên thời gian còn lại, không vượt 120; kiểm tra expiry phía server là quyết định cuối.

## 5. Chi tiết API

### API-AUTH-01 — Register (UC-AUTH-01)

Request:
```json
{"username":"Student01","email":"student01@example.com","password":"Demo-passphrase-2026"}
```
201:
```json
{"id":"1","username":"student01","email":"student01@example.com"}
```
Role user mặc định; hash Argon2id; UNIQUE trong DB chống concurrent duplicate; tạo user và sự kiện bắt buộc cùng transaction. Không tạo credential, challenge hoặc session; FE chuyển Login. Trùng username/email trả 409 ACCOUNT_CONFLICT chung, không xác định trường nào bị trùng; vẫn có giới hạn chống enumeration do 409 tiết lộ xung đột.

### API-AUTH-02 — Login (UC-AUTH-02)

Request:
```json
{"username":"student01","password":"Demo-passphrase-2026"}
```
200 khi NONE/DISABLED/PENDING (password đúng):
```json
{"status":"AUTHENTICATED","two_factor_required":false,"user":{"id":"1","username":"student01","email":"student01@example.com","role":"user","two_factor_enabled":false,"auth_level":"PASSWORD"}}
```
Set-Cookie sau commit. 200 khi ENABLED (password đúng):
```json
{"status":"OTP_REQUIRED","two_factor_required":true,"challenge_id":"<opaque-random-token>","expires_in":120}
```
Token trong ví dụ là placeholder, không phải token hợp lệ. Không có user hoặc session mới trong OTP_REQUIRED. TTL tuyệt đối 120s, revoke challenge cũ trước tạo mới (kể cả expired chưa terminal). FE chỉ giữ token trong React memory; reload thì login lại. Sai password/unknown username trả 401 INVALID_CREDENTIALS chung, dummy hash cho unknown. PASSWORD attempt SUCCESS khác LOGIN_SUCCESS. Nếu đã có session hợp lệ trả 409 ALREADY_AUTHENTICATED; không tạo session/challenge mới.

### API-AUTH-03 — Verify OTP (UC-AUTH-03)

Request:
```json
{"challenge_id":"<opaque-random-token>","otp":"048219"}
```
200:
```json
{"status":"AUTHENTICATED","two_factor_required":false,"user":{"id":"1","username":"student01","email":"student01@example.com","role":"user","two_factor_enabled":true,"auth_level":"TOTP"}}
```
OTP string đúng format mới chuyển nghiệp vụ. User xác định từ challenge, không từ client. TV4 gọi TV1 để xác minh SHA1/6 digits/30s/T0=0/window ±1, reject ambiguous match, matched step tăng đơn điệu. Transaction chung: step update + consume challenge + session liên kết + mandatory log. OTP sai/replay/mơ hồ → 401 INVALID_OTP, giữ challenge, không gia hạn; commit thất bại xác thực và limiter/log. Challenge không hợp lệ (đúng format nhưng hết hạn/revoked/consumed/không tồn tại) → 401 INVALID_CHALLENGE; FE xóa challenge và quay Login. Rate limit theo user/IP, không reset khi tạo challenge mới; IP fallback khi không xác định được user. Không cấp cookie nếu lỗi, kể cả commit không xác định được kết quả.

### API-AUTH-04 — Current User (UC-AUTH-04)

GET, browser tự gửi cookie. 200:
```json
{"id":"1","username":"student01","email":"student01@example.com","role":"user","two_factor_enabled":true,"auth_level":"TOTP"}
```
Kiểm tra DB mỗi protected request; không gia hạn session. 401 UNAUTHENTICATED nếu thiếu/expired/revoked/invalid evidence; 503 nếu dependency cần thiết không khả dụng. FE khôi phục trạng thái qua /me khi load trang; không coi 503 là 401.

### API-AUTH-05 — Logout (UC-AUTH-05)

POST body `{}`. 204 không body, xóa cookie đúng tên/path/host-only và cấu hình môi trường. Revoke session hiện tại nếu active; expired/revoked/unknown/missing token vẫn 204 sau guard hợp lệ. Không revoke mọi phiên hoặc challenge đang chờ. Nếu DB cần thiết không khả dụng, trả 503, không xác nhận logout thành công. FE xóa state sau 204; khi đang OTP_PENDING có thể xóa challenge trong memory, server challenge tự hết hạn.

## 6. Cookie Contract

| Thuộc tính | Dev HTTP cục bộ | Production HTTPS |
|---|---|---|
| Name | secureauth_session | __Host-secureauth_session |
| HttpOnly | true | true |
| Secure | false | true |
| SameSite | Lax | Lax |
| Path | / | / |
| Domain | không khai báo | không khai báo |
| Max-Age | tối đa 28800s, không vượt TTL còn lại | như dev |

Token riêng 32 random bytes, lưu SHA-256 digest duy nhất. TTL tuyệt đối 8h, không sliding/idle P0. Mỗi user có thể có nhiều session; TV4 enable/disable/change secret thu hồi toàn bộ session/challenge trong transaction và yêu cầu login lại, xóa cookie phía browser. Không cấp token qua JSON. Ví dụ dev: `Set-Cookie: secureauth_session=<token>; Path=/; HttpOnly; SameSite=Lax; Max-Age=28800`. Khi xóa dùng Max-Age=0 với cùng tên/phạm vi, Secure trên HTTPS.

## 7. Error Schemas và mã lỗi

| ID | Model | Fields |
|---|---|---|
| SCH-AUTH-10 | ErrorResponse | code, message, request_id (UUID string) |
| SCH-AUTH-11 | FieldError | field, code, message |
| SCH-AUTH-12 | ValidationErrorResponse | ErrorResponse + errors: list[FieldError] không rỗng |
| SCH-AUTH-13 | RateLimitErrorResponse | ErrorResponse + retry_after: int dương |

| HTTP | Error Code | Áp dụng |
|---|---|---|
| 401 | INVALID_CREDENTIALS | Login |
| 401 | INVALID_OTP | Verify OTP (sai/replay/mơ hồ) |
| 401 | INVALID_CHALLENGE | Verify OTP (challenge không còn hợp lệ) |
| 401 | UNAUTHENTICATED | Me / protected API |
| 403 | CSRF_REJECTED | POST |
| 403 | FORBIDDEN | Protected API thiếu role/ownership (dùng chung liên module) |
| 409 | ACCOUNT_CONFLICT | Register |
| 409 | ALREADY_AUTHENTICATED | Register/Login/Verify OTP |
| 415 | UNSUPPORTED_MEDIA_TYPE | POST không phải JSON |
| 422 | VALIDATION_ERROR | POST sai schema/JSON |
| 429 | RATE_LIMITED | Login/Verify OTP |
| 500 | INTERNAL_SERVER_ERROR | Lỗi ngoài dự kiến |
| 503 | SERVICE_UNAVAILABLE | Dependency cần thiết không khả dụng |

Ví dụ 401:
```json
{"code":"INVALID_CREDENTIALS","message":"Tên đăng nhập hoặc mật khẩu không chính xác.","request_id":"550e8400-e29b-41d4-a716-446655440000"}
```
Ví dụ 422:
```json
{"code":"VALIDATION_ERROR","message":"Dữ liệu đầu vào không hợp lệ.","request_id":"550e8400-e29b-41d4-a716-446655440000","errors":[{"field":"otp","code":"INVALID_LENGTH","message":"OTP phải có đúng 6 chữ số."}]}
```
Field codes: REQUIRED, INVALID_TYPE, INVALID_LENGTH, INVALID_FORMAT, EXTRA_FIELD, INVALID_JSON, INVALID_VALUE. Handler ánh xạ từ loại lỗi sang code/message cố định; không trả exc.errors(), exc.body, str(exc), input, ctx hoặc loc thô. Tên field chỉ từ allowlist schema; trường lạ dùng `body`. Không log Pydantic error thô hoặc request/response chứa secret. Lỗi response validation là lỗi server, không phải client 422. Chi tiết 422 chỉ xuất hiện ở 422.

Ví dụ 429 (`Retry-After: 45`):
```json
{"code":"RATE_LIMITED","message":"Quá nhiều lần thử. Vui lòng thử lại sau.","request_id":"550e8400-e29b-41d4-a716-446655440000","retry_after":45}
```
Giá trị chỉ minh họa; TV5 tính thời gian thật, đồng nhất header và body. Không xác minh OTP/password khi bị chặn. FE không tự reset limiter; nếu challenge hết hạn trong thời gian chờ thì login lại.

## 8. Request pipeline và transaction

1. Request Context tạo UUID, thiết lập metadata an toàn.
2. Request Guard trước parse/validate body: Origin/header sai → 403; nếu hợp lệ nhưng Content-Type sai → 415.
3. Schema validation → 422 nếu không hợp lệ.
4. Authentication Context: đọc session DB, kiểm tra quyền/409; không nắm khóa nghiệp vụ sai thứ tự.
5. Rate Limit admission trước xác minh; khóa tất cả keys theo thứ tự cố định.
6. Business + transaction: kiểm tra lại dưới khóa User → Credential → Challenge → Session, dùng giờ server sau khi chờ lock, không trust pre-read; limiter, verify, ghi dữ liệu trong cùng transaction phù hợp.
7. Commit xác nhận rồi trả response/cookie; lỗi xác thực dự kiến commit counter/attempt/log trước trả HTTP error; lỗi hệ thống rollback hoặc xử lý commit bất định an toàn.

Các bước 5–6 chạy trong transaction nghiệp vụ, không hiểu sơ đồ là limiter thực hiện ngoài transaction. Application Service sở hữu commit/rollback; supporting services/repository không tự commit. Middleware/APIRoute guard và exception handler cần test thực tế để bảo đảm thứ tự; không mặc định Dependency chạy đúng thứ tự. Scope guard chỉ endpoint thay đổi trạng thái thuộc chính sách; không chặn health/docs/GET. Khai báo error models trong OpenAPI; Swagger direct-origin POST cần cấu hình thử nghiệm hợp lệ hoặc dùng client test với Origin đúng, không nới guard tùy tiện.

## 9. Traceability và kiểm thử dự kiến

| API | UC | SPEC-AUTH chính | AC-AUTH chính | Test file |
|---|---|---|---|---|
| Register | 01 | 01–06 | 01,02,18 | test_auth_schemas.py; integration/test_auth_*.py |
| Login | 02 | 07–18,25–30 | 03–05,15,17 | test_auth_schemas.py; integration/test_auth_*.py |
| Verify OTP | 03 | 13–30 | 06–10,15,17 | integration/test_auth_token_services.py; test_auth_flow.py |
| Me | 04 | 26–29,31 | 11,12,16,18 | integration/test_auth_http.py; test_auth_flow.py |
| Logout | 05 | 27–32 | 12,13,16 | integration/test_auth_http.py; test_auth_flow.py |
| Password utility | dùng chung | 04,09 | 01,05,18 | test_password.py |

SPEC 32–36 xuyên suốt khi phù hợp. AC14 kiểm thử tích hợp TV4/TV6. Các test dự kiến TC-SCH-01–24 (không phải test đã chạy):

| ID | Tình huống | Kỳ vọng |
|---|---|---|
| 01 | Username hợp lệ cần chuẩn hóa | lowercase |
| 02 | Username Unicode ngoài ASCII | 422 |
| 03 | Username <3 | 422 |
| 04 | Username >50 | 422 |
| 05 | Email sai định dạng | 422 |
| 06 | Email trim/lowercase | chuẩn hóa |
| 07 | Register password <15 | 422 |
| 08 | Password có khoảng trắng | giữ nguyên |
| 09 | Password >128 | 422 |
| 10 | Register role extra | 422 |
| 11 | Thiếu field | 422 |
| 12 | Field null | 422 |
| 13 | Login password ngắn không rỗng | schema pass |
| 14 | OTP bắt đầu 0 | schema pass |
| 15 | OTP number | 422 |
| 16 | OTP có chữ | 422 |
| 17 | OTP khoảng trắng | 422 |
| 18 | Challenge sai format | 422 |
| 19 | Login response mâu thuẫn | lỗi contract server |
| 20 | Logout extra field | 422 |
| 21 | Validation lỗi với secret input | không lộ secret |
| 22 | Tên field lạ nhạy cảm | không phản chiếu |
| 23 | CSRF sai + body sai | 403 |
| 24 | Guard đúng, media type sai + body sai | 415 |

Bổ sung khi thiết kế test chi tiết: JSON malformed/null/top-level array, Email display name, Unicode OTP digits, literal response branch, expired/revoked evidence, response filtering và Request ID/header/no-store ở nhánh lỗi. Giữ 5 file test TV2, phối hợp integration PostgreSQL TV6; không tự thay số test tổng thể Excel.

## 10. Decision Log bổ sung

| ID | Chốt |
|---|---|
| 59 | A — 5 endpoints /api/auth, Username login |
| 60 | A — X-CSRF-Guard: 1, Origin allowlist, POST JSON, Logout {} |
| 61 | A — decimal string user ID |
| 62 | A — minimal Register, status Login/Verify, Me user, Logout204 |
| 63 | A — error envelope, errors422, retry_after429 |
| 64 | A — cookie dev/HTTPS riêng, TTL8h |
| 65 | A — Register/Login/Verify từ chối active session; idempotent Logout |
| 66 | A — guard/schema/auth context/limiter/business/transaction |
| 67 | A — schemas.py 12 classes + Union, strict/forbid extra |
| 68 | A — shared username validator, EmailStr, SecretStr, preserve password |
| 69 | A — 43 Base64URL challenge + 6 ASCII digit OTP string |
| 70 | A — discriminated Union, safe response mapping/response_model |
| 71 | A — safe error schema/handler, không phản chiếu input |
| 72 | A — request context/guard trước schema, 403 trước 415, test thứ tự |

Các quyết định trên có tiền tố DEC-AUTH-. DEC-AUTH-60 chuẩn hóa tên header, thay tên từng dùng tại Requirements Bài 02; không giảm lớp bảo vệ. DEC-55–58 giữ kiến trúc và cấu trúc test hiện có.

## 11. Điểm mở và bàn giao

- TV3 xác nhận JSON, relative path, cookie, CSRF và handling 401/409/422/429/503. Không phải hợp đồng đã được tất cả thành viên duyệt.
- TV1/4 xác nhận typed match result theo DEC-73/74; TV4 reauth password khi enable, thu hồi mọi phiên và challenge mở khi đổi TOTP; giữ evidence đã consumed. DR-05/08 còn mở.
- TV5 xác nhận exact threshold IP/account, atomic admission, namespace/key, logging và Retry-After. Không reset OTP limiter khi đổi challenge.
- TV6 đồng bộ DB-REV-01–04; DDL hiện có vẫn auth_level, UNIQUE(request_id), thiếu ENROLLMENT và partial UNIQUE open challenge. Không chạy DDL cũ trực tiếp trên DB đang có dữ liệu. Kiểm tra dependency email-validator và fixture.
- TV2/TV6 kiểm thử guard order, transaction/locking, commit uncertainty và HTTP response validation; chưa thực hiện. Kiểm tra lại môi trường máy clone: health backend đã 200, DB health lần gần nhất 503, port 5173 chưa xác nhận giải quyết.
- Bài 03.4–03.8 đã chốt thiết kế phía TV2. Các chữ ký liên module cần owner xác nhận; chưa commit/push, chưa kiểm checkout hoặc chạy code.

## 12. Bổ sung đồng bộ DEC-AUTH-73–100

- DEC-73–78: typed match result; TV4 verify/replay trên credential đã khóa; TV5 admission nguyên tử theo PASSWORD/OTP/ENROLLMENT, ghi attempt/event riêng; một DB Session, application service commit. Không bổ sung endpoint.
- DEC-79–90: [D06](authentication_sequence.md) mô tả luồng và transaction; READ COMMITTED, Autobegin, ordered locks, UTC sau lock, TTL recheck; commit failure counters/logs, không auto retry P0 khi lỗi DB. Nếu commit bất định không cấp cookie/challenge token; lỗi delivery sau commit không hoàn tác commit.
- DEC-91–96: typed issued/session/context và result; session token ở phần nội bộ tách JSON; router chỉ map HTTP và cookie sau commit; guard trước schema, context sau schema; giữ health endpoints.
- DEC-97–100: PASS WITH CONDITIONS, không đồng nghĩa owner approval hoặc test pass. Nếu challenge hết hạn khi verify, không commit step/consume/session/LOGIN_SUCCESS; xử lý counter/log theo contract. Cơ chế SAVEPOINT hoặc staging còn chờ TV4/TV6 (DR-08). Lỗi challenge hết hạn dùng INVALID_CHALLENGE, không cấp cookie.

Tham chiếu [D05 Requirements](authentication_requirements.md), [D06 Sequence](authentication_sequence.md), [D07 Design Review](authentication_design_review.md). Nguồn: Word TV2 Bài 03 mục 03.2–03.8 và HANDOFF mục 6. Các 24 TC-SCH là expected; integration/DB revisions chưa được xác minh.
