> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# Frontend Architecture – React + TypeScript

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D08 |
| Owner | TV3 – Giao Giao |
| Reviewer | TV2, TV4, TV5, TV6 |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – tổng hợp từ bàn giao TV3 V3; chờ owner review** |
| Phụ thuộc | README Foundation, PROJECT_STRUCTURE V3, D03–D07, D09–D11 |

> Cây thư mục V3 là target, không chứng minh mọi page/component đã tồn tại trong repository. Frontend không tự xác minh OTP, không truy cập PostgreSQL và không tự quyết định quyền truy cập.

## 1. Mục tiêu và phạm vi

Frontend cung cấp giao diện cho Register, Login, Verify OTP, QR enrollment, `/api/auth/me`, Dashboard, Security History, Security Lab chỉ đọc và Logout. Cần có loading, empty, error, network failure và rate-limit states.

Theo bàn giao TV3, MVP không bao gồm trang Admin, giao diện quản trị/phân quyền, Recovery Code, OAuth/SSO, quản lý thiết bị hoặc biểu đồ nâng cao chưa được duyệt. `role` trong response Backend không đồng nghĩa phải xây Admin UI. Disable 2FA chỉ tích hợp nếu TV4 xác nhận API và UX thuộc phạm vi demo.

## 2. Công nghệ và nguyên tắc

| Thành phần | Baseline nguồn | Ghi chú |
|---|---|---|
| UI | React | Giữ project hiện có |
| Language | TypeScript theo README Foundation | Không tự migrate nếu branch thực tế khác |
| Dev server | Vite | Proxy `/api` ở development |
| HTTP | Axios | Relative base path `/api` |
| Routing | React Router | Điều hướng UX; Backend vẫn authorize |
| Icon/chart | Lucide React / Recharts | Chỉ dùng khi cần |
| Test | Vitest + Testing Library | Xác minh script trong `package.json` |

Nguyên tắc:
1. Pages gọi `services`, không rải URL ở component.
2. `AuthContext` quản lý UI state; `/me` là nguồn xác nhận Session.
3. `ProtectedRoute` chỉ hỗ trợ điều hướng, không phải security boundary.
4. Không lưu Password, OTP, Secret, OTPAuth URI, QR hoặc token vào localStorage/sessionStorage/IndexedDB, console hay analytics.
5. Session cookie HttpOnly; JavaScript không đọc raw cookie.
6. Browser không sinh hoặc xác minh TOTP.

## 3. Cấu trúc thư mục mục tiêu

```text
frontend/src/
├── assets/
├── components/
│   ├── common/       # Loading, Error, EmptyState, ConfirmDialog
│   ├── auth/         # LoginForm, RegisterForm, PasswordInput, OTPInput
│   ├── security/     # QRCodeDisplay, TwoFactorStatus, SecurityEventTable
│   └── charts/       # charts chỉ khi có dữ liệu
├── layouts/          # AuthLayout, DashboardLayout
├── pages/
│   ├── Login/
│   ├── Register/
│   ├── VerifyOTP/
│   ├── TwoFactorSetup/
│   ├── SecuritySettings/
│   ├── Dashboard/
│   ├── LoginHistory/
│   ├── SecurityLab/
│   └── NotFound/
├── services/         # apiClient, authApi, totpApi, securityApi
├── contexts/         # AuthContext
├── hooks/            # useAuth, useCountdown
├── routes/           # ProtectedRoute
├── types/
├── mocks/            # chỉ dev/test; gắn nhãn mock
└── tests/
```

Đây là target tree của PROJECT_STRUCTURE V3. Kiểm tra `frontend/src` và `package.json` trước khi tạo file.

## 4. Auth state machine

| State | Ý nghĩa | UI behavior |
|---|---|---|
| `loading` | Đang gọi `/me` khi mở/refresh | Không hiển thị Dashboard trước kết quả |
| `anonymous` | Không có Session hợp lệ (401) | Login/Register |
| `otp_pending` | Login trả `OTP_REQUIRED` | Verify OTP; Challenge chỉ giữ trong React memory |
| `authenticated` | `/me` hoặc Login xác nhận thành công | Dashboard/routes được phép |
| `error` | Network/503 hoặc lỗi chưa xác định | Hiển thị lỗi + Retry; không tự coi là anonymous |

Quy tắc:
- Khi khởi động/refresh: `/api/auth/me`. 200 → authenticated; 401 → anonymous; 503/network → error/retry.
- Challenge ID chỉ giữ trong memory. Reload ở `otp_pending` làm mất Challenge; người dùng Login lại.
- 204 Logout → xóa UI state. 503 Logout không được báo đã Logout thành công.
- Enable/Disable 2FA có thể revoke Session theo contract; sau đó quay Login và xác minh trạng thái mới qua `/me`.

## 5. Pages và API

| Page | Mục đích | API | Trạng thái |
|---|---|---|---|
| Register | Tạo tài khoản | `POST /api/auth/register` | 201, 409, 422, 429, 503 |
| Login | Username + Password | `POST /api/auth/login` | PASSWORD authenticated hoặc OTP_REQUIRED |
| VerifyOTP | OTP 6 chữ số | `POST /api/auth/verify-otp` | 200, INVALID_OTP, INVALID_CHALLENGE, 429 |
| TwoFactorSetup | QR + Enable | TV4 `/api/2fa/*` | PENDING, ENABLED, expired, cancelled; D09 pending |
| SecuritySettings | Trạng thái 2FA | TV4 status/cancel/disable | Không hiển thị Secret/QR cũ |
| Dashboard | Thông tin user | `GET /api/auth/me` | Loading, 401, 503 |
| LoginHistory | Lịch sử user hiện tại | TV5 `/api/security/history` | Pagination, empty, error |
| SecurityLab | Đọc kết quả fixed scenario | TV5 `/api/lab/results/{scenario}` | simulation/measured, 404 no result |

TV4/TV5 endpoints là target từ tài liệu bàn giao, chưa phải contract đóng cho tới khi owner xác nhận D09/D10/D25.

## 6. Form, OTP và QR

### 6.1 Register / Password
- Username 3–50 ASCII chữ/số/underscore; Backend là nguồn validation cuối.
- Email tối đa 254 ký tự; không dùng Email thay Username để Login.
- Register Password 15–128; không ép tổ hợp; không trim/lowercase/normalize Password.
- Confirm Password chỉ kiểm tra UX, không thay Backend validation.
- Không lưu Password qua refresh hoặc browser storage.

### 6.2 OTP input
- Dùng input text, không dùng `type=number`.
- Chỉ nhận 6 ASCII digits; giữ leading zero, ví dụ `048219`.
- Hỗ trợ paste; chặn submit lặp; hiển thị submitting.
- Không tự tính OTP ở Browser và không log OTP trong console.

### 6.3 QR
- QR chỉ hiển thị khi enrollment còn hiệu lực.
- Không cache response; không lưu ảnh/URI/Secret vào public assets, Web Storage hoặc telemetry.
- Khi Cancel, Expire hoặc Enable thành công, xóa QR khỏi UI state.
- Screenshot evidence phải che QR thật hoàn toàn.

## 7. API client và HTTP handling

- Axios dùng relative `/api`; Vite proxy → FastAPI `127.0.0.1:8000` trong development.
- Production ưu tiên HTTPS + same-origin/reverse proxy; host chưa được chốt.
- POST gửi JSON, `X-CSRF-Guard: 1`, Origin hợp lệ theo cấu hình; không dùng CORS wildcard với credentials.
- `X-Request-ID` do Server trả để trace, không phải quyền truy cập.

| HTTP / code | UI behavior |
|---|---|
| 401 `INVALID_CREDENTIALS` | Thông báo chung, không tiết lộ Username tồn tại |
| 401 `INVALID_OTP` | Cho nhập lại nếu Challenge còn hợp lệ |
| 401 `INVALID_CHALLENGE` | Xóa Challenge memory, quay Login |
| 401 `UNAUTHENTICATED` | Xóa Auth state và quay Login |
| 403 `CSRF_REJECTED` / `FORBIDDEN` | Hiển thị lỗi, không retry mù |
| 409 `ALREADY_AUTHENTICATED` | Đồng bộ `/me` hoặc hướng dẫn Logout |
| 422 `VALIDATION_ERROR` | Hiển thị field errors an toàn |
| 429 `RATE_LIMITED` | Dùng `retry_after`/`Retry-After`; không tự reset |
| 503 `SERVICE_UNAVAILABLE` | Giữ error state; không coi là Logout |

## 8. Accessibility và responsive

- Mỗi input có label và mô tả lỗi; focus state rõ.
- Tab order hợp lý; không chỉ dùng màu để báo lỗi.
- Password toggle có accessible name.
- OTP có label/aria-description, paste được.
- Kiểm tra viewport 360px và desktop 1280px theo kế hoạch TV3; không tràn ngang.
- Loading/empty/error state có nội dung rõ, hỗ trợ keyboard.

## 9. Test plan Frontend

| Nhóm | Case | Expected |
|---|---|---|
| Register | Valid, duplicate, validation | Map đúng status/error |
| Login | PASSWORD và OTP_REQUIRED | Điều hướng theo response |
| OTP | Leading zero, paste, invalid, expiry | String 6 digits, không mất 0 |
| Session | Refresh, `/me` 401/503, Logout | Không giả lập authenticated |
| QR | Setup, cancel, expire, enable | Xóa QR khỏi state sau kết thúc |
| Security | 403/429/503, history scope | Không vượt quyền |
| Accessibility | Keyboard, focus, labels | Điều khiển được |
| Responsive | 360px, 1280px | Không tràn ngang |

Chỉ chạy script thực sự có trong `package.json`:

```powershell
cd frontend
npm.cmd run build
npm.cmd run lint
npm.cmd run test
```

Chưa có kết quả build/test nào được ghi nhận trong tài liệu này.

## 10. Ownership và điểm chờ

| Chủ đề | Owner | Phối hợp |
|---|---|---|
| Auth API/cookie/CSRF/errors | TV2 | TV3 |
| QR/2FA/replay | TV4 | TV1, TV2, TV6, TV3 |
| History/statistics/lab | TV5 | TV2, TV6, TV3 |
| DB/migration/integration | TV6 | TV2, TV4, TV5 |
| UI/UX/API client | TV3 | TV2, TV4, TV5 |

Open items: API TV4/TV5 cuối; QR response shape; cursor pagination; disable 2FA có thuộc P0; production deployment. Không tự quyết thay owner.

## 11. Nguồn
- `TV3_Giao_Giao_SecureAuth_Ban_giao_v3.docx`.
- `PROJECT_STRUCTURE.md` V3.
- `README.md` Foundation.
- D04–D07, D09–D11 và DEC-AUTH-01–100.
