> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# SecureAuth-TOTP – Authentication Requirements (TV2)

**Phiên bản:** 1.1 – 30/11/2026 (Draft đồng bộ tài liệu).  **Trạng thái:** TV2 đã chốt nghiệp vụ; chờ owner review bản cập nhật và tích hợp.

**Owner:** TV2. **Reviewer:** TV4, TV6; TV1/TV3/TV5 đối với contract liên quan. **ID kế hoạch:** D05.

> Revision 1.1: giữ nguyên toàn bộ 54 DEC, 184 BR, 36 SPEC, 14 FR, 5 UC, 18 AC từ Bài 02. Bổ sung diễn giải theo Word Bài 03 và HANDOFF đến DEC-AUTH-100. Không mở rộng nghiệp vụ; không đánh dấu AC đạt.

Cơ sở: các quyết định DEC-AUTH-01–54 trong phiên phân tích TV2; đối chiếu PROJECT_STRUCTURE.md và secureauth_schema_v2.sql bản hiện có. Đây là đặc tả yêu cầu, không phải xác nhận code/test đã đạt. Giữ ID lịch sử; nội dung được chuẩn hóa ngắn gọn, không phải bản chép nguyên văn.

## 1. Phạm vi

ĐT16: tự cài đặt TOTP từ HMAC và RFC vectors (TV1), website login + QR Authenticator (TV2/3/4/6), thí nghiệm dò mã, giới hạn lần thử, lệch đồng hồ (TV5). TV2 phụ trách 5 API xác thực; không viết lại Core, QR, limiter hoặc models. Không mở rộng OAuth, recovery email, IAM, cloud trước P0.

## 2. Functional Requirements (P0)

- AUTH-FR-01: Đăng ký tài khoản
- AUTH-FR-02: Hash và xác minh Password
- AUTH-FR-03: Login Username + Password
- AUTH-FR-04: Kiểm tra trạng thái TOTP
- AUTH-FR-05: Tạo Auth Challenge
- AUTH-FR-06: Verify Login OTP
- AUTH-FR-07: Quản lý Session
- AUTH-FR-08: Kiểm tra quyền truy cập API
- AUTH-FR-09: Lấy Current User
- AUTH-FR-10: Logout
- AUTH-FR-11: Tích hợp Rate Limiting
- AUTH-FR-12: Tích hợp Replay Protection
- AUTH-FR-13: Tích hợp Security Logging
- AUTH-FR-14: CSRF Protection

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

## 4. Business Rules – 184 ID lịch sử

BR-AUTH-120–123, 135 được sửa theo DEC-35 B/51; BR-AUTH-164, 171, 174 và 110 được làm rõ theo quyết định mới. Các nội dung triển khai chi tiết (tên header, threshold IP, error mapping) chốt tại Bài 03.

### Registration & Account

- BR-AUTH-001: Username bắt buộc.
- BR-AUTH-002: Username dài 3–50 ký tự.
- BR-AUTH-003: Username chỉ chữ cái ASCII, chữ số, dấu gạch dưới; kiểm tra ASCII trước khi chuyển lowercase.
- BR-AUTH-004: Trim khoảng trắng hai đầu và lowercase Username.
- BR-AUTH-005: Username chuẩn hóa duy nhất.
- BR-AUTH-006: Email bắt buộc.
- BR-AUTH-007: Email đúng định dạng, tối đa 254 ký tự.
- BR-AUTH-008: Email trim và lowercase theo chính sách nhóm.
- BR-AUTH-009: Email chuẩn hóa duy nhất.
- BR-AUTH-010: Không dùng Email thay Username để Login.
- BR-AUTH-011: Password bắt buộc.
- BR-AUTH-012: Password dài 15–128 ký tự.
- BR-AUTH-013: Cho phép Unicode, chữ, số, ký tự đặc biệt và khoảng trắng.
- BR-AUTH-014: Không ép tổ hợp ký tự.
- BR-AUTH-015: Không trim, lowercase hoặc sửa Password.
- BR-AUTH-016: Hash Password bằng Argon2id.
- BR-AUTH-017: Không ghi Password gốc trong Log, Response hoặc Database.
- BR-AUTH-018: Role mới mặc định user.
- BR-AUTH-019: Register không cho phép Client truyền Role.
- BR-AUTH-020: Tài khoản mới chưa bật TOTP.
- BR-AUTH-021: Register thành công không tạo Session.
- BR-AUTH-022: Không tự sinh Secret khi Register.

### Password Login

- BR-AUTH-023: Login chỉ nhận Username và Password.
- BR-AUTH-024: Chuẩn hóa Username như Register.
- BR-AUTH-025: Giữ nguyên Password khi xác minh.
- BR-AUTH-026: Từ chối thiếu trường, sai kiểu, vượt giới hạn hoặc trường ngoài phạm vi; Login Password không rỗng và tối đa 128 ký tự, không áp lại minimum của Register.
- BR-AUTH-027: Không phản chiếu Password trong Response/Log/Validation Error.
- BR-AUTH-028: Kiểm tra Rate Limit trước khi xác minh Password.
- BR-AUTH-029: Giới hạn theo định danh đăng nhập và IP kể cả Username không tồn tại.
- BR-AUTH-030: Trả 429 khi đang bị chặn.
- BR-AUTH-031: Không cấp Challenge hoặc Session khi bị chặn.
- BR-AUTH-032: Bộ đếm Password và OTP độc lập.
- BR-AUTH-033: Password đúng được reset bộ đếm Password của tài khoản theo chính sách; không tự reset IP/OTP.
- BR-AUTH-034: Kiểm soát đồng thời để không vượt chính sách giới hạn.
- BR-AUTH-035: Tìm User bằng Username chuẩn hóa.
- BR-AUTH-036: Xác minh Password bằng Argon2id/pwdlib.
- BR-AUTH-037: Username không tồn tại và Password sai trả lỗi chung.
- BR-AUTH-038: Dùng Dummy Hash với chi phí tương đương khi Username không tồn tại.
- BR-AUTH-039: Không tiết lộ Password Hash hoặc trạng thái TOTP trước khi Password đúng.
- BR-AUTH-040: Ghi nhận thất bại theo Rate Limit và Logging.
- BR-AUTH-041: Chỉ phân nhánh TOTP sau khi Password hợp lệ.
- BR-AUTH-042: Không có Credential, DISABLED hoặc PENDING là chưa bật 2FA.
- BR-AUTH-043: ENABLED yêu cầu OTP.
- BR-AUTH-044: OTP_PENDING không cấp Session đầy đủ.
- BR-AUTH-045: DB lỗi hoặc Credential bất thường phải Fail Closed.
- BR-AUTH-046: Kiểm tra trạng thái Credential và cấp Session/Challenge trong transaction an toàn.
- BR-AUTH-047: Trả kết quả đúng trạng thái xác thực.
- BR-AUTH-048: Session Token chỉ truyền qua Cookie.
- BR-AUTH-049: Không tạo Session và Challenge cùng lúc cho một Password Login.
- BR-AUTH-050: LOGIN_SUCCESS chỉ khi hoàn tất xác thực và tạo Session commit thành công.
- BR-AUTH-051: Lưu bộ đếm và nhật ký thất bại, không rollback chúng vì lỗi xác thực nghiệp vụ.
- BR-AUTH-052: Chỉ gửi Cookie hoặc Challenge Token sau commit tương ứng.
- BR-AUTH-053: Từ chối Login mới nếu request có Session hợp lệ.

### Auth Challenge

- BR-AUTH-054: Chỉ tạo Challenge khi Password đúng và TOTP ENABLED.
- BR-AUTH-055: Challenge thuộc một User xác định.
- BR-AUTH-056: Token sinh từ 32 byte ngẫu nhiên an toàn mật mã.
- BR-AUTH-057: Chỉ lưu SHA-256 digest.
- BR-AUTH-058: Digest duy nhất.
- BR-AUTH-059: Không dùng ID tự tăng làm token.
- BR-AUTH-060: Không lưu token gốc trong Log, URL hoặc DB.
- BR-AUTH-061: Purpose chỉ LOGIN_OTP.
- BR-AUTH-062: TTL tuyệt đối 120 giây từ lúc tạo.
- BR-AUTH-063: OTP sai không gia hạn.
- BR-AUTH-064: Chỉ sử dụng thành công một lần.
- BR-AUTH-065: Hết hạn, thu hồi hoặc tiêu thụ đều không hợp lệ để Verify OTP.
- BR-AUTH-066: Suy ra trạng thái từ timestamp, không thêm status.
- BR-AUTH-067: Consumed_at và revoked_at không đồng thời có giá trị.
- BR-AUTH-068: Dùng thời gian Server, kiểm tra lại sau khi lấy khóa.
- BR-AUTH-069: Mỗi User tối đa một Challenge hiện hành.
- BR-AUTH-070: Tạo Challenge mới thu hồi các Challenge cũ chưa tiêu thụ/thu hồi, kể cả hết hạn.
- BR-AUTH-071: Thu hồi cũ và tạo mới trong cùng transaction.
- BR-AUTH-072: Kiểm tra giới hạn OTP trước khi xác minh.
- BR-AUTH-073: Tạo Challenge mới không reset bộ đếm OTP.
- BR-AUTH-074: OTP sai không consume hoặc gia hạn Challenge.
- BR-AUTH-075: Đang bị Rate Limit không xác minh TOTP/cấp Session.
- BR-AUTH-076: Challenge không hợp lệ vẫn chịu giới hạn IP phù hợp.
- BR-AUTH-077: Verify OTP chỉ nhận Challenge Token và OTP, không nhận User ID làm định danh.
- BR-AUTH-078: Xác định User từ Challenge đã xác minh.
- BR-AUTH-079: Kiểm tra lại trạng thái TOTP trước khi hoàn tất Challenge.
- BR-AUTH-080: Lỗi Challenge không hợp lệ trả INVALID_CHALLENGE chung.
- BR-AUTH-081: Thay đổi/vô hiệu hóa TOTP thu hồi Challenge cũ trong transaction tương ứng.
- BR-AUTH-082: Challenge không thay thế Session Token.
- BR-AUTH-083: Chỉ trả token sau commit.
- BR-AUTH-084: Frontend chỉ giữ token trong bộ nhớ, reload thì Login lại.
- BR-AUTH-085: Consume Challenge, cập nhật timestep và cấp Session cùng transaction.

### OTP Verification

- BR-AUTH-086: Verify OTP chỉ nhận challenge_id và otp.
- BR-AUTH-087: OTP có kiểu String nghiêm ngặt.
- BR-AUTH-088: OTP đúng 6 chữ số ASCII.
- BR-AUTH-089: Giữ số 0 đầu.
- BR-AUTH-090: Không trim hoặc sửa OTP sai định dạng.
- BR-AUTH-091: Không ghi OTP gốc trong DB/Log.
- BR-AUTH-092: Cấu hình SHA1, 6 digits, 30s, T0=0.
- BR-AUTH-093: Dùng thời gian Server.
- BR-AUTH-094: Window ±1 timestep.
- BR-AUTH-095: Client không tự cung cấp timestamp xác minh API thật.
- BR-AUTH-096: Không tự mở rộng Time Window khi sai.
- BR-AUTH-097: Clock Drift Experiment chạy trong Lab riêng.
- BR-AUTH-098: TV2 dùng TOTP Verification Service TV4.
- BR-AUTH-099: TV4 dùng TOTP Core TV1.
- BR-AUTH-100: Kết quả xác minh xác định matched timestep; từ chối mã khớp nhiều timestep (DEC-28).
- BR-AUTH-101: Phân biệt None với timestep 0.
- BR-AUTH-102: Lỗi giải mã hoặc thuật toán Fail Closed.
- BR-AUTH-103: Matched step > last_used_time_step nếu đã có giá trị.
- BR-AUTH-104: Cập nhật đúng matched step, không dùng mặc định step hiện tại.
- BR-AUTH-105: Replay Protection dùng chung Enrollment/Login; Enable lưu step đã dùng.
- BR-AUTH-106: Không chọn step khác để bỏ qua Replay.
- BR-AUTH-107: Kiểm soát đồng thời khi xác minh OTP.
- BR-AUTH-108: Step, consume Challenge, Session và nhật ký bắt buộc cùng transaction.
- BR-AUTH-109: Repository/Service con không tự commit.
- BR-AUTH-110: Thứ tự khóa thống nhất giữa module theo DEC-53.
- BR-AUTH-111: Xác minh thất bại vẫn lưu bộ đếm và nhật ký.
- BR-AUTH-112: Chỉ cấp Cookie sau commit xác nhận thành công.

### Session Management

- BR-AUTH-113: Chỉ tạo Session sau hoàn tất yếu tố xác thực bắt buộc.
- BR-AUTH-114: Session Token sinh từ 32 byte ngẫu nhiên an toàn mật mã.
- BR-AUTH-115: Chỉ lưu SHA-256 digest.
- BR-AUTH-116: Session Token mới, độc lập Challenge.
- BR-AUTH-117: Không đưa Session Token vào URL, JSON Response hoặc Log.
- BR-AUTH-118: Chỉ gửi Cookie sau commit.
- BR-AUTH-119: Session thuộc User tồn tại.
- BR-AUTH-120: Cấp độ xác thực logic chỉ PASSWORD hoặc TOTP; không lưu enum auth_level trực tiếp (DEC-35 B, DEC-51).
- BR-AUTH-121: PASSWORD suy ra từ Session cấp hợp lệ theo luồng password-only, auth_challenge_id NULL; không được hạ cấp bằng xóa FK.
- BR-AUTH-122: TOTP suy ra từ Challenge cùng User, purpose LOGIN_OTP, tiêu thụ hợp lệ trước hoặc lúc cấp Session; liên kết UNIQUE, giữ bằng chứng khi còn tham chiếu.
- BR-AUTH-123: Authentication Level khác Role; không suy ra cấp độ chỉ từ trạng thái Credential hiện tại.
- BR-AUTH-124: Session Token chỉ qua Cookie.
- BR-AUTH-125: HttpOnly và SameSite=Lax, Path=/, host-only.
- BR-AUTH-126: HTTPS dùng Secure Cookie; chỉ ngoại lệ HTTP cục bộ.
- BR-AUTH-127: Không lưu token trong Web Storage.
- BR-AUTH-128: API thay đổi trạng thái cần CSRF Protection.
- BR-AUTH-129: Absolute Timeout 8 giờ.
- BR-AUTH-130: Kiểm tra hết hạn phía Server.
- BR-AUTH-131: Không tự gia hạn theo hoạt động; không Idle Timeout P0.
- BR-AUTH-132: Phiên hết hạn/thu hồi không tái kích hoạt.
- BR-AUTH-133: Kiểm tra Session PostgreSQL trên mọi Protected Request.
- BR-AUTH-134: Current User lấy từ Session hợp lệ.
- BR-AUTH-135: Cấp độ suy ra từ bằng chứng Session theo DEC-51 và phải phù hợp trạng thái Credential hiện tại; nếu bằng chứng bất thường thì từ chối.
- BR-AUTH-136: /auth/me không trả dữ liệu xác thực bí mật; auth_level là giá trị tính ra.
- BR-AUTH-137: Cho phép nhiều Session/User, chưa làm giao diện thiết bị.
- BR-AUTH-138: Logout thu hồi phiên hiện tại, xóa Cookie, idempotent 204 sau kiểm tra CSRF và xác nhận thu hồi nếu cần.
- BR-AUTH-139: Enable/Disable/đổi Secret thu hồi toàn bộ Session/Challenge trong transaction, yêu cầu Login lại.
- BR-AUTH-140: Thu hồi phiên phối hợp khóa với xác thực/thay đổi TOTP; thao tác nhạy cảm kiểm tra lại Session trong transaction.

### Authorization & Security

- BR-AUTH-141: Guest chỉ dùng API công khai phù hợp.
- BR-AUTH-142: OTP Pending chưa đăng nhập.
- BR-AUTH-143: Protected API yêu cầu Session hợp lệ.
- BR-AUTH-144: Quyền xác định phía Server.
- BR-AUTH-145: Deny by Default.
- BR-AUTH-146: Không cấp admin qua Register.
- BR-AUTH-147: Kiểm tra quyền trên mọi Protected Request.
- BR-AUTH-148: User chỉ truy cập dữ liệu bảo mật của mình.
- BR-AUTH-149: API toàn hệ thống yêu cầu quyền phù hợp.
- BR-AUTH-150: Không tin Role/User ID Client tự khai báo.
- BR-AUTH-151: React Route Guard không thay thế Backend Authorization.
- BR-AUTH-152: 401 khi chưa xác thực, 403 khi không đủ quyền.
- BR-AUTH-153: Request thay đổi trạng thái phải có CSRF Protection.
- BR-AUTH-154: GET không thay đổi dữ liệu nghiệp vụ.
- BR-AUTH-155: Kiểm tra Origin theo allowlist.
- BR-AUTH-156: Từ chối request thay đổi trạng thái thiếu custom header theo chính sách A.
- BR-AUTH-157: API có body yêu cầu Content-Type phù hợp.
- BR-AUTH-158: CSRF không hợp lệ phải từ chối trước nghiệp vụ.
- BR-AUTH-159: Chỉ cho phép Origin đã cấu hình.
- BR-AUTH-160: Không dùng CORS wildcard cho xác thực Cookie.
- BR-AUTH-161: Không tin forwarded header từ nguồn không đáng tin.
- BR-AUTH-162: Triển khai thực tế phải HTTPS.
- BR-AUTH-163: Thay đổi thiết lập bảo mật yêu cầu xác thực lại phù hợp.
- BR-AUTH-164: Setup yêu cầu Password trước khi trả QR/Secret; Enable yêu cầu Password + OTP Enrollment (DEC-46).
- BR-AUTH-165: Disable yêu cầu Password + OTP mới hợp lệ.
- BR-AUTH-166: Xác thực lại chịu Rate Limiting.
- BR-AUTH-167: Thay đổi TOTP phối hợp revoke Session theo DEC-40.
- BR-AUTH-168: Dùng Rate Limiting Service thống nhất của TV5.
- BR-AUTH-169: Login và xác thực lại Password không bỏ qua giới hạn chung.
- BR-AUTH-170: Đổi Challenge không reset giới hạn OTP.
- BR-AUTH-171: Enrollment có scope độc lập và giới hạn phù hợp theo DEC-47.
- BR-AUTH-172: Đang bị chặn trả 429 + Retry-After.
- BR-AUTH-173: Không xác định được Rate Limit an toàn thì Fail Closed.
- BR-AUTH-174: Ghi từng lần xác minh theo Login Attempts; tối đa một lần mỗi attempt_type/request (DEC-52).
- BR-AUTH-175: Security Log dùng danh mục sự kiện chung.
- BR-AUTH-176: Không ghi thông tin xác thực bí mật.
- BR-AUTH-177: Backend tạo Request ID để truy vết.
- BR-AUTH-178: Phân biệt Login Attempts và Security Logs.
- BR-AUTH-179: LOGIN_SUCCESS chỉ có hiệu lực sau transaction tạo Session thành công.
- BR-AUTH-180: Response lỗi thống nhất.
- BR-AUTH-181: Không tiết lộ stack trace, SQL, thông tin nội bộ.
- BR-AUTH-182: Validation Error loại bỏ dữ liệu nhạy cảm.
- BR-AUTH-183: Response chứa thông tin xác thực dùng Cache-Control: no-store.
- BR-AUTH-184: Security Lab chỉ trên môi trường/dữ liệu nhóm kiểm soát.

## 5. 36 Specification tổng hợp

| ID | Quy tắc | Truy vết BR-AUTH |
|---|---|---|
| SPEC-AUTH-01 | Register chỉ nhận username, email, password; từ chối trường ngoài phạm vi. | 001,006,011,019 |
| SPEC-AUTH-02 | Username chuẩn hóa, 3–50 ASCII, duy nhất. | 002–005 |
| SPEC-AUTH-03 | Email bắt buộc, đúng định dạng, chuẩn hóa, duy nhất; chưa xác minh. | 006–010 |
| SPEC-AUTH-04 | Password 15–128, không ép tổ hợp, giữ nguyên, Argon2id. | 011–017 |
| SPEC-AUTH-05 | Role user, chưa bật TOTP, không tự tạo Session/Secret. | 018–022 |
| SPEC-AUTH-06 | Register transaction, UNIQUE và chỉ báo thành công sau commit. | Workflow Register; 005,009,016–022 |
| SPEC-AUTH-07 | Login Username + Password, chuẩn hóa Username, giữ nguyên Password. | 023–027 |
| SPEC-AUTH-08 | Rate Limit trước verify, kiểm soát đồng thời. | 028–034 |
| SPEC-AUTH-09 | Argon2id, Dummy Hash và lỗi chung. | 035–040 |
| SPEC-AUTH-10 | NONE/DISABLED/PENDING → PASSWORD; ENABLED → Challenge. | 041–044 |
| SPEC-AUTH-11 | Fail Closed và kiểm tra lại Credential trong transaction. | 045–046 |
| SPEC-AUTH-12 | Kết quả sau commit; phân biệt password success/login success; 409 nếu có phiên. | 047–053 |
| SPEC-AUTH-13 | Challenge sau Password đúng và TOTP ENABLED; User và LOGIN_OTP. | 054–055,061 |
| SPEC-AUTH-14 | Token 32 byte, SHA-256 digest duy nhất, không lộ token. | 056–060 |
| SPEC-AUTH-15 | TTL 120s, derived state, một lần thành công. | 062–068 |
| SPEC-AUTH-16 | Một Challenge hiện hành/User; revoke và create cùng transaction. | 069–071 |
| SPEC-AUTH-17 | OTP sai không consume; Rate Limit bền vững. | 072–076 |
| SPEC-AUTH-18 | User từ Challenge; trạng thái TOTP; lỗi chung; revoke; lưu React memory. | 077–085 |
| SPEC-AUTH-19 | OTP strict string 6 ASCII, không trim/log. | 086–091 |
| SPEC-AUTH-20 | SHA1/6/30/T0=0/window ±1; Server time. | 092–097 |
| SPEC-AUTH-21 | TV2→TV4→TV1; matched step, 0 vs None; reject ambiguity. | 098–102,106; DEC-28 |
| SPEC-AUTH-22 | Step tăng đơn điệu, đúng matched step, chung Enrollment/Login. | 103–106 |
| SPEC-AUTH-23 | Row lock, thứ tự khóa, transaction chung. | 107–110; DEC-53 |
| SPEC-AUTH-24 | Commit thất bại xác thực, lỗi chung, cookie sau commit. | 111–112; DEC-32–33 |
| SPEC-AUTH-25 | Token phiên mới, 32 byte, digest, Cookie sau commit. | 113–118 |
| SPEC-AUTH-26 | Cấp độ phiên suy ra từ bằng chứng Challenge, không lưu enum. | 119–123,135; DEC-35,51 |
| SPEC-AUTH-27 | Cookie HttpOnly/Lax/host-only/Secure HTTPS, CSRF, không Web Storage. | 124–128 |
| SPEC-AUTH-28 | Absolute 8h, không gia hạn, kiểm tra Server. | 129–132 |
| SPEC-AUTH-29 | Protected Request kiểm tra DB, Current User, response an toàn. | 133–136 |
| SPEC-AUTH-30 | Nhiều phiên, logout hiện tại, thay đổi TOTP revoke mọi phiên/Challenge. | 137–140 |
| SPEC-AUTH-31 | Deny by Default, user/admin, Session/Role/ownership phía Server. | 141–152 |
| SPEC-AUTH-32 | CSRF Origin allowlist, custom header, Content-Type, SameSite. | 153–158 |
| SPEC-AUTH-33 | Same-origin proxy, HTTPS, CORS/trusted proxy. | 159–162 |
| SPEC-AUTH-34 | Setup Password; Enable Password+Enrollment OTP; Disable Password+OTP mới. | 163–167; DEC-46 |
| SPEC-AUTH-35 | PASSWORD/OTP/ENROLLMENT độc lập, account/IP, atomic, 429/Retry-After. | 168–173 |
| SPEC-AUTH-36 | Attempts/Logs tách biệt, Request ID, lỗi an toàn, lab cô lập. | 174–184; DEC-52 |

## 6. Use Case và API dự kiến

| UC | API | FR chính | SPEC liên quan |
|---|---|---|---|
| UC-AUTH-01 Register Account | POST /api/auth/register | 01,02 | 01–06,32–36 phù hợp |
| UC-AUTH-02 Password Login | POST /api/auth/login | 02–05,07 | 07–18,25–30,32–36 phù hợp |
| UC-AUTH-03 Verify Login OTP | POST /api/auth/verify-otp | 05–07,12 | 13–30,32–36 phù hợp |
| UC-AUTH-04 Get Current User | GET /api/auth/me | 07–09 | 26–29,31,36 phù hợp |
| UC-AUTH-05 Logout | POST /api/auth/logout | 07,10 | 27–32,36 phù hợp |

FR-11/13/14 xuyên suốt các API phù hợp. API Contract chính thức tại Bài 03.

## 7. Acceptance Criteria (chưa chạy/nghiệm thu)

- [ ] AC-AUTH-01: Register hợp lệ tạo đúng một User với Password Hash và Role user.
- [ ] AC-AUTH-02: Register từ chối dữ liệu không hợp lệ, trùng tài khoản và trường Role.
- [ ] AC-AUTH-03: Password đúng, chưa bật TOTP, cấp Session hợp lệ.
- [ ] AC-AUTH-04: Password đúng, đã bật TOTP, chỉ cấp Challenge.
- [ ] AC-AUTH-05: Password sai và Username không tồn tại trả lỗi chung.
- [ ] AC-AUTH-06: Challenge hết hạn sau 120s, không gia hạn.
- [ ] AC-AUTH-07: Challenge đã consume hoặc revoke không được tái sử dụng.
- [ ] AC-AUTH-08: OTP hợp lệ trong Time Window được xác minh đúng nếu đủ điều kiện.
- [ ] AC-AUTH-09: OTP sai, Replay, mã mơ hồ không cấp Session.
- [ ] AC-AUTH-10: Hai request đồng thời không consume cùng Challenge thành công hai lần.
- [ ] AC-AUTH-11: Session Token lưu digest, HttpOnly Cookie; có bằng chứng xác thực đúng.
- [ ] AC-AUTH-12: Session hết hạn/thu hồi không truy cập Protected API.
- [ ] AC-AUTH-13: Logout thu hồi phía Server, không chỉ đổi UI.
- [ ] AC-AUTH-14: Enable/Disable TOTP thu hồi mọi phiên và Challenge cũ.
- [ ] AC-AUTH-15: Rate Limit đúng, không reset khi đổi Challenge.
- [ ] AC-AUTH-16: Role, ownership, CSRF, Origin được kiểm tra đúng.
- [ ] AC-AUTH-17: Transaction lỗi không cấp phiên sai; thất bại xác thực lưu được bộ đếm và Log theo contract.
- [ ] AC-AUTH-18: Response, Log, mã nguồn không lộ thông tin xác thực bí mật.

## 8. Điều chỉnh Database cần TV6 đồng bộ

| ID | Bảng | Yêu cầu |
|---|---|---|
| DB-REV-01 | auth_challenges | Partial UNIQUE(user_id) WHERE consumed_at IS NULL AND revoked_at IS NULL; revoke cả bản ghi hết hạn chưa terminal trước insert. |
| DB-REV-02 | sessions, auth_challenges | Thay auth_level bằng auth_challenge_id nullable; UNIQUE(auth_challenge_id), FK (auth_challenge_id,user_id) tới auth_challenges(id,user_id), đích FK cần UNIQUE(id,user_id). Không SET NULL; giữ Challenge khi Session còn tham chiếu; service xác minh consumed_at, purpose, user, thời điểm. |
| DB-REV-03 | rate_limit_states | CHECK scope thêm ENROLLMENT. |
| DB-REV-04 | login_attempts | Thay UNIQUE(request_id) bằng UNIQUE(request_id,attempt_type). |

Không thay đổi số bảng. TV6 quyết định DDL/migration cụ thể; tránh sửa revision đã áp dụng. Khi xóa User/cleanup phải kiểm tra tương thích FK, xóa Session trước Challenge khi cần. Không tự chuyển Session TOTP cũ thành PASSWORD nếu thiếu bằng chứng lịch sử; cần phương án migration an toàn (ví dụ thu hồi/xóa phiên cũ theo duyệt nhóm).

## 9. Contract liên module và transaction

| Owner | Bàn giao |
|---|---|
| TV1 | Baseline match_totp_step; target DEC-73: match_totp → TOTPMatchResult phân biệt MATCHED/NO_MATCH/AMBIGUOUS; step 0 hợp lệ. Wrapper nếu cần; không DB/FastAPI. TV1/TV4 xác nhận DR-05. |
| TV4 | Xác minh credential, decrypt, matched step/replay; dùng chung transaction; sử dụng TV2 re-auth và revoke. |
| TV5 | Rate Limit, logging, request ID, giới hạn nguyên tử; không reset khi thay challenge. |
| TV6 | Models, migration, session factory, fixture, DB thật và concurrency test. |
| TV2 | 5 API, Session/Challenge, Password, authorization, CSRF, transaction. |
| TV3 | API same-origin, React memory cho Challenge, cookie HttpOnly, /auth/me, custom header. |

Thứ tự khóa chung: các Rate Limit key theo thứ tự cố định → User → Credential → Challenge → Session. Đọc trước chỉ để xác định key; kiểm tra lại dưới khóa và dùng thời gian Server sau khi chờ khóa. Repository không commit. Xác thực sai commit dữ liệu thất bại rồi trả lỗi; lỗi hệ thống rollback nghiệp vụ; chỉ gửi token khi commit đã xác nhận.

## 10. Đồng bộ quyết định Bài 03 và điểm mở trước tích hợp

- PROJECT_STRUCTURE.md mục 3.3 và 5: Login Email → Username; Enable OTP → Password + OTP; DEC-35/51 thay đổi session schema; thêm scope ENROLLMENT và sửa unique attempt. Chưa chỉnh file gốc.
- **Đã chốt phía TV2 (DEC-60):** `X-CSRF-Guard: 1` là tên/value chuẩn, exact Origin allowlist, POST JSON, Logout `{}`; TV3 đồng bộ. Header cố định không phải secret.
- **Đã chốt phía TV2 (DEC-63):** `INVALID_OTP`, `INVALID_CHALLENGE`, `UNAUTHENTICATED` thay tên lỗi cũ; ErrorResponse có code/message/request_id; 422 có errors đã lọc; 429 có retry_after khớp Retry-After. D04 là đặc tả wire contract.
- TV5 chốt ngưỡng IP, key namespace/account ổn định, giới hạn IP cho invalid challenge và atomic admission.
- TV6 xác nhận schema và migration thực tế; TV1/4 xác nhận contract từ chối mã mơ hồ; TV3 xác nhận API.
- Chưa kiểm tra nội dung 12 file mới của TV2, chưa xác nhận security.py, modules/__init__.py và test_auth_challenge.py tồn tại. Chưa chạy test, chưa sửa Excel/SQL/repo.

### 10.1. Bảng diễn giải bổ sung (không tạo BR/SPEC mới)

| Truy vết Bài 02 | Quyết định Bài 03 | Diễn giải áp dụng |
|---|---|---|
| BR-003/004/026, SPEC-01–04/07 | DEC-67/68 | Strict string, trim username rồi kiểm ASCII trước lowercase; EmailStr địa chỉ đơn; password register 15–128, login 1–128, giữ nguyên. |
| BR-056–060/086–091, SPEC-14/19 | DEC-69 | Challenge opaque 43 ký tự Base64URL, OTP string 6 ASCII; không trim/coerce. |
| BR-100/101, SPEC-21 | DEC-73/74 | None/step 0 là diễn giải lịch sử của wrapper; target typed result; chỉ MATCHED có step, không chọn step khác khi AMBIGUOUS. TV4 kiểm replay trên credential đã khóa. |
| BR-028–034/168–174, SPEC-08/35/36 | DEC-75/76 | PASSWORD keyed identifier digest + IP; OTP/ENROLLMENT user ID + IP; invalid challenge ít nhất IP limit; admission nguyên tử, log không trùng. TV5 xác nhận chính sách. |
| BR-108–112, SPEC-23/24 | DEC-77/83–89 | READ COMMITTED, một DB Session/request, Autobegin, ordered upsert/lock, refresh dưới khóa, UTC mới; không auto retry P0; commit bất định không cấp cookie. |
| BR-062–068/085/103–108, AC-06/09/17 | DEC-86/99 | Recheck TTL trước consume; nếu hết hạn trong verify không commit step/consume/session hoặc LOGIN_SUCCESS; failure counter/log theo contract. Savepoint hoặc staging còn chờ TV4/TV6. |
| BR-119–123/135, SPEC-26 | DEC-88/93 | Giữ DEC-35 B/51, DB-REV-02; tách tạo PASSWORD/TOTP session; thiếu evidence không downgrade. |
| BR-153–158/180–183, SPEC-32/36 | DEC-60/63/72/95 | Guard trước schema, auth context sau schema; 403 → 415 → 422 khi lỗi tương ứng; no-store/request ID, sanitized errors. |
| UC-AUTH-01–05 | DEC-59/61/62/65/70 | 5 API; ID JSON decimal string; Register 201, Login/Verify 200, Me 200, Logout 204; Register/Login/Verify từ chối active session. |
| AC-AUTH-01–18 | DEC-90/96/97–100 | Test và review gates; chưa có evidence mới; không phát hành API thiếu dependency/phòng thủ. |

Bảng viết tắt BR/SPEC/DEC theo tiền tố AUTH tương ứng. Tham chiếu: [D04 API](authentication_api.md), [D06 Sequence](authentication_sequence.md), [D07 Review](authentication_design_review.md). Nguồn ưu tiên: Word TV2 Bài 02 (mục 2–9), Word Bài 03 (03.2–03.8), HANDOFF mục 6. Các điều chỉnh trên là đồng bộ thiết kế đã chốt phía TV2, chưa thay contract toàn nhóm.

## 11. Trạng thái bàn giao

Bài 02: chốt ở mức nghiệp vụ TV2 (54 DEC, 184 BR, 36 SPEC, 14 FR, 5 UC, 18 AC). Bài 03: thiết kế API, interfaces, sequence, transaction và file Python. Không coi chốt nghiệp vụ là nghiệm thu code. Bài 03 đã chốt DEC-55–100 phía TV2 (PASS WITH CONDITIONS); DR-13 đã xử lý phần nội dung D05 trong bản nháp, còn owner review/PR. 18 AC vẫn chưa chạy.
