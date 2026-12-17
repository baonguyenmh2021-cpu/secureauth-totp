> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# SecureAuth-TOTP — Authentication Design Review (TV2)

**Phiên bản:** 1.1 — 30/11/2026, Draft đồng bộ Review Bài 03.8.
**Owner:** TV2; **Reviewer:** TV4/TV6 và owner từng finding; **ID:** D07.  
**Đường dẫn đề xuất:** `docs/architecture/authentication_design_review.md`.  
**Trạng thái:** Review tĩnh; 100 quyết định TV2 đã chốt (PASS WITH CONDITIONS). Đủ cơ sở thiết kế cho triển khai độc lập, chưa nghiệm thu tích hợp. DEC-97–100 đã chốt A theo Word Bài 03 mục 8 và HANDOFF; chưa có owner approval của bản đồng bộ 1.1.

## 1. Phạm vi và cơ sở

Đã đọc trực tiếp năm file trong phiên review: `PROJECT_STRUCTURE.md`, `authentication_requirements.md`, `authentication_api.md`, `authentication_sequence.md`, `secureauth_schema_v2.sql`. Bài 03.4, 03.6, 03.7 dựa trên các quyết định đã xác nhận trong cuộc trao đổi. Không có bản checkout repo thực tế được kiểm tra trong phiên này.

| Hạng mục | Kết quả kiểm tra tĩnh |
|---|---|
| Requirements | 54 DEC (01–54), 184 BR (001–184), 36 SPEC (01–36), 14 AUTH-FR (01–14), 5 UC, 18 AC; giữ mã lịch sử |
| API | 5 endpoint, 12 lớp schema và 1 union; DEC-59–72 |
| Sequence | 5 sequenceDiagram và 2 flowchart Mermaid; DEC-79–82; chưa kiểm render |
| Database | 7 bảng V2; thiếu DB-REV-01–04 |
| Python Design | Các trách nhiệm và chữ ký thiết kế đã chốt ở DEC-91–96; chưa đọc mã nguồn thực tế |
| Test | 24 TC-SCH, 16 TC-TX là kế hoạch, có thể trùng/chồng phủ test tổng thể; chưa chạy |

Giữ 5 API và phạm vi ĐT16; không bổ sung endpoint, bảng, microservice, recovery, OAuth. Không thay đổi file gốc, SQL, Excel, GitHub trong review này.

## 2. Các phát hiện và hành động

Severity áp dụng cho phạm vi tích hợp: BLOCKER = không tích hợp/release chức năng bị ảnh hưởng; MAJOR = phải xử lý trước nghiệm thu liên quan; MINOR = chỉnh đồng bộ tài liệu. Đây không phải bug đã tái hiện trên code.

| ID | Mức | Phát hiện / bằng chứng | Hành động, owner |
|---|---|---|---|
| DR-01 | BLOCKER | `secureauth_schema_v2.sql` auth_challenges chưa partial unique open user (khoảng dòng 53–70) | TV6 DB-REV-01, TV2 revoke mọi open cũ trước insert, kể cả expired chưa terminal; test concurrent login |
| DR-02 | BLOCKER | DDL sessions còn auth_level NOT NULL, không có challenge FK (72–86) | TV6 DB-REV-02: nullable auth_challenge_id, UNIQUE challenge, composite FK cùng user, đích UNIQUE(id,user_id); không SET NULL. Không suy ra evidence cho phiên legacy; đề xuất revoke/xóa legacy theo kế hoạch migration được duyệt; xóa session trước challenge khi cần. TV2 kiểm consumed/purpose/timestamp/current credential; không downgrade |
| DR-03 | BLOCKER | ck_rate_scope chỉ PASSWORD, OTP (136) | TV6 DB-REV-03 ENROLLMENT; TV5/TV4 thống nhất namespace và kiểm thử |
| DR-04 | BLOCKER | login_attempts.request_id UNIQUE riêng (89–103) | TV6 DB-REV-04 UNIQUE(request_id, attempt_type), không giữ UNIQUE riêng cản re-auth hai yếu tố |
| DR-05 | BLOCKER | PROJECT_STRUCTURE §4.1 còn match_totp_step int/None; DEC-73 yêu cầu phân biệt AMBIGUOUS | TV1/TV4 xác nhận match result và wrapper; test step 0, unique match, no match, ambiguous; TV2 không thay core |
| DR-06 | BLOCKER | Chưa xác nhận policy TV5 và chữ ký admission/attempt/logger với transaction chung | TV5 chốt account/IP, scope, invalid challenge, reset, lần sai thứ 5, Retry-After, canonical IP/trusted proxy, HMAC identifier chung login/reauth, xử lý key chưa có, atomicity; test concurrency; không reset IP chung tùy tiện |
| DR-07 | MAJOR | PROJECT_STRUCTURE §5.2 Login email, /me thiếu role/auth_level; enable chỉ OTP, logout yêu cầu phiên, lỗi tên cũ | TV2/TV3/TV4/TV5/TV6 đồng bộ: username, current user schema, enable password+OTP, logout idempotent, INVALID_OTP/INVALID_CHALLENGE/UNAUTHENTICATED; header X-CSRF-Guard đã thống nhất ở kiến trúc và API; không sửa toàn bộ tài liệu thay owner |
| DR-08 | MAJOR | SD-03 cập nhật step trước consume; DEC-86 yêu cầu kiểm TTL trước consume khi cần | TV2/TV4 chốt cách bảo đảm nếu TTL hết trong lúc verify thì không commit step/session/consume nhưng vẫn commit counter/log cần thiết. Đề xuất savepoint chỉ bao success mutations, sau khi lấy đủ khóa, rollback savepoint khi hết hạn rồi xử lý failure ở outer transaction; hoặc thống nhất staging mutation tương đương. Cần test thật, chưa sửa interface |
| DR-09 | MAJOR | DDL default now() cho created/expires; DEC-86 dùng clock sau khóa | TV2/TV4/TV5/TV6 thống nhất UTC clock, truyền created_at/expires_at tường minh từ cùng mốc cấp mới, không dùng transaction start làm TTL sau chờ khóa; recheck sau lock và trước consume; test TTL boundary |
| DR-10 | MAJOR | Request Guard trước Schema, Auth Context sau Schema, sanitized validation/response/log chưa kiểm chứng code | TV2 kiểm thứ tự thực tế, 403 trước 415 trước 422, 409 khi phiên hợp lệ sau schema, 503 DB outage; test không phản chiếu password/OTP/token, không log raw exception, response validation lỗi server, không tự cấp cookie sau commit bất định |
| DR-11 | MAJOR | Môi trường máy clone: log gần nhất backend health 200, DB health 503; port 5173 chiếm; chưa xác nhận lại file/branch hiện tại | TV2 kiểm tra đúng working tree trước sửa; TV6 hỗ trợ DB dev/test và migrations; TV3 xử lý port nếu còn. Không coi kết quả máy cũ là máy hiện tại |
| DR-12 | MAJOR | EmailStr cần dependency và test chuẩn hóa; mã nguồn/config thực chưa được kiểm tra | TV6 xác nhận email-validator, requirements/lockfile; TV2 test raw string/length/display name, normalization; không sửa config chung không review |
| DR-13 | MINOR | Requirements §10 còn ghi header và error naming là điểm mở; sequence §10 còn ghi chờ Bài 03.6 | Đánh dấu đã giải quyết theo DEC-60/63/83–90, cập nhật tài liệu chung qua PR review; giữ ID BR |

## 3. Bất biến cần giữ khi triển khai

- Credential là nguồn trạng thái TOTP duy nhất. Session level suy ra từ evidence; PASSWORD chỉ khi credential phù hợp, TOTP cần challenge đã consume hợp lệ. Challenge hết TTL sau consume không tự làm session hết hạn. Enable/disable/đổi secret revoke mọi phiên và challenge mở trong cùng transaction; không revoke evidence đã consume.
- Rate keys theo thứ tự (scope, scope_key) → User → Credential → Challenge → Session. Khóa User kể cả credential chưa tồn tại. Pre-read không xác thực, refresh dưới khóa; không bổ sung key ngược thứ tự. Xét cả FK locks khi logging; không dùng identity từ pre-read làm bằng chứng.
- SQLAlchemy READ COMMITTED/Autobegin; 1 DB Session/request, Application Service sở hữu commit, get_db cleanup. Không mở begin() chồng transaction đã autobegin. Child service không commit. DTO được xây dựng an toàn, không lazy-load ngoài vòng đời session.
- Lỗi xác thực dự kiến commit counter/log trước HTTP 401/429; lỗi hệ thống trước commit rollback; commit bất định không cấp cookie, không giả định rollback, không tự retry P0.
- CSRF guard + origin strict; JSON POST (logout {}); 403/415/422 theo thứ tự; no-store/request ID, cookie dev/production theo API Contract. Challenge chỉ React memory; không log bí mật. Các mã lỗi theo contract mới.
- Không dùng giả lập rate limiter/no-op logging để phát hành API xác thực thực; test doubles chỉ trong kiểm thử. Import dependency chưa tồn tại không được merge làm hỏng develop.

## 4. Gate trước lập trình và tích hợp

| Gate | Phạm vi | Đánh giá hiện tại | Tiêu chí tiếp theo |
|---|---|---|---|
| G0 | Design | PASS WITH CONDITIONS; 8/8 bài đã chốt | Đã chấp nhận review phía TV2; xử lý blocker theo owner |
| G1 | Security utility độc lập | Có thể bắt đầu sau preflight | Đúng branch/worktree, xem nội dung file, Python/venv/pwdlib/argon2/pytest dùng được, unit test pass |
| G2 | Schema độc lập | Có thể làm sau xác nhận dependency | EmailStr dependency, strict validator và error sanitation tests |
| G3 | Auth DB/integration | BLOCKED / chưa xác minh | DB dev/test hoạt động, 4 DB-REV áp dụng an toàn, models/migrations, interfaces TV4/5/6, integration tests |
| G4 | Release | Chưa nghiệm thu | 18 AC có evidence, regression + PostgreSQL concurrency, review/PR; FE contract xác nhận; không có blocker mở |

Không yêu cầu PostgreSQL chạy để unit test hash/password/digest/token; yêu cầu trước kiểm thử truy cập DB thực. Không đánh dấu AC pass từ tài liệu. G1 không cho phép deploy Auth API thiếu phòng thủ.

## 5. Ánh xạ nghiệm thu

| UC | AC chính | File |
|---|---|---|
| UC-AUTH-01 | 01,02,17,18 | test_auth_schemas.py; integration/test_auth_*.py; test_password.py |
| UC-AUTH-02 | 03–05,15,17 | test_auth_schemas.py; integration/test_auth_*.py; test_password.py |
| UC-AUTH-03 | 06–11,15,17 | integration/test_auth_token_services.py; integration/test_auth_flow.py |
| UC-AUTH-04 | 11,12,16,18 | integration/test_auth_http.py; integration/test_auth_flow.py |
| UC-AUTH-05 | 12,13,16 | integration/test_auth_http.py; integration/test_auth_flow.py |
| Liên module TV4/TV6 | 14,17 | integration/test_auth_flow.py, test_concurrency.py và test liên quan |

AC IDs ở bảng viết tắt của AC-AUTH-. Các test xuyên suốt không giới hạn ở một file. 16 TC-TX theo Bài 03.6 sử dụng PostgreSQL secureauth_test và DB sessions độc lập. Bổ sung coverage TTL hết trong lúc verify, TTL tạo sau chờ lock và late expiry rollback partial mutations vào các test liên quan (không tự tăng Excel count). Toàn bộ AC chưa chạy/chưa nghiệm thu.

## 6. Preflight Bài 04.1 (Windows CMD)

Chạy từ repo root đang thực sự sử dụng, không giả định đường dẫn máy cũ:

```cmd
git rev-parse --show-toplevel
git branch --show-current
git status --short
git branch -vv
dir /a backend\app\core\security.py
dir /a backend\app\core\dependencies.py
dir /a backend\app\modules\__init__.py
dir /a backend\tests\test_password.py
dir /a backend\tests\test_auth_challenge.py
backend\.venv\Scripts\python.exe --version
backend\.venv\Scripts\python.exe -c "import pwdlib, argon2, pytest; print('Password dependencies OK')"
backend\.venv\Scripts\python.exe -m pip check
```

Nhánh dự kiến `feature/auth-backend`. Nếu nhánh chưa đúng hoặc working tree có thay đổi, xem trạng thái trước khi switch/merge; không reset hoặc ghi đè file. Nếu venv chưa tồn tại, thiết lập theo requirements đã duyệt. Kiểm tra nội dung `security.py` và `test_password.py` trước khi viết. Không gửi `.env` hay secret vào chat. Sau đó Bài 04.1: hash/verify/dummy hash/token/digest, test từng hàm. Không chạy backend hoặc DB chỉ để kiểm thử utility độc lập.

## 7. Decision Log bổ sung (đã chốt từ chat)

| DEC | Tóm tắt |
|---|---|
| 73–74 A | TOTP match result phân biệt mơ hồ; TV4 verify/replay dùng credential đã khóa và transaction chung |
| 75–76 A | Atomic admission + keys chung; tách attempts và events, no duplicate/no independent commit |
| 77–78 A | Application Service transaction owner; 9 IF, owner xác nhận, fixtures/test doubles, PG integration |
| 83–84 A | READ COMMITTED + locks/constraints/recheck; Autobegin một DB Session/request |
| 85–86 A | Ordered locks, User anchor; pre-read/refresh/UTC clock/recheck TTL |
| 87–88 A | Ordered upsert/lock rate rows; DB-REV-01–04, không SET NULL, map unique cụ thể |
| 89–90 A | Failure counter/log commit, no retry P0, no cookie ambiguous commit; 16 TC-TX |
| 91–92 A | Giữ file/functions, independent security, repository find/lock no commit |
| 93–94 A | Typed issued/context, split password/TOTP session creation; typed result, token ngoài payload |
| 95–96 A | HTTP adapter/guard/context đúng thứ tự; incremental code/test, no insecure release |

Tất cả mã có tiền tố DEC-AUTH-. 01–54 trong Requirements, 59–72 trong API, 79–82 trong Sequence; 55–58 giữ kiến trúc/phân trách nhiệm/supporting services/test structure. Nội dung trên là tổng hợp, không thay thế nguyên văn quyết định.

## 8. Quyết định Design Review đã chốt (DEC-AUTH-97–100)

- DEC-AUTH-97 A: Chốt design TV2 có điều kiện; 5 API, 7 bảng, file hiện có, không mở rộng scope; chưa nghiệm thu code.
- DEC-AUTH-98 A: Dùng review log theo owner; DB-REV và service contracts là integration gate; đồng bộ tài liệu chung qua review, không tự sửa phần owner khác.
- DEC-AUTH-99 A: Giữ toàn bộ bất biến transaction; chốt xử lý late expiry với TV4/TV6 trước tích hợp, kiểm thử không commit step/session khi challenge hết hạn; giữ test hiện có, không đánh dấu pass từ thiết kế.
- DEC-AUTH-100 A: Sau preflight, chuyển Bài 04.1 security.py/test_password.py; chỉ merge chức năng có đủ dependency, phòng thủ và test phù hợp. Không chờ DB để làm unit test độc lập.

**Giới hạn:** review tĩnh từ năm tài liệu và các quyết định trong cuộc trao đổi. Chưa kiểm tra GitHub/checkout, chưa chạy SQL/migration, Python, pytest hoặc Mermaid CLI; chưa xác nhận owner khác đã đồng ý/triển khai. Không thay đổi tiến độ Excel. Các trạng thái blocker nói về khả năng tích hợp và nghiệm thu, không phải kết luận bug runtime đã được tái hiện.


## 9. Theo dõi findings sau đồng bộ tài liệu 1.1

13 finding lịch sử giữ nguyên ID/severity; không biến phát hiện tài liệu thành bug runtime. Bản cập nhật này xử lý phần nội dung DR-13 trong D05/D06 và thể hiện invariant DR-08/09; không tự đóng gate.

| Finding | Trạng thái hiện tại | Minh chứng còn cần |
|---|---|---|
| DR-01 | OPEN | TV6 migration + constraint + test concurrent login |
| DR-02 | OPEN | Migration/evidence FK, legacy plan, session validation test |
| DR-03 | OPEN | ENROLLMENT schema, operation-to-scope owner confirmation |
| DR-04 | OPEN | Composite UNIQUE, test password + OTP/Enrollment attempts |
| DR-05 | OPEN | TV1/TV4 typed result và test ambiguity/step 0 |
| DR-06 | OPEN | TV5 policy/signatures/atomicity, account/IP concurrency evidence |
| DR-07 | OPEN | TV3/4/5/6 review contract; V3/README PR sau đồng thuận |
| DR-08 | OPEN, invariant documented | Owner chốt savepoint/staging, PG late-expiry test |
| DR-09 | OPEN, invariant documented | Shared UTC clock, boundary/lock-delay evidence |
| DR-10 | OPEN | Guard order, sanitized error, dependency/commit failure test |
| DR-11 | OPEN | Preflight và smoke evidence trên checkout thực |
| DR-12 | OPEN | email-validator dependency và normalization tests |
| DR-13 | DRAFT FIX, chờ review | D05/D06 v1.1 đã cập nhật điểm mở cũ; owner review, PR/commit thực |

Không có finding nào được đánh dấu CLOSED. G0 chốt phía TV2 không phải duyệt toàn bộ docs; G3/G4 vẫn chưa nghiệm thu. Nguồn mới: Word TV2 Bài 03 mục 03.8 và HANDOFF mục 6; [D05](authentication_requirements.md), [D04](authentication_api.md), [D06](authentication_sequence.md) là bản đồng bộ nháp. Chưa thực hiện preflight tại chat tài liệu.
