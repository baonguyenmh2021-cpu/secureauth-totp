> **HISTORICAL DESIGN DRAFT - GS-05 (2026-12-05)**
>
> Preserved from documentation commit `8a396ca`.
> This document has not been revalidated against BE-05.
> Current implementation and newer integration evidence take precedence.
> Do not use historical SQL, migration, API or activation instructions
> as authorization to change the current system.
> Owner review and source alignment remain pending.

# Cơ sở lý thuyết HOTP và TOTP

| Thông tin | Giá trị |
|---|---|
| Dự án | ĐT16 – SecureAuth-TOTP |
| Mã tài liệu | D01 |
| Đường dẫn mục tiêu | `docs/theory/totp_core.md` |
| Phiên bản / ngày | 0.3 – 30/11/2026 |
| Owner | TV1 – Trần Quốc Trường |
| Reviewer đề xuất | TV4, TV5; TV6 đối chiếu integration khi cần |
| Trạng thái | Draft, chưa được Owner duyệt; chưa xác minh code/test |
| Traceability | DT16-01; TV1-01–06; DEC-AUTH-26–29, 73–74; DR-05; INTF-01 |

> Tài liệu tổng hợp từ gói bàn giao V3 và thiết kế Authentication đến DEC-AUTH-100. Công thức và vector chuẩn là dữ liệu tham chiếu, không phải kết quả chạy của SecureAuth. Phần interface mới ghi theo yêu cầu đã chốt phía TV2, chờ TV1/TV4 duyệt. Không phát sinh code hoặc thay đổi phạm vi của TV1.

> **Revision 0.2:** Làm rõ công thức time-step có `floor()` và đổi cách diễn đạt “mã hóa counter” thành “biểu diễn counter” trong Mermaid/D19 để tránh nhầm encoding với encryption.
> **Revision 0.3:** Đối chiếu lại bảng tham số TV1 V3; bổ sung so sánh interface TV1 V3 với target DEC-AUTH-73 của TV2; giữ nguyên các khác biệt cần TV1/TV4 xác nhận.

## 1. Mục tiêu và phạm vi

ĐT16 yêu cầu nhóm tự cài đặt TOTP theo RFC 6238 từ HMAC, đối chiếu vector RFC, tích hợp web login hai yếu tố và đăng ký bằng QR với Authenticator. HOTP theo RFC 4226 là nền tảng trực tiếp của TOTP. Tài liệu này tập trung vào thuật toán và hợp đồng core, không mô tả chi tiết API, DB, QR hoặc các thí nghiệm.

TV1 tự xây dựng logic HOTP/TOTP (counter, dynamic truncation, modulo, time-step, window, verification) bằng Python; sử dụng `hmac`, `hashlib` của thư viện chuẩn để thực hiện nguyên thủy HMAC/hash. Không tự viết SHA/HMAC ở mức bit; không dùng PyOTP để thay phần thuật toán cần tự cài.

## 2. Xác thực một yếu tố và hai yếu tố

- Password là yếu tố kiến thức (something you know).
- TOTP trên ứng dụng Authenticator là bằng chứng sở hữu khóa bí mật dùng chung (something you have), nếu khóa được quản lý an toàn trên thiết bị riêng.
- OTP là mã dùng một lần theo chính sách xác minh. TOTP tự sinh lại cùng mã trong một time-step; chỉ giới hạn thời gian không bảo đảm mã không bị dùng lại. Server phải có replay protection.

| Khái niệm | Ý nghĩa |
|---|---|
| HOTP | HMAC-based One-Time Password; dùng bộ đếm sự kiện C |
| TOTP | Time-based One-Time Password; thay C bằng time-step T |
| Secret K | Khóa bí mật dùng chung giữa Authenticator và server; core nhận raw bytes |
| HMAC | Message Authentication Code dựa trên hash và khóa bí mật |
| Time-step | Số nguyên biểu diễn một khoảng thời gian cố định |
| Window | Số time-step lân cận được kiểm tra khi xác minh |
| Dynamic Truncation (DT) | Cách chọn 4 byte từ HMAC, tạo số nguyên 31 bit |
| Base32 | Mã hóa biểu diễn dữ liệu; không phải mã hóa bảo mật |

Authenticator và server tự tính OTP từ K, timestamp và cùng cấu hình. Không cần gửi OTP từ server đến điện thoại trong mỗi lần đăng nhập. Người dùng nhập mã hiện trên Authenticator; Backend xác minh. Frontend không nắm khóa của core để tự xác minh login.

## 3. HMAC — nền tảng mật mã

SHA là hàm băm; HMAC kết hợp một hàm băm H với secret K để tạo mã xác thực thông điệp. HMAC không phải hàm mã hóa có thể giải mã.

$$
\operatorname{HMAC}(K,m)=H((K'\oplus opad)\parallel H((K'\oplus ipad)\parallel m))
$$

Trong đó K' là khóa đã chuẩn hóa theo kích thước block của hàm băm, m là thông điệp (8 byte counter trong HOTP), ipad/opad là các chuỗi padding quy định trong HMAC, `⊕` là XOR, `∥` là phép nối byte.

HMAC phụ thuộc cả khóa lẫn thông điệp. Khi cùng khóa và thông điệp, kết quả xác định. Không có khóa thì việc tính đúng HMAC cho counter tương lai là không khả thi thực tế dưới các giả định mật mã phù hợp; tuy nhiên OTP bị rút ngắn xuống sáu chữ số nên vẫn có thể bị đoán online.

Trong SecureAuth, TV1 dùng API thư viện chuẩn Python cho HMAC-SHA1/SHA256/SHA512; chỉ tự viết lớp logic OTP. SHA1 trong cấu hình website là HMAC-SHA1 theo baseline tương thích Authenticator, không đồng nghĩa khuyến nghị dùng SHA1 trần cho chữ ký hay lưu password. Password hash là Argon2id ở TV2, không dùng HOTP/HMAC thay thế.

## 4. HOTP theo RFC 4226

### 4.1. Đầu vào và công thức

$$
\operatorname{HOTP}(K,C)=\operatorname{DT}(\operatorname{HMAC}(K,C_{8}))\bmod 10^d
$$

- `K`: secret dạng bytes, không rỗng.
- `C`: unsigned counter 64 bit, từ 0 đến 2^64−1; `C8` biểu diễn 8 byte big-endian.
- `d`: số chữ số OTP; website 6, bộ vector TOTP RFC 6238 là 8. Dải digits hỗ trợ chính thức do TV1 xác nhận.
- HOTP theo RFC 4226 dùng HMAC-SHA1; lựa chọn SHA256/512 trong core phục vụ TOTP RFC 6238.

### 4.2. Các bước

1. Kiểm tra cấu hình, secret và counter hợp lệ.
2. Chuyển C sang 8 byte big-endian; tính HMAC trên dãy byte này.
3. Offset bằng 4 bit thấp của byte cuối HMAC (`digest[-1] & 0x0f`).
4. Lấy 4 byte từ offset, diễn giải big-endian và bỏ bit cao nhất (`& 0x7fffffff`). Giá trị thu được là số nguyên không âm 31 bit.
5. Lấy modulo `10^d`, rồi định dạng chuỗi đủ d ký tự bằng thêm số 0 ở đầu nếu cần.

### 4.3. Ví dụ tính tay từ khóa thử RFC công khai

Ví dụ có trong Word bàn giao TV1 V3, mục ví dụ thuật toán. Chỉ dùng làm vector thử, tuyệt đối không dùng khóa này cho tài khoản.

| Bước | Giá trị tham chiếu |
|---|---|
| Secret K (ASCII công khai) | `12345678901234567890` |
| Counter C | `0` |
| C8 dạng hex | `0000000000000000` |
| HMAC-SHA1 | `cc93cf18508d94934c64b65d8ba7667fb7cde4b0` |
| Offset | nibble thấp của `b0` = 0 |
| 4 byte tại offset | `cc93cf18` |
| Bỏ bit cao | `0x4c93cf18` = 1.284.755.224 |
| Modulo 10^6 | 1.284.755.224 mod 1.000.000 = 755224 |
| OTP expected | `"755224"` |

Điểm cần nhớ: modulo chỉ tạo giá trị số, bước padding mới đảm bảo kết quả luôn đúng độ dài. Ví dụ nếu số thu được là 1234 và d=6 thì chuỗi là `"001234"`. Đây là ví dụ định dạng, không phải vector đo.

## 5. TOTP theo RFC 6238

### 5.1. Công thức

$$
T=\left\lfloor\frac{UnixTime-T_0}{X}\right\rfloor
$$

$$
\operatorname{TOTP}(K,t)=\operatorname{HOTP}(K,T)
$$

`UnixTime` là thời gian Unix tính bằng giây, `T0` là thời điểm gốc (website mặc định 0), `X` là period (30 giây). Không tính từ chuỗi ngày giờ địa phương; timezone không làm thay đổi Unix timestamp. Không dùng milliseconds như giây. Time-step cần hỗ trợ giá trị vượt giới hạn 32 bit.

| Unix timestamp (s) | T0 | Period | T | Nhận xét |
|---:|---:|---:|---:|---|
| 0 | 0 | 30 | 0 | Step 0 hợp lệ |
| 29 | 0 | 30 | 0 | Cuối step 0 |
| 30 | 0 | 30 | 1 | Đầu step 1 |
| 59 | 0 | 30 | 1 | Cuối step 1 |
| 60 | 0 | 30 | 2 | Đầu step 2 |

Cùng K, algorithm, digits và T thì mã giống nhau. Khi T thay đổi, HMAC đầu vào thay đổi; OTP thường thay đổi nhưng có thể trùng do modulo. Không giả định mọi step sinh mã khác nhau.

### 5.2. Lưu đồ sinh TOTP

![Lưu đồ sinh TOTP — thiết kế](../diagrams/totp_algorithm_flow.png)

Nguồn logic có thể chỉnh sửa (Mermaid):

```mermaid
flowchart TD
    A[Secret bytes, Unix timestamp, T0, period X, digits, algorithm] --> B{Đầu vào hợp lệ?}
    B -- Không --> E[Từ chối dữ liệu hoặc cấu hình sai]
    B -- Có --> C[Time-step T = floor((UnixTime - T0) / X)]
    C --> D[Biểu diễn T thành 8 byte big-endian]
    D --> F[HMAC(secret, counter_bytes)]
    F --> G[Offset = 4 bit thấp của byte cuối HMAC]
    G --> H[Lấy 4 byte từ offset, bỏ bit cao]
    H --> I[Modulo 10^digits]
    I --> J[Padding số 0 ở đầu, trả OTP dạng chuỗi]
```

Hình và Mermaid mô tả thuật toán mục tiêu, không phải sơ đồ trích từ code đã nghiệm thu.

### 5.3. Profile thuật toán

| Tham số | Website (DEC-AUTH-27) | Core / RFC tests |
|---|---|---|
| HMAC | SHA1 | SHA1, SHA256, SHA512 |
| Digits | 6 ASCII | 6 cho HOTP RFC; 8 cho TOTP RFC |
| Period | 30 s | Mặc định 30 s, test truyền được |
| T0 | 0 | 0 theo profile hiện có |
| Verify window | ±1 tại tầng ứng dụng | Mặc định 0; policy do caller truyền |
| Secret | TV4 quản lý, raw bytes đưa vào core | Khóa công khai theo từng vector |

Website profile đã được TV2 chốt; việc TV1/TV4 thực hiện đồng nhất phải được review trước tích hợp. Không tự thay profile do thấy thuật toán khác mới hơn; không cho browser quyết định window/digits/algorithm.

## 6. Xác minh TOTP và cửa sổ thời gian

TV1 kiểm định dạng OTP dạng `str`, đúng d ký tự ASCII `0–9`, không trim hoặc ép thành số. Xác định time-step hiện tại từ timestamp đáng tin cậy; kiểm các step hợp lệ từ `T-window` đến `T+window`, bỏ step ngoài miền counter. Tính mã kỳ vọng cho từng step và so sánh bằng `hmac.compare_digest`. Khi cần phát hiện ambiguity phải xác định đầy đủ số step khớp, không trả ngay ở match đầu tiên.

Ví dụ server time = 325, period = 30: server T=10. Window=0 chỉ xét step 10; window=1 xét 9, 10, 11.

| Server time | Client time | Server T | Client T | Window | Kỳ vọng lý thuyết về cửa sổ |
|---:|---:|---:|---:|---:|---|
| 310 | 310 | 10 | 10 | 0 | Trong |
| 310 | 325 | 10 | 10 | 0 | Trong |
| 325 | 340 | 10 | 11 | 0 | Ngoài |
| 325 | 340 | 10 | 11 | 1 | Trong |
| 310 | 370 | 10 | 12 | 1 | Ngoài |

Bảng mô tả việc step có được kiểm hay không, không cam kết OTP thực tế chắc chắn bị từ chối ngoài cửa sổ vì trùng mã có thể xảy ra. Step trong cửa sổ cũng chưa đủ để cấp phiên (cần OTP khớp duy nhất, chống replay, challenge, limiter và transaction). Không diễn giải ±1 thành mọi lệch đồng hồ ±30 giây luôn tương đương cùng kết quả; vị trí trong chu kỳ ảnh hưởng tập step được xét.

### 6.1. Xử lý khác biệt hợp đồng V3 và DEC-AUTH-73

| Trạng thái | Ý nghĩa | matched_step |
|---|---|---|
| MATCHED | Duy nhất một step hợp lệ có mã khớp | Số nguyên ≥0 |
| NO_MATCH | Không step hợp lệ nào khớp | None |
| AMBIGUOUS | Nhiều hơn một step hợp lệ khớp | None |

V3/Word TV1 cũ đề xuất `match_totp_step()` trả `int | None`; thiết kế TV2 DEC-28/73 yêu cầu phân biệt NO_MATCH và AMBIGUOUS. Đây là DR-05 BLOCKER. Bảng trên là ngữ nghĩa target, **không chốt tên class, enum, tên hàm typed result hoặc chữ ký mới thay TV1**. Có thể giữ wrapper `match_totp_step` trả int chỉ khi khớp duy nhất nếu owner duyệt. Step 0 không phải None, không dùng truthiness để kiểm kết quả. Nếu có wrapper bool, chỉ coi MATCHED là True.

### 6.2. Replay protection không nằm trong core

TV1 chỉ cho biết kết quả match; không lưu DB, không cấp session. TV4 giải mã credential, nhận kết quả match, từ chối NO_MATCH/AMBIGUOUS và kiểm `matched_step > last_used_time_step` (hoặc chưa có last-used step); cập nhật step theo transaction chung. DEC-AUTH-29 dùng cùng replay state giữa enrollment và login; TV4/TV6 phải đồng bộ. TV2 sở hữu challenge/session; TV5 limiter và logging.

Thành công OTP phải cập nhật step, consume challenge, tạo session và mandatory log nhất quán; nếu challenge hết hạn trong lúc verify, không commit success mutations. Cách xử lý savepoint/staging còn chờ TV4/TV6 (DR-08). Không xử lý transaction trong TV1.

## 7. Hợp đồng module và dữ liệu đầu vào

Chữ ký baseline lấy từ Word TV1, chưa xác minh mã nguồn thực tế:

```text
generate_hotp(secret: bytes, counter: int, digits=6, algorithm="sha1") -> str
generate_totp(secret: bytes, timestamp=None, period=30, digits=6, algorithm="sha1") -> str
match_totp_step(secret: bytes, otp: str, timestamp=None, period=30,
                digits=6, algorithm="sha1", window=0) -> int | None  # baseline cũ
```

Không phải code cài đặt. Đây là chữ ký baseline trích từ TV1 V3; chưa xác minh mã nguồn thực tế.

### 7.1. Đối chiếu với target interface trong Design TV2

Design Bài 03, DEC-AUTH-73 đưa ra chữ ký thiết kế sau:

```python
def match_totp(secret: bytes, otp: str, timestamp: int, *,
               digits: int = 6, period: int = 30,
               algorithm: str = "SHA1", window: int = 0) -> TOTPMatchResult: ...
```

| Điểm khác biệt | TV1 V3 | Design TV2 | Trạng thái |
|---|---|---|---|
| Tên hàm | `match_totp_step` | `match_totp` | TV1/TV4 xác nhận tên public cuối cùng |
| Timestamp | `timestamp=None` | `timestamp: int` bắt buộc | Xác nhận cách truyền giờ Server và giữ khả năng test timestamp cố định |
| Algorithm | `sha1` (lowercase) | `SHA1` (uppercase) | Chuẩn hóa literal/case |
| Return | `int or None` | `TOTPMatchResult` | Phải phân biệt MATCHED/NO_MATCH/AMBIGUOUS theo DEC-AUTH-73 |
| Wrapper | Có thể thêm `verify_totp` bool | Wrapper `match_totp_step` chỉ khi cần tương thích | Wrapper không được làm mất trạng thái AMBIGUOUS ở contract mà TV4 sử dụng |

Đây là khác biệt giữa hai tài liệu thiết kế, không phải lỗi đã tái hiện trong code. TV1 sở hữu Core; TV4 là bên nhận trực tiếp. Hai owner cần chốt chữ ký, kiểu kết quả và cách xử lý input lỗi trước khi integration. TV2 không tự thay tên hàm hoặc ép TV1 dùng một chữ ký chưa được duyệt. DR-05 vẫn là integration blocker cho tới khi có xác nhận và test tương ứng.

Không phải code cài đặt. Target typed result ở mục 6.1 phải được TV1/TV4 xác nhận; không công bố wrapper là interface đủ để TV4 phân biệt ambiguity nếu chưa có typed result.

| Đầu vào | Baseline trong bàn giao TV1 V3 | Ghi chú tích hợp |
|---|---|---|
| `secret` | `bytes`, không rỗng | TV4 chịu trách nhiệm Base32 decode trước khi gọi Core. |
| `counter` | Số nguyên từ 0 đến `2**64 - 1`; không chấp nhận `bool` | Biểu diễn 8 byte big-endian. |
| `timestamp` | `None` dùng `time.time()`; nếu truyền thì `int/float` hữu hạn, không âm, đơn vị giây Unix | Design TV2 đề xuất truyền tường minh `timestamp: int` từ Server cho Verify. Hai chữ ký cần được owner thống nhất. |
| `period` | Số nguyên dương | Website dùng 30 giây. |
| `digits` | 6 hoặc 8 | Website 6; RFC 6238 Appendix B dùng 8. Không tự mở rộng dải. |
| `algorithm` | `sha1`, `sha256`, `sha512` (lowercase trong chữ ký TV1 V3) | Design TV2 ghi `SHA1`; chuẩn hóa cách viết/case trước tích hợp. |
| `otp` | Chuỗi ASCII đúng số chữ số; không ép sang int | Giữ số 0 đầu. |
| `window` | 0, 1 hoặc 2; mặc định 0 | Website policy ±1; không nhận window tùy ý từ Client. |

Theo bảng tham số TV1 V3, cấu hình/đầu vào không hợp lệ được báo `ValueError`; OTP sai định dạng hoặc không khớp ở baseline cũ trả `None`. DEC-AUTH-73 yêu cầu kết quả Verify phân biệt `MATCHED`, `NO_MATCH`, `AMBIGUOUS`, vì vậy hành vi trả về mới phải được TV1/TV4 chốt; không dùng `None` đơn lẻ để biểu diễn đồng thời hai trạng thái nếu caller cần phân biệt ambiguity. Lỗi DB/decrypt không được biến thành `NO_MATCH`. Không ghi secret hoặc OTP vào log.

| Bên cung cấp | Bên nhận | Trách nhiệm |
|---|---|---|
| TV1 | TV4, TV5 | Core, interface, vector report, timestamp/window |
| TV4 | TV2 | Secret/QR, verification & replay service; không cấp phiên |
| TV5 | TV2, TV4 | Admission/limiter/logger; không sửa thuật toán core |
| TV6 | TV2, TV4, TV5 | Models, migration, DB transaction test |
| TV2/4/5 | TV3 | Backend API; FE không tự xác minh OTP |

## 8. Bộ vector tham chiếu RFC

Các bảng dưới đây được chép lại từ tài liệu TV1 V3 dẫn RFC 4226 Appendix D và RFC 6238 Appendix B, là **expected values** công khai. Chưa chạy test project, chưa xác nhận actual. Giữ khóa kiểm thử tách khỏi khóa thật.

### 8.1. RFC 4226 — HOTP (10 vector)

Secret ASCII công khai: `12345678901234567890`; SHA1; digits=6.

| Counter | Expected OTP |
|---:|---|
| 0 | `755224` |
| 1 | `287082` |
| 2 | `359152` |
| 3 | `969429` |
| 4 | `338314` |
| 5 | `254676` |
| 6 | `287922` |
| 7 | `162583` |
| 8 | `399871` |
| 9 | `520489` |

### 8.2. RFC 6238 — TOTP (18 vector)

Profile: period=30, T0=0, digits=8. Khóa ASCII công khai theo từng thuật toán (20/32/64 byte):

- SHA1: `12345678901234567890`
- SHA256: `12345678901234567890123456789012`
- SHA512: `1234567890123456789012345678901234567890123456789012345678901234`

| Unix timestamp | SHA1 expected | SHA256 expected | SHA512 expected |
|---:|---|---|---|
| 59 | `94287082` | `46119246` | `90693936` |
| 1111111109 | `07081804` | `68084774` | `25091201` |
| 1111111111 | `14050471` | `67062674` | `99943326` |
| 1234567890 | `89005924` | `91819424` | `93441116` |
| 2000000000 | `69279037` | `90698825` | `38618901` |
| 20000000000 | `65353130` | `77737706` | `47863826` |

Không dùng chung khóa 20 byte cho ba thuật toán; không chuyển `07081804` thành int. Website 6 chữ số không thay expected vector 8 chữ số. Timestamp cuối kiểm tra khả năng xử lý thời gian lớn hơn 32 bit.

## 9. Kiểm thử dự kiến và minh chứng

Giữ TC1-01–12 trong Word TV1, đối chiếu `Test_Cases` của Excel V2; không tự tạo ID test chính thức mới. Bổ sung điều kiện kiểm tra ambiguity dưới TC1-06/09 theo review, TV1 xác nhận mapping. Không cộng 28 vector thành số testcase mới trong Excel khi chưa thống nhất quy ước.

| ID nguồn | Nội dung | Expected | Actual / trạng thái |
|---|---|---|---|
| TC1-01 | HOTP C=0–9 | Khớp 10 vector | — / Chưa có evidence |
| TC1-02 | TOTP SHA1 | Khớp 6 vector | — / Chưa có evidence |
| TC1-03 | TOTP SHA256 | Khớp 6 vector | — / Chưa có evidence |
| TC1-04 | TOTP SHA512 | Khớp 6 vector | — / Chưa có evidence |
| TC1-05 | Digits và padding | 6/8 ký tự, giữ 0 đầu | — / Chưa có evidence |
| TC1-06 | OTP đúng/sai | Unique match/no match, step 0, ambiguity theo DEC-73 | — / Chưa có evidence |
| TC1-07 | Định dạng | Từ chối chữ, Unicode digits, thiếu/thừa số | — / Chưa có evidence |
| TC1-08 | Biên 29/30s | Chuyển step đúng | — / Chưa có evidence |
| TC1-09 | Window 0/±1 | Xét step hợp lệ, bỏ counter âm; không chấp nhận ambiguous | — / Chưa có evidence |
| TC1-10 | Tham số sai | Xử lý rõ ràng, không lộ secret | — / Chưa có evidence |
| TC1-11 | Timestamp >2038 | Khớp expected, không tràn | — / Chưa có evidence |
| TC1-12 | Tính xác định | Cùng input cùng OTP | — / Chưa có evidence |

Lệnh dự kiến trong CMD tại `backend/`, chỉ chạy khi đã có venv và file test thật:

```cmd
.venv\Scripts\python.exe -m pytest tests/test_hotp.py -v
.venv\Scripts\python.exe -m pytest tests/test_totp.py -v
.venv\Scripts\python.exe -m pytest tests/test_totp_verify.py -v
```

TV1 ghi môi trường, lệnh, commit SHA, ngày giờ, expected/actual, kết luận và evidence đã lọc. Chỉ xác nhận Pass khi chạy thật. Không coi bảng RFC là output pytest. Core unit test không cần PostgreSQL; replay/concurrency/lifecycle là test tích hợp PostgreSQL của TV2/4/5/6. Test doubles chỉ dùng trong test.

## 10. Giới hạn và liên hệ bảo mật

OTP 6 chữ số chỉ có 10^6 khả năng. Với giả định phân bố gần đều, một lần đoán ngẫu nhiên với một mã hợp lệ có xác suất gần 1/10^6; nếu có ba mã hợp lệ phân biệt trong window ±1 thì gần 3/10^6, còn rate limiter/challenge quyết định số lần được thử thực tế. Đây là lập luận lý thuyết, không phải số liệu lab. Window lớn giúp chịu lệch thời gian nhưng mở rộng tập mã có thể được chấp nhận; replay, brute force, phishing thời gian thực, lộ secret, chiếm phiên và thiết bị bị xâm nhập không tự biến mất nhờ TOTP.

Chi tiết threat model, xác suất có điều kiện, giới hạn và thiết kế thí nghiệm sẽ được soạn trong `totp_security.md` (D02, TV5), số liệu chỉ xuất hiện trong `security_lab_report.md` khi có kết quả thật. Không mô tả cách tắt phòng thủ trên ứng dụng chính. Chỉ lab cô lập của nhóm.

## 11. Câu hỏi ôn vấn đáp

| Câu hỏi | Hướng trả lời ngắn |
|---|---|
| HOTP khác TOTP chỗ nào? | HOTP dùng counter sự kiện; TOTP suy counter từ Unix timestamp và period. |
| HMAC khác SHA như thế nào? | HMAC có khóa, SHA là hash; HMAC xác thực thông điệp, không phải encryption. |
| Tại sao counter phải 8 byte big-endian? | Bảo đảm biểu diễn chuẩn, giống nhau giữa client/server và vector RFC. |
| Dynamic truncation làm gì? | Từ offset chọn 4 byte, bỏ bit dấu thành số 31 bit, modulo và padding. |
| Timestamp 59 và 60 có step nào? | 1 và 2 với period 30, T0=0. |
| Vì sao OTP là string? | Giữ số 0 đầu, kiểm ASCII đúng độ dài. |
| Window ±1 khác TTL challenge 120s không? | Có; window là step xét OTP, TTL là thời gian tồn tại challenge login. |
| TOTP có tự chống replay không? | Không; cùng step có thể sinh lại mã, server kiểm last-used step và transaction. |
| Vì sao không dùng PyOTP làm toàn bộ core? | Đề tài yêu cầu tự triển khai logic từ HMAC và đối chiếu vector. |
| 28 vector đã Pass chưa? | Đây chỉ là expected values; cần log test thực tế của TV1. |

## 12. Review checklist

- [ ] TV1 xác nhận lý thuyết và 28 expected values đối chiếu RFC.
- [ ] TV1/TV4 xác nhận typed match result, wrapper nếu cần, xử lý step 0 và ambiguity (DR-05).
- [ ] TV1/TV4 chốt tên hàm, kiểu kết quả, timestamp bắt buộc/tùy chọn, cách viết algorithm và wrapper; đóng DR-05.
- [ ] TV1 xác nhận digits 6/8, window 0/1/2, kiểu timestamp, ValueError và xử lý OTP sai theo interface cuối; TV5 xác nhận timestamp/window dùng cho lab.
- [ ] TV4 xác nhận replay boundary; TV2/TV6 xác nhận transaction gate thuộc tài liệu module tương ứng.
- [ ] Sơ đồ D19 khớp công thức, xuất PNG rõ và có nguồn Mermaid.
- [ ] Evidence chỉ ghi sau test thực tế; không công nhận draft là nghiệm thu core.

## 13. Nguồn tham khảo

Nguồn nội bộ đã dùng:

1. `secureauth_final/TV1_Tran_Quoc_Truong_SecureAuth_Ban_giao_v3.docx`: mục 1–4, 7–10 và ví dụ tính tay trong phần bổ sung V3.
2. `PROJECT_STRUCTURE.md`: mục 4.1, 6 và 8.3.
3. `TV2_Bai_02_Authentication_Requirements.docx`: DEC-AUTH-26–33; `TV2_Bai_03_Authentication_Design.docx`: DEC-73/74, DR-05/08 và DEC-97–100.
4. `authentication_design_review.md`; `HANDOFF_SecureAuth_Tai_lieu_chung.md`: trạng thái và điều kiện tích hợp.
5. PDF danh mục đề tài, trang 7 ĐT16; `Ke_hoach_SecureAuth_DT16_V2.xlsx`, sheet Yeu_cau_de_tai, Test_Cases, Quan_ly_tich_hop.

Chuẩn tham chiếu được dẫn trong nguồn TV1 (chưa mở bản RFC trực tuyến trong lần soạn này):

- [RFC 2104 — HMAC: Keyed-Hashing for Message Authentication](https://www.rfc-editor.org/rfc/rfc2104)
- [RFC 4226 — HOTP: An HMAC-Based One-Time Password Algorithm](https://www.rfc-editor.org/rfc/rfc4226), §5.3 và Appendix D.
- [RFC 6238 — TOTP: Time-Based One-Time Password Algorithm](https://www.rfc-editor.org/rfc/rfc6238), §4–5 và Appendix B.
- [Python 3.11 — hmac](https://docs.python.org/3.11/library/hmac.html).

**Ghi chú AI:** Bản draft được tổng hợp với trợ lý AI từ tài liệu nhóm; owner phải review, giải thích được thuật toán và xác minh vector khi nghiệm thu. Không có code hoặc kết quả kiểm thử mới trong tài liệu này.
