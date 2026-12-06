# D08 — Frontend Architecture (React + TypeScript)

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D08 |
| Owner | TV3 – Giao Giao |
| Reviewer | TV2, TV4, TV5, TV6; trưởng nhóm khi merge |
| Phiên bản | 0.2 – 06/12/2026 |
| Trạng thái | **SOURCE-ALIGNED DRAFT — Frontend local và CI PASS; chờ owner review/merge** |
| Baseline mã nguồn | `feature/frontend` – `3309065f65802a1490ad5c8911f486e9d30d2b72` |
| Phạm vi cập nhật | FEH-13.5; đối chiếu với FEH-13.1–13.4 và PROJECT_STRUCTURE V4 |

> Thay thế bản D08 lịch sử GS-05 (commit `8a396ca`, v0.1). Bản này mô tả mã Frontend đã kiểm kê ở baseline trên; không phải chứng nhận API Backend, toàn hệ thống, triển khai production hoặc mở activation/release gate. Các hợp đồng Backend do TV2/4/5 sở hữu; khi có khác biệt cần review cùng owner, không tự đổi Backend để khớp tài liệu.

## 1. Mục tiêu, phạm vi và ranh giới

Frontend cung cấp Register, Login, Verify OTP, QR enrollment và lifecycle TOTP, Dashboard, lịch sử sự kiện, Security Lab & Charts chỉ đọc và Logout. MVP không có Admin UI, Recovery Code, OAuth/SSO, quản lý thiết bị hoặc chạy thử nghiệm bảo mật từ Browser. Trường `role` trong response không tự cấp quyền UI/API.

Frontend chịu trách nhiệm trình bày, validation hỗ trợ UX, điều hướng và gọi HTTP API. FastAPI chịu trách nhiệm xác thực Password/TOTP, session, authorization, lifecycle, rate limiting, replay protection và dữ liệu; PostgreSQL không được truy cập trực tiếp từ Browser.

## 2. Công nghệ và cấu hình

| Thành phần | Baseline thực tế |
|---|---|
| UI / routing | React 19, React DOM, React Router DOM 7 |
| Language | TypeScript, strict, ES2022, JSX react-jsx |
| Dev/build | Vite 8.3.8 (bản lock và log build); React plugin |
| HTTP | Axios; API relative `/api` |
| Icon / chart | Lucide React / Recharts |
| QA | Oxlint, Vitest 5.1.2, Testing Library, jsdom |
| Dependencies | `package.json` + `package-lock.json`; cài bằng `npm ci` |
| Dev server | `localhost:5173`, strictPort, proxy `/api` → `http://127.0.0.1:8000` |

Không nâng dependency hoặc thay đổi giới hạn chunk trong FEH-13.3/13.4. Production host, HTTPS/reverse proxy, SPA history fallback và cấu hình cookie thực tế cần xác nhận khi triển khai; Vite dev proxy không phải production reverse proxy.

## 3. Cấu trúc và trách nhiệm code

| Đường dẫn dưới frontend/src | Trách nhiệm |
|---|---|
| `main.tsx` | Entry, StrictMode, BrowserRouter, AuthProvider |
| `App.tsx` | Khai báo route, lazy import Security Lab + Suspense |
| `contexts/AuthContext.tsx` | AuthProvider: user, status, challenge, lỗi và thao tác API |
| `contexts/authContextValue.ts` | Context instance + AuthStatus, OTPChallenge, AuthContextValue |
| `hooks/useAuth.ts` | Đọc context; phát hiện dùng ngoài provider |
| `hooks/useCountdown.ts` | Countdown hiển thị theo deadline; cleanup timer |
| `routes/ProtectedRoute.tsx` | Loading/error/retry, redirect hoặc Outlet |
| `components/common/` | ConfirmDialog, EmptyState, ErrorMessage, LoadingSpinner |
| `components/auth/` | LoginForm, RegisterForm, PasswordInput, OTPInput |
| `components/security/` | QRCodeDisplay, TwoFactorStatus, SecurityEventTable |
| `components/charts/` | LoginActivityChart, RateLimitChart, ClockDriftChart, ReplayProtectionChart |
| `layouts/`, `pages/` | AuthLayout/DashboardLayout và 9 page nghiệp vụ |
| `services/` | apiClient, apiErrors, authApi, totpApi, securityApi |
| `types/` | auth.types, totp.types, security.types |
| `tests/` | 10 file test, setup.ts |
| `App.css`, `index.css`, `assets/` | Styles, hình ảnh/tài nguyên |
| `mocks/` | 3 placeholder 0 byte; không phải mock runtime |

Cây chi tiết và các placeholder giữ nguyên xem mục 2 của `PROJECT_STRUCTURE.md`. Các file CSS module 0 byte, `eslint.config.js` rỗng và assets scaffold không phải chức năng đã hoàn tất. Lint hiện dùng `.oxlintrc.json`.

```mermaid
flowchart TD
    A["Browser / App"] --> B["Pages và layouts"]
    B --> C["AuthProvider / hooks"]
    B --> D["Typed services"]
    C --> D
    D --> E["Axios /api"]
    E --> F["FastAPI"]
    F --> G["PostgreSQL / artifact"]
```

## 4. Routing và auth state

| Route | Trạng thái truy cập | Page / hành vi |
|---|---|---|
| `/` | Công khai | Loading khi khôi phục phiên; authenticated → dashboard, còn lại → login |
| `/login` | Công khai | Đã authenticated → dashboard; OTP_REQUIRED → verify-otp |
| `/register` | Công khai | Tạo tài khoản; success sau response, chuyển login bằng nút |
| `/verify-otp` | Có challenge trong memory | Không có challenge/otp_required → login; đã authenticated → dashboard |
| `/dashboard` | ProtectedRoute | Tổng quan tài khoản và session |
| `/security` | ProtectedRoute | Trạng thái TOTP, setup/disable |
| `/security/setup` | ProtectedRoute | QR enrollment, cancel, enable |
| `/security/login-history` | ProtectedRoute | Lịch sử phân trang |
| `/security/lab` | ProtectedRoute | Lazy Security Lab & Charts |
| `*` | Công khai | NotFoundPage |

| AuthStatus trong source | Ý nghĩa |
|---|---|
| `loading` | Khôi phục/kiểm tra lại session |
| `unauthenticated` | Session không hợp lệ/không có (401 /me), hoặc logout/clearChallenge thành công |
| `otp_required` | Login yêu cầu challenge, chưa authenticated |
| `authenticated` | Response /me, login hoặc verify OTP xác nhận thành công |
| `error` | Khôi phục session lỗi khác 401, ví dụ 503/network; không giả định logout |

```mermaid
stateDiagram-v2
    [*] --> loading
    loading --> authenticated: /me thành công
    loading --> unauthenticated: /me 401
    loading --> error: /me lỗi khác
    error --> loading: Retry
    unauthenticated --> otp_required: OTP_REQUIRED
    unauthenticated --> authenticated: AUTHENTICATED
    otp_required --> authenticated: Verify thành công
    otp_required --> unauthenticated: Hủy / challenge invalid
    authenticated --> unauthenticated: Logout thành công
    authenticated --> loading: Refresh session
```

- Provider dùng operationRef để bỏ qua kết quả thao tác đã bị thay thế; lỗi /me xóa user/challenge. ProtectedRoute chỉ render Outlet khi authenticated; error hiển thị nút kiểm tra lại, loading hiển thị spinner. Không có interceptor tự coi mọi HTTP 401 là logout.
- Challenge có challengeId, expiresIn và expiresAt trong React memory, không ghi Web Storage; refresh mất challenge, cần login lại. Hết hạn hiển thị trạng thái hết hạn và người dùng quay lại login; backend là quyết định cuối.
- Logout chỉ đổi UI state sau khi API resolve; lỗi giữ thông báo, không tuyên bố logout thành công.
- Auth level PASSWORD/TOTP là thông tin Backend trả về, không phải cơ chế cấp quyền phía client.

## 5. Hợp đồng HTTP mà Frontend đang sử dụng

Tất cả đường dẫn đầy đủ bên dưới có prefix `/api`. Kiểu dữ liệu là interface TypeScript, không phải runtime schema validator hoặc quyết định thay Backend. Xem D04/D09/D10 sau khi owner đối chiếu.

| Method | Endpoint | Request | Response / sử dụng |
|---|---|---|---|
| POST | /api/auth/register | username, email, password | id, username, email |
| POST | /api/auth/login | username, password | AUTHENTICATED + user hoặc OTP_REQUIRED + challenge_id, expires_in; two_factor_required tương ứng |
| POST | /api/auth/verify-otp | challenge_id, otp (string) | AUTHENTICATED + user |
| GET | /api/auth/me | Session cookie | User với id, username, email, role, two_factor_enabled, auth_level |
| POST | /api/auth/logout | {} | Chỉ cần API resolve thành công |
| GET | /api/2fa/status | — | status, enabled |
| POST | /api/2fa/setup | password | PENDING, qr_code, algorithm, digits, period, expires_in |
| POST | /api/2fa/cancel-setup | {} | status, enabled, reauthentication_required |
| POST | /api/2fa/enable | password, otp | status, enabled, reauthentication_required |
| POST | /api/2fa/disable | password, otp | status, enabled, reauthentication_required |
| GET | /api/security/history | limit=20, cursor tùy chọn | items, next_cursor |
| GET | /api/security/statistics | — | period_days=7, login_success/failed, otp_failed, rate_limited |
| GET | /api/lab/results/rate-limit | — | Metadata + before/after, p95_ms |
| GET | /api/lab/results/clock-drift | — | Metadata + rows |
| GET | /api/lab/results/replay | — | Metadata + rows |

History dùng cursor opaque do Server cấp, lưu stack cursor cho nút trước/sau; làm mới đưa về trang đầu. Event có event_type, created_at, outcome, reason; không tự tạo Admin history.

## 6. Form, OTP và QR lifecycle

### 6.1 Register / Password

- Username trim, ASCII chữ/số/underscore 3–50 ký tự; email trim, tối đa 254 và input type email. Password 15–128 code points, giữ nguyên; không trim/lowercase.
- Register form hiện không có Confirm Password riêng. Login dùng username/password; Backend quyết định validation, trùng lặp và chính sách.
- PasswordInput có hiển thị/ẩn, label và autocomplete phù hợp; loading disable thao tác. Không lưu Password vào storage.

### 6.2 OTP

- OTPInput dùng type text, inputMode numeric, pattern 6 ASCII digits; lọc ký tự không phải chữ số, giữ leading zero, ví dụ 048219 (giá trị test).
- VerifyOTPPage kiểm tra regex và deadline trước submit. Lỗi verify xóa input; INVALID_CHALLENGE đưa về login. Không tự sinh/kiểm tra tính hợp lệ mật mã OTP ở Browser.
- useCountdown tính max(0, ceil((expiresAt - Date.now())/1000)), tick 250 ms qua timer và dừng khi 0; cleanup khi deadline đổi/unmount. Không tái sử dụng kết quả countdown của deadline cũ.

### 6.3 QR và bật/tắt TOTP

- UI đọc DISABLED/PENDING/ENABLED từ Backend. Setup gửi password, nhận QR và profile SHA1/6 digits/30s theo type; thời hạn hiển thị dựa expires_in.
- QR chỉ giữ trong React state, hiển thị khi còn hạn; timer hết hạn xóa setup, deadline, password, OTP và đọc lại status. Hết hạn ở UI không tự cancel credential trên Backend; nếu còn PENDING cần thao tác hủy hợp lệ.
- Cancel thành công xóa QR/input và refresh status; Enable/Disable cần password + OTP, sau thành công xóa input, refreshSession và điều hướng login. Backend chịu trách nhiệm revoke session theo contract.
- Reload/unmount không khôi phục QR cũ. Không ghi QR/Secret/OTPAuth URI/token vào public asset, Web Storage, console/analytics hoặc evidence. Không chứa secret trong biến Vite phía client.

## 7. API client và xử lý lỗi thực tế

Axios baseURL `/api`, timeout 10000 ms, withCredentials true, header JSON và X-CSRF-Guard: 1. Session cookie HttpOnly do Backend cấp; client không đọc raw token. CSRF/Origin, cookie flags, CORS và quyền truy cập phải được Backend kiểm tra. Cấu hình client không thay thế các kiểm soát đó.

| HTTP / code | Hành vi hiện có |
|---|---|
| 401 /me | unauthenticated; ProtectedRoute về login |
| 401 INVALID_CHALLENGE ở verify | Xóa challenge/user, về login |
| INVALID_OTP / INVALID_CREDENTIALS | Hiển thị message Backend hoặc fallback; không tự xác minh |
| 403, 409, 422 | Message Backend hoặc fallback chung; chưa có mapper riêng cho từng field/status |
| RATE_LIMITED + message + retry_after dạng number | Hiển thị message và số giây thử lại; không tự reset limiter |
| 503 /me hoặc network | AuthStatus error; ProtectedRoute cho retry |
| 503 ở API khác | Message Backend hoặc fallback thích hợp; không báo thành công giả |
| 404 LAB_RESULT_NOT_FOUND | Empty state cho kịch bản tương ứng; lỗi 404 khác vẫn là lỗi |

apiErrors.ts ưu tiên message hợp lệ trong response; nếu không có response thì thông báo kết nối, nếu không có message thì fallback 401/503 hoặc fallback chung. AuthError có request_id tùy chọn; chưa có UI trace request_id toàn cục hoặc đọc Retry-After header. Không tuyên bố các cơ chế này đã triển khai.

## 8. Security Lab, hiệu năng và UX

- SecurityLabPage lấy 4 nguồn dữ liệu bằng Promise.allSettled (statistics, ba kịch bản); lỗi một nguồn không ngăn kết quả nguồn thành công được hiển thị. Không tạo số liệu thay artifact chưa có.
- Provenance UI phân biệt Simulation/Measured, run_id, component, commit rút gọn, measured_at (UTC) và dirty; metadata còn có config, patch_sha256 trong type, không phải mọi field đều hiện trên UI.
- RateLimitChart, ClockDriftChart, ReplayProtectionChart hiển thị kết quả theo dữ liệu Backend trả về; LoginActivityChart dùng thống kê tài khoản. Frontend không chạy thí nghiệm, không tự gắn nhãn measured.
- FEH-13.4: React.lazy dynamic import SecurityLabPage trong ProtectedRoute, Suspense spinner trong lúc tải. Người chưa xác thực không mount lazy page. Đây là tách thời điểm tải code, không phải security boundary hoặc giảm tổng mọi chunk.
- FEH-13.3: tách context instance khỏi provider; bỏ import thừa; cập nhật loading từ tương tác, setState trong kết quả async thay vì đồng bộ effect; ignore stale result sau cleanup/request mới; dùng timer expiry; bổ sung kiểm thử.
- UX: form có label, hint, loading/empty/error; điều hướng sidebar, nút refresh, xác nhận disable. Việc kiểm tra keyboard/focus/contrast và viewport 360/1280 trên Browser thực tế vẫn là QA cần thực hiện, chưa có chứng nhận WCAG.

## 9. Kiểm thử và CI

### 9.1 Suite đã có — 10 file / 17 case

| File dưới frontend/src/tests | Case | Phạm vi |
|---|---:|---|
| App.test.tsx | 1 | Lazy route chỉ tải sau auth guard |
| AuthContext.test.tsx | 2 | Phân biệt 503 với session hết hạn; 401 /me |
| LoginPage.test.tsx | 1 | OTP_REQUIRED → verify OTP |
| RegisterPage.test.tsx | 2 | Username validation; success sau API resolve |
| VerifyOTPPage.test.tsx | 1 | Giữ leading zero và submit string |
| ProtectedRoute.test.tsx | 3 | Authenticated, anonymous redirect, retry khi lỗi |
| LoginHistoryPage.test.tsx | 2 | event/reason/cursor và next/previous/refresh |
| TwoFactorSetupPage.test.tsx | 2 | Enable + refresh session; xóa QR/input khi expire |
| SecurityLabPage.test.tsx | 1 | Empty state khi artifact thiếu |
| useCountdown.test.tsx | 2 | Deadline/cleanup và thay deadline |
| **Tổng** | **17** | 10 test files |

Các test mock API hoặc provider; đây không phải E2E với Backend/PostgreSQL thật. setup.ts nạp jest-dom, cleanup và ResizeObserver mock; vite.config.ts dùng jsdom.

### 9.2 Lệnh QA

PowerShell, từ root repository:

```powershell
cd frontend
npm.cmd ci
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
npm.cmd run dev
```

Production build dùng `tsc --noEmit && vite build`; preview dùng `npm.cmd run preview`. Không commit node_modules/dist.

### 9.3 GitHub Actions

`.github/workflows/frontend-ci.yml` (Frontend CI) dùng ubuntu-latest, Node 24.15.0, npm ci theo lockfile, typecheck → lint → test → build. Trigger push develop/feature/frontend, PR vào develop/main, workflow_dispatch; quyền contents: read, timeout 15 phút, concurrency cancel-in-progress theo ref.

- CI #1, commit cf85d13738b3eba8899889ebabb78a61fada00e2: [run 47559200447](https://github.com/baonguyenmh2021-cpu/secureauth-totp/actions/runs/47559200447), SUCCESS.
- CI #2, commit 3309065f65802a1490ad5c8911f486e9d30d2b72: [run 47595347958](https://github.com/baonguyenmh2021-cpu/secureauth-totp/actions/runs/47595347958), SUCCESS, 06/12/2026. Xác nhận trạng thái run qua GitHub; không suy diễn số liệu chi tiết CI từ log local.

### 9.4 Evidence local do người triển khai cung cấp

Windows, Node 24.15.0/npm 11.12.1 theo preflight đã báo; Vite 8.3.8, Vitest 5.1.2.

| Tiêu chí | Trước FEH-13.3/13.4 | Sau FEH-13.3/13.4 (06/12/2026) |
|---|---:|---:|
| Typecheck | PASS | PASS |
| Oxlint | 8 warnings / 0 errors | 0 warnings / 0 errors |
| Tests | 8 files / 12 PASS | 10 files / 17 PASS |
| JS entry minified | 805.46 kB | 367.69 kB |
| JS entry gzip | 241.09 kB | 118.25 kB |
| Security Lab chunk | nằm trong entry | 440.12 kB (gzip 124.58 kB) |
| CSS | 19.27 kB (gzip 4.61 kB) | 19.27 kB (gzip 4.61 kB) |
| Build | PASS, warning chunk >500 kB | PASS, không warning chunk |

Sau: Vitest 6.88 s, Vite build 1.29 s theo log local. JS entry giảm 54.35%; tổng hai JS chunk 807.81 kB, không tuyên bố tổng bundle giảm. Thời gian build chỉ là kết quả một lần chạy, không benchmark có kiểm soát. Không suy ra latency/TTI từ kích thước file.

## 10. Ownership và nghiệm thu

| Chủ đề | Owner chính | Phối hợp |
|---|---|---|
| Auth API/cookie/CSRF | TV2 | TV3 |
| QR/2FA/replay | TV4 | TV1, TV2, TV6, TV3 |
| History/statistics/lab | TV5 | TV2, TV6, TV3 |
| DB/migration/integration | TV6 | TV2, TV4, TV5 |
| UI/UX, typed client, FE QA | TV3 | TV2, TV4, TV5, TV6 |

| Hạng mục | Trạng thái tại baseline |
|---|---|
| FEH-13.1 Frontend Hardening | Đã tích hợp vào develop (18cf2cd) |
| FEH-13.2 Frontend CI | Push TV3, CI SUCCESS |
| FEH-13.3 Lint cleanup | Local và CI PASS |
| FEH-13.4 Bundle optimization | Local và CI PASS |
| FEH-13.5 D08 | Bản cập nhật này, chờ review/merge |
| FEH-13.6 PROJECT_STRUCTURE | Cập nhật inventory TV3 cùng PR, chờ review/merge |

Còn phải review PR TV3 → develop, kiểm thử CI trên PR, smoke test toàn luồng thật (register/login/QR/enable/login lại/OTP/history/lab/logout), các nhánh lỗi và 2FA disable, đối chiếu owner API, evidence artifact và deployment. Không dùng PASS Frontend thay Backend release/activation gate; không mở gate chỉ vì CI xanh.

## 11. Nguồn đối chiếu

- [Baseline Frontend 3309065](https://github.com/baonguyenmh2021-cpu/secureauth-totp/commit/3309065f65802a1490ad5c8911f486e9d30d2b72), `git ls-files frontend`, package.json/lock, source routes/services/pages/types/tests và workflow.
- [Develop 18cf2cd](https://github.com/baonguyenmh2021-cpu/secureauth-totp/commit/18cf2cdcf3aaa99f840f9d9c4ca182b82c90efb4), trạng thái lấy ngày 06/12/2026; chưa chứa các commit TV3 CI/cleanup mới tại thời điểm đối chiếu.
- Log local người triển khai ngày 06/12/2026 và CI #2 nêu tại mục 9.
- D08 v0.1, PROJECT_STRUCTURE V4, D04–D07/D09–D11; tài liệu owner Backend chưa được revalidate trong PR chỉ-Frontend này.
