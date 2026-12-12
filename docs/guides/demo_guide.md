# Demo Guide & Presentation Runbook

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D27 |
| Owner | Cả nhóm; TV6 điều phối tích hợp |
| Reviewer | TV1–TV5 |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **Cập nhật phục vụ rehearsal QA trên localhost; thao tác quét QR trên điện thoại thực tế là thủ công** |

## 1. Mục tiêu demo

Chứng minh các yêu cầu ĐT16 theo PDF đề tài:
1. Tự cài TOTP theo RFC 6238 từ HMAC và đối chiếu RFC test vectors.
2. Website đăng ký/đăng nhập và enrollment QR với Authenticator trên điện thoại.
3. Phân tích/demo trong lab cô lập: OTP guessing, Rate Limiting, Clock Drift; giải thích Replay và giới hạn TOTP.

Câu hỏi trọng tâm: **Mã OTP sáu số chống được những tấn công nào và không chống được những tấn công nào?**

## 2. Yêu cầu nộp bài và rubric ĐT16

Theo hướng dẫn chung trong PDF đề tài:
- Báo cáo viết **10–20 trang**, không tính phụ lục; gồm đủ 9 mục: bìa, giới thiệu, cơ sở lý thuyết/threat model, thiết kế, cài đặt/cấu hình, kiểm thử/tấn công và kết quả, đánh giá, phân công/đóng góp, tài liệu tham khảo.
- Bảng kiểm thử có **ít nhất 10 trường hợp**, gồm vector/chuẩn, biên/lỗi và ít nhất một kịch bản tấn công với kết quả trước/sau phòng thủ.
- Video demo tối đa **5 phút** hoặc đường dẫn trong README nếu file lớn; video chỉ là phương án khi môi trường lỗi, không thay demo trực tiếp khi hệ thống chạy được.
- Thuyết trình **10 phút + 5 phút vấn đáp**. Mọi thành viên đều tham gia trình bày.
- Khi vấn đáp, giảng viên có thể yêu cầu giải thích/sửa nhanh phần code hoặc cấu hình thành viên tự viết, đổi tham số rồi chạy lại, hoặc tính tay một bước thuật toán.
- Báo cáo phải khai báo nguồn tham khảo và việc sử dụng AI; bảng phân công/đóng góp, nhật ký hoặc Git commit phải phản ánh công việc thật.

Các yêu cầu này là tiêu chí bài nộp, không phải bằng chứng nhóm đã đáp ứng. Phân công demo cần bảo đảm từng thành viên hiểu và giải thích được phần mình nhận.

## 3. Trước ngày demo

### 2.1 Environment preflight
- [ ] Xác định commit/tag demo và branch release.
- [ ] Clean clone/run đã thử trên máy demo; lưu log.
- [ ] Python/Node/PostgreSQL versions đối chiếu manifest/lockfile.
- [ ] DB dev/test tách biệt; migration đã review và chạy trên DB test.
- [ ] `.env` và encryption keys local, không xuất hiện trong screenshot/log.
- [ ] Frontend/Backend health endpoints phản hồi.
- [ ] Authenticator app cài trên điện thoại demo; đồng hồ tự đồng bộ.
- [ ] Tài khoản demo/test riêng, không chứa dữ liệu cá nhân.
- [ ] Network/ports 5173, 8000, 5432 sẵn sàng.
- [ ] Có fallback recording/screenshot đã che dữ liệu nhạy cảm nếu nhóm đã chuẩn bị.

### 2.2 An toàn
- Chỉ dùng tài khoản/Secret test của nhóm.
- Không chiếu QR/OTP/Secret/raw token hoặc `.env`.
- Không dùng Authenticator cá nhân đang sử dụng.
- Lab chạy trên synthetic data và Database test riêng.
- Không tắt phòng thủ app chính để minh họa trước/sau.
- Không chạy tấn công vào URL/website bên ngoài.

## 4. Walkthrough đề xuất

| Bước | Hành động | Người trình bày | Điều cần chứng minh |
|---|---|---|---|
| 1 | Giới thiệu Monorepo, Modular Monolith, Layered | TV6 | Ranh giới 6 module, PostgreSQL |
| 2 | HOTP/TOTP và RFC vectors | TV1 | HMAC, counter/time-step, Dynamic Truncation, 10 HOTP + 18 TOTP vectors |
| 3 | Register tài khoản demo | TV2/3 | Password hashing, Username, không auto-login |
| 4 | Login khi chưa bật 2FA | TV2/3 | PASSWORD Session và `/me` |
| 5 | Setup QR và scan Authenticator | TV4/3 | Secret/URI/QR; che QR trên màn hình công khai |
| 6 | Enable bằng OTP Enrollment | TV4 | PENDING → ENABLED, Replay step được consume |
| 7 | Logout rồi Login lại | TV2/3 | ENABLED → OTP_REQUIRED, không cấp Session sớm |
| 8 | Verify OTP | TV2/4/1 | Verify + Replay + Session sau commit |
| 9 | Current User và Logout | TV2/3 | `/me`, HttpOnly cookie, revoke current session |
| 10 | Security Lab | TV5 | Guessing/rate, drift, replay; source simulation/measured rõ |
| 11 | DB/QA | TV6 | Constraints, migrations, concurrency tests có evidence |

Thời lượng demo chính thức chưa có trong nguồn hiện tại; nhóm điều chỉnh thứ tự theo yêu cầu giảng viên.

## 5. Demo TOTP Core

- Nêu khác biệt SHA và HMAC.
- HOTP: counter 8-byte big-endian, Dynamic Truncation, modulo `10^digits`.
- TOTP: `T=floor((UnixTime-T0)/X)`, website profile SHA1/6/30/T0=0.
- So sánh profile website 6 digits với RFC vectors 8 digits.
- Trình bày step 0, leading zero, large timestamp và ambiguous match.
- Không dùng thư viện TOTP có sẵn thay implementation nhóm.

Chỉ báo số vector PASS khi có log thật, commit SHA và ngày chạy. Nếu chưa có log, trình bày expected vector RFC và nói rõ chưa chạy.

## 6. Demo QR / Authenticator

1. Mở Setup bằng user test đã xác thực.
2. QR hiển thị tạm thời; không chụp/phát QR thật lên slide/video.
3. Scan bằng Authenticator trên thiết bị demo.
4. Nhập OTP hiện tại; chờ Backend xác nhận Enabled.
5. Đăng xuất, Login lại và nhập OTP của time-step mới (OTP dùng khi Enable đã consume theo Replay policy).
6. Status endpoint không trả Secret hoặc QR cũ.

Nếu OTP mismatch: kiểm tra đồng hồ, SHA1/6/30, Base32 decode, account pending, server time và Replay state; không in Secret để debug.

## 7. Demo Security Lab

Chỉ demo kịch bản đã chạy và có evidence. Kịch bản đã triển khai trong `backend/tests/security_lab/` và `scripts/export_research_evidence.py`:
1. OTP guessing simulation (`20` lần thử: `20` kiểm tra/`0` chặn trước phòng thủ vs `5` kiểm tra/`15` chặn sau `RateLimiter`) đối chiếu với HTTP/PostgreSQL integration (`401` -> `429 Retry-After` -> cooldown recovery `200`, ngưỡng IP `30`, và 3 scope độc lập `PASSWORD`/`OTP`/`ENROLLMENT`).
2. Clock Drift (`SHA1`, `6` digits, `period=30s`, `T0=0`): 5 vị trí trong chu kỳ (`0, 1, 15, 28, 29s`) × 13 offsets (`-90..+90s` bước `15s`) × 3 windows (`0, 1, 2`) = **195 tổ hợp**; minh họa trực tiếp hiệu ứng lệch tại ranh giới `30s` và trade-off usability/security.
3. Replay Protection tách rõ 3 cấp độ: (1) simulation trong bộ nhớ, (2) PostgreSQL repository concurrency (`Barrier(4)`), (3) HTTP authentication integration (bao gồm chặn dùng lại OTP enrollment tại bước đăng nhập và rollback khi lỗi transaction/audit).

Không lấy ví dụ 100 requests/5 checked/95 blocked từ tài liệu TV5 làm số liệu thật. Nếu chưa có measured run, hiển thị “Chưa có dữ liệu” hoặc ghi rõ simulation.

## 8. Fallback và xử lý sự cố

| Sự cố | Hành động an toàn |
|---|---|
| PostgreSQL không kết nối | Dừng nghiệp vụ; dùng sơ đồ/recording đã chuẩn bị, không giả lập success |
| Backend 503 | Kiểm tra logs đã lọc; không lặp OTP vô hạn |
| Frontend proxy lỗi | Kiểm tra Vite proxy/host; không sửa API URL tùy tiện |
| QR không quét | Dừng; kiểm tra config/clock bằng tài khoản test; không hiển thị Secret |
| OTP sai | Không bỏ Replay/Rate Limit; chờ step mới và kiểm tra clock |
| Rate Limit block | Dùng retry_after; không reset DB state thủ công |
| Lab result 404 | Trình bày “chưa có dữ liệu”; không thay bằng số giả |
| Port conflict | Xác định process đúng; không kill PID không rõ |

## 9. Phân công thuyết trình gợi ý

| TV | Nội dung |
|---|---|
| TV1 | HMAC/HOTP/TOTP, RFC vectors, Core boundary |
| TV2 | Requirements, Register/Login/Challenge/Session/API |
| TV3 | Frontend flow, state, UX/accessibility, API mapping |
| TV4 | Secret protection, QR, enrollment, replay |
| TV5 | Threat model, Rate Limit, Clock Drift, lab results |
| TV6 | ERD/Data Dictionary, migrations, transaction/integration QA |

Đây là gợi ý theo ownership, không phải lịch đã được nhóm chốt.

## 10. Câu hỏi vấn đáp

- Vì sao TOTP phụ thuộc thời gian và cùng step tạo mã ổn định?
- Vì sao 6-digit OTP có 1 triệu khả năng nhưng vẫn cần Rate Limiting?
- Tăng Validation Window giúp usability và tăng rủi ro ra sao?
- Tại sao OTP cần Replay Protection phía server?
- Vì sao Enrollment OTP và Login OTP dùng chung Replay state nhưng Rate Limit scope độc lập?
- Vì sao Challenge không phải Session?
- Vì sao chỉ cấp Cookie sau DB commit?
- Tại sao SQLite không chứng minh PostgreSQL row locking?
- Fernet khác Base32 thế nào? Vì sao TOTP Secret không thể chỉ hash như Password?
- TOTP có chống phishing/real-time proxy không? Giới hạn nào cần nêu?

## 11. Sau demo

Lưu commit/tag, log test, screenshots đã lọc và video nếu có. Ghi lỗi/issue thật, owner, severity và bước tái lập. Không ghi “đã demo thành công” nếu chỉ chạy mock hoặc slide. Cập nhật Excel dựa trên evidence/PR.

## 12. Nguồn
- PDF `Danh mục 30 đề tài báo cáo cuối kỳ – An toàn Thông tin`, mục ĐT16.
- `README.md`, `PROJECT_STRUCTURE.md` V3.
- Word bàn giao TV1–TV6 V3 và Excel V2.
- D01, D02, D03, D09–D11, D25–D26, D28.
