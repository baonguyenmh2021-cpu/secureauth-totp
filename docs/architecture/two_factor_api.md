> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# Two-Factor Authentication API & Service Contract

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D09 |
| Owner | TV4 – Thanh Việt |
| Reviewer | TV1, TV2, TV5, TV6; TV3 là consumer UI |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – tổng hợp TV4 V3 và quyết định TV2; cần TV4/nhóm xác nhận** |
| Phụ thuộc | D01–D07, D11, D13–D14, D25 |

> TV4 sở hữu Secret, QR, Credential lifecycle, Verify/Replay và API quản lý 2FA. TV2 vẫn sở hữu `POST /api/auth/verify-otp`, Challenge và cấp Session. Các route dưới đây là baseline trong tài liệu TV4 V3, không phải OpenAPI đã triển khai.

## 1. Mục tiêu và phạm vi

- Sinh Secret ngẫu nhiên, biểu diễn Base32.
- Mã hóa Secret trước khi lưu; giải mã chỉ trong Backend khi xác minh.
- Tạo OTPAuth URI và QR PNG trong bộ nhớ.
- Quản lý Credential `DISABLED → PENDING → ENABLED`, Cancel/Expire/Disable.
- Cung cấp service Verify TOTP và Replay cho TV2.

TV4 không tạo Authentication Session riêng trong Login. Không API nào trả Secret bản rõ, ciphertext, raw OTP hoặc raw token.

## 2. TOTP profile

| Thuộc tính | Giá trị mục tiêu | Nguồn / trạng thái |
|---|---|---|
| Algorithm | HMAC-SHA1 | DEC-AUTH-27, TV4 V3 |
| Digits | 6 | DEC-AUTH-26/27 |
| Period | 30 giây | DEC-AUTH-27 |
| T0 | 0 | DEC-AUTH-27 |
| Validation window | ±1 | DEC-AUTH-27; Core default window=0 theo TV1 |
| OTP input | String ASCII `[0-9]{6}` | DEC-AUTH-26 |
| Time source | UTC/server time | DEC-AUTH-86 |
| Replay | Matched step phải mới hơn step đã dùng | DEC-AUTH-29, BR-AUTH-103–107 |

TV1 vẫn cần hỗ trợ SHA-1/SHA-256/SHA-512 và 8 digits để kiểm RFC 6238. Profile website SHA1/6/30 không thay thế các RFC vectors.

## 3. Secret lifecycle

### 3.1. Sinh Secret
- TV4 V3 đề xuất sinh 20 bytes độc lập bằng CSPRNG (`secrets.token_bytes(20)`).
- Encode Base32 để tương thích Authenticator. Base32 là encoding, không phải encryption.
- Khi gọi Core, decode Base32 thành bytes theo interface TV1/TV4 đã thống nhất.
- Không dùng `random`, secret cố định, RFC test secret hoặc secret dùng chung.
- Không log, in console, commit, screenshot hoặc đưa raw Secret vào API status/history.

### 3.2. Encryption at rest
TV4 V3 đề xuất Fernet từ `cryptography` và khóa `TOTP_ENCRYPTION_KEY` bên ngoài DB. Đây là proposal của TV4; HANDOFF đánh dấu quản lý/rotation key là điểm cần owner xác nhận, không coi là quyết định cuối toàn nhóm.

Yêu cầu:
- Khóa ổn định qua restart; không tự sinh key mới mỗi lần chạy.
- Không lưu key trong DB, frontend, Git hoặc evidence.
- Thiếu key, sai định dạng hoặc decrypt failure phải fail closed.
- Không log ciphertext, raw Secret, Fernet key hoặc exception chứa dữ liệu nhạy cảm.
- Test dùng key và Secret synthetic.

Helper target trong bàn giao TV4 (tên hàm cần xác nhận trong implementation):

```python
generate_secret() -> str
encrypt_secret(secret: str) -> str
decrypt_secret(encrypted_secret: str) -> str
```

### 3.3. Credential state

| State | encrypted_secret | pending_expires_at | last_used_time_step | Login policy |
|---|---|---|---|---|
| Không có row / DISABLED | NULL | NULL | NULL | Password-only |
| PENDING | Có | Có | NULL | Password-only; enrollment đang chờ |
| ENABLED | Có | NULL | Có, có thể bằng 0 | Password + OTP |

Đây là target data lifecycle từ SQL V2/TV6, cần DB owner giữ bằng CHECK/constraints/migration.

## 4. OTPAuth URI và QR

Target URI từ TV4 V3:

```text
otpauth://totp/SecureAuth:<encoded-account>?secret=<BASE32>&issuer=SecureAuth&algorithm=SHA1&digits=6&period=30
```

- Encode label/issuer đúng URL rules; issuer ở label và query phải nhất quán.
- Account/Secret trong ví dụ là placeholder, không phải credential thật.
- Tạo PNG trong memory buffer bằng `qrcode`/Pillow; response Data URL cần TV4 chốt.
- Không ghi QR vào public assets; response `Cache-Control: no-store`.
- Không log URI vì URI chứa Secret.
- TV4 V3 lưu ý tránh import nhầm package nội bộ cùng tên `qrcode`.

## 5. API mục tiêu của TV4

Request/response đầy đủ, status, error code và re-auth policy cần TV4/TV2/TV3 xác nhận qua D25.

| API ID | Method + path | Mục đích | Request target | Success target | Status |
|---|---|---|---|---|---|
| API-2FA-01 | `POST /api/2fa/setup` | Tạo PENDING + QR | Session hợp lệ + Password re-auth theo TV2 | PENDING, `qr_code`, algorithm/digits/period/expires_in | Draft |
| API-2FA-02 | `POST /api/2fa/enable` | Xác nhận Enrollment OTP | Password + OTP String | ENABLED; session/revoke behavior cần chốt | Draft |
| API-2FA-03 | `GET /api/2fa/status` | Đọc trạng thái | Session hợp lệ | `enabled`, `status`; không Secret/QR | Draft |
| API-2FA-04 | `POST /api/2fa/cancel-setup` | Hủy pending của user hiện tại | Session; HANDOFF ghi không re-auth password | trạng thái sau cancel cần chốt | Draft |
| API-2FA-05 | `POST /api/2fa/disable` | Tắt 2FA | Password + OTP mới + TOTP Session theo HANDOFF | DISABLED; revoke sessions/challenges | Draft; P0/extension cần xác nhận |

### 5.1. Setup response minh họa – chưa phải schema chốt

```json
{
  "status": "PENDING",
  "qr_code": "data:image/png;base64,<redacted-placeholder>",
  "algorithm": "SHA1",
  "digits": 6,
  "period": 30,
  "expires_in": 300
}
```

`expires_in=300` là baseline Enrollment TTL trong bàn giao TV4/V3, không phải TTL đã được xác nhận trong DEC-AUTH. TV4/TV6 cần chốt TTL và cách lưu `pending_expires_at`.

### 5.2. Request semantics
- `otp` luôn là String, không dùng JSON number.
- Không nhận `user_id` từ Client; lấy user từ Session.
- Setup không ghi đè Credential ENABLED.
- Pending setup cũ phải xử lý theo lifecycle/TTL đã duyệt; schema unique `user_id` giới hạn một Credential/user.
- Cancel chỉ tác động pending credential của user hiện tại.
- Status không trả Secret, ciphertext, OTPAuth URI hoặc QR cũ.

## 6. Service contract TV1 → TV4 → TV2

### 6.1. TOTP Core result
DEC-AUTH-73 yêu cầu:
- `MATCHED` + `matched_step` khi khớp duy nhất.
- `NO_MATCH` khi không có time-step khớp.
- `AMBIGUOUS` khi nhiều time-step khớp cùng OTP.

Step `0` hợp lệ; kiểm tra `is not None`, không dùng truthiness. Wrapper `match_totp_step()` có thể trả `int | None` khi tương thích nhưng không được làm mất trạng thái ambiguous trong luồng cần phân biệt. Tên enum/class, chữ ký cuối, casing algorithm và timestamp parameter còn cần TV1/TV4 xác nhận (DR-05).

### 6.2. Verify & Replay
1. Nhận Credential đã được khóa theo transaction lock order.
2. Kiểm tra status `ENABLED` (hoặc `PENDING` trong enrollment confirmation).
3. Decrypt Secret; decrypt failure là lỗi hệ thống/credential, không giả làm OTP sai.
4. Gọi TV1 với server timestamp và window đã duyệt.
5. Reject `NO_MATCH` và `AMBIGUOUS`.
6. Với `MATCHED`, yêu cầu `matched_step > last_used_time_step`; nếu state NULL thì step 0 vẫn hợp lệ.
7. Cập nhật step bằng row lock/conditional update; hai request đồng thời không được consume cùng step thành công.
8. Khi được TV2 gọi trong `/api/auth/verify-otp`, TV4 không tự commit và không tạo Session.

Target result trong TV2 Design: `VERIFIED`, `INVALID_OTP`, `REPLAY`, `AMBIGUOUS`; `matched_step` chỉ có khi VERIFIED. Shape cuối do TV4 xác nhận.

### 6.3. Replay state và Rate Limit scope là hai khái niệm
DEC-AUTH-29/BR-AUTH-105: Enrollment và Login dùng chung Replay state của cùng Credential; OTP dùng để Enable đã consume thì Login liền sau cần step mới.

DEC-AUTH-47/75/BR-AUTH-171: Rate Limit scope `ENROLLMENT` độc lập với `OTP`. Không tách Replay state chỉ vì Rate Limit scope độc lập.

## 7. Transaction và revoke sessions

- Login Verify: TV2 Application Service sở hữu transaction; TV4 verify/replay, không commit và không tạo Session.
- Setup/Enable/Disable/Cancel: HANDOFF ghi TV4 sở hữu transaction nghiệp vụ 2FA; TV4/TV6/TV2 phải chốt chính xác service nào là outer transaction owner. Repository/child service không commit riêng.
- Enable/Disable/change Secret: revoke mọi Session và open Challenge trong cùng transaction theo DEC-AUTH-40; không xóa consumed Challenge evidence một cách tùy tiện.
- Cancel/Expire PENDING: pending không còn dùng được; cách delete/status transition cần DB owner xác nhận.
- DB outage/commit ambiguity: không trả success, không cấp Cookie; không tự retry P0.

### 7.1. Late expiry
Nếu Challenge hết hạn sau khi Core match hoặc sau khi Replay step được cập nhật nhưng trước khi Challenge consume, không được commit step/session/consume success mutations. DEC-AUTH-99 yêu cầu TV4/TV6 chốt SAVEPOINT hoặc staging mutation tương đương để rollback riêng success mutations nhưng vẫn commit failure counter/log theo contract. Phương án implementation chưa được xác nhận.

## 8. Error handling target

| Tình huống | Hành vi |
|---|---|
| OTP sai | Từ chối, ghi attempt/limiter theo policy; không consume pending/challenge |
| OTP khớp nhiều step | Từ chối AMBIGUOUS; không chọn step tùy tiện |
| Replay | Từ chối; reason code an toàn |
| Decrypt failure | Fail closed, lỗi hệ thống phù hợp; không log key/secret |
| Pending hết hạn | Từ chối Enable, cleanup/expire |
| Setup khi ENABLED | Từ chối, không ghi đè |
| DB unavailable | 503/service unavailable; không giả làm OTP invalid |
| Secret/QR response | no-store; không cache/log |

Error code cuối của API TV4 cần owner xác nhận; không tự lấy mã lỗi Auth TV2 nếu chưa mapping.

## 9. Test plan TV4 – chưa chạy

| ID | Case | Expected |
|---|---|---|
| TV4-01 | Sinh Secret mới | Secret độc lập, Base32 |
| TV4-02 | Encrypt/decrypt roundtrip | Khôi phục đúng Secret fixture |
| TV4-03 | Sai key/ciphertext hỏng | Fail closed |
| TV4-04 | OTPAuth URI encoding | Label/issuer/query hợp lệ |
| TV4-05 | QR generation | PNG memory/Data URL; không ghi public file |
| TV4-06 | Authenticator scan | Mã app khớp Core khi clock đồng bộ |
| TV4-07 | Setup | PENDING, không overwrite ENABLED |
| TV4-08 | Enable đúng/sai/expired | Chỉ đúng và còn hạn mới ENABLED |
| TV4-09 | Cancel/expiry | Pending không sử dụng được |
| TV4-10 | Status response | Không lộ Secret/ciphertext/QR |
| TV4-11 | Replay tuần tự | Cùng step lần hai bị từ chối |
| TV4-12 | Replay đồng thời | Tối đa một consume thành công |
| TV4-13 | Enable → Login ngay | Step Enable không được dùng lại |
| TV4-14 | Enable/Disable | Revoke Session/open Challenge theo policy |

Concurrency cần PostgreSQL `secureauth_test` và DB Session riêng cho worker; SQLite không chứng minh row lock.

## 10. Handover checklist
- [ ] TV1 xác nhận typed Match Result và interface.
- [ ] TV4 xác nhận request/response, status/error, Enrollment TTL, key management và Disable.
- [ ] TV2 xác nhận re-auth, revoke-all, CSRF, Session behavior.
- [ ] TV5 xác nhận Rate Limit scope/event mapping.
- [ ] TV6 xác nhận schema/constraint/migration DB-REV-01–04 và transaction support.
- [ ] TV3 xác nhận QR Data URL, no-store, UI state và cleanup.
- [ ] Chỉ chuyển Approved khi có owner sign-off và evidence thật.

## 11. Nguồn
- `TV4_Thanh_Viet_SecureAuth_Ban_giao_v3.docx`.
- `TV2_Bai_03_Authentication_Design.docx`, DEC-AUTH-29, 40, 46, 47, 73–78, 83–100.
- `HANDOFF_SecureAuth_Tai_lieu_chung.md`.
- RFC 6238: https://www.rfc-editor.org/rfc/rfc6238
- RFC 4648: https://www.rfc-editor.org/rfc/rfc4648
- Google Authenticator Key URI Format: https://github.com/google/google-authenticator/wiki/Key-Uri-Format
- Fernet: https://cryptography.io/en/latest/fernet/

## 12. Sơ đồ Enrollment

![D18 – Two-Factor Setup Flow](../diagrams/two_factor_setup_flow.png)

D18 minh họa PENDING → ENABLED, QR/Secret handling và nhánh Cancel/Expire. Endpoint và transaction behavior vẫn chờ TV4/TV6 sign-off.
