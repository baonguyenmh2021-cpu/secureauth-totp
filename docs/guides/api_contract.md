# System API Contract – Consolidated

> **Cập nhật BE-04 — 05/12/2026 (ICT):** TV2 Activation Readiness đã qua technical QA trên baseline `d40fd00` + 6 file BE-04; 1185 tests PASS. Chưa merge tại thời điểm lập bản cập nhật. Không thay đổi request/response schema, error codes hoặc public endpoints. D10 v0.9 và các số liệu BE-03 bên dưới là snapshot tại thời điểm tương ứng; D25 vẫn chờ owner sign-off và API Freeze.

### Trạng thái triển khai Activation Guard (BE-04)

- `POST /api/2fa/enable`: sau các kiểm tra HTTP và có cookie, guard CLOSED trả 503 `SERVICE_UNAVAILABLE` trước khi gọi service Enable; không xác nhận session hợp lệ ở chính nhánh guard này. Không cấp/thu hồi cookie hoặc ghi dữ liệu nghiệp vụ trong đường xử lý đã kiểm thử.
- Không cookie: 401 `UNAUTHENTICATED` với request hợp lệ; trường approval lạ trong JSON: 422; approval qua header/query không mở guard. Các quy tắc Origin/CSRF/media/schema hiện hành vẫn áp dụng.
- Setup, status, cancel-setup, disable và verify-otp không được đổi contract trong BE-04. Setup vẫn có thể tạo PENDING nếu thỏa điều kiện nghiệp vụ. Guard không phải công tắc vô hiệu hóa mọi chức năng 2FA.
- Không có API/biến môi trường/client flag cấp quyền activation. Runtime server wiring truyền `activation_approved=False`. QA B10 chỉ mở gate trong app kiểm thử riêng, không phải phê duyệt rollout.
- Xem [review BE-04](../reviews/TV2_BE04_REVIEW.md) và [evidence](../../evidence/be04/be04_regression_20261205.md).

> **BE-03 — 04/12/2026:** Security Read APIs đã qua regression
> trên baseline B10 + BE-01 + BE-02.
> 527 targeted PASS; 1093 full PASS.
> D10 v0.9 là contract Security hiện hành.
> Tài liệu D25 vẫn chờ owner sign-off và API Freeze.

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D25 |
| Owner | TV2 (Auth), TV4 (2FA), TV5 (Security), TV6 (integration), TV3 (consumer) |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – Auth contract TV2 confirmed; TV4/TV5 APIs pending owner sign-off** |

## 1. Mục đích

D25 gom contract HTTP toàn hệ thống để Frontend và Backend modules dùng chung. D04 là nguồn chi tiết năm Auth APIs; D09/D10 là target TV4/TV5 chưa đóng. D25 không tạo API mới và không thay thế tài liệu owner.

## 2. Transport conventions

- Prefix API `/api`.
- Request/response JSON, trừ Logout 204 không body.
- Frontend gọi relative `/api` qua Vite proxy trong development.
- Production ưu tiên HTTPS và same-origin; deployment topology chưa chốt.
- POST theo Auth contract: `Content-Type: application/json`, `X-CSRF-Guard: 1`, Origin thuộc exact allowlist.
- Guard order: CSRF/Origin 403 trước media type 415; schema 422 sau; active session 409 theo DEC-AUTH-65/72.
- `Cache-Control: no-store` cho response nhạy cảm như Challenge/QR/session-sensitive responses.
- `X-Request-ID` UUID do Server tạo; không coi client-provided ID là tin cậy.
- Không echo password, OTP, Secret, token, raw validation body hoặc stack trace.

## 3. Authentication APIs – TV2 contract

| ID | Method + path | Request | Success | Error chính |
|---|---|---|---|---|
| API-AUTH-01 | POST `/api/auth/register` | `{username,email,password}` | 201 `{id,username,email}`; không auto-login | 403, 415, 422, 409 ACCOUNT_CONFLICT, 429, 503 |
| API-AUTH-02 | POST `/api/auth/login` | `{username,password}` | 200 AUTHENTICATED + Cookie khi PASSWORD; hoặc OTP_REQUIRED + challenge_id/expires_in | 401 INVALID_CREDENTIALS, 409 ALREADY_AUTHENTICATED, 429, 503 |
| API-AUTH-03 | POST `/api/auth/verify-otp` | `{challenge_id,otp}` | 200 AUTHENTICATED + Cookie TOTP | 401 INVALID_OTP / INVALID_CHALLENGE, 409, 429, 503 |
| API-AUTH-04 | GET `/api/auth/me` | Cookie | 200 CurrentUserResponse | 401 UNAUTHENTICATED, 503 |
| API-AUTH-05 | POST `/api/auth/logout` | `{}` + cookie nếu có | 204 no body; clear cookie | 403, 415, 422, 503 |

### 3.1 User response minh họa

```json
{
  "id": "1",
  "username": "student01",
  "email": "student01@example.com",
  "role": "user",
  "two_factor_enabled": true,
  "auth_level": "TOTP"
}
```

Đây là shape minh họa, không phải user record thật. `auth_level` được suy ra từ evidence, không lưu trực tiếp trong Session theo DEC-AUTH-35 phương án B.

### 3.2 Login branching

- Credential không tồn tại/DISABLED/PENDING: password đúng → PASSWORD Session.
- Credential ENABLED: password đúng → OTP_REQUIRED + Challenge; không cấp full Session.
- Verify OTP thành công: TV4 verify/replay; TV2 consume Challenge + tạo TOTP Session + required logs trong transaction; cookie chỉ sau commit.
- Challenge token: 32 random bytes, Base64URL 43 chars; DB chỉ lưu digest; Frontend giữ raw Challenge trong React memory.

## 4. Cookie / Session contract

| Attribute | Dev HTTP | Production HTTPS |
|---|---|---|
| Name | `secureauth_session` | `__Host-secureauth_session` |
| HttpOnly | true | true |
| Secure | false (local only) | true |
| SameSite | Lax | Lax |
| Path | `/` | `/` |
| Domain | omit/host-only | omit/host-only |
| TTL | absolute 8h max | absolute 8h max |

Session token 32 random bytes; DB lưu SHA-256 digest. No sliding/idle timeout trong P0. Logout revoke current Session, idempotent 204. Enable/Disable/change Secret revoke all sessions/open challenges theo DEC-AUTH-40; consumed Challenge evidence không bị xóa tùy tiện.

## 5. Shared error envelope

```json
{
  "code": "INVALID_CREDENTIALS",
  "message": "Tên đăng nhập hoặc mật khẩu không chính xác.",
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

422 có `errors` list đã lọc. 429 có `retry_after` và header `Retry-After` đồng nhất. Auth error codes chính: `INVALID_CREDENTIALS`, `INVALID_OTP`, `INVALID_CHALLENGE`, `UNAUTHENTICATED`, `FORBIDDEN`, `CSRF_REJECTED`, `ACCOUNT_CONFLICT`, `ALREADY_AUTHENTICATED`, `UNSUPPORTED_MEDIA_TYPE`, `VALIDATION_ERROR`, `RATE_LIMITED`, `INTERNAL_SERVER_ERROR`, `SERVICE_UNAVAILABLE`.

Không dùng các tên lỗi cũ trong PROJECT_STRUCTURE V3 như OTP_INVALID/CHALLENGE_INVALID/SESSION_REQUIRED nếu mâu thuẫn Auth contract mới.

## 6. Two-Factor APIs – TV4 target, pending confirmation

| ID | Method + path | Request target | Response target | Status |
|---|---|---|---|---|
| API-2FA-01 | POST `/api/2fa/setup` | Full session + Password re-auth | PENDING + QR data URL + algorithm/digits/period/expires_in | Draft TV4 |
| API-2FA-02 | POST `/api/2fa/enable` | Password + OTP String | ENABLED; session/revoke behavior cần chốt | Draft TV4 |
| API-2FA-03 | GET `/api/2fa/status` | Session | enabled/status; no Secret/QR | Draft TV4 |
| API-2FA-04 | POST `/api/2fa/cancel-setup` | Session; không re-auth theo HANDOFF | Pending cancelled/disabled | Draft TV4 |
| API-2FA-05 | POST `/api/2fa/disable` | Password + fresh OTP + TOTP Session | Disabled; revoke sessions/challenges | Draft; P0/extension cần xác nhận |

Enrollment TTL 300s là baseline TV4 V3, chưa được xác nhận trong DEC-AUTH như Challenge TTL 120s. Fernet và `TOTP_ENCRYPTION_KEY` là proposal TV4; key management/rotation còn mở.

## 7. Security APIs – triển khai TV5 và chờ nghiệm thu

**Tiến độ BE-03:** 5 GET Security/Lab đã tích hợp và qua full regression. Adapter/logger bảo toàn B10; OTP verification dùng Typed Result BE-02. Schema Group D không thay đổi. TV3 đã đồng ý schema phần D theo xác nhận lịch sử của người dùng; review liên owner và nghiệm thu giao diện vẫn còn chờ. Xem [D10 v0.9](../architecture/security_api.md#4-api-đọc).

Hồi quy lịch sử trước BE-03 đạt **460 PASS, 1 warning trong 282.68 giây**; evidence `evidence/security_lab/group_b_otp_integration.txt`. Đây là kiểm chứng tích hợp trong lab/DB test; không phải kết quả deployment hoặc số liệu đo phần E.

Kết quả ngày 03/12 trước merge TV2: A/B/C/D cùng Auth/2FA đạt **408 PASS, 1 warning trong 349.74 giây**. DB cases chỉ dùng secureauth_test với schema QA riêng. Evidence `group_d_security_api.txt` giữ nguyên trạng thái tại thời điểm đó; test HTTP OTP-login thật được bổ sung trong cập nhật 04/12. Chưa có measured artifact phần E.

**Thiết kế chốt 02/12/2026 và đã triển khai 03/12/2026:** History limit 20, max 100, cursor theo (created_at,id); statistics 7 ngày UTC; các GET chỉ dùng user từ session. Rate-limit/status để sau MVP. Response/lỗi giữ code/message/request_id; chưa có artifact trả 404 LAB_RESULT_NOT_FOUND. QA độc lập bên dưới chưa đồng nghĩa đã nghiệm thu tích hợp HTTP OTP-login hoặc TV2/TV3/TV4/TV6 đã review.

| ID | Method + path | Purpose | Status |
|---|---|---|---|
| API-SEC-01 | GET `/api/security/history` | History current user | QA lab PASS; TV3 đồng ý schema |
| API-SEC-02 | GET `/api/security/statistics` | Statistics current user | QA lab PASS; TV3 đồng ý schema |
| API-SEC-03 | GET `/api/security/rate-limit/status` | Optional limiter state | Optional; requires group approval |
| API-LAB-01 | GET `/api/lab/results/rate-limit` | Read fixed result | QA fixture PASS; TV3 đồng ý; chờ kết quả E |
| API-LAB-02 | GET `/api/lab/results/clock-drift` | Read fixed result | QA fixture PASS; TV3 đồng ý; chờ kết quả E |
| API-LAB-03 | GET `/api/lab/results/replay` | Read fixed result | QA fixture PASS; TV3 đồng ý; chờ kết quả E |

Không có API chạy lab từ Browser, không nhận URL mục tiêu tùy ý. Chưa có kết quả trả 404 `LAB_RESULT_NOT_FOUND`; UI hiển thị “Chưa có dữ liệu”. `source` là `simulation` hoặc `measured`; artifact cần run_id, full commit SHA, UTC time, component và config. Chỉ đọc JSON theo ba tên cố định trong data/experiments; chưa tạo artifact khi chưa có kết quả. Mọi GET yêu cầu full session hợp lệ; chỉ history nhận limit/cursor, query khác hoặc lặp trả 422. Response có Cache-Control:no-store và X-Request-ID do server tạo; file hỏng trả 503 SERVICE_UNAVAILABLE an toàn.

## 8. Request/data rules

- Login bằng Username, không dùng Email thay Username.
- Register Password 15–128; Login Password 1–128; giữ nguyên Unicode/whitespace.
- OTP 6 ASCII digits dạng String; không trim/coerce, giữ leading zero.
- Challenge ID pattern Base64URL 43 chars; không log token.
- User ID decimal string trong JSON.
- Role mặc định user; Client không gửi role.
- History/Statistics lấy user từ Session; không cho Client query user bất kỳ.
- QR/Secret/ciphertext không có trong status/history response.

## 9. Ownership and approval

| Contract | Owner | Consumer |
|---|---|---|
| Auth 5 endpoints | TV2 | TV3, TV4, TV5, TV6 |
| Two-Factor routes/service | TV4 | TV2, TV3, TV1, TV6 |
| Security routes/limiter/logging | TV5 | TV2, TV3, TV4, TV6 |
| DB schema/migrations | TV6 | TV2, TV4, TV5 |
| Frontend client/state | TV3 | TV2, TV4, TV5 |

Chỉ Auth API được xem là TV2 contract đã chốt. TV4/TV5 cần owner sign-off. Thay đổi request/response/error/schema phải cập nhật D09/D10, D25, frontend types và tests cùng PR.

## 10. Sources
- `authentication_api.md`, `authentication_requirements.md`, `authentication_sequence.md`.
- TV2 Bài 03 Authentication Design, TV4/TV5 V3 handoff.
- `PROJECT_STRUCTURE.md` V3 và `HANDOFF_SecureAuth_Tai_lieu_chung.md`.
