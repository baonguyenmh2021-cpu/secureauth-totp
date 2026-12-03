# Technical Decision Register – SecureAuth-TOTP

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D24 |
| Owner | Trưởng nhóm + TV6; mỗi DEC giữ owner nghiệp vụ |
| Reviewer | TV1–TV6 theo phạm vi ảnh hưởng |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – hợp nhất DEC-AUTH-01–100; DEC do TV2 chốt, chưa tự động thành quyết định toàn nhóm** |

> D24 là nơi tra cứu quyết định, không thay Word Bài 02/Bài 03, không đổi ID lịch sử và không tuyên bố module đã triển khai. DEC của TV2 đã chốt được phân biệt với owner sign-off liên module.

## 1. Quy tắc quản lý

1. Giữ nguyên ID `DEC-AUTH-01` đến `DEC-AUTH-100`; không đánh số lại/tái sử dụng.
2. DEC-AUTH-01–54 xuất phát từ Requirements Bài 02; 55–100 từ Architecture/API/Sequence/Transaction/Python Design/Review Bài 03.
3. `A` hoặc `B` là phương án TV2 đã chốt trong phạm vi Authentication; không đồng nghĩa tất cả TV đã approve.
4. Khi quyết định tác động TV1/3/4/5/6, owner module đó phải review contract trước triển khai.
5. Khi thay đổi, ghi ID, lựa chọn cũ/mới, lý do, owner, consumer, API/schema/test ảnh hưởng và trạng thái.
6. Tách trạng thái `TV2_CONFIRMED`, `PENDING_OWNER_REVIEW`, `IMPLEMENTED`, `TESTED`, `APPROVED_GROUP`. Không suy từ tài liệu sang code/test.

## 2. Trạng thái nền

| Hạng mục | Baseline | Trạng thái |
|---|---|---|
| Authentication decisions | 100 DEC-AUTH đã chốt phía TV2 | TV2_CONFIRMED |
| Authentication Design | 8/8 bài Bài 03 | PASS WITH CONDITIONS (design review) |
| Cross-module contracts | TV1/4 Core; TV5 limiter; TV6 DB revisions; TV3 UI | PENDING_OWNER_REVIEW |
| Database V2 | 7 bảng đề xuất | Chưa migration/DB nghiệm thu |
| Security Lab | Kịch bản/metrics | Planned; chưa có measured results |
| Code/tests | Chỉ theo repo thật | Chưa xác minh trong package này |

## 3. DEC-AUTH-01–54 – Requirements Bài 02

## 3. Decision Log

| ID | Phương án | Quyết định |
|---|---|---|
| DEC-AUTH-01 | A | Username + Password, không đăng nhập bằng Email. |
| DEC-AUTH-02 | A | Register thành công chuyển Login, không tự tạo Session. |
| DEC-AUTH-03 | A | Người dùng chủ động bật 2FA sau đăng nhập. |
| DEC-AUTH-04 | A | Server-side Session + HttpOnly Cookie. |
| DEC-AUTH-05 | A | Trạng thái 2FA từ totp_credentials, không lưu Boolean trùng trong users. |
| DEC-AUTH-06 | A | Username 3–50 ASCII, trim/lowercase, chữ/số/_ sau chuẩn hóa. |
| DEC-AUTH-07 | A | Email bắt buộc, duy nhất, chuẩn hóa, chưa xác minh quyền sở hữu. |
| DEC-AUTH-08 | A | Password 15–128 ký tự, không ép tổ hợp ký tự. |
| DEC-AUTH-09 | A | Argon2id qua pwdlib. |
| DEC-AUTH-10 | A | Role mặc định user, từ chối role do Client gửi. |
| DEC-AUTH-11 | A | Confirm Password chỉ kiểm tra tại Frontend; Backend kiểm tra Password. |
| DEC-AUTH-12 | A | Lỗi INVALID_CREDENTIALS chung cho Username không tồn tại và Password sai. |
| DEC-AUTH-13 | A | Dummy Hash khi tài khoản không tồn tại. |
| DEC-AUTH-14 | A | Giới hạn theo Username và IP; dự kiến 5 sai/60s, chặn 60s; phối hợp TV5. |
| DEC-AUTH-15 | A | Không có Credential/DISABLED/PENDING → Session PASSWORD; ENABLED → Challenge. |
| DEC-AUTH-16 | A | Fail Closed, không cấp Session/Challenge nếu không xác minh được điều kiện. |
| DEC-AUTH-17 | A | 409 khi đã có Session hợp lệ, Logout trước khi Login lại. |
| DEC-AUTH-18 | A | PASSWORD SUCCESS khác LOGIN_SUCCESS; LOGIN_SUCCESS chỉ có hiệu lực khi tạo phiên commit thành công. |
| DEC-AUTH-19 | A | Challenge token 32 byte ngẫu nhiên, lưu SHA-256 digest. |
| DEC-AUTH-20 | A | Challenge 120s tuyệt đối, không gia hạn. |
| DEC-AUTH-21 | A | Một Challenge hiện hành/User; Login mới thu hồi Challenge cũ. |
| DEC-AUTH-22 | A | Suy ra trạng thái từ expires_at, consumed_at, revoked_at. |
| DEC-AUTH-23 | A | OTP sai giữ Challenge trong thời hạn; Rate Limit bền vững theo User/IP. |
| DEC-AUTH-24 | A | INVALID_CHALLENGE chung, phân biệt nguyên nhân trong Log đã lọc. |
| DEC-AUTH-25 | A | Challenge token chỉ trong bộ nhớ React; reload thì Login lại. |
| DEC-AUTH-26 | A | OTP String đúng 6 chữ số ASCII, không trim, giữ số 0 đầu. |
| DEC-AUTH-27 | A | HMAC-SHA1, 6 digits, period 30s, T0=0, Window ±1. |
| DEC-AUTH-28 | A | TV4 dùng matched timestep TV1; từ chối mã khớp nhiều timestep. |
| DEC-AUTH-29 | A | Matched step > last used step; dùng chung Enrollment/Login. |
| DEC-AUTH-30 | A | Row-level Lock, transaction chung, thứ tự khóa thống nhất. |
| DEC-AUTH-31 | A | Cập nhật step, consume Challenge, tạo Session và nhật ký bắt buộc cùng transaction. |
| DEC-AUTH-32 | A | OTP sai không consume; commit Rate Limit và nhật ký thất bại. |
| DEC-AUTH-33 | A | INVALID_OTP chung cho sai và Replay; log nguyên nhân xác định được. |
| DEC-AUTH-34 | A | Session token 32 byte ngẫu nhiên, SHA-256 digest, độc lập Challenge. |
| DEC-AUTH-35 | B | Chỉ lưu Session, suy ra cấp độ xác thực bằng bằng chứng bổ sung; không lưu auth_level trực tiếp (phương án B). |
| DEC-AUTH-36 | A | HttpOnly, SameSite=Lax, Path=/, host-only, Secure HTTPS; ngoại lệ HTTP cục bộ. |
| DEC-AUTH-37 | A | Absolute Timeout 8h, không gia hạn, chưa có Idle Timeout P0. |
| DEC-AUTH-38 | A | Nhiều Session/User, chưa xây giao diện quản lý thiết bị. |
| DEC-AUTH-39 | A | Logout thu hồi phiên hiện tại, xóa Cookie, idempotent 204. |
| DEC-AUTH-40 | A | Enable/Disable/đổi Secret thu hồi mọi Session và Challenge; Login lại. |
| DEC-AUTH-41 | A | Kiểm tra Session PostgreSQL trên mọi Protected Request. |
| DEC-AUTH-42 | A | Role user/admin cơ bản, không mở rộng quản trị. |
| DEC-AUTH-43 | A | Deny by Default, Backend kiểm tra Session, Role, ownership. |
| DEC-AUTH-44 | A | Origin allowlist + custom header + Content-Type phù hợp + SameSite=Lax. |
| DEC-AUTH-45 | A | Same-origin qua Vite Proxy; production HTTPS; CORS origin cụ thể nếu cần. |
| DEC-AUTH-46 | A | Setup Password; Enable Password + OTP Enrollment; Disable Password + OTP mới. |
| DEC-AUTH-47 | A | PASSWORD, OTP, ENROLLMENT độc lập; giới hạn tài khoản/IP, phối hợp TV5/TV6. |
| DEC-AUTH-48 | A | Tách Login Attempts và Security Logs; Request ID; không ghi bí mật. |
| DEC-AUTH-49 | A | Error Code thống nhất, thông báo an toàn, Request ID, Fail Closed. |
| DEC-AUTH-50 | A | Lab cô lập, dữ liệu thử nghiệm, hệ thống chính luôn giữ phòng thủ. |
| DEC-AUTH-51 | A | Session liên kết Challenge đã tiêu thụ; Composite FK, UNIQUE, giữ bằng chứng khi còn tham chiếu. |
| DEC-AUTH-52 | A | UNIQUE(request_id, attempt_type), mỗi loại tối đa một lần/request. |
| DEC-AUTH-53 | A | Khóa Rate Limit keys theo thứ tự cố định → User → Credential → Challenge → Session. |
| DEC-AUTH-54 | A | Giữ 184 mã BR, 36 SPEC, 5 UC, 18 AC. |

## 4. DEC-AUTH-55–58 – Architecture & responsibilities

| ID | Phương án | Tóm tắt |
|---|---|---|
| DEC-AUTH-55 | A | Giữ Modular Monolith, Layered Architecture và cấu trúc thư mục mục tiêu. |
| DEC-AUTH-56 | A | Phân vai Router, Service, Repository và Schema. |
| DEC-AUTH-57 | A | Supporting Services; tránh Circular Import và trùng trách nhiệm module. |
| DEC-AUTH-58 | A | Giữ 5 file test TV2 và phối hợp Integration Test trên PostgreSQL. |

## 5. DEC-AUTH-59–72 – API, schemas, validation, request guard

| ID | Phương án | Tóm tắt |
|---|---|---|
| DEC-AUTH-59 | A | 5 endpoint `/api/auth`; Login bằng Username. |
| DEC-AUTH-60 | A | `X-CSRF-Guard: 1`, Origin allowlist, POST JSON, Logout body empty object. |
| DEC-AUTH-61 | A | User ID trong JSON là decimal string. |
| DEC-AUTH-62 | A | Register response tối thiểu; Login/Verify status; Me trả user; Logout 204. |
| DEC-AUTH-63 | A | Error envelope thống nhất; validation errors 422; retry_after 429. |
| DEC-AUTH-64 | A | Cookie dev/HTTPS riêng; Session TTL 8 giờ. |
| DEC-AUTH-65 | A | Register/Login/Verify từ chối nếu đã có Session hợp lệ; Logout idempotent. |
| DEC-AUTH-66 | A | Request pipeline theo guard/schema/auth context/limiter/business transaction. |
| DEC-AUTH-67 | A | `schemas.py`: 12 classes + 1 Union; strict/forbid extra. |
| DEC-AUTH-68 | A | Username validator dùng chung; EmailStr; SecretStr; giữ nguyên Password. |
| DEC-AUTH-69 | A | Challenge token 43 Base64URL chars; OTP là 6 ASCII digits String. |
| DEC-AUTH-70 | A | Discriminated Union và safe response mapping. |
| DEC-AUTH-71 | A | Safe error schema/handler; không phản chiếu input. |
| DEC-AUTH-72 | A | Request context/guard trước schema; 403 trước 415; test thứ tự. |

## 6. DEC-AUTH-73–78 – Core, Replay, Rate Limit, logging, service contracts

| ID | Phương án | Tóm tắt |
|---|---|---|
| DEC-AUTH-73 | A | TOTP result phân biệt MATCHED/NO_MATCH/AMBIGUOUS và matched_step; wrapper nếu cần. |
| DEC-AUTH-74 | A | TV4 Verify & Replay nhận Credential đã khóa; không commit/cấp Session. |
| DEC-AUTH-75 | A | Atomic admission; keys cố định; PASSWORD dùng identifier digest + IP; OTP/ENROLLMENT dùng user + IP. |
| DEC-AUTH-76 | A | Tách Attempt và Event; Request ID chung; mã an toàn; không tự commit. |
| DEC-AUTH-77 | A | Application Service là transaction owner, dùng DB Session chung. |
| DEC-AUTH-78 | A | Chín interface IF-AUTH; owner review; fixtures/test doubles; PostgreSQL concurrency. |

## 7. DEC-AUTH-79–82 – Sequence & failure behavior

| ID | Phương án | Tóm tắt |
|---|---|---|
| DEC-AUTH-79 | A | Năm Sequence Diagram tương ứng năm Use Case Auth; tách guard và transaction failure dùng chung. |
| DEC-AUTH-80 | A | Pre-read chỉ xác định candidate/key; recheck dưới lock; lấy giờ server mới. |
| DEC-AUTH-81 | A | Response/Cookie chỉ sau commit xác nhận; failure counter/log commit theo contract; commit bất định không giả định rollback. |
| DEC-AUTH-82 | A | Trace Sequence tới API, file, DB, AC và nhánh lỗi/concurrency. |

## 8. DEC-AUTH-83–90 – Transaction, concurrency, database revisions

| ID | Phương án | Tóm tắt |
|---|---|---|
| DEC-AUTH-83 | A | PostgreSQL READ COMMITTED + row locks/constraints/recheck. |
| DEC-AUTH-84 | A | SQLAlchemy Autobegin; một DB Session/request; `get_db` cleanup. |
| DEC-AUTH-85 | A | Lock order Rate Limit keys → User → Credential → Challenge → Session; User anchor. |
| DEC-AUTH-86 | A | Pre-read/refresh, không lấy key sai thứ tự; UTC clock và TTL recheck. |
| DEC-AUTH-87 | A | Ordered upsert/lock Rate Limit rows, giữ khóa đến outcome/commit. |
| DEC-AUTH-88 | A | DB-REV-01–04, migration TV6; không SET NULL; unique violation map theo constraint. |
| DEC-AUTH-89 | A | Commit failure counter/log; rollback lỗi hệ thống; no auto retry P0; không Cookie khi commit outcome bất định. |
| DEC-AUTH-90 | A | Giữ 5 test file TV2 và 16 kịch bản PostgreSQL độc lập; chưa chạy. |

## 9. DEC-AUTH-91–96 – Python file design

| ID | Phương án | Tóm tắt |
|---|---|---|
| DEC-AUTH-91 | A | Giữ cấu trúc Python và nhóm hàm mục tiêu đã thiết kế. |
| DEC-AUTH-92 | A | Security utility độc lập DB; Repository find/lock không commit. |
| DEC-AUTH-93 | A | IssuedChallenge, IssuedSession, SessionContext; tách PASSWORD/TOTP Session. |
| DEC-AUTH-94 | A | Typed Success/Failure; token ngoài JSON; transaction trước kết quả. |
| DEC-AUTH-95 | A | Router là HTTP/Cookie/Error adapter; Guard trước Schema, Context sau Schema; giữ Health endpoints. |
| DEC-AUTH-96 | A | Lập trình từng file, test từng phần; không phát hành thiếu bảo mật. |

## 10. DEC-AUTH-97–100 – Design Review

| ID | Phương án | Tóm tắt |
|---|---|---|
| DEC-AUTH-97 | A | Chốt Design TV2 có điều kiện; 5 API, 7 bảng, giữ file/scope; chưa nghiệm thu code. |
| DEC-AUTH-98 | A | Review log theo owner; DB-REV và service contracts là integration gate; đồng bộ qua review. |
| DEC-AUTH-99 | A | Giữ transaction invariants; chốt late expiry với TV4/TV6 trước tích hợp; test không commit step/session khi Challenge hết hạn; không tự đánh dấu pass. |
| DEC-AUTH-100 | A | Sau preflight chuyển Bài 04.1 `security.py`/`test_password.py`; chỉ merge khi dependency, defense và test phù hợp. |

## 11. Cross-module decisions cần owner sign-off

| Topic | TV2 baseline | Owner cần xác nhận |
|---|---|---|
| Typed TOTP match result | DEC-73 | TV1 + TV4 |
| Verify/Replay service và step atomicity | DEC-74 | TV4 + TV1 + TV6 |
| Rate Limit scopes/keys/threshold/reset | DEC-47/75 | TV5 + TV4 + TV6 |
| Event taxonomy và logging | DEC-48/76 | TV5 + TV2 + TV6 |
| DB-REV-01–04 | DEC-51/52/88 | TV6 + TV2/4/5 |
| Fernet/key management/rotation | TV4 V3 proposal | TV4 + TV6 |
| Late expiry SAVEPOINT/staging | DEC-86/99, DR-08 | TV2 + TV4 + TV6 |
| Frontend state/API mapping | API contract | TV3 + TV2/4/5 |
| Production deployment | Chưa có platform | Cả nhóm/TV6 |

## 12. Change record

| Version | Date | Change | Approval |
|---|---|---|---|
| 0.1 | 30/11/2026 | Hợp nhất 100 DEC từ nguồn TV2 và HANDOFF; đánh dấu cross-owner gates | Draft; chưa group approved |

## 13. Nguồn
- `TV2_Bai_02_Authentication_Requirements.docx`.
- `TV2_Bai_03_Authentication_Design.docx`, DEC-AUTH-55–100.
- `authentication_requirements.md`, `authentication_api.md`, `authentication_sequence.md`, `authentication_design_review.md`.
- `HANDOFF_SecureAuth_Tai_lieu_chung.md`.
