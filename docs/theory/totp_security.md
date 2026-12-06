# TOTP Security – Threat Model, Rate Limiting và Security Lab

> **Cập nhật BE-03 — 04/12/2026:** Group D đã tích hợp
> với Authentication B10 và Typed Result BE-02.
> Full regression đạt 1093 PASS.
> Contract triển khai hiện hành xem D10 v0.9;
> các bảng thiết kế ban đầu bên dưới được giữ để truy vết.
> Chưa có kết quả measured Group E; activation gate CLOSED.

> **D02 – Tài liệu lý thuyết bảo mật TOTP**  
> Dự án: SecureAuth-TOTP · ĐT16 – An toàn thông tin  
> Phiên bản: 0.2 · Ngày: 2026-11-30  
> Trạng thái: **Thiết kế TV5 chốt theo D10 v0.2; triển khai/review liên module chưa nghiệm thu**
> Owner: TV5 – Đăng Nhật Thanh  
> Reviewer đề xuất: TV1, TV2, TV4, TV6  
> Phạm vi lưu trữ: `docs/theory/totp_security.md`
> Revision 0.2: Đồng bộ Rate Limit scopes theo DEC-AUTH-47/75; phân biệt Rate Limit với Replay state; bổ sung contract mới của TV2, match status trong lab và chênh lệch event taxonomy.

**Tiến độ 04/12/2026:** Limiter PostgreSQL, adapter và logger đã đồng bộ OTP-login sau merge TV2; hồi quy 460 PASS trên DB test, xem [báo cáo Security Lab](../experiments/security_lab_report.md). HTTP verify-login thật đã được kiểm với adapter TV5 và verifier TV4; gate HTTP Enable vẫn đóng chờ review rollout. Các mô tả thiết kế ban đầu bên dưới không phải kết quả đo thực nghiệm; chưa có số liệu đối chứng phần E.

**Quyết định bổ sung 02/12/2026:** Người dùng đã ủy quyền chốt thiết kế TV5. [D10 v0.2](../architecture/security_api.md#quyết-định-tv5-ngày-02122026) là nguồn hiện hành cho policy, interface, key/IP, event và API; các phương án/chờ xác nhận bên dưới là lịch sử trước quyết định này. Account 5 lần sai/60s, IP bổ sung 30 lần sai/60s, cùng block 60s; ba scope PASSWORD/OTP/ENROLLMENT độc lập, Disable dùng PASSWORD + OTP. D10 đã đóng lựa chọn thiết kế OPEN-SEC-01–07, còn implementation/test/review. OPEN-SEC-08–10 vẫn cần công việc của owner và evidence. Không đánh dấu test PASS từ quyết định thiết kế.

---

## Review nhóm A ngày 02/12/2026

**Tiến độ nhóm C ngày 03/12/2026:** Đã hoàn thiện logging allowlist, alias mapping, context UUID/UTC/IP, chống event trùng qua writer và retention preview/batch. Regression 326 PASS, gồm 60 test logging mới; xem bàn giao C trong `docs/experiments/security_lab_report.md`. Không thay đổi trạng thái HTTP verify-login hoặc các kết quả thí nghiệm chưa chạy.

Đã rà soát TH-01–TH-10 với code Auth/2FA, Core và models hiện có. Đây là threat model, chưa phải các lỗi đã tái hiện.

| Rủi ro | Điểm kiểm tra đã xác định |
|---|---|
| Guessing / rate-limit DoS | Ngưỡng account/IP, cooldown, recovery và false rejection theo D10 |
| Drift / trùng OTP giữa step | Fake timestamp, 63 tổ hợp; Core hiện báo NO_UNIQUE_MATCH khi None |
| Replay / race | Credential step dùng chung; hai connection PostgreSQL; kiểm state và session |
| Bypass / challenge / session misuse | Chưa đủ OTP không có session; expired/consumed/revoked bị từ chối |
| Secret / information leakage | Allowlist log/error/export; không ghi password, OTP, secret, QR, token |
| Lab ảnh hưởng ứng dụng | Fixture chỉ secureauth_test, schema qa_tv5 riêng; không public hoặc DB app |

Nhóm A bàn giao fixture và contract. Limiter/logger, security test nghiệp vụ và measured experiments thuộc các nhóm tiếp theo.

## 1. Mục tiêu và phạm vi

Tài liệu phân tích các rủi ro liên quan đến TOTP trong SecureAuth-TOTP, tập trung vào:

1. OTP guessing / brute-force đối với mã sáu chữ số.
2. Rate Limiting và kiểm soát số lần thử.
3. Clock Drift và Validation Window.
4. Replay Attack và xác minh đồng thời.
5. Bypass 2FA thông qua Challenge hoặc trạng thái xác thực không đầy đủ.
6. Secret Leakage, Session Misuse và Information Leakage.
7. Cô lập Security Lab, phương pháp đo và điều kiện tạo minh chứng.

Tài liệu này là nền tảng lý thuyết và thiết kế thí nghiệm. Nó **không phải** báo cáo kết quả thực nghiệm, không xác nhận tính năng đã được lập trình, không xác nhận test đã chạy và không thay thế API Contract của TV2/TV4/TV5.

### 1.1. Ngoài phạm vi

- Không xây dựng công cụ dò OTP nhắm vào website, tài khoản hoặc hệ thống bên ngoài.
- Không cung cấp API để người dùng tùy ý chỉ định URL mục tiêu hoặc bật/tắt bảo mật của ứng dụng chính.
- Không dùng tài khoản, Secret Key, QR, OTP, token hoặc dữ liệu cá nhân thật trong lab.
- Không thay đổi cấu hình bảo mật của ứng dụng chính để tạo kịch bản “trước khi phòng thủ”.
- Không tự chốt chính sách Rate Limiting còn chờ TV5 và các owner liên quan.
- Không tự tạo số liệu latency, tỷ lệ bị chặn, tỷ lệ từ chối hợp lệ hoặc kết quả PASS/FAIL.

## 2. Nguyên lý bảo mật cần nhớ

### 2.1. TOTP không tự giới hạn số lần thử

TOTP sinh mã dựa trên Secret Key và time-step. Với cấu hình website hiện tại:

| Tham số | Cấu hình ứng dụng |
|---|---|
| Algorithm | HMAC-SHA1 |
| OTP digits | 6 chữ số ASCII |
| Period | 30 giây |
| T0 | 0 |
| Validation Window | ±1 time-step |
| Nguồn thời gian xác minh | Server |

Mã TOTP có tính xác định trong cùng time-step và cùng cấu hình. Vì vậy, một mã đã được chấp nhận có thể được gửi lại trong cùng time-step nếu server không lưu trạng thái chống Replay. Thuật toán TOTP tự nó không thay thế Rate Limiting hoặc Replay Protection.

### 2.2. Không gian mã OTP sáu chữ số

Mã có đúng sáu chữ số từ `000000` đến `999999`, do đó có:

\[
N = 10^6 = 1.000.000
\]

khả năng biểu diễn. Nếu giả định mỗi mã được đoán phân bố đều và chỉ có một mã được chấp nhận, xác suất đoán đúng trong một lần thử là:

\[
P_1 = \frac{1}{10^6}
\]

Khi Validation Window cho phép xét các time-step lân cận, số mã được chấp nhận có thể tăng. Với window ±1, tối đa có ba time-step cần xét. Nếu ba time-step tạo ra ba mã khác nhau, xác suất một lần đoán ngẫu nhiên trúng một trong các mã đó xấp xỉ:

\[
P_1 \approx \frac{3}{10^6}
\]

Đây là mô hình lý thuyết. Nếu mã ở các time-step trùng nhau, số mã phân biệt nhỏ hơn ba. Không được diễn giải con số trên thành xác suất đo thực tế của ứng dụng.

Với `q` lần đoán độc lập, cùng một tập gồm `m` mã phân biệt được chấp nhận và giả định phân bố đều, mô hình xác suất là:

\[
P_q = 1 - \left(1 - \frac{m}{10^d}\right)^q
\]

Trong đó `d` là số chữ số OTP và `m` là số mã phân biệt được chấp nhận tại thời điểm xét. Đây là mô hình đơn giản để giải thích vì sao số lần thử và độ rộng Window ảnh hưởng đến rủi ro; nó không thay thế kết quả lab.

**Kết luận:** Không gian một triệu mã không tự bảo đảm an toàn nếu server cho phép thử không giới hạn. Rate Limiting làm giảm số lần thử được xác minh; Validation Window càng rộng thì tập mã có thể được chấp nhận càng lớn.

## 3. Tài sản, tác nhân và ranh giới tin cậy

### 3.1. Tài sản cần bảo vệ

| Tài sản | Ý nghĩa | Owner chính |
|---|---|---|
| TOTP Secret Key | Bí mật dùng để sinh và xác minh OTP | TV4 |
| OTP / matched time-step | Bằng chứng xác minh TOTP | TV1 cung cấp kết quả; TV4 xử lý |
| Auth Challenge | Bằng chứng đang chờ hoàn tất bước OTP | TV2 |
| Session Token và Session | Quyền truy cập sau xác thực | TV2 |
| Rate-limit state | Trạng thái số lần thử và thời gian chặn | TV5 + TV6 |
| Security Logs | Dấu vết sự kiện bảo mật đã lọc | TV5 + TV6 |
| Database test và dữ liệu lab | Dữ liệu giả phục vụ kiểm thử/thực nghiệm | TV5 + TV6 |

### 3.2. Tác nhân và điều kiện rủi ro

- **Người dùng hợp lệ:** có thể nhập sai OTP, đồng hồ thiết bị lệch hoặc gửi lại yêu cầu do thao tác lặp.
- **Người gửi yêu cầu không hợp lệ:** thử nhiều mã, gửi lại OTP cũ, dùng Challenge hết hạn hoặc gọi API khi mới ở trạng thái OTP Pending.
- **Client không đáng tin cậy:** có thể sửa dữ liệu gửi lên, gửi lại request hoặc cung cấp timestamp không đáng tin.
- **Mạng / Proxy:** IP nguồn có thể không chính xác nếu ứng dụng tin vào header forwarding không được kiểm soát.
- **Lỗi vận hành:** cấu hình sai, log quá chi tiết, lộ Secret Key hoặc sử dụng nhầm Database dev thay cho Database test.
- **Yêu cầu đồng thời:** nhiều request cùng lúc có thể cạnh tranh một lượt thử, một Challenge hoặc một time-step.

### 3.3. Ranh giới trách nhiệm giữa các thành viên

| Thành viên | Trách nhiệm liên quan bảo mật TOTP | Không được tự làm thay |
|---|---|---|
| TV1 | HOTP/TOTP Core; kiểm tra định dạng; trả kết quả match và matched step | Không quản lý Replay DB, Challenge, Session hoặc Rate Limiting |
| TV2 | Authentication, Challenge, Session, Authorization và luồng xác thực | Không viết lại TOTP Core hoặc tự sở hữu Rate Limiter |
| TV3 | Hiển thị trạng thái, lỗi và dữ liệu API được phép | Không xác minh OTP hoặc tự quyết định quyền truy cập ở Frontend |
| TV4 | Secret, mã hóa, QR, 2FA lifecycle, Verify và Replay Protection | Không cấp Session độc lập thay TV2 |
| TV5 | Threat Model, Rate Limiter, Security Logging, Security Lab và phân tích | Không sửa thuật toán TOTP hoặc thay đổi nghiệp vụ Auth của TV2 |
| TV6 | Database, constraints, transaction support, migration và integration QA | Không tự đổi chính sách bảo mật do TV2/TV4/TV5 sở hữu |

## 4. Threat Model

Các tình huống dưới đây được tổng hợp từ bản bàn giao TV5 và các yêu cầu Authentication liên quan. Cột “Kiểm soát” mô tả biện pháp thiết kế hoặc kỳ vọng, không khẳng định biện pháp đã được triển khai.

| ID | Mối đe dọa / điều kiện | Tác động có thể xảy ra | Kiểm soát / owner | Minh chứng cần có |
|---|---|---|---|---|
| TH-01 | OTP Guessing: gửi nhiều mã đoán | Tăng cơ hội đoán đúng OTP | Rate Limiting theo tài khoản; IP bổ sung theo chính sách tin cậy – TV5/TV6 | So sánh số request được kiểm tra và bị chặn trong lab synthetic |
| TH-02 | Clock Drift: đồng hồ client lệch server | Người dùng hợp lệ bị từ chối hoặc Window quá rộng làm tăng tập mã được chấp nhận | Server time; Window ứng dụng ±1; timestamp cố định trong lab – TV1/TV5 | Ma trận offset và Window, ghi matched step/accepted |
| TH-03 | Replay: gửi lại OTP đã dùng | Một OTP có thể được chấp nhận nhiều lần trong cùng step nếu không có state | `last_used_time_step` tăng đơn điệu; cập nhật nguyên tử – TV4/TV6 | Test tuần tự và hai request đồng thời, tối đa một thành công |
| TH-04 | Challenge misuse / 2FA bypass | Truy cập API bảo vệ khi mới xác minh Password hoặc dùng Challenge không hợp lệ | Challenge riêng, TTL, purpose, consume một lần; OTP Pending không phải Session – TV2 | Test Challenge hết hạn/đã dùng và Pending gọi Protected API |
| TH-05 | Secret Leakage | Kẻ khác có thể sinh OTP nếu lấy được Secret Key | Secret sinh ngẫu nhiên, lưu dạng mã hóa theo thiết kế được duyệt; không log/commit/hiển thị ngoài luồng enrollment – TV4 | Kiểm tra DB/log/repository và lỗi giải mã fail closed |
| TH-06 | Session Misuse | Token bị lộ hoặc phiên không có bằng chứng xác thực phù hợp | Session Token độc lập Challenge; chỉ truyền qua Cookie; lưu digest; kiểm tra phía Server – TV2 | Test cookie, session hết hạn/thu hồi và quyền truy cập |
| TH-07 | Information Leakage | Response hoặc log tiết lộ OTP, Password, Secret, token hoặc dữ liệu tài khoản | Error chung; log theo event taxonomy; lọc dữ liệu nhạy cảm – TV2/TV5/TV6 | Kiểm tra log/response không chứa dữ liệu bí mật |
| TH-08 | Race Condition | Hai request cùng vượt ngưỡng, consume Challenge hoặc dùng một step | Atomic reservation/row lock/transaction; thứ tự khóa thống nhất – TV2/TV4/TV5/TV6 | PostgreSQL integration test với các transaction độc lập |
| TH-09 | Rate-limit Denial of Service | Kẻ khác cố tình làm tài khoản hợp lệ bị chặn | Không khóa vĩnh viễn; cân nhắc account và IP; Retry-After; chính sách reset rõ – TV5 | Đo false rejection và kiểm tra thời gian phục hồi |
| TH-10 | Lab ảnh hưởng ứng dụng chính | Dữ liệu test hoặc cấu hình thử làm suy yếu hệ thống đang dùng | Lab cô lập, tài khoản/Secret giả, DB test riêng, không có công tắc tắt bảo vệ app chính – TV5/TV6 | Kiểm tra cấu hình, DB đích và tái lập lab |

### 4.1. Nguyên tắc đánh giá rủi ro

1. Không gán mức Critical/High/Medium/Low khi nhóm chưa thống nhất thang đo và tiêu chí đánh giá.
2. Phân biệt **mối đe dọa**, **điểm yếu thiết kế**, **lỗi đã tái hiện** và **kết quả test**. Một mục trong Threat Model không tự động có nghĩa ứng dụng đang mắc lỗi đó.
3. Mỗi biện pháp phải có owner, điểm kiểm tra và evidence tương ứng.
4. Nếu phát hiện lỗi, ghi điều kiện, commit, test ID, expected/actual và owner; không tuyên bố lỗ hổng khi chưa tái hiện được.

## 5. Rate Limiting

### 5.1. Mục đích

Rate Limiting giới hạn số lần xác minh được phép thực hiện trong một khoảng thời gian. Nó làm giảm số lần đoán OTP hoặc Password mà server phải xử lý, đồng thời tạo phản hồi có kiểm soát khi người dùng đang bị chặn.

Rate Limiting phải được thực hiện phía Server. Không dùng bộ đếm ở Frontend, biến global Python hoặc việc tạo Challenge mới để thay thế trạng thái giới hạn bền vững.

### 5.2. Scope và định danh

Các nguyên tắc và quyết định đã có trong nguồn mới nhất:

- PASSWORD, OTP và ENROLLMENT là ba scope độc lập (DEC-AUTH-47); Enrollment có scope riêng theo BR-AUTH-171.
- Login Password được giới hạn theo định danh đăng nhập và IP kể cả khi Username không tồn tại (BR-AUTH-029).
- Tạo Challenge mới không reset bộ đếm OTP (BR-AUTH-073 và BR-AUTH-170).
- Challenge không hợp lệ vẫn phải chịu giới hạn IP phù hợp (BR-AUTH-076).
- DEC-AUTH-75 xác định admission nguyên tử và tập key: PASSWORD dùng `identifier:<keyed_digest>` cho Login/Re-auth cùng IP; OTP và ENROLLMENT dùng `user:<user_id>` cùng IP. OTP và ENROLLMENT vẫn là hai scope khác nhau, dù cùng kiểu định danh user/IP.
- Không tin `X-Forwarded-For` tùy ý. Việc xác định canonical client IP, trusted proxy và chính sách áp dụng key IP phải do TV5/TV6 chốt.
- Không reset trạng thái IP dùng chung một cách tùy tiện vì có thể ảnh hưởng nhiều tài khoản cùng mạng; Design TV2 yêu cầu không tự reset IP dùng chung khi một user xác thực thành công.

**Đối chiếu phiên bản nguồn:** phần E2 trong bàn giao TV5 V3 là baseline cũ, mô tả OTP Login/Enrollment/Disable dùng chung scope OTP theo `user_id`. Quyết định mới hơn của TV2 (DEC-AUTH-47/75, BR-AUTH-171) đã tách PASSWORD, OTP và ENROLLMENT thành các scope độc lập. Vì vậy, không coi cách gộp scope trong E2 là quyết định hiện hành. TV5 cần xác nhận cập nhật contract/implementation theo quyết định mới; TV4 xác nhận operation-to-scope cho các luồng 2FA, đặc biệt Disable; TV6 đồng bộ DB-REV-03 và test.

### 5.3. Chính sách số lần thử – trạng thái đề xuất, chưa phải policy cuối

Tài liệu TV5 v3 và DEC-AUTH-14 có nêu cấu hình tham khảo:

| Tham số | Giá trị đề xuất | Trạng thái |
|---|---:|---|
| Số lần sai | 5 | Đề xuất cần TV5 xác nhận |
| Cửa sổ quan sát | 60 giây kể từ lần sai đầu | Đề xuất cần TV5 xác nhận |
| Thời gian tạm chặn | 60 giây kể từ lần sai thứ 5 | Đề xuất cần TV5 xác nhận |
| Phản hồi khi đang chặn | HTTP 429 + `Retry-After` | Yêu cầu đã có trong BR-AUTH-172; semantics cụ thể cần chốt |

Theo mô hình E2 của TV5:

1. `begin_attempt` kiểm tra scope/key và đặt chỗ lượt thử một cách nguyên tử.
2. Nếu đã bị chặn, không xác minh Password/OTP; trả quyết định blocked và `retry_after`.
3. Lần sai thứ 5 vẫn được xác minh và trả lỗi xác thực nghiệp vụ; các lần sau trong thời gian chặn mới nhận 429.
4. Khi hết thời gian chặn hoặc hết cửa sổ mà không bị chặn, bộ đếm được đặt lại theo policy.
5. Xác thực thành công reset scope tương ứng theo policy đã thống nhất; không tự reset key IP dùng chung chỉ vì một user thành công.
6. Tạo Challenge mới không reset bộ đếm OTP.
7. Không khóa tài khoản vĩnh viễn.

Các con số 5/60/60 là **baseline đề xuất**, không phải mức bảo mật được chứng nhận và chưa được coi là policy tích hợp cuối cùng. Không tự đưa các giá trị này thành cấu hình production trước khi TV5 xác nhận.

### 5.4. Admission, cập nhật và tính nguyên tử

TV5 V3 đưa ra các tên hàm dự kiến sau; đây là giao diện thảo luận, không phải chữ ký implementation đã được duyệt:

```python
begin_attempt(db, scope, scope_key, now) -> decision
finish_attempt(db, reservation, success, now) -> None
get_retry_after(db, scope, scope_key, now)
```

Design Bài 03 của TV2 sau đó đưa ra target service interface khác (DEC-AUTH-75/76):

```python
acquire_admission(db, *, keys: tuple[RateLimitKey, ...]) -> RateLimitDecision
record_failure(db, *, scope: RateLimitScope,
               keys: tuple[RateLimitKey, ...], now: datetime) -> None
record_success(db, *, scope: RateLimitScope,
               keys: tuple[RateLimitKey, ...], now: datetime) -> None
```

Hai nhóm tên hàm trên là hai phiên bản đề xuất từ hai tài liệu khác nhau; không tự coi chúng là tương đương hoặc cùng tồn tại trong implementation. TV5/TV6/TV2 phải thống nhất interface cuối, reservation lifecycle, tập key, transaction ownership và hành vi lỗi trước tích hợp. Cả hai nguồn đều chưa chứng minh code đã tồn tại.

Nguyên tắc thiết kế:

- Kiểm tra admission trước khi thực hiện phép xác minh tốn chi phí.
- Cập nhật counter phải nguyên tử để nhiều request đồng thời không vượt ngưỡng.
- State cần lưu bền vững trong Database; không dựa vào biến trong một process.
- TV5 sở hữu logic Rate Limiter; TV6 sở hữu model/Database support; TV2 và TV4 gọi service theo transaction contract.
- Với reservation model trong TV5 E2, phải xử lý cả trường hợp row chưa tồn tại và giữ transaction/lock tới khi hoàn tất `finish_attempt`. Với target interface TV2, transaction owner và thời điểm ghi failure/success phải theo Application Service; hai cách phải được reconcile trước tích hợp.
- Theo thiết kế Authentication, thứ tự khóa chung bắt đầu từ các Rate Limit key theo thứ tự cố định, sau đó mới đến User → Credential → Challenge → Session.
- Lỗi xác thực nghiệp vụ như Password/OTP sai hoặc Replay phải lưu counter/log theo contract trước khi trả lỗi. Lỗi hệ thống/Database không được giả làm OTP sai; xử lý rollback và lỗi dịch vụ theo contract.
- Không dùng no-op Rate Limiter trong luồng xác thực thật.

### 5.5. Trade-off và giới hạn

- Ngưỡng quá cao làm giảm hiệu quả chống guessing.
- Ngưỡng quá thấp có thể chặn nhầm người dùng hợp lệ.
- Chỉ giới hạn IP có thể bị ảnh hưởng bởi NAT hoặc mạng dùng chung.
- Chỉ giới hạn account có thể bị lợi dụng để gây từ chối dịch vụ cho một tài khoản.
- Không được tin IP do client tự khai báo hoặc header forwarding từ proxy chưa được tin cậy.
- Chính sách phải đánh giá đồng thời khả năng chống guessing, khả năng phục hồi và tỷ lệ từ chối nhầm.

## 6. Clock Drift và Validation Window

### 6.1. Nguyên lý

TOTP sử dụng time-step:

\[
T = \left\lfloor \frac{UnixTime - T_0}{X} \right\rfloor
\]

Với cấu hình ứng dụng, `T0 = 0` và `X = 30` giây. Server và điện thoại có thể không cùng thời điểm tuyệt đối. Nếu đồng hồ client lệch, mã do Authenticator tạo có thể thuộc time-step trước hoặc sau server.

Validation Window xác định các time-step lân cận được phép kiểm tra. Với server step hiện tại là `T`:

- Window 0: chỉ kiểm tra `T`.
- Window ±1: kiểm tra `T-1`, `T`, `T+1` (loại bỏ counter âm).
- Window ±2: kiểm tra tối đa năm step hợp lệ quanh `T`.

Ứng dụng SecureAuth hiện đặt Window ±1 theo BR-AUTH-094. Client không được tự gửi timestamp để quyết định OTP hợp lệ (BR-AUTH-095). Server dùng thời gian của mình; timestamp cố định chỉ được truyền vào hàm trong unit test/lab.

### 6.2. Trade-off của Window

| Window | Khả năng chịu lệch thời gian | Tập step được xét | Ảnh hưởng bảo mật |
|---|---|---:|---|
| 0 | Thấp hơn | Tối đa 1 | Ít mã/step được xét nhất |
| ±1 | Cân bằng theo cấu hình ứng dụng | Tối đa 3 | Tập mã được chấp nhận có thể lớn hơn Window 0 |
| ±2 | Rộng hơn | Tối đa 5 | Tăng khả năng chấp nhận mã lệch xa hơn, đồng thời mở rộng tập mã được xét |

Không tự mở rộng Window của ứng dụng khi OTP sai. Window 0/±1/±2 trong lab chỉ phục vụ so sánh, không có nghĩa production được phép tự thay đổi.

### 6.3. Ma trận Clock Drift theo tài liệu TV5

TV5 đề xuất dùng timestamp giả lập, không thay đổi đồng hồ hệ điều hành:

- Server timestamp: `300 + vị_trí_trong_chu_kỳ`.
- Vị trí trong chu kỳ: `0`, `10`, `29` giây.
- Clock offset: `-60`, `-30`, `-15`, `0`, `+15`, `+30`, `+60` giây.
- Window: `0`, `1`, `2`.

Tổng số tổ hợp dự kiến:

\[
3 \times 7 \times 3 = 63
\]

Mỗi trường hợp cần ghi:

| Trường | Ý nghĩa |
|---|---|
| `server_timestamp` | Unix timestamp giả lập phía server |
| `client_timestamp` | Timestamp giả lập phía Authenticator |
| `offset_seconds` | Chênh lệch client so với server |
| `server_step` | Step tính từ server timestamp |
| `client_step` | Step tính từ client timestamp |
| `window` | Cửa sổ xác minh đang thử |
| `match_status` | `MATCHED`, `NO_MATCH` hoặc `AMBIGUOUS` theo DEC-AUTH-73 |
| `matched_step` | Step thực sự khớp khi `MATCHED`; nếu không thì `None` |
| `accepted` | Kết quả xác minh trong điều kiện test sau các kiểm tra tương ứng |

Nên kiểm tra các biên 29/30, 59/60 và thời điểm ngay trước/sau mốc chuyển step. Vì OTP có thể trùng ngẫu nhiên giữa các step, không chỉ suy luận kết quả từ `client_step`; cần gọi logic xác minh và ghi cả `match_status` lẫn `matched_step` thực tế.

### 6.4. Điều kiện an toàn khi thử nghiệm

- Dùng Secret Key test riêng và timestamp cố định.
- Không chỉnh đồng hồ Windows hoặc đồng hồ thật của điện thoại để tạo drift.
- Không thay cấu hình Window của ứng dụng chính trong quá trình đo.
- Không đưa timestamp từ client vào API xác minh thật.
- Ghi rõ Window và offset trong mỗi dòng kết quả để tránh so sánh sai điều kiện.

## 7. Replay Protection

### 7.1. Vì sao TOTP cần chống Replay ở Server?

TOTP tạo cùng một OTP trong cùng time-step với cùng Secret Key và cấu hình. Nếu server chỉ kiểm tra “mã có đúng không” mà không ghi nhận step đã sử dụng, cùng mã có thể được gửi lại trong khoảng thời gian nó còn được chấp nhận.

Vì vậy, Replay Protection là trạng thái nghiệp vụ ở server/database, không phải chức năng mà HOTP/TOTP Core tự lưu.

### 7.2. Quy tắc `last_used_time_step`

Theo DEC-AUTH-28/29 và BR-AUTH-100–108:

1. TV1 tính kết quả và trả `MATCHED`, `NO_MATCH` hoặc `AMBIGUOUS` cùng matched step khi phù hợp.
2. TV4 từ chối `NO_MATCH` và `AMBIGUOUS`.
3. Nếu đã có `last_used_time_step`, chỉ chấp nhận khi `matched_step > last_used_time_step`.
4. Step `0` là hợp lệ; không dùng truthiness để kiểm tra step. Phải phân biệt `None` với `0`.
5. Enrollment và Login dùng chung trạng thái Replay theo credential; OTP đã dùng để Enable không được tái sử dụng cho Login.
6. Không nhầm Replay state với Rate Limit scope: Replay state được dùng chung theo credential giữa Enrollment/Login, còn Rate Limit có ba scope độc lập PASSWORD, OTP, ENROLLMENT theo DEC-AUTH-47/75.
7. Cập nhật step phải nguyên tử, có khóa dòng hoặc cơ chế cập nhật có điều kiện phù hợp.
8. Khi hai request đồng thời dùng cùng credential/step, tối đa một request được thành công.

### 7.3. Phân chia transaction

- **TV1:** không lưu Database, không quản lý Replay.
- **TV4:** xác minh Secret, gọi Core, kiểm tra matched step và Replay.
- **TV2:** quản lý Challenge, Session và luồng Authentication.
- **TV6:** cung cấp Database constraint/transaction và kiểm thử tích hợp.
- **TV5:** xây dựng kịch bản kiểm tra Replay và ghi nhận sự kiện bảo mật.

Khi Login OTP thành công, cập nhật step, consume Challenge, tạo Session và ghi log bắt buộc phải nhất quán trong transaction theo thiết kế TV2. Nếu Challenge hết hạn trong lúc Verify, không được commit success mutations (step/session/consume); cách xử lý cụ thể đang thuộc điều kiện phối hợp DR-08 giữa TV2/TV4/TV6. Tài liệu này không tự chọn savepoint hoặc thay đổi transaction boundary.

### 7.4. Kịch bản kiểm tra Replay

- OTP hợp lệ lần đầu: kỳ vọng có thể thành công nếu các điều kiện Challenge/credential khác đều hợp lệ.
- Cùng OTP/step gửi lại tuần tự: kỳ vọng bị từ chối.
- Hai request đồng thời cùng OTP/step: kỳ vọng tối đa một thành công.
- OTP dùng để Enable rồi dùng lại trong Login: kỳ vọng bị từ chối nếu vẫn là cùng step.
- Challenge hết hạn hoặc đã consume: kỳ vọng không cấp Session.

Đây là expected behavior, chưa phải kết quả đã chạy.

## 8. Challenge, 2FA Bypass và Session Misuse

### 8.1. Challenge không phải Session

Theo Authentication Requirements của TV2:

- Khi Password đúng và TOTP đang ENABLED, server tạo Challenge; chưa cấp Session đầy đủ.
- Challenge được sinh từ 32 byte ngẫu nhiên an toàn mật mã; DB lưu SHA-256 digest, không lưu token gốc.
- Challenge có purpose `LOGIN_OTP`, TTL tuyệt đối 120 giây, chỉ sử dụng thành công một lần.
- Mỗi User tối đa một Challenge hiện hành; tạo Challenge mới thu hồi Challenge cũ theo transaction.
- OTP sai không consume và không gia hạn Challenge.
- Tạo Challenge mới không reset bộ đếm OTP.
- OTP Pending không phải Role và không được truy cập Protected API.

TV2 sở hữu Challenge/Session. TV4 cung cấp kết quả xác minh TOTP và Replay; TV5 cung cấp Rate Limiting; TV6 hỗ trợ Database và transaction.

### 8.2. Các kiểm tra cần có để tránh bypass

- Không cấp Session đầy đủ ngay sau Password nếu credential đang ENABLED.
- Các thao tác bật/tắt 2FA phải tuân thủ yêu cầu xác thực lại; Requirements TV2 nêu Setup cần Password trước khi trả QR, Enable cần Password + Enrollment OTP và Disable cần Password + OTP mới hợp lệ (BR-AUTH-164/165).
- Không chấp nhận Challenge sai purpose, hết hạn, đã consume, đã revoke hoặc không thuộc User phù hợp.
- Không tin User ID do Client gửi để định danh Challenge.
- Kiểm tra lại trạng thái Challenge và Credential dưới transaction/khóa theo thiết kế Authentication.
- Lỗi giải mã Secret hoặc lỗi hệ thống không được giả làm OTP sai; phải fail closed.
- Frontend chỉ giữ Challenge token trong bộ nhớ theo thiết kế; không lưu vào Web Storage.

### 8.3. Session

Session Token độc lập với Challenge Token. Theo thiết kế TV2, token được sinh từ 32 byte ngẫu nhiên an toàn mật mã, DB chỉ lưu SHA-256 digest và token chỉ được truyền qua Cookie; không đưa token vào URL, JSON response hoặc log. Server phải kiểm tra Session và Authorization cho Protected Request. Logout thu hồi Session phía server; chỉ đổi giao diện ở Frontend không phải logout bảo mật.

## 9. Secret, QR và Security Logging

### 9.1. Secret Key và QR

Theo tài liệu bàn giao TV4:

- Mỗi enrollment mới sinh Secret Key độc lập bằng bộ sinh ngẫu nhiên an toàn; tài liệu TV4 đề xuất `secrets.token_bytes(20)`.
- Base32 là encoding để tương thích Authenticator, **không phải encryption**.
- Backend cần khôi phục Secret để tính OTP nên không thể thay bằng password hashing một chiều.
- TV4 đề xuất Fernet authenticated encryption và khóa cấu hình riêng ngoài Database/repository; đây là phương án đề xuất trong bàn giao, cần owner xác nhận trước khi coi là implementation contract cuối.
- Lỗi giải mã phải fail closed; không ghi Secret vào log.
- QR và `otpauth://` URI chỉ dùng trong luồng enrollment; response cần `Cache-Control: no-store`; không lưu QR thật trong thư mục public hoặc GitHub.

### 9.2. Security Logging

Log cần hỗ trợ truy vết sự kiện nhưng không trở thành nơi rò rỉ dữ liệu xác thực.

| Event được TV5 đề xuất | Ý nghĩa |
|---|---|
| `LOGIN_SUCCESS` / `LOGIN_FAILED` | Kết quả xác thực Login theo đúng thời điểm hoàn tất |
| `OTP_REQUIRED` / `OTP_SUCCESS` / `OTP_FAILED` | Trạng thái bước OTP |
| `OTP_REPLAY_REJECTED` | Từ chối OTP đã sử dụng |
| `RATE_LIMIT_TRIGGERED` | Rate Limit được kích hoạt |
| `CHALLENGE_EXPIRED` | Challenge hết hạn |
| `2FA_ENABLED` / `2FA_DISABLED` | Thay đổi trạng thái 2FA |
| `UNAUTHORIZED_ACCESS` | Yêu cầu truy cập bị từ chối |

Dữ liệu log mẫu có thể gồm `event_type`, `user_id` thử nghiệm, timestamp UTC, outcome và reason. Nếu thu thập IP, cần giới hạn mục đích, hiển thị và thời gian lưu theo nhu cầu.

**Đối chiếu với thiết kế TV2:** DEC-AUTH-76 và Design Bài 03 nêu danh mục event target gồm `REGISTER_SUCCESS`, `LOGIN_PASSWORD_FAILED`, `CHALLENGE_CREATED`, `CHALLENGE_REJECTED`, `OTP_VERIFICATION_FAILED`, `OTP_REPLAY_REJECTED`, `LOGIN_SUCCESS`, `LOGOUT_SUCCESS`, `RATE_LIMIT_BLOCKED`, `TOTP_ENABLED` và `TOTP_DISABLED`. Danh sách ở bảng trên là đề xuất trong tài liệu TV5 V3 và có một số tên khác (ví dụ `RATE_LIMIT_TRIGGERED`, `OTP_FAILED`, `2FA_ENABLED`). TV5/TV2 cần lập mapping và chốt enum dùng chung; không tự đổi tên event hoặc coi một trong hai danh sách đã được triển khai.

**Không ghi:** Password, Password Hash, OTP gốc, Secret Key, QR/otpauth URI, raw Challenge Token, Session Token, encryption key hoặc toàn bộ request body. Không phản chiếu dữ liệu bí mật trong Response/Validation Error.

API history/statistics nếu được triển khai phải suy ra User từ Session hiện tại và chỉ trả dữ liệu thuộc tài khoản đó; không nhận `user_id` tùy ý để truy vấn lịch sử của người khác.

## 10. Thiết kế Security Lab an toàn

### 10.1. Môi trường cô lập

Lab phải đáp ứng tất cả điều kiện sau:

1. Chạy local trong môi trường thử nghiệm riêng.
2. Chỉ dùng tài khoản, Secret Key và dữ liệu tổng hợp.
3. Sử dụng Database test riêng (`secureauth_test` theo cấu hình nhóm); không dùng Database dev/production để reset hoặc thử tải.
4. Không nhận URL mục tiêu tùy ý và không gửi yêu cầu đến website/tài khoản ngoài lab.
5. Không tạo API bật/tắt bảo vệ của ứng dụng chính.
6. Mô hình “trước phòng thủ” và “sau phòng thủ” nằm trong harness/fixture độc lập; cấu hình bảo vệ của ứng dụng chính luôn bật.
7. Kiểm tra đúng Database đích trước mọi thao tác reset.
8. Không đưa secret, QR, OTP, password, token hoặc dump DB nhạy cảm vào evidence/GitHub.

### 10.2. Thiết kế đối chứng

Đối với mô phỏng OTP guessing:

- Dùng cùng tập yêu cầu OTP sai tổng hợp cho hai mô hình.
- Giữ cùng số lượng request, dữ liệu, điều kiện và thời điểm giả lập.
- Mô hình A: harness không áp dụng limiter để làm đối chứng.
- Mô hình B: harness áp dụng chính sách Rate Limiting đang được thử.
- Reset state test giữa các lần chạy.
- TV5 đề xuất tối thiểu ba lần chạy độc lập.
- Chỉ đo request được kiểm tra, request bị chặn, request được chấp nhận và latency.
- Không xây dựng công cụ dò mã nhắm đến website hoặc tài khoản ngoài lab.

Ví dụ `100` request tổng hợp, `5` request được kiểm tra và `95` request bị chặn là **bảng minh họa trong tài liệu TV5**, không phải kết quả đo. Không được đưa các con số này vào báo cáo thực nghiệm như actual.

### 10.3. Clock Drift Lab

Sử dụng timestamp cố định truyền vào hàm TV1. Không thay đổi đồng hồ hệ điều hành. Ma trận 63 tổ hợp tại Mục 6.3 là kế hoạch thử nghiệm, không phải dữ liệu đã đo.

### 10.4. Replay Lab

Dùng credential test và Database test riêng. Kiểm tra tuần tự, đồng thời, Challenge hết hạn/đã dùng và tình huống OTP Enable được gửi lại. Test concurrency cần PostgreSQL với các transaction/session độc lập; không dùng một SQLAlchemy Session chung cho nhiều thread và không coi SQLite là bằng chứng thay thế cho row lock PostgreSQL.

### 10.5. Kết quả và API đọc dữ liệu

Mỗi kết quả phải phân biệt:

- `source = simulation`: dữ liệu sinh từ mô hình/harness, không phải số đo production.
- `source = measured`: kết quả đo thực tế; phải có `run_id`, commit SHA, `measured_at` UTC, cấu hình và dữ liệu thực.

Các trường dữ liệu TV5 đề xuất gồm:

`scenario`, `source`, `run_id`, `commit`, `config`, `total`, `checked`, `blocked`, `accepted`, `latency_ms`, `p95_ms`, `measured_at`.

CSV có thể lưu một dòng cho mỗi run/kịch bản. Không chứa Secret, QR, raw token, OTP hoặc Password. Endpoint lab chỉ đọc kết quả đã lưu; không nhận URL mục tiêu và không thực thi kịch bản đo theo request từ Client. Nếu chưa có kết quả, API đọc kết quả lab trả `404 LAB_RESULT_NOT_FOUND` và Frontend hiển thị “Chưa có dữ liệu”; không tự tạo dữ liệu thay thế.

## 11. Chỉ số cần báo cáo

| Chỉ số | Ý nghĩa | Ghi chú |
|---|---|---|
| `total_requests` | Tổng request synthetic trong một run | Ghi rõ số lượng đầu vào |
| `checked_requests` | Request được phép đi đến bước xác minh | Không đồng nghĩa xác minh thành công |
| `blocked_requests` | Request bị Rate Limiter chặn | Ghi rõ scope và policy |
| `accepted_requests` | Request được chấp nhận theo điều kiện kịch bản | Không diễn giải thành tỷ lệ xâm nhập thành công ngoài lab |
| `blocked_rate` | Tỷ lệ request bị chặn trên tổng request | Ghi rõ công thức và mẫu số |
| `average_latency_ms` | Latency trung bình | Ghi phương pháp đo |
| `p95_latency_ms` | Phân vị 95 của latency | Ghi phương pháp tính và số mẫu |
| `recovery_time` | Thời gian tới khi có thể thử lại theo policy | Đối chiếu `Retry-After` và thời điểm thực tế |
| `valid_request_rejection_rate` | Tỷ lệ yêu cầu hợp lệ bị từ chối nhầm | Cần bộ dữ liệu hợp lệ tổng hợp riêng |

Mỗi báo cáo cần ghi mục tiêu, giả thuyết, môi trường, commit, cấu hình, số lần lặp, bảng kết quả thật, biểu đồ (nếu có), nhận xét và giới hạn. Không diễn giải tỷ lệ request bị chặn là tỷ lệ giảm toàn bộ rủi ro bảo mật.

## 12. Danh sách kiểm thử kỳ vọng của TV5

Các trường hợp dưới đây là **Expected**, không phải Actual. Giữ nguyên ID trong tài liệu nguồn; không tự đánh dấu PASS.

| ID nguồn | Kịch bản | Kết quả kỳ vọng | Trạng thái |
|---|---|---|---|
| TC5-01 | OTP sai nhiều lần | Đạt ngưỡng tạm chặn đã duyệt | Chưa có evidence |
| TC5-02 | Trong/sau thời gian chặn | 429 và Retry-After đúng; hết chặn được thử lại theo policy | Chưa có evidence |
| TC5-03 | Yêu cầu đồng thời | Không vượt ngưỡng | Chưa có evidence |
| TC5-04 | Challenge mới / IP khác | Không reset giới hạn account trái policy | Chưa có evidence |
| TC5-05 | Backend restart | Rate-limit state bền vững | Chưa có evidence |
| TC5-06 | Drift 0, ±15, ±30, ±60 | Kết quả khớp step/window kỳ vọng | Chưa có evidence |
| TC5-07 | Ranh giới chu kỳ | Step chính xác tại các mốc thời gian | Chưa có evidence |
| TC5-08 | Replay tuần tự/đồng thời | Tối đa một thành công cho cùng credential/step | Chưa có evidence |
| TC5-09 | Challenge hết hạn/đã dùng | Từ chối | Chưa có evidence |
| TC5-10 | Pending gọi Protected API | Từ chối | Chưa có evidence |
| TC5-11 | Đọc log User khác | Từ chối | Chưa có evidence |
| TC5-12 | Log không lộ dữ liệu | Không chứa OTP/Secret/Password/Token | Chưa có evidence |
| TC5-13 | Lab không ảnh hưởng ứng dụng chính | Không thay cấu hình bảo mật thật | Chưa có evidence |
| TC5-14 | CSV/JSON | Đúng schema, số liệu có nguồn | Chưa có evidence |
| TC5-15 | Lặp thực nghiệm | Có điều kiện, commit và kết quả thật | Chưa có evidence |

Tài liệu TV5 còn có một danh sách chi tiết khác mang ID `T5-01` đến `T5-24`. Không gộp, đổi tên hoặc đánh lại ID trong tài liệu này; cần đối chiếu với Excel `Test_Cases` ở giai đoạn Testing Guide để thống nhất cách quản lý test.

## 13. Điểm còn mở và điều kiện chốt tài liệu

| ID | Vấn đề | Owner cần xác nhận | Điều kiện đóng |
|---|---|---|---|
| OPEN-SEC-01 | Ngưỡng thất bại, cửa sổ, thời gian chặn, reset và semantics lần sai thứ 5 | TV5 + TV2 | TV5 xác nhận policy cuối, cập nhật contract và test case; 5/60/60 vẫn là baseline đề xuất |
| OPEN-SEC-02 | Đồng bộ TV5 E2 cũ với ba scope PASSWORD/OTP/ENROLLMENT đã chốt ở DEC-AUTH-47/75 | TV5 + TV2 + TV4 + TV6 | Không còn là lựa chọn thiết kế mở: cập nhật E2/contract, TV4 xác nhận operation-to-scope (nhất là Disable), TV6 xác nhận DB-REV-03 và test |
| OPEN-SEC-03 | Canonical client IP, trusted proxy, chính sách key IP và reset key IP dùng chung | TV5 + TV6 + TV2 | Chốt nguồn IP đáng tin, test proxy spoofing và không reset key IP dùng chung khi một user thành công |
| OPEN-SEC-04 | Key HMAC cho `identifier:<keyed_digest>` và chuẩn hóa Username/Email | TV5 + TV2 | Chốt cách tạo/giữ key, chuẩn hóa identifier và xử lý user không tồn tại |
| OPEN-SEC-05 | Áp dụng IP limit cho Challenge không hợp lệ theo BR-AUTH-076 | TV5 + TV2 + TV6 | Requirement đã có; chốt canonical IP/key, admission path và test |
| OPEN-SEC-06 | Reconcile TV5 `begin_attempt/finish_attempt` với TV2 `acquire_admission/record_failure/record_success`; Retry-After và transaction boundary | TV5 + TV6 + TV2/TV4 | Có interface cuối, reservation/lock lifecycle, ownership, atomicity và test concurrency |
| OPEN-SEC-07 | Mapping event/reason code giữa TV5 V3 và DEC-AUTH-76; dữ liệu log được phép | TV5 + TV2 + TV6 | Có taxonomy/mapping chung, không ghi trùng event và được phản ánh trong data dictionary |
| OPEN-SEC-08 | Encryption choice, key management và rotation | TV4 + TV6 | Chốt phương án; không coi Fernet là contract cuối chỉ từ đề xuất |
| OPEN-SEC-09 | Xử lý Challenge hết hạn trong lúc Verify | TV2 + TV4 + TV6 | Đóng DR-08 bằng thiết kế và test transaction |
| OPEN-SEC-10 | Kết quả đo, biểu đồ và evidence | TV5 | Chỉ cập nhật sau khi có run thực tế và commit tương ứng |

### 13.1. Những nội dung đã có căn cứ trong Requirements/Design TV2

- OTP 6 chữ số ASCII, SHA1, period 30 giây, T0=0, Window ±1 và dùng giờ Server: BR-AUTH-087–096.
- Từ chối OTP khớp nhiều time-step; phân biệt `None` với step `0`: BR-AUTH-100–101.
- Matched step phải lớn hơn step đã dùng; Replay dùng chung Enrollment/Login: BR-AUTH-103–107.
- Cập nhật step, consume Challenge, tạo Session và log bắt buộc theo transaction: BR-AUTH-108–112.
- PASSWORD, OTP và ENROLLMENT là ba scope độc lập: DEC-AUTH-47; admission/key design theo DEC-AUTH-75.
- Challenge mới không reset OTP counter: BR-AUTH-073 và BR-AUTH-170; Challenge không hợp lệ vẫn chịu IP limit phù hợp: BR-AUTH-076.
- Enrollment có scope độc lập: BR-AUTH-171. Đây là Rate Limit scope; không làm thay đổi quy tắc Replay state dùng chung Enrollment/Login theo DEC-AUTH-29 và BR-AUTH-105.
- Đang bị chặn trả 429 + Retry-After; không xác định được Rate Limit an toàn thì Fail Closed: BR-AUTH-172–173.
- DEC-AUTH-76 tách Login Attempts và Security Events, dùng Request ID chung, mã an toàn và không tự commit; event taxonomy cụ thể cần TV5/TV2 đồng bộ.
- Không ghi thông tin xác thực bí mật: BR-AUTH-176.

Các yêu cầu này đã được chốt phía TV2 nhưng không đồng nghĩa tất cả module đã tích hợp hoặc test đã đạt.

## 14. Câu hỏi ôn tập vấn đáp

| Câu hỏi | Hướng trả lời |
|---|---|
| Vì sao OTP sáu chữ số không đủ để chống brute-force một mình? | Chỉ có một triệu khả năng; nếu server cho thử không giới hạn, kẻ gửi yêu cầu có nhiều cơ hội đoán. |
| Window ±1 ảnh hưởng xác suất đoán thế nào? | Server có thể xét tối đa ba step; nếu ba mã phân biệt, tập mã được chấp nhận lớn hơn Window 0. |
| Rate Limiting nên chạy ở đâu? | Phía Server, trước bước xác minh; state phải bền vững và cập nhật nguyên tử. |
| Vì sao không chỉ giới hạn IP? | IP có thể dùng chung qua NAT/proxy và không đại diện ổn định cho một tài khoản; cần scope account và IP theo policy. |
| Tại sao tạo Challenge mới không được reset OTP counter? | Nếu reset, người gửi có thể liên tục tạo Challenge để né giới hạn thử OTP. |
| Vì sao TOTP vẫn có Replay? | OTP giữ nguyên trong một time-step; Core chỉ tính/match mã, không lưu mã đã dùng. |
| Ai chịu trách nhiệm Replay? | TV4 xử lý matched step và last-used state; TV6 hỗ trợ transaction; TV2 quản lý Challenge/Session; TV5 kiểm thử. |
| Vì sao phải kiểm tra `matched_step > last_used_time_step`? | Để chỉ nhận step mới hơn step đã dùng; tránh chấp nhận lại OTP cũ trong cùng step hoặc step lùi. |
| Vì sao cần kiểm thử đồng thời bằng PostgreSQL? | Phải kiểm tra row lock/transaction thật; test một process hoặc một Session không chứng minh được tính nguyên tử giữa các transaction. |
| Vì sao không ghi OTP/Secret vào log? | Log có thể được nhiều người/quy trình truy cập; ghi bí mật tạo thêm đường rò rỉ thông tin xác thực. |
| Vì sao không chỉnh giờ Windows để thử Clock Drift? | Dùng timestamp giả lập giúp tái lập điều kiện mà không làm ảnh hưởng đồng hồ và dịch vụ trên máy thật. |
| Số liệu 100 request, 5 checked, 95 blocked có phải kết quả không? | Không. Đây là bảng minh họa trong tài liệu TV5; chỉ kết quả có run, commit, cấu hình và thời điểm đo mới được báo cáo là measured. |

## 15. Nguồn và truy vết

### 15.1. Nguồn nội bộ

1. `secureauth_final/TV5_Dang_Nhat_Thanh_SecureAuth_Ban_giao_v3.docx`: mục 1–4, 7–11, phần E1–E4, bảng Threat/Rate Limit/Clock Drift/Replay/Logging và các test TC5/T5.
2. `secureauth_final/TV1_Tran_Quoc_Truong_SecureAuth_Ban_giao_v3.docx`: HOTP/TOTP Core, matched step, Window, định dạng OTP và ranh giới trách nhiệm TV1.
3. `secureauth_final/TV4_Thanh_Viet_SecureAuth_Ban_giao_v3.docx`: Secret, encryption proposal, QR, lifecycle và Replay Protection.
4. `TV2_Bai_02_Authentication_Requirements.docx`: BR-AUTH-028–035, 054–085, 087–112, 164–178 và AC-AUTH-09/10/15/17/18.
5. `TV2_Bai_03_Authentication_Design.docx`: thiết kế API/Sequence, transaction và các quyết định đến DEC-AUTH-100.
6. `authentication_sequence.md`: SD-AUTH-03 – Verify Login OTP và bất biến liên quan.
7. `authentication_design_review.md`: DR-05, DR-06, DR-08 và các điều kiện tích hợp.
8. `secureauth_final/TV6_Truc_SecureAuth_Ban_giao_v3.docx`: Database, transaction, test PostgreSQL và lab data.
9. `HANDOFF_SecureAuth_Tai_lieu_chung.md`: trạng thái tích hợp, owner và các điểm còn mở.

### 15.2. Chuẩn và hướng dẫn tham khảo được tài liệu nguồn dẫn

- [RFC 4226 – HOTP: An HMAC-Based One-Time Password Algorithm](https://www.rfc-editor.org/rfc/rfc4226)
- [RFC 6238 – TOTP: Time-Based One-Time Password Algorithm](https://www.rfc-editor.org/rfc/rfc6238)
- [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
- [OWASP CSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- [SQLAlchemy 2.0 Session Basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)

**Ghi chú nguồn:** Các ngưỡng Rate Limiting, ma trận lab và event proposal được trích từ bàn giao TV5; interface và một số quyết định tích hợp được đối chiếu thêm với Design TV2 đến DEC-AUTH-100. Quyết định TV2 là baseline thiết kế đã chốt phía TV2, không đồng nghĩa TV5/TV4/TV6 đã xác nhận hoặc code đã tích hợp. Không có kết quả đo mới trong lần cập nhật này; các điểm cần owner xác nhận được liệt kê tại Mục 13.

---

## 16. Review Checklist

- [ ] TV5 xác nhận Threat Model, scope và nội dung Security Lab.
- [ ] TV2 xác nhận các BR/AC Authentication được trích dẫn đúng và không thay đổi nghiệp vụ.
- [ ] TV4 xác nhận ranh giới Secret, Verify, Replay và enrollment.
- [ ] TV6 xác nhận các yêu cầu transaction/Database và test concurrency phù hợp PostgreSQL.
- [ ] OPEN-SEC-01 đến OPEN-SEC-10 có owner, trạng thái và quyết định/contract/evidence tương ứng.
- [ ] TV5 E2 đã được đối chiếu/cập nhật theo DEC-AUTH-47/75; không còn mô tả Enrollment dùng chung OTP Rate Limit scope.
- [ ] TV5/TV2 thống nhất operation-to-scope, interface Rate Limiter và event taxonomy; TV4/TV6 xác nhận phần phụ thuộc.
- [ ] Clock Drift lab ghi `match_status` để phân biệt NO_MATCH với AMBIGUOUS theo DEC-AUTH-73.
- [ ] Không có số liệu mô phỏng bị trình bày thành actual.
- [ ] Không có Secret, OTP, Password, QR, token hoặc dữ liệu nhạy cảm trong tài liệu/evidence.
- [ ] Sau review, cập nhật version/status và đồng bộ `technical_decisions.md` qua quy trình nhóm; không tự sửa `PROJECT_STRUCTURE.md` trước khi thay đổi được duyệt.

**Kết luận trạng thái:** D02 hiện là bản Draft phục vụ review. Chưa có kết quả thực nghiệm được ghi nhận trong tài liệu này và chưa xác nhận triển khai Rate Limiter, Replay Protection hoặc Security Logging trên repository.
