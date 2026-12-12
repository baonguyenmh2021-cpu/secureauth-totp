# Kiến trúc tổng thể hệ thống SecureAuth-TOTP

| Thông tin | Giá trị |
|---|---|
| Dự án | ĐT16 – SecureAuth-TOTP |
| Mã tài liệu | D03 |
| Đường dẫn mục tiêu | `docs/architecture/system_architecture.md` |
| Phiên bản / ngày | 1.0 – Cập nhật đồng bộ theo codebase trên nhánh `develop` |
| Owner chính | TV6 – Trúc + các thành viên |
| Reviewer đề xuất | TV1, TV2, TV3, TV4, TV5 |
| Trạng thái | **Đồng bộ với mã nguồn đang chạy trên `develop` (local dev & PostgreSQL QA); production rollout vẫn là hạng mục riêng** |
| Phụ thuộc | `PROJECT_STRUCTURE.md`, `README.md`, D01–D14, `docs/threat_model/threat_model.md`, `docs/report/research_evidence.md` |

> Tài liệu mô tả kiến trúc Modular Monolith & Layered Architecture thực tế của SecureAuth-TOTP trên nhánh `develop` (6 module Backend: `totp`, `auth`, `qrcode`, `two_factor`, `security_lab`; Frontend React/Vite; PostgreSQL V3 7 bảng). Việc triển khai production (TLS, reverse proxy, rotation key) vẫn là phạm vi riêng ngoài local dev/QA.

> **Nguyên tắc kiểm soát thay đổi:** D03 là bản draft mới. Không dùng tài liệu này để tự sửa `PROJECT_STRUCTURE.md`, README, schema, code hoặc phân công nghiệp vụ. Chỉ cập nhật kiến trúc chung sau khi owner liên quan review và nhóm thống nhất.

## 1. Mục tiêu và phạm vi

SecureAuth-TOTP là hệ thống web xác thực hai yếu tố (Two-Factor Authentication – 2FA) sử dụng Time-Based One-Time Password (TOTP), QR Code và ứng dụng Authenticator trên điện thoại. Phạm vi ĐT16 gồm ba yêu cầu chính:

1. Tự triển khai TOTP theo RFC 6238 dựa trên HMAC và đối chiếu test vector RFC.
2. Xây dựng website đăng ký/đăng nhập, đăng ký và kích hoạt TOTP bằng QR, xác minh OTP khi đăng nhập.
3. Phân tích và trình diễn trong lab cô lập các nội dung OTP guessing, Rate Limiting, Clock Drift, Replay Protection và giới hạn bảo mật của TOTP.

Tài liệu mô tả:

- System Context và topology chạy local.
- Kiến trúc Backend Modular Monolith theo Layered Architecture.
- Ranh giới module và quyền sở hữu của sáu thành viên.
- Luồng tương tác giữa Frontend, Authentication, Two-Factor, TOTP Core, Security và Database.
- Các nguyên tắc bảo mật, session, transaction và tích hợp.
- Phân biệt quyết định đã chốt, baseline đề xuất và vấn đề còn mở.

Không thay thế tài liệu API chi tiết, Authentication Design, Database Design, Use Case, Sequence Diagram hoặc Security Lab Report. Những nội dung này thuộc D04–D14, D17–D20 và D28.

## 2. Kiến trúc tổng quan

### 2.1. Kiểu kiến trúc

Baseline V3 định hướng hệ thống theo:

- **Monorepo:** Frontend, Backend, Database migration, tài liệu, test và evidence nằm trong cùng repository.
- **Modular Monolith:** một Backend FastAPI, chia module theo trách nhiệm; không tách thành các microservice độc lập trong phạm vi đồ án.
- **Layered Architecture:** Router → Application Service → Repository → SQLAlchemy Model → PostgreSQL; Schema, Dependencies và Configuration hỗ trợ các tầng.
- **Client–Server:** Browser chỉ giao tiếp với Backend qua HTTP API; không kết nối trực tiếp PostgreSQL.
- **Server-side Session:** Backend tạo, kiểm tra và thu hồi session; không dùng JWT song song trong baseline Authentication đã chốt.

Các nguyên tắc này kế thừa `PROJECT_STRUCTURE.md` V3 và README Foundation. Việc triển khai thực tế phải tiếp tục giữ cấu trúc và dependency hiện có, không tạo lại Vite hoặc tự ý thay framework.

### 2.2. System Context

```mermaid
flowchart LR
    U[Người dùng] --> B[Browser]
    B --> FE[React + TypeScript]
    FE -->|HTTP /api/*| VP[Vite Dev Proxy]
    VP -->|Development only| API[FastAPI]
    API --> PG[(PostgreSQL)]
    API --> AUTH[Authentication]
    API --> MFA[Two-Factor]
    API --> SEC[Security / Lab Results]
    AUTH --> MFA
    AUTH --> SEC
    MFA --> SEC
    MFA --> QR[QR Helper]
    MFA --> CORE[TOTP Core]
    SEC --> LAB[Lab Harness]
    LAB -->|test only| CORE
    LAB --> TDB[(Test Database riêng)]
    LAB --> OUT[CSV / JSON đã lọc]
    SEC --> OUT
```

**Diễn giải:**

- Người dùng thao tác trên Browser; React + TypeScript chịu trách nhiệm giao diện, trạng thái hiển thị và gọi API.
- Trong môi trường phát triển local, Frontend gọi đường dẫn tương đối `/api/*`; Vite proxy chuyển tiếp đến FastAPI tại `127.0.0.1:8000`.
- FastAPI điều phối các Router và module nghiệp vụ. Backend dùng SQLAlchemy Session và psycopg để làm việc với PostgreSQL.
- TOTP Core là module thuật toán độc lập, không phụ thuộc FastAPI hoặc Database.
- Lab Harness sử dụng dữ liệu synthetic, fixture và Database test riêng. Kết quả được lọc trước khi cung cấp cho API đọc dữ liệu hoặc xuất CSV/JSON.

Vite Proxy chỉ là cấu hình development. Production cần HTTPS và cấu hình reverse proxy/host phù hợp; topology triển khai production chưa được chốt trong các nguồn bàn giao hiện có.

### 2.3. Topology chạy local theo README Foundation

| Thành phần | Địa chỉ / vai trò trong môi trường local |
|---|---|
| Browser | Mở giao diện tại `http://localhost:5173` |
| Vite | Development server và proxy `/api` |
| FastAPI / Uvicorn | Backend tại `http://127.0.0.1:8000` |
| PostgreSQL | Database local, mặc định cổng `5432` |
| `secureauth_dev` | Database phát triển |
| `secureauth_test` | Database kiểm thử; không dùng để thay thế DB dev |

Mỗi máy thành viên có cấu hình kết nối và thông tin xác thực riêng. Không đưa password, token, encryption key hoặc secret vào repository. Ứng dụng không dùng tài khoản PostgreSQL superuser cho kết nối runtime.

System Health Check chỉ xác nhận trạng thái nền tảng/khả năng phản hồi theo thiết kế; không phải chức năng Login, Session Validation hoặc Authorization.

## 3. Kiến trúc Backend theo tầng

### 3.1. Luồng phụ thuộc giữa các tầng

```mermaid
flowchart TD
    C[Browser / Frontend] --> R[Router]
    SC[Request / Response Schemas] -. validate and serialize .-> R
    DEP[Dependencies / Security Guards] -. context and access .-> R
    R --> APP[Application Service]
    APP --> SVC[Domain / Supporting Services]
    APP --> REP[Repository]
    SVC --> REP
    REP --> MODEL[SQLAlchemy Models]
    MODEL --> DB[(PostgreSQL)]
    CFG[Core Config] -. configuration .-> APP
```

| Thành phần | Trách nhiệm kiến trúc | Ranh giới cần giữ |
|---|---|---|
| `main.py` | Khởi tạo FastAPI và đăng ký các Router | Một nơi đăng ký Router; tránh đăng ký endpoint trùng |
| Router | Nhận HTTP request; với Auth áp dụng Guard → Schema → Auth Context theo DEC-AUTH-95; gọi Application Service và ánh xạ kết quả sang HTTP | Không chứa nghiệp vụ phức tạp hoặc tự quản lý SQL transaction riêng |
| Schemas | Kiểm tra và định nghĩa request/response | Không truy vấn Database; không trả password hash, token digest, raw secret hoặc dữ liệu nội bộ |
| Application Service | Điều phối nghiệp vụ, gọi các module hỗ trợ và sở hữu transaction của use case | Xác định commit/rollback; chỉ trả kết quả đã được xác nhận |
| Supporting Service | Thực hiện nghiệp vụ chuyên biệt như Challenge, Session, TOTP Verify, Replay, Rate Limit hoặc Logging | Dùng chung DB Session theo hợp đồng; không tự commit ngoài transaction owner |
| Repository | Truy vấn và cập nhật dữ liệu qua Session được truyền vào | Không tự tạo Session hoặc commit rời rạc |
| SQLAlchemy Models | Biểu diễn bảng, quan hệ, constraint và index | Schema/migration do TV6 quản lý sau review |
| Dependencies / Guards | Cung cấp DB Session, kiểm tra Session, Origin/CSRF và context | Không dùng trạng thái Frontend thay cho kiểm tra Backend |
| Core Config | Đọc cấu hình và biến môi trường | Không hard-code hoặc commit giá trị bí mật |

### 3.2. Nguyên tắc phụ thuộc module

Baseline import direction trong Design TV2:

```text
main
  → router
    → service / dependencies / schemas
      → challenge_service / session_service / security / repository
        → database models
```

- Module nghiệp vụ không import ngược Router hoặc Application Service của module khác.
- TV4 cung cấp Verification/Replay Service để TV2 gọi; TV4 không sở hữu endpoint `/api/auth/verify-otp` và không tự cấp Authentication Session cho Login.
- TV5 cung cấp Rate Limiter và Security Logging dùng chung; không thay thế nghiệp vụ Authentication của TV2 hoặc Two-Factor của TV4.
- TV1 chỉ cung cấp thuật toán HOTP/TOTP; không phụ thuộc Database, FastAPI, QR hoặc Rate Limiter.
- TV6 cung cấp Database foundation và test support; không tự sửa nghiệp vụ của owner khác.

Các tên hàm, import path và kiểu kết quả giữa module phải được ghi trong Integration Contract và xác nhận bởi bên cung cấp/bên nhận trước khi tích hợp.

## 4. Các module và trách nhiệm sở hữu

| Module / thành phần | Owner | Trách nhiệm chính | Không thuộc phạm vi tự quyết |
|---|---|---|---|
| `core/` | TV2 / TV6 theo file | Security utilities, Dependencies, Configuration | Không tạo cơ chế Session hoặc Config trùng lặp |
| `database/` | TV6 | Base, Engine, Session theo request, Models, migration và fixture | Không đổi BR/UC của module khác |
| `modules/totp/` | TV1 | HOTP, TOTP, Dynamic Truncation, match step và RFC vectors | Không quản lý Secret tài khoản, QR, DB, Challenge hoặc Replay |
| `modules/auth/` | TV2 | Register, Login, Verify OTP endpoint, Challenge, Session, Me, Logout | Không viết lại TOTP Core hoặc QR helper |
| `modules/qrcode/` | TV4 | OTPAuth URI và QR PNG trong bộ nhớ | Không cấp Session hoặc xác minh Login độc lập |
| `modules/two_factor/` | TV4 | Secret lifecycle, encryption, Setup, Enable, Status, Cancel, Disable, Verify và Replay | Không sở hữu `/api/auth/verify-otp`, không tự cấp Login Session |
| `modules/security_lab/` | TV5 | Rate Limiting, Security Logging, Clock Drift/Replay/Guessing Lab, Metrics và kết quả đọc | Không tắt phòng thủ ứng dụng chính, không tạo công cụ nhắm hệ thống ngoài |
| `frontend/` | TV3 | Register/Login/Verify OTP, QR Setup, Dashboard, Security History/Lab UI và API client | Không xác minh OTP, không kết nối Database, không tự quyết quyền truy cập |
| `tests/` và QA tích hợp | TV6 điều phối; từng TV sở hữu test module | Unit, API, PostgreSQL concurrency, integration và regression | TV6 không thay owner sửa nghiệp vụ module |

### 4.1. Ranh giới giữa Auth và Two-Factor

**TV2 – Authentication:**

- Sở hữu 5 API: Register, Login, Verify OTP, Current User (`/me`) và Logout.
- Quản lý Challenge đăng nhập, Session và trạng thái xác thực.
- Với Login bật 2FA, chỉ tạo Challenge `OTP_REQUIRED`; không cấp Session đầy đủ.
- Khi Verify OTP thành công, TV2 điều phối consume Challenge, tạo Session và ghi log bắt buộc trong transaction của use case.

**TV4 – Two-Factor:**

- Sở hữu Secret Key, mã hóa/giải mã Secret, OTPAuth URI, QR và vòng đời Credential.
- Sở hữu các API quản lý 2FA như Setup, Enable, Status, Cancel Setup và Disable theo contract đã duyệt.
- Cung cấp service xác minh TOTP và Replay Protection để TV2 gọi.
- Không tạo Authentication Session riêng trong luồng Login.

**TV1 – TOTP Core:**

- Cung cấp hàm sinh HOTP/TOTP và xác minh mã theo thời gian.
- Target Authentication yêu cầu phân biệt `MATCHED`, `NO_MATCH`, `AMBIGUOUS` và `matched_step` theo DEC-AUTH-73.
- Tên hàm, timestamp bắt buộc/tùy chọn, chữ hoa/thường của `algorithm` và kiểu trả về vẫn cần TV1/TV4 chốt theo DR-05; không coi chữ ký cũ V3 là hợp đồng tích hợp cuối.

### 4.2. Phân biệt Security Defense và Security Lab

`security_lab` có hai phạm vi khác nhau:

1. **Defense services dùng trong nghiệp vụ thật:** Rate Limiter và Security Logger được TV2/TV4 gọi trước/sau các bước xác thực theo contract.
2. **Lab/Experiments:** các harness mô phỏng OTP guessing, Clock Drift và Replay bằng dữ liệu synthetic, fixture và Database test riêng.

Không được tạo một API trên ứng dụng chính để tắt Rate Limiter hoặc giảm bảo mật nhằm làm mô hình “trước phòng thủ”. So sánh trước/sau phải nằm trong harness/fixture cô lập. API đọc history/statistics/lab results (nếu được duyệt) chỉ trả dữ liệu được phép, theo Session hiện tại và không chạy kịch bản tấn công theo URL tùy ý từ Client.

## 5. Kiến trúc dữ liệu ở mức hệ thống

### 5.1. Bảy bảng logic trong V3

| Bảng | Owner nghiệp vụ chính | Mục đích |
|---|---|---|
| `users` | TV2 | Tài khoản, Username/Email đã chuẩn hóa và Password Hash |
| `totp_credentials` | TV4 | Trạng thái Credential, Secret đã mã hóa, Enrollment và Replay step |
| `auth_challenges` | TV2 | Challenge đăng nhập có Purpose, TTL và trạng thái consume/revoke |
| `sessions` | TV2 | Digest Session Token, User, expiry, revoke và bằng chứng liên kết Challenge khi cần |
| `login_attempts` | TV2 / TV5 | Ghi nhận từng lần thử xác thực theo Request ID và Attempt Type |
| `security_logs` | TV2 / TV4 / TV5 | Security Events đã lọc dữ liệu nhạy cảm |
| `rate_limit_states` | TV5 | State Rate Limiting bền vững theo scope/key, có thể gồm account và IP |

Đây là danh mục bảng logic theo V3 và Design TV2/TV6, không phải xác nhận DDL đã được áp dụng. TV6 chịu trách nhiệm DBML, Data Dictionary, migration và constraint sau khi owner review.

### 5.2. Các điểm Database cần bảo toàn

- Thời gian lưu theo `timestamptz`, quy ước UTC.
- Raw Password, OTP, Challenge Token, Session Token, Secret Key và encryption key không được lưu/log ở dạng không phù hợp.
- TOTP Secret cần được Backend khôi phục để xác minh; không dùng Password Hash một chiều thay cho encryption.
- Trạng thái bật 2FA lấy từ `totp_credentials`; không lưu Boolean trùng trong `users` theo DEC-AUTH-05.
- `auth_level` được suy ra từ bằng chứng Session; không lưu trường enum `auth_level` trực tiếp trong Session theo DEC-AUTH-35 phương án B.
- Challenge và Session có ràng buộc theo User; Session TOTP phải liên kết bằng chứng Challenge đã tiêu thụ hợp lệ theo thiết kế.
- Replay step được lưu theo Credential và cập nhật nguyên tử.
- Rate Limit state phải hỗ trợ scope/key và cập nhật đồng thời an toàn.
- Login Attempts và Security Events là hai loại dữ liệu riêng; có Request ID chung nhưng không gộp thành một bản ghi nghiệp vụ.

### 5.3. Database revisions và giới hạn hiện tại

Design TV2 yêu cầu TV6 xử lý DB-REV-01–04:

- **DB-REV-01:** Partial unique cho Challenge đang mở theo User; xử lý cả row expired chưa terminal theo thiết kế.
- **DB-REV-02:** Session có liên kết Challenge nullable, unique và composite FK cùng User; không tùy tiện `SET NULL` hoặc làm mất evidence đã consume.
- **DB-REV-03:** Bổ sung scope `ENROLLMENT` cho Rate Limiting.
- **DB-REV-04:** Unique `(request_id, attempt_type)` cho Login Attempts.

Không chạy SQL, không tạo migration và không đánh dấu các revision đã áp dụng trong chat tài liệu này. DDL V2 là nguồn thiết kế cũ cần đối chiếu với TV6; D13–D14 mới là tài liệu DB mục tiêu.

## 6. Các luồng nghiệp vụ chính

### 6.1. Register

1. Frontend gửi `username`, `email`, `password` đến Auth Router.
2. Router kiểm tra Guard/Schema; Auth Service chuẩn hóa Username/Email, kiểm tra trùng và gọi Password Security Utility.
3. Password được hash Argon2id; không lưu bản rõ.
4. User và Security Event bắt buộc được ghi theo transaction.
5. Thành công trả Register Response; không tự tạo Credential, Challenge hoặc Session. Frontend chuyển người dùng đến Login.

### 6.2. Login khi chưa bật TOTP

1. Frontend gửi Username và Password.
2. Auth Router kiểm tra request; Auth Service thực hiện PASSWORD Rate Limit và xác minh Password.
3. Theo DEC-AUTH-15, không có Credential hoặc Credential ở trạng thái DISABLED/PENDING thì có thể tạo Session PASSWORD; Credential ENABLED thì chuyển sang Challenge OTP_REQUIRED.
4. Chỉ sau commit được xác nhận mới gửi Session Cookie.
5. Frontend gọi `/api/auth/me` để khôi phục Current User.

### 6.3. Login khi TOTP đã bật

```mermaid
sequenceDiagram
    actor U as User
    participant FE as React Frontend
    participant A as TV2 Auth
    participant L as TV5 Rate Limiter
    participant M as TV4 Two-Factor
    participant T as TV1 TOTP Core
    participant DB as TV6 Database
    U->>FE: Username + Password
    FE->>A: POST /api/auth/login
    A->>L: PASSWORD admission
    A->>DB: Đọc User / Credential state
    A->>A: Verify Password
    A->>DB: Tạo Challenge digest, TTL 120s
    A-->>FE: OTP_REQUIRED + opaque challenge_id
    U->>FE: Nhập OTP từ Authenticator
    FE->>A: POST /api/auth/verify-otp
    A->>L: OTP admission
    A->>M: Verify và Replay check
    M->>DB: Đọc Credential, giải mã Secret
    M->>T: Match TOTP theo giờ Server
    T-->>M: MATCHED / NO_MATCH / AMBIGUOUS
    M-->>A: Verification outcome
    A->>DB: Step + consume Challenge + Session + required logs
    A->>DB: Commit một lần
    A-->>FE: Authenticated Response + HttpOnly Cookie
    FE->>A: GET /api/auth/me
    A-->>FE: CurrentUserResponse
```

Sơ đồ là luồng mục tiêu đã tổng hợp từ Authentication Sequence; nhánh lỗi, concurrency và late expiry được mô tả chi tiết ở D06. Không cấp Session đầy đủ khi Password chỉ đúng nhưng TOTP còn pending.

**Bất biến:**

- Challenge Token được sinh từ 32 byte ngẫu nhiên, chỉ trả raw token một lần và lưu SHA-256 digest.
- Challenge Login có TTL tuyệt đối 120 giây; OTP sai không gia hạn Challenge.
- Verify xác định User từ Challenge, không nhận User ID do Client tự chọn.
- TV4 xác minh Secret, match TOTP và kiểm tra Replay; TV2 sở hữu Challenge/Session và endpoint Verify.
- OTP phải khớp duy nhất; `AMBIGUOUS` bị từ chối. `matched_step` phải mới hơn step đã dùng.
- Step update, Challenge consume, Session create và mandatory logs phải nhất quán trong transaction thành công.
- Lỗi xác thực dự kiến phải lưu counter/log theo contract trước khi trả 401/429. Lỗi hệ thống không được giả làm OTP sai.
- Chỉ cấp Cookie sau khi commit thành công được xác nhận.

### 6.4. Setup và Enable TOTP

1. Người dùng đã có Session đầy đủ; Setup yêu cầu Password re-auth theo Authentication Requirements.
2. TV4 sinh Secret ngẫu nhiên độc lập, mã hóa để lưu Credential `PENDING`, tạo OTPAuth URI và QR PNG trong bộ nhớ.
3. Response QR dùng `Cache-Control: no-store`; Frontend chỉ hiển thị QR trong thời gian Enrollment còn hiệu lực. Không lưu QR/URI/Secret vào Web Storage, log, analytics hoặc thư mục public.
4. Enrollment có TTL mục tiêu 300 giây theo baseline TV4/V3; không coi QR đã quét là Credential đã ENABLED.
5. Enable yêu cầu Password + OTP Enrollment theo DEC-AUTH-46. TV4 gọi TOTP Core, kiểm tra Replay và chuyển Credential sang ENABLED khi điều kiện hợp lệ.
6. OTP dùng để Enable được tiêu thụ trong Replay state dùng chung với Login; lần Login tiếp theo cần OTP/step mới.
7. Thay đổi TOTP kích hoạt revoke Session và Challenge theo DEC-AUTH-40/TV4 contract; người dùng phải Login lại.

Chi tiết endpoint, status, response, expiry và các nhánh Cancel/Disable thuộc D09 và cần TV4/TV2 xác nhận trước khi chốt.

### 6.5. Current User và Logout

- `/api/auth/me` kiểm tra Session ở Backend trên mỗi Protected Request; không gia hạn TTL.
- `auth_level` trả về là kết quả suy ra từ evidence, không phải field được lưu trực tiếp trong Session.
- Logout thu hồi Session hiện tại, xóa Cookie và idempotent 204 theo DEC-AUTH-39.
- Lỗi Database khi kiểm tra Session/Logout không được diễn giải thành đăng xuất thành công hoặc tự động cấp quyền.

## 7. Security Architecture và Trust Boundaries

### 7.1. Các vùng tin cậy

| Vùng | Mức tin cậy | Dữ liệu / quyền | Kiểm soát bắt buộc |
|---|---|---|---|
| Browser / Frontend | Không tin cậy | User input, OTP đang nhập, Challenge token trong bộ nhớ | Validate UX không thay Backend validation; không giữ Secret/Password/token trong Web Storage; không tự quyết role hoặc Auth Level |
| HTTP API boundary | Biên vào hệ thống | Request, Cookie, Origin, Request ID, IP metadata | Schema strict; Origin allowlist; CSRF guard cho POST; JSON; Request ID do Server tạo; lỗi đã lọc |
| Backend Application | Tin cậy có điều kiện | Nghiệp vụ Auth, Two-Factor, Security | Authorization server-side; Fail Closed; không log bí mật; transaction đúng thứ tự |
| TOTP / Two-Factor services | Internal security boundary | Raw Secret trong thời gian cần thiết, OTP và matched step | TV4 giải mã Secret; TV1 chỉ xử lý bytes/OTP; Replay state được cập nhật nguyên tử |
| Database | Vùng lưu trữ hạn chế | Password Hash, Secret ciphertext, token digests, Challenge, Session, logs và limiter state | Least privilege, constraints, migration review, dev/test tách biệt, không trả ciphertext/digest ra API |
| Security Lab | Vùng thử nghiệm cô lập | Tài khoản/Secret giả, synthetic requests, kết quả thử | Test DB riêng, không nhận URL mục tiêu tùy ý, không tắt bảo vệ ứng dụng chính |

### 7.2. Authentication, Session và Cookie

- Login dùng Username đã chuẩn hóa; Email là thông tin đăng ký/liên hệ theo contract, không thay Username làm định danh Login.
- Password được xử lý bằng Argon2id qua `pwdlib[argon2]`.
- Session Token ngẫu nhiên 32 byte; Database chỉ lưu SHA-256 digest.
- Session có Absolute Timeout 8 giờ; chưa có Idle Timeout trong phạm vi P0; nhiều Session/User được cho phép theo quyết định TV2.
- Session TOTP phải có evidence Challenge đã consumed hợp lệ; Challenge hết TTL sau khi đã consume không tự làm Session TOTP hết hạn.
- Cookie: HttpOnly, SameSite=Lax, Path=/, host-only; Secure khi HTTPS, có ngoại lệ cấu hình local development theo API Contract.
- POST yêu cầu JSON, `X-CSRF-Guard: 1` và Origin thuộc allowlist chính xác; header cố định không phải secret. Không dùng CORS wildcard với credentials.
- Response Authentication dùng `Cache-Control: no-store` và `X-Request-ID` do Server tạo. Không trả raw Session Token trong JSON.
- Không có Session đầy đủ ở trạng thái `OTP_REQUIRED`; Challenge không phải Session hoặc role.
- Role mặc định là `user`; Client không được tự gửi role để nâng quyền. Backend áp dụng Deny by Default và kiểm tra Session, Role, ownership trên từng Protected API.

### 7.3. TOTP và Replay

Website profile theo DEC-AUTH-27: HMAC-SHA1, 6 chữ số ASCII, period 30 giây, T0=0, Window ±1 và dùng giờ Server. Core hỗ trợ thêm SHA-256/SHA-512 và 8 chữ số để đối chiếu RFC.

TOTP Core không tự chống Replay. TV4 kiểm tra `matched_step > last_used_time_step` (hoặc chưa có step đã dùng) và cập nhật nguyên tử. Enrollment và Login dùng chung Replay state theo Credential (DEC-AUTH-29/BR-AUTH-105).

**Không nhầm hai chính sách:** Replay state dùng chung giữa Enrollment/Login theo Credential; Rate Limit scopes lại tách PASSWORD, OTP và ENROLLMENT theo DEC-AUTH-47/75.

### 7.4. Rate Limiting và Logging

Thiết kế TV2 đến DEC-AUTH-75 xác định ba scope độc lập:

- `PASSWORD`: định danh `identifier:<keyed_digest>` cùng IP, áp dụng Login/Re-auth theo contract.
- `OTP`: `user:<user_id>` cùng IP.
- `ENROLLMENT`: `user:<user_id>` cùng IP, tách khỏi OTP dù dùng cùng kiểu định danh.
- Challenge không hợp lệ vẫn phải chịu IP limit phù hợp theo BR-AUTH-076.

DEC-AUTH-76 tách Login Attempts và Security Events, dùng Request ID chung, mã an toàn và không tự commit. TV5 cần xác nhận interface, ngưỡng, reset, Retry-After, canonical IP/trusted proxy và mapping event; không coi các tên hàm/event trong bản bàn giao cũ là contract đã tích hợp.

Mức 5 lần sai/60 giây và chặn 60 giây từ lần sai thứ 5 là baseline đề xuất trong tài liệu, chưa phải policy cuối được TV5 xác nhận. Không reset limiter bằng Challenge mới; không reset key IP dùng chung chỉ vì một User xác thực thành công.

### 7.5. Secret Encryption và Key Management

Secret TOTP phải được lưu dưới dạng ciphertext có bảo vệ toàn vẹn vì Backend cần giải mã để xác minh mã. TV4 V3 đề xuất Fernet từ `cryptography`, khóa cấu hình nằm ngoài Database/repository và không sinh lại mỗi lần chạy. Đây vẫn là phương án đề xuất: TV4/TV6 cần xác nhận thuật toán, cách cấp phát/bảo vệ/backup/rotation key và xử lý lỗi giải mã trước khi coi là implementation contract. Lỗi giải mã phải fail closed; không log Secret hoặc ciphertext trong response.

### 7.6. Bảo vệ dữ liệu và Logging

Không ghi Password, Password Hash, OTP gốc, Secret Key, QR/OTPAuth URI, raw Challenge Token, Session Token, encryption key hoặc toàn bộ request body vào log. API history/statistics chỉ truy xuất dữ liệu thuộc Session hiện tại. Nếu thu thập IP, phải có mục đích, nguồn tin cậy và chính sách lưu/hiển thị do owner thống nhất.

## 8. Transaction, Concurrency và Failure Handling

### 8.1. Transaction ownership

- Một SQLAlchemy DB Session theo request/use case theo thiết kế TV2/TV6; Database Isolation mục tiêu là PostgreSQL READ COMMITTED theo DEC-AUTH-83.
- Lưu ý SQLAlchemy Autobegin: bắt đầu transaction trước query đầu tiên hoặc dùng transaction đã mở; không gọi `begin()` lồng sau khi Session đã autobegin.
- Application Service sở hữu commit/rollback của use case; Repository và Supporting Service chỉ truy vấn, cập nhật hoặc flush theo hợp đồng, không tự commit.
- Với Login Verify, TV2 điều phối Challenge/Session và commit; TV4 thực hiện Verify/Replay trong cùng transaction, không tự commit.
- Với nghiệp vụ Enable/Disable, Application Service của luồng 2FA chịu trách nhiệm transaction theo contract đã thống nhất; các revoke/update liên quan phải nhất quán.
- `get_db` cấp Session và cleanup; không tự commit thay nghiệp vụ.

### 8.2. Lock order và concurrency

Thứ tự khóa chung theo Design TV2:

```text
Rate Limit keys (theo thứ tự cố định)
    → User
        → Credential
            → Challenge
                → Session
```

Pre-read chỉ tìm candidate/identity, không phải bằng chứng xác thực. Sau khi có khóa phải đọc lại và kiểm tra trạng thái. Không bổ sung key theo thứ tự ngược; xét cả khóa ngầm từ FK/logging. Với Rate Limit, cần xử lý race tạo row và giữ atomicity. Replay step, Challenge consume và Session create không được chỉ kiểm tra rồi cập nhật rời rạc.

### 8.3. Kết quả transaction

| Outcome | Hành vi dữ liệu | HTTP/Frontend |
|---|---|---|
| Thành công | Commit dữ liệu nghiệp vụ và log bắt buộc | Chỉ trả Success/Cookie sau khi commit được xác nhận |
| Thất bại xác thực dự kiến | Commit attempt/counter/log theo contract | 401 hoặc 429; không cấp Session |
| Lỗi hệ thống trước commit | Rollback các thay đổi chưa commit | 500/503 phù hợp; không cấp Cookie |
| Commit outcome bất định | Không giả định rollback; không tự retry P0 | Không cấp Cookie; không báo thành công |
| Challenge hết hạn trong lúc Verify | Không commit success mutations (step/session/consume) | Từ chối; cách xử lý SAVEPOINT/staging còn chờ DR-08 |

### 8.4. Kiểm thử concurrency

Các tình huống cạnh tranh phải kiểm tra bằng PostgreSQL test với DB Session riêng cho từng worker. Không dùng SQLite hoặc một SQLAlchemy Session chung cho nhiều thread để chứng minh PostgreSQL row lock. TV6 điều phối test tích hợp; từng owner chịu trách nhiệm test module. Chưa có kết quả PASS nào được suy ra từ sơ đồ hoặc tài liệu.

## 9. Frontend Architecture

Frontend là React + TypeScript + Vite theo Foundation README. Vite proxy `/api` chỉ phục vụ local development; Axios/API Client dùng relative path. Frontend không truy cập Database.

Các vùng chức năng chính theo V3:

- Auth: Register, Login, Verify OTP.
- Two-Factor: QR Setup, Security Settings, trạng thái Credential.
- Dashboard: Current User và điều hướng theo response Backend.
- Security: History, Statistics và Lab Results khi API/contract được owner duyệt.
- Shared UI: Layout, loading, error, empty state, form components.

Quy tắc Frontend:

- Không sinh hoặc xác minh OTP ở Browser.
- Không tự quyết quyền truy cập; `ProtectedRoute` chỉ là điều hướng UX, Backend kiểm tra mọi Protected Request.
- Challenge token chỉ ở React memory theo contract; reload thì người dùng Login lại.
- Session cookie là HttpOnly; JavaScript không đọc raw cookie.
- Không lưu Password, OTP, QR, OTPAuth URI, Secret hoặc token trong localStorage/sessionStorage, console hoặc analytics.
- Không hiển thị `ENABLED`, Authenticated hoặc Dashboard chỉ dựa trên trạng thái UI; phải dựa trên response Backend.
- Mock API chỉ dùng dev/test độc lập và phải gắn nhãn dữ liệu mẫu; không trình bày mock là hệ thống xác thực thật.

## 10. Environment, Deployment và Operations

### 10.1. Development

- Windows 11 là môi trường phát triển được ghi trong README và các tài liệu thành viên.
- Python 3.11.x cho Backend; React/TypeScript/Vite với Node.js theo phiên bản lockfile.
- PostgreSQL 18.x theo README Foundation; SQLAlchemy 2.x, psycopg 3 và Alembic theo dependency được nhóm duyệt.
- Backend và Frontend chạy ở terminal riêng; Frontend gọi `/api` qua Vite proxy.
- Database `secureauth_dev` và `secureauth_test` tách biệt; test chỉ dùng TEST_DATABASE_URL và phải xác nhận đúng database trước thao tác phá hủy dữ liệu.

Các version pin chính xác phải đọc từ `backend/requirements*.txt` và `frontend/package*.json` tại repository đang dùng; không tự nâng phiên bản dựa trên tài liệu kiến trúc.

### 10.2. Production / Deployment

Nguồn hiện có xác định HTTPS và ưu tiên same-origin trong production, nhưng chưa xác định nền tảng host, reverse proxy cụ thể, domain, TLS termination, backup/restore, monitoring hoặc CI/CD release policy. Không tự giả định triển khai cloud hay public internet. Các nội dung này cần nhóm thống nhất nếu nằm trong yêu cầu triển khai cuối kỳ.

### 10.3. Health, Observability và dữ liệu vận hành

- Health Check không thay thế Authentication/Authorization.
- Request ID hỗ trợ truy vết xuyên Router/Service/Logging; không dùng Request ID do Client tự gửi làm nguồn tin cậy.
- Metrics/History/Lab API chỉ trả dữ liệu được phép, đã lọc; không lộ thông tin xác thực.
- Log và evidence phải loại bỏ dữ liệu nhạy cảm trước khi đưa vào repository hoặc báo cáo.

## 11. Những khác biệt giữa V3 và baseline Authentication mới

V3 tiếp tục là nguồn cho cấu trúc module, phân công và nguyên tắc kiến trúc tổng thể. Các chi tiết Authentication sau đây phải theo tài liệu TV2 mới hơn trong phạm vi Auth, không sao chép nguyên trạng V3:

| Chủ đề | Baseline V3 cũ | Thiết kế Authentication mới hơn |
|---|---|---|
| Login identifier | Email | Username đã chuẩn hóa |
| `/auth/me` | ID, username, email, `two_factor_enabled` | Thêm `role` và `auth_level` suy ra từ evidence |
| Session auth level | Mô tả đơn giản | DEC-AUTH-35 phương án B: không lưu enum `auth_level` trực tiếp trong Session |
| TOTP match | `match_totp_step` trả `int/None` | DEC-AUTH-73 yêu cầu phân biệt MATCHED/NO_MATCH/AMBIGUOUS; chữ ký cuối chờ TV1/TV4 |
| Rate Limit | PASSWORD và OTP | PASSWORD, OTP, ENROLLMENT độc lập theo DEC-AUTH-47/75 |
| Attempts / Events | Mô tả chung | DEC-AUTH-76 tách Login Attempts và Security Events |
| Transaction | Mô tả tổng quát | DEC-AUTH-77 Application Service sở hữu transaction; child services không tự commit |
| DB schema | DDL/ERD V3 | DB-REV-01–04 cần TV6 review và migration |
| Review status | V3 baseline | TV2 Design Review PASS WITH CONDITIONS; chưa nghiệm thu code/integration |

Các khác biệt này không cho phép chat tài liệu tự sửa module. Owner của từng hợp đồng phải xác nhận trước khi D03 được Approved.

## 12. Rủi ro, phụ thuộc và điểm còn mở

| ID / nguồn | Vấn đề | Owner cần phối hợp | Ảnh hưởng kiến trúc |
|---|---|---|---|
| DR-01–04 / DB-REV-01–04 | Constraint và schema cần sửa theo thiết kế mới | TV6 + TV2/TV4/TV5 | D13–D14 và mọi Repository/Service phụ thuộc |
| DR-05 / DEC-AUTH-73 | Typed Core result, wrapper, timestamp và algorithm casing chưa thống nhất | TV1 + TV4, TV2 review | D01, D09, Verify flow và Integration Contract |
| DR-06 / DEC-AUTH-75 | Rate Limit threshold, keys, trusted proxy, interface, reset và Retry-After | TV5 + TV6 + TV2/TV4 | D02, D10, D11, DB-REV-03 |
| DEC-AUTH-76 | Event taxonomy TV5 và TV2 cần mapping | TV5 + TV2 + TV6 | Security Logger, Data Dictionary, API/History |
| DR-08 | Challenge có thể hết hạn trong lúc Verify; cần chốt savepoint/staging | TV2 + TV4 + TV6 | Transaction boundary, Session/Replay correctness |
| OPEN-ARCH-01 | Fernet/key management trong bàn giao TV4 mới là đề xuất; chưa chốt rotation và vận hành key | TV4 + TV6 | Secret storage, config, backup/restore và xử lý decrypt failure |
| DR-09 | UTC clock sau lock và thời điểm kiểm tra TTL | TV2 + TV4 + TV5 + TV6 | Challenge, Session, TOTP và Lab |
| Production deployment | Host, reverse proxy, domain, TLS, backup/monitoring chưa được xác định | Nhóm + TV6 | Deployment Guide, không ảnh hưởng local architecture |

Các finding là design review findings, không phải bug đã được tái hiện trên code. Trạng thái Authentication hiện tại là PASS WITH CONDITIONS; không chuyển thành Approved/Implemented chỉ vì tài liệu đã được soạn.

## 13. Điều kiện nghiệm thu D03

- [ ] TV6 xác nhận mô hình Modular Monolith, Layered Architecture và phân ranh giới Database.
- [ ] TV1 xác nhận ranh giới TOTP Core và interface target theo DEC-AUTH-73.
- [ ] TV2 xác nhận Auth API, Challenge, Session, guard và transaction ownership.
- [ ] TV3 xác nhận Frontend topology, API boundary, challenge memory và các trạng thái UI.
- [ ] TV4 xác nhận Secret/QR/Two-Factor/Replay boundary và các luồng Setup/Enable/Disable.
- [ ] TV5 xác nhận Rate Limiter, Security Logging và Lab isolation.
- [ ] TV6 xác nhận DB-REV-01–04, Session scope, PostgreSQL concurrency và test topology.
- [ ] Các sơ đồ trong D03 khớp D04–D14 sau khi owner review.
- [ ] Không có API, bảng, service, deployment provider hoặc nghiệp vụ mới được tự ý thêm.
- [ ] Chỉ sau khi thống nhất mới đề xuất cập nhật `PROJECT_STRUCTURE.md` và các tài liệu chung.

## 14. Nguồn và truy vết

1. `PROJECT_STRUCTURE.md` V3: mục 2–6 (cấu trúc, System Context, Layered Architecture, ownership, Database/API, baseline kỹ thuật).
2. `README.md`: mục 1–4 (Foundation, stack, local topology, cấu trúc thực tế và giới hạn của cây mục tiêu).
3. Word bàn giao TV1–TV6 V3: ranh giới module, API, 2FA, Security Lab, Database, QA và quy trình tích hợp.
4. `authentication_requirements.md`: DEC-AUTH-01–54 và các BR/SPEC/UC/AC.
5. `authentication_api.md`: 5 Authentication endpoints, schema, Cookie, CSRF, Error và transaction contract.
6. `authentication_sequence.md`: SD-AUTH-01–05, guard/schema/context, transaction, locking và failure branches.
7. `authentication_design_review.md`: DR-01–13, DEC-AUTH-97–100 và PASS WITH CONDITIONS.
8. D01 `docs/theory/totp_core.md` và D02 `docs/theory/totp_security.md`: ranh giới thuật toán, bảo mật và lab; hiện vẫn Draft.
9. `Ke_hoach_SecureAuth_DT16_V2.xlsx`: các sheet `Phan_cong`, `Theo_doi_nhiem_vu`, `Yeu_cau_de_tai`, `Quan_ly_tich_hop` và `Test_Cases`.

**Ghi chú:** Tài liệu được tổng hợp từ nguồn nhóm. Các sơ đồ là mô hình thiết kế, không phải kết quả trích xuất từ code runtime. Chưa chạy ứng dụng, chưa truy cập repository live, chưa chạy migration hoặc test tích hợp trong lần soạn D03.


## Sơ đồ hệ thống & nguồn có thể chỉnh sửa

![D16 – System Architecture](../diagrams/system_architecture.png)

Danh mục sơ đồ chuẩn hóa (kèm source Mermaid/DBML và ảnh PNG/SVG phục vụ báo cáo):
- Use Case: [use_case.png](../diagrams/use_case.png) | [use_case.mmd](../diagrams/use_case.mmd)
- System Architecture: [system_architecture.png](../diagrams/system_architecture.png) | [system_architecture.mmd](../diagrams/system_architecture.mmd)
- ERD: [erd.png](../database/erd.png) | [erd.dbml](../database/erd.dbml)
- TOTP Algorithm Flow: [totp_algorithm_flow.png](../diagrams/totp_algorithm_flow.png) | [totp_algorithm_flow.mmd](../diagrams/totp_algorithm_flow.mmd)
- Sequence Đăng nhập 2FA: [authentication_flow.png](../diagrams/authentication_flow.png) | [authentication_flow.mmd](../diagrams/authentication_flow.mmd)
- Sequence Đăng ký QR & 2FA Setup: [two_factor_setup_flow.png](../diagrams/two_factor_setup_flow.png) | [two_factor_setup_flow.mmd](../diagrams/two_factor_setup_flow.mmd)
- Rate Limiting Flow: [rate_limiting_flow.png](../diagrams/rate_limiting_flow.png) | [rate_limiting_flow.mmd](../diagrams/rate_limiting_flow.mmd)
- Replay Protection Flow: [replay_protection_flow.png](../diagrams/replay_protection_flow.png) | [replay_protection_flow.svg](../diagrams/replay_protection_flow.svg) | [replay_protection_flow.mmd](../diagrams/replay_protection_flow.mmd)
- Threat Model & Trust Boundaries: [threat_model_boundaries.png](../diagrams/threat_model_boundaries.png) | [threat_model_boundaries.svg](../diagrams/threat_model_boundaries.svg) | [threat_model_boundaries.mmd](../diagrams/threat_model_boundaries.mmd) | [threat_model.md](../threat_model/threat_model.md)
