> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# SecureAuth-TOTP — Authentication Sequence Diagrams

**Phiên bản:** 1.1 — 30/11/2026, Draft đồng bộ Bài 03.5–03.8, DEC-AUTH-79–100.
**Owner:** TV2; **Reviewer:** TV4/TV5/TV6; **ID:** D06.

> Revision 1.1: giữ 5 sequenceDiagram và 2 flowchart; thêm late-expiry branch ở SD-AUTH-03, đồng bộ transaction Bài 03.6; sơ đồ nguồn chưa render/kiểm thử runtime.  
**Đường dẫn:** `docs/architecture/authentication_sequence.md`.  
**Trạng thái:** Đã chốt thiết kế TV2; chưa nghiệm thu code, migration hoặc test tích hợp.

**Cơ sở:** `authentication_requirements.md` v1.0, `authentication_api.md` v1.0 (bản đồng bộ D05/D04 v1.1), `PROJECT_STRUCTURE.md`, `secureauth_schema_v2.sql` và DEC-AUTH-55–82. DDL hiện tại chưa có DB-REV-01–04; sơ đồ mô tả mục tiêu sau khi TV6 đồng bộ. Khi kiến trúc cũ khác contract mới, ưu tiên quyết định TV2 đã chốt trong phạm vi Auth và phối hợp owner cập nhật tài liệu chung.

## 1. Danh mục và quy ước

| Sơ đồ | Use Case | Endpoint | Thành công |
|---|---|---|---|
| SD-AUTH-01 | UC-AUTH-01 Register | POST /api/auth/register | 201 |
| SD-AUTH-02 | UC-AUTH-02 Login | POST /api/auth/login | 200 AUTHENTICATED hoặc OTP_REQUIRED |
| SD-AUTH-03 | UC-AUTH-03 Verify OTP | POST /api/auth/verify-otp | 200 AUTHENTICATED |
| SD-AUTH-04 | UC-AUTH-04 Me | GET /api/auth/me | 200 |
| SD-AUTH-05 | UC-AUTH-05 Logout | POST /api/auth/logout | 204 |

Mermaid sequenceDiagram: thời gian từ trên xuống; `alt` là nhánh loại trừ, `opt` là bước tùy điều kiện; nét đứt là phản hồi. DB Layer đại diện Repository, SQLAlchemy và PostgreSQL, không bỏ qua Repository. Auth Service sở hữu transaction ghi; các service hỗ trợ dùng cùng DB Session, không commit riêng. Tên hàm là contract thiết kế, cần đối chiếu với owner.

## 2. Luồng dùng chung: Request Guard và Context

```mermaid
flowchart TD
    A[Request ID do server tạo] --> B{POST thay đổi trạng thái?}
    B -->|Có| C{Origin và X-CSRF-Guard hợp lệ?}
    C -->|Không| D[403 CSRF_REJECTED]
    C -->|Có| E{Content-Type JSON?}
    E -->|Không| F[415 UNSUPPORTED_MEDIA_TYPE]
    E -->|Có| G{Schema hợp lệ?}
    G -->|Không| H[422 VALIDATION_ERROR đã lọc]
    G -->|Có| I[Authentication Context]
    B -->|GET me| I
    I --> J{Điều kiện truy cập thỏa?}
    J -->|Không| K[401 hoặc 409 theo endpoint]
    J -->|Có| L[Application Service]
    L --> M[Response theo API Contract]
```

POST Logout vẫn qua guard/schema nhưng không yêu cầu session hợp lệ. Register/Login/Verify OTP từ chối nếu có session hợp lệ. OTP_PENDING không phải Role. `/me` đọc DB, không gia hạn TTL. Lỗi hệ thống tại bất kỳ bước nào dùng 500/503 phù hợp, không trả raw exception. Mọi Auth Response có `Cache-Control: no-store`, `X-Request-ID`; lỗi có request_id tương ứng. Rate Limit chỉ áp dụng theo nghiệp vụ; admission có transaction trước khi xác minh. Context đọc ban đầu không thay thế recheck dưới khóa cho thao tác nhạy cảm.

## 3. SD-AUTH-01 — Register Account

```mermaid
sequenceDiagram
    actor U as User
    participant F as TV3 Frontend
    participant R as Auth Router
    participant S as Auth Service TV2
    participant P as Password Utility
    participant D as DB Layer TV6
    participant L as Security Logger TV5
    U->>F: Nhập username, email, password
    F->>R: POST /api/auth/register
    R->>R: Guard, schema, context
    R->>S: register()
    S->>D: Kiểm tra trùng hỗ trợ
    alt Định danh đã tồn tại
        S->>D: Kết thúc transaction đọc
        S-->>R: ACCOUNT_CONFLICT
        R-->>F: 409
    else Có thể đăng ký
        S->>P: hash_password()
        P-->>S: Argon2id hash
        S->>D: INSERT user role=user, flush
        alt UNIQUE username hoặc email vi phạm
            S->>D: Rollback
            S-->>R: ACCOUNT_CONFLICT
            R-->>F: 409
        else Insert thành công
            S->>L: REGISTER_SUCCESS
            L->>D: INSERT security event
            S->>D: Commit
            D-->>S: Commit xác nhận
            S-->>R: RegisterResponse
            R-->>F: 201 Created
            F-->>U: Chuyển Login
        end
    end
```

**Bất biến:** UNIQUE DB là hàng rào cuối chống đăng ký đồng thời; chỉ map 409 cho constraint định danh đã biết. Không tạo credential, challenge, session; không Set-Cookie đăng nhập. Nếu log bắt buộc hoặc commit thất bại, áp dụng mục 8.

## 4. SD-AUTH-02 — Password Login

```mermaid
sequenceDiagram
    actor U as User
    participant F as TV3 Frontend
    participant R as Auth Router
    participant S as Auth Service TV2
    participant L as Security TV5
    participant P as Password Utility
    participant C as Challenge Service
    participant A as Session Service
    participant D as DB Layer TV6
    U->>F: Nhập username và password
    F->>R: POST /api/auth/login
    R->>R: Guard, schema, context
    R->>S: login()
    S->>L: Atomic PASSWORD admission
    L->>D: Khóa rate keys theo thứ tự
    L-->>S: Decision
    alt Blocked
        S->>L: Ghi BLOCKED attempt và event
        S->>D: Commit
        S-->>R: RATE_LIMITED
        R-->>F: 429 + Retry-After
    else Allowed
        S->>D: Tìm và khóa User nếu có
        S->>P: Verify password hoặc dummy hash
        P-->>S: Kết quả
        alt Unknown user hoặc password sai
            S->>L: Failure counter và log
            S->>D: Commit
            S-->>R: INVALID_CREDENTIALS
            R-->>F: 401
        else Password đúng
            S->>D: Đọc và khóa Credential
            alt NONE, DISABLED, PENDING nhất quán
                S->>A: Tạo Session PASSWORD
                A->>D: INSERT session không có challenge FK
                S->>L: PASSWORD SUCCESS, LOGIN_SUCCESS
                S->>D: Commit
                S-->>R: AuthenticatedResponse
                R-->>F: 200 + Set-Cookie
            else ENABLED nhất quán
                S->>C: Tạo challenge mới
                C->>D: Revoke challenge mở cũ
                C->>D: INSERT challenge digest và TTL
                S->>L: PASSWORD SUCCESS, CHALLENGE_CREATED
                S->>D: Commit
                S-->>R: OTPRequiredResponse
                R-->>F: 200, không cấp session cookie
            else Credential bất thường
                S->>D: Rollback
                S-->>R: System error
                R-->>F: 500/503 phù hợp
            end
        end
    end
```

**Bất biến:** login dùng username chuẩn hóa; PASSWORD limiter dùng identifier/IP, dummy hash cho user không tồn tại; không reset OTP limiter khi tạo challenge. Cập nhật limiter thành công theo policy TV5, không reset IP dùng chung tùy tiện. Challenge mở cũ bao gồm row expired chưa terminal. Session PASSWORD chỉ khi trạng thái credential phù hợp. `LOGIN_SUCCESS` chỉ cùng transaction tạo session, không ghi khi chỉ đúng password và còn OTP.

## 5. SD-AUTH-03 — Verify Login OTP

```mermaid
sequenceDiagram
    actor U as User
    participant F as TV3 Frontend
    participant R as Auth Router
    participant S as Auth Service TV2
    participant L as Security TV5
    participant M as Verify and Replay TV4
    participant T as TOTP Core TV1
    participant D as DB Layer TV6
    U->>F: Nhập OTP string 6 chữ số
    F->>R: POST /api/auth/verify-otp
    R->>R: Guard, schema, context
    R->>S: verify_login_otp()
    S->>D: Pre-read digest để tìm candidate user, không khóa
    D-->>S: Candidate identity hoặc không có
    S->>L: OTP admission với các key đã xác định
    L->>D: Khóa rate keys theo thứ tự
    L-->>S: Decision
    alt Blocked
        S->>L: BLOCKED attempt và event
        S->>D: Commit
        S-->>R: RATE_LIMITED
        R-->>F: 429 + Retry-After
    else Allowed
        S->>D: Khóa User, Credential, Challenge nếu có
        S->>S: Giờ server mới, recheck trạng thái
        alt Challenge không hợp lệ hoặc không tìm thấy
            S->>L: Rejection log và limiter theo policy
            S->>D: Commit
            S-->>R: INVALID_CHALLENGE
            R-->>F: 401
        else Challenge và Credential hợp lệ
            S->>M: Verify OTP với credential đã khóa
            M->>M: Giải mã secret
            M->>T: match_totp() với giờ server
            T-->>M: MATCHED / NO_MATCH / AMBIGUOUS
            M->>M: Kiểm tra matched step tăng đơn điệu
            alt No match, replay hoặc ambiguous
                M-->>S: Rejected
                S->>L: Failure counter và log
                S->>D: Commit
                S-->>R: INVALID_OTP
                R-->>F: 401
            else Verified
                M->>D: UPDATE last_used_time_step
                M-->>S: VERIFIED và matched step
                S->>S: Lấy UTC mới, recheck TTL trước consume
                alt Challenge hết hạn trong verify
                    Note over S,D: DR-08 - cách rollback step hoặc staging chờ owner
                    S->>D: Bảo đảm không commit step/consume/session
                    S->>L: Ghi rejection và counter theo contract
                    S->>D: Commit failure nếu đủ điều kiện
                    D-->>S: Commit xác nhận
                    S-->>R: INVALID_CHALLENGE
                    R-->>F: 401, không cấp Cookie
                else Còn hạn và đủ điều kiện
                    S->>D: Consume Challenge qua Challenge Service
                    S->>D: INSERT Session qua Session Service
                    S->>L: OTP SUCCESS, LOGIN_SUCCESS
                    S->>D: Commit
                    D-->>S: Commit xác nhận
                    S-->>R: AuthenticatedResponse TOTP
                    R-->>F: 200 + Set-Cookie
                end
            end
        end
    end
```

**Bất biến:** pre-read chỉ tìm candidate identity, không xác thực; khóa đủ rate keys trước User → Credential → Challenge → Session. Nếu candidate/key thay đổi, không lấy thêm khóa sai thứ tự; dừng và thiết kế lại admission ở transaction mới theo policy 03.6. Challenge không tồn tại vẫn kiểm soát IP. Kiểm tra TTL 120s, purpose LOGIN_OTP, cùng user, chưa revoke/consume, credential ENABLED. Dữ liệu bất thường/lỗi decrypt → system error, không giả làm OTP sai. TOTP SHA1, 6 digits, period 30s, T0=0, window ±1; reject nhiều match; chỉ nhận step lớn hơn last_used_time_step. Consume, step update, session cùng user và log bắt buộc trong một transaction. OTP sai giữ challenge, không gia hạn; TV5 quyết định policy chi tiết với invalid challenge. Session evidence giữ nguyên khi challenge hết TTL sau consume. Nhánh late expiry là invariant thiết kế DEC-86/99, không khẳng định đã triển khai rollback từng phần. SAVEPOINT sau đủ khóa hoặc staging tương đương do TV4/TV6 xác nhận; nếu không bảo đảm được thì không tích hợp chức năng.

**Concurrency:** nếu A và B cùng challenge, A commit trước; B phải đọc lại trạng thái sau khóa, nhận INVALID_CHALLENGE (hoặc 429 nếu admission chặn trước). Nếu A rollback xác định, B chỉ có thể thành công khi tất cả điều kiện vẫn hợp lệ. UNIQUE challenge FK và composite FK là hàng rào DB bổ sung.

## 6. SD-AUTH-04 — Get Current User

```mermaid
sequenceDiagram
    actor U as User
    participant F as TV3 Frontend
    participant R as Auth Router
    participant A as Auth Dependencies
    participant S as Session Service
    participant D as DB Layer TV6
    U->>F: Mở hoặc reload website
    F->>R: GET /api/auth/me + Cookie
    R->>A: get_current_user()
    alt Thiếu cookie hoặc token sai định dạng
        A-->>R: UNAUTHENTICATED
        R-->>F: 401
    else Token có định dạng hợp lệ
        A->>S: validate_session()
        S->>S: SHA-256 digest
        S->>D: Đọc Session, User, Credential, evidence
        alt Dữ liệu và phiên hợp lệ
            S->>S: Suy ra PASSWORD hoặc TOTP
            S-->>A: Current User an toàn
            A-->>R: CurrentUserResponse
            R-->>F: 200 OK
        else Hết hạn, revoked hoặc evidence sai
            S-->>A: UNAUTHENTICATED
            R-->>F: 401
        else Database không khả dụng
            S-->>A: SERVICE_UNAVAILABLE
            R-->>F: 503
        end
    end
```

**Bất biến:** DB validation mỗi protected request; đọc nhất quán, không gia hạn TTL 8h, không tạo session/cookie. PASSWORD có FK null, phù hợp credential hiện tại; TOTP có evidence consumed đúng user/purpose trước expiry và không muộn hơn session.created_at, không revoked, credential hiện tại phù hợp. Không hạ cấp TOTP thành PASSWORD khi evidence hỏng. Challenge đã hết TTL sau consume không làm session hết hạn. FE không coi 503 là logout.

## 7. SD-AUTH-05 — Logout

```mermaid
sequenceDiagram
    actor U as User
    participant F as TV3 Frontend
    participant R as Auth Router
    participant S as Auth Service TV2
    participant A as Session Service
    participant D as DB Layer TV6
    participant L as Logger TV5
    U->>F: Nhấn Logout
    F->>R: POST /api/auth/logout body rỗng object
    R->>R: Guard, schema
    R->>S: logout()
    alt Thiếu cookie hoặc token sai định dạng
        S-->>R: No session to revoke
        R-->>F: 204 + Clear Cookie
    else Có token cần tra cứu
        S->>A: revoke_session()
        A->>D: Pre-read và khóa theo thứ tự chung
        alt Session còn hiệu lực
            A->>D: UPDATE revoked_at
            A-->>S: Revoked
            S->>L: LOGOUT_SUCCESS
            L->>D: INSERT event
            S->>D: Commit
            S-->>R: Logout thành công
            R-->>F: 204 + Clear Cookie
        else Không tồn tại, hết hạn hoặc revoked
            A-->>S: Không cần thay đổi
            S->>D: Kết thúc transaction
            R-->>F: 204 + Clear Cookie
        else Database không khả dụng
            S->>D: Rollback nếu transaction còn mở
            S-->>R: SERVICE_UNAVAILABLE
            R-->>F: 503
        end
    end
```

**Bất biến:** idempotent, CSRF luôn kiểm tra, 204 không body, xóa cookie đúng name/path/host môi trường. Chỉ revoke session hiện tại; không revoke các session khác hoặc challenge pending. TV4 dùng revoke-all khi thay đổi TOTP. Không báo thành công khi lỗi DB cần thiết. FE xóa current user sau 204.

## 8. Luồng dùng chung: kết thúc transaction

```mermaid
flowchart TD
    A[Application Service] --> B{Outcome}
    B -->|Thành công| C[Commit dữ liệu và log bắt buộc]
    B -->|Thất bại xác thực dự kiến| D[Commit counter và log]
    B -->|Lỗi trước commit| E[Rollback]
    C --> F{Commit xác nhận?}
    D --> G{Commit xác nhận?}
    F -->|Có| H[Success Response và cookie nếu cần]
    G -->|Có| I[401 hoặc 429 theo nghiệp vụ]
    F -->|Không| J[500 hoặc 503, không cấp cookie]
    G -->|Không| J
    E --> J
```

- Không throw HTTPException cho lỗi xác thực bên trong block transaction khiến counter/log bị rollback; trả outcome rồi map HTTP sau commit.
- Lỗi UNIQUE định danh khi Register: rollback rồi 409; lỗi constraint khác phân loại riêng, không giả là trùng account.
- Lỗi log bắt buộc trước commit: rollback dữ liệu chưa commit. Khi commit mất kết nối và kết quả bất định, không khẳng định rollback thành công, không tự retry commit, không cấp cookie mới.
- Lỗi HTTP delivery sau commit không hoàn tác transaction đã commit. Session/challenge có thể tồn tại đến khi hết hạn/revoke; client kiểm tra /me hoặc login lại theo contract, không tự gửi lại OTP.

## 9. Ma trận truy vết

| SD | UC / AC chính | File TV2 chủ yếu | Test |
|---|---|---|---|
| 01 | UC-01; AC-01,02,17,18 | router, schemas, service, repository, security | test_auth_schemas.py; integration/test_auth_*.py |
| 02 | UC-02; AC-03–05,15,17 | router, schemas, service, repository, security, challenge_service, session_service | test_auth_schemas.py; integration/test_auth_*.py |
| 03 | UC-03; AC-06–11,15,17 | router, schemas, service, repository, challenge_service, session_service, security | integration/test_auth_token_services.py; test_auth_flow.py |
| 04 | UC-04; AC-11,12,16,18 | router, schemas, dependencies, session_service, repository, security | integration/test_auth_http.py; test_auth_flow.py |
| 05 | UC-05; AC-12,13,16 | router, schemas, service, session_service, repository, security | integration/test_auth_http.py; test_auth_flow.py |

UC và AC ở bảng là dạng rút gọn của UC-AUTH/AC-AUTH. Guard và dependencies hỗ trợ mọi endpoint phù hợp. AC-14 tích hợp TV4/TV6; `test_password.py` kiểm thử utility dùng chung. TV6 phối hợp `tests/integration/test_auth_flow.py`, `test_concurrency.py` và các bài test tích hợp liên quan. Không tạo mã BR mới.

| Bảng | Register | Login | Verify OTP | Me | Logout |
|---|---|---|---|---|---|
| users | CR | R | R | R | R khi cần khóa owner |
| totp_credentials | —* | R | RU | R | — |
| auth_challenges | —* | CRU | RU | R | — |
| sessions | R* | CR* | CR* | R | RU |
| login_attempts | — | C | C | — | — |
| security_logs | C | C | C | — | C |
| rate_limit_states | — | CRU | CRU | — | — |

C=create, R=read, U=update. * Context kiểm tra session nếu có cookie có thể đọc thêm user/credential/evidence; bảng phản ánh luồng nghiệp vụ chính, không phải mọi câu SQL. Logout cần pre-read owner và lock User trước Session. Chỉ thao tác theo nhánh phù hợp.

## 10. Decision Log và điều kiện tích hợp

| DEC | Phương án đã chốt |
|---|---|
| DEC-AUTH-79 A | 5 SD tương ứng 5 UC; tách guard và transaction failure dùng chung |
| DEC-AUTH-80 A | Pre-read không khóa chỉ xác định candidate/key; recheck dưới khóa, giờ server mới |
| DEC-AUTH-81 A | Response/cookie sau commit xác nhận; commit failure counter/log; không giả định rollback khi commit bất định |
| DEC-AUTH-82 A | Trace SD tới API, file, DB, AC và kiểm thử nhánh lỗi/concurrency |

**Chờ phối hợp:** TV1/TV4 match result và replay interface; TV5 threshold IP, invalid challenge, reset policy; TV6 DB-REV-01 partial unique open challenge, 02 composite FK và unique challenge evidence thay auth_level, 03 ENROLLMENT scope, 04 unique request_id + attempt_type. Bài 03.6 đã chốt transaction boundary, ordered upsert/lock, refresh ORM và UTC clock phía TV2; timeout cụ thể chờ TV6, cơ chế late expiry chờ TV4/TV6. Xem mục 11. Chưa sửa SQL, Python, Excel hay GitHub. Sơ đồ Mermaid là nguồn editable; chưa kiểm tra render bằng Mermaid CLI hoặc chạy test PostgreSQL.


## 11. Transaction & Concurrency Design — đồng bộ Bài 03.6

Nguồn: Word TV2 Bài 03, mục 03.6, DEC-AUTH-83–90; DEC-99 ở mục 03.8. Nội dung bảng giữ nguyên từ Word, mô tả thiết kế mục tiêu chứ không phải schema/implementation đã chạy.

### 11.1. Transaction boundary và lock order

READ COMMITTED, row-level locks, UNIQUE/FK/CHECK và recheck. Một SQLAlchemy Session/request với Autobegin; không mở begin() chồng tùy tiện. Application Service commit/rollback; repository/supporting services không commit; get_db cleanup. Me đọc một statement snapshot phù hợp, không gia hạn TTL.

| Thứ tự | Nhóm row | Quy tắc |
| --- | --- | --- |
| 1 | Rate Limit States | Sắp xếp (scope, scope_key), upsert và lock từng key |
| 2 | Users | Khóa theo ID; điểm đồng bộ khi Credential chưa có |
| 3 | TOTP Credentials | Lock, refresh, kiểm trạng thái và replay |
| 4 | Auth Challenges | Lock theo ID; recheck token, TTL, purpose |
| 5 | Auth Sessions | Lock theo token_digest; kiểm lại trạng thái |

| Nghiệp vụ | Rate | User | Credential | Challenge | Session |
| --- | --- | --- | --- | --- | --- |
| Register | — | INSERT | — | — | Context |
| Login | Lock | Lock | Lock nếu có | Lock/tạo nếu ENABLED | Tạo nếu PASSWORD |
| Verify OTP | Lock | Lock | Lock | Lock | Tạo |
| Me | — | Read | Read | Read | Read |
| Logout | — | Lock nếu cần | — | — | Lock |
| Setup 2FA | Lock | Lock | Lock/tạo | — | Lock |
| Enable/Disable | Lock | Lock | Lock | Lock | Lock |
| Cancel Setup | — | Lock | Lock | — | Lock |

Có thể bỏ nhóm khóa không liên quan, không quay ngược thứ tự. Xét FK locks khi logging; pre-read chỉ xác định candidate, nếu key thay đổi dừng transaction, không thêm key ngược thứ tự, không auto retry P0. Refresh ORM dưới khóa khi chưa có thay đổi cần giữ. Khởi tạo rate row bằng ON CONFLICT DO NOTHING rồi SELECT FOR UPDATE từng key theo thứ tự, giữ đến outcome/commit. Policy account/IP và reset chờ TV5.

### 11.2. UTC clock, late expiry và lỗi DB

Dùng UTC mới sau khóa; `now()`/`CURRENT_TIMESTAMP` là transaction start trong PostgreSQL, `clock_timestamp()` là thời gian thực. Clock chung chờ owner thống nhất. created_at/expires_at truyền tường minh từ thời điểm cấp 120s/8h; recheck trước consume. Nếu hết hạn sau step update thì không được commit step, consume, session, LOGIN_SUCCESS. SAVEPOINT sau đủ khóa hoặc staging tương đương chờ TV4/TV6; failure counter/log theo contract. Nếu lỗi hệ thống trước commit rollback; nếu commit bất định không cấp cookie, không tự retry.

| SQLSTATE | Ý nghĩa | Xử lý |
| --- | --- | --- |
| 23505 | Unique violation | Rollback, map theo constraint; 409 chỉ định danh trùng |
| 23503 / 23514 | FK / CHECK | Rollback, lỗi bất nhất hoặc nghiệp vụ phù hợp |
| 40P01 / 40001 | Deadlock / serialization failure | Rollback, lỗi tạm thời, không auto retry P0 |
| 55P03 | Lock unavailable | Rollback, lỗi tạm thời |

Timeout hữu hạn do TV6 thống nhất, không nhầm pool timeout và lock timeout. DB-REV-01–04 cần migration TV6; không SET NULL hoặc downgrade phiên legacy thiếu evidence.

### 11.3. Transaction plan

| TX | Phạm vi |
| --- | --- |
| TX-AUTH-01 | Register: User + event; UNIQUE chống trùng đồng thời |
| TX-AUTH-02 | Login: admission, verify, challenge/session, attempts/logs |
| TX-AUTH-03 | Verify: admission, step, consume, session, attempts/logs |
| TX-AUTH-04 | Me: đọc nhất quán, không sửa dữ liệu |
| TX-AUTH-05 | Logout: revoke hiện tại + event; idempotent |

Login trước Enable: phiên PASSWORD vừa tạo bị Enable revoke. Enable trước Login: thấy ENABLED và OTP_REQUIRED. Verify trước Disable: phiên vừa tạo bị revoke; Disable trước Verify: challenge revoke, không tạo phiên. Giả định nghiệp vụ hợp lệ và commit thành công. Cookie đến sau revoke vẫn phải kiểm DB ở protected API.

### 11.4. 16 kịch bản PostgreSQL dự kiến

| ID | Kịch bản | Kết quả dự kiến |
| --- | --- | --- |
| TC-TX-01 | Hai Register cùng Username | Một tài khoản |
| TC-TX-02 | Hai Register cùng Email | Một tài khoản |
| TC-TX-03 | Hai Login tạo Challenge | Một challenge mở |
| TC-TX-04 | Hai Verify cùng Challenge | Tối đa một Session |
| TC-TX-05 | Replay OTP Step | Không chấp nhận lại |
| TC-TX-06 | Challenge hết hạn khi chờ khóa | Không cấp phiên |
| TC-TX-07 | Concurrent limiter | Không lost update |
| TC-TX-08 | Tạo rate row đồng thời | Không trùng PK |
| TC-TX-09 | Session INSERT lỗi | Rollback step/consume |
| TC-TX-10 | Log bắt buộc ghi lỗi | Không xác nhận thành công |
| TC-TX-11 | Password/OTP sai | Lưu counter/log |
| TC-TX-12 | Login đồng thời Enable | Không bypass TOTP |
| TC-TX-13 | Verify đồng thời Disable | Không cấp phiên sai trạng thái |
| TC-TX-14 | Hai Logout | Idempotent |
| TC-TX-15 | Deadlock/timeout | Không cấp Cookie |
| TC-TX-16 | Commit bất định | Không auto retry/cookie |

Tất cả TC-TX-01–16: PLANNED, chưa chạy. TV6 dùng secureauth_test, worker có DB sessions độc lập, Barrier/Event, fixture đã commit. Không dùng SQLite thay bằng chứng PG locks. Coverage bổ sung trong các test liên quan: expiry trong lúc verify, TTL tạo sau chờ lock, không commit partial success khi late expiry; không tự tăng số test Excel.

### 11.5. Decision Log bổ sung

| DEC-AUTH | Quyết định A đã chốt |
| --- | --- |
| 83 | READ COMMITTED + locks/constraints/recheck |
| 84 | Autobegin, một DB Session/request, get_db cleanup |
| 85 | Thứ tự Rate Limit → User → Credential → Challenge → Session, User anchor |
| 86 | Pre-read/refresh, không lấy key sai thứ tự, UTC clock và TTL recheck |
| 87 | ON CONFLICT DO NOTHING, khóa từng key đến outcome/commit |
| 88 | DB-REV-01–04, migration TV6, không SET NULL, map unique theo constraint |
| 89 | Commit failure counter/log, rollback lỗi hệ thống, không auto retry/ambiguous cookie |
| 90 | 5 test TV2, 16 kịch bản PostgreSQL độc lập |

Các DEC trên mang tiền tố DEC-AUTH-, phương án A. DEC-97–100 xác nhận review có điều kiện và invariant late expiry; không đóng DR-08/09. Tham chiếu [D04](authentication_api.md), [D05](authentication_requirements.md), [D07](authentication_design_review.md). Chưa chạy Mermaid CLI, PostgreSQL, Python hoặc migration.


## Sơ đồ luồng Authentication D17

![D17 – Authentication Flow](../diagrams/authentication_flow.png)

D17 bổ trợ các Sequence Diagram bằng flow tổng quát Register/Login/OTP/Session. Chi tiết thứ tự transaction và concurrency vẫn theo các sequence trong tài liệu này.
