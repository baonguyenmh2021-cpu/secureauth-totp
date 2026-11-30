# Security Lab Report – TOTP Guessing, Rate Limiting, Clock Drift & Replay

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D28 |
| Owner | TV5 – Đăng Nhật Thanh |
| Reviewer | TV1, TV2, TV4, TV6 |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **PLANNED / TEMPLATE – chưa có thực nghiệm, không có kết quả đo** |
| Phụ thuộc | D01, D02, D09–D11, D13–D14, D20, D26 |

> Đây là report template và protocol dựa trên bàn giao TV5. Không điền kết quả đo, biểu đồ hoặc kết luận thực nghiệm khi chưa chạy. Chỉ dùng lab do nhóm sở hữu, tài khoản/Secret giả và Database test riêng.

## 1. Mục tiêu và câu hỏi nghiên cứu

Câu hỏi chính ĐT16: **Mã OTP sáu số chống được những tấn công nào và không chống được những tấn công nào?**

Mục tiêu:
1. Mô tả rủi ro OTP guessing khi server cho phép quá nhiều lần thử.
2. Đánh giá Rate Limiting theo số request được xác minh/bị block trong cùng điều kiện synthetic.
3. Khảo sát Clock Drift và Validation Window ảnh hưởng khả năng chấp nhận OTP hợp lệ.
4. Kiểm tra Replay Protection tuần tự và đồng thời.
5. Phân tích giới hạn: TOTP không tự bảo vệ khỏi phishing/real-time relay, malware, Secret theft, session theft hoặc server compromise.

## 2. Phạm vi và điều kiện an toàn

- Environment: local lab do nhóm sở hữu; không chạy vào website/tài khoản bên ngoài.
- Identity: synthetic users; không dùng email/password/Secret thật.
- Database: `secureauth_test` hoặc test DB cô lập TV6 xác nhận; không dùng `secureauth_dev` cho destructive experiment.
- Network: không nhận URL/IP/host mục tiêu từ request; không tạo scanner/credential-stuffing tool.
- Defense: app chính luôn giữ Rate Limiting, Replay Protection, CSRF và Session checks bật.
- Baseline “before defense” chỉ mô phỏng trong harness riêng, không tắt defense app chính.
- Evidence không có raw OTP, Secret, QR URI, token, password hoặc DB dump nhạy cảm.

## 3. Threat Model tóm tắt

| Threat | Asset | Precondition | Impact | Mitigation / owner |
|---|---|---|---|---|
| OTP guessing | OTP endpoint | Có thể gửi nhiều lần thử | Xác suất đoán tăng theo số lần | Rate Limiting; TV5/TV2/TV6 |
| Replay | Credential/auth flow | OTP đã accept có thể gửi lại cùng step | Reuse OTP hợp lệ | `last_used_time_step` atomic; TV4/TV6 |
| Clock drift | Availability/OTP validation | Client/server clock lệch | False reject hoặc acceptance window rộng | Window giới hạn, đồng bộ giờ; TV1/TV5 |
| Secret leakage | TOTP credential | Secret/QR/log/backup lộ | Attacker sinh OTP | Encryption at rest, no-store/no-log; TV4/5/6 |
| 2FA bypass | Challenge/Session | Challenge bị coi như Session hoặc protected API bỏ qua 2FA | Unauthorized access | Challenge separation, Session evidence; TV2/TV5 |
| Session misuse | Session cookie/token | Cookie/token bị đánh cắp hoặc không revoke | Session hijack | HttpOnly/SameSite/Secure, DB check, revoke; TV2 |
| Information leakage | Logs/API | Raw input/secret/exception lộ | Recon/credential exposure | Safe event/reason codes; TV2/5/6 |

Đây là threat model định tính, không phải kết luận lỗ hổng đã tái hiện.

## 4. Environment record – điền sau khi chạy

| Field | Actual value |
|---|---|
| Run ID | `[điền]` |
| Scenario | `[rate-limit / clock-drift / replay]` |
| Commit SHA | `[điền]` |
| Branch/tag | `[điền]` |
| Run date/time UTC | `[điền]` |
| OS | `[điền]` |
| Python/package versions | `[điền]` |
| PostgreSQL version / DB target | `[điền; xác nhận test DB]` |
| TOTP profile | `[algorithm/digits/period/T0/window]` |
| Iterations | `[điền]` |
| Test fixture identity | `[synthetic identifier only]` |

## 5. Experiment A – OTP Guessing và Rate Limiting

### 5.1 Hypothesis
Cùng một tập synthetic requests trong harness, Rate Limiting server-side làm giảm số lần request được chuyển tới OTP verifier so với baseline harness không giới hạn. Không suy luận rằng toàn bộ rủi ro OTP đã bị loại bỏ.

### 5.2 Protocol
1. Dùng cùng synthetic fixture, tổng request sai, time source và lab config.
2. Chạy baseline trong harness cô lập (không thay đổi defense app chính).
3. Reset test state giữa các run bằng fixture an toàn.
4. Chạy defended harness với policy được TV5 xác nhận.
5. Lặp ít nhất 3 run độc lập theo đề xuất TV5; ghi commit/config/UTC time.
6. Không dùng số minh họa 100 requests/5 checked/95 blocked làm actual.

### 5.3 Policy fields

| Parameter | Value | Status |
|---|---|---|
| Scope | PASSWORD / OTP / ENROLLMENT | Scope split DEC-AUTH-47/75 |
| Failure threshold | `[TV5 confirm]` | 5 là proposal cũ, chưa final |
| Observation window | `[TV5 confirm]` | 60s proposal cũ |
| Block duration | `[TV5 confirm]` | 60s proposal cũ |
| IP policy | `[TV5/TV6 confirm]` | Trusted proxy/canonical IP pending |
| Reset policy | `[TV5 confirm]` | Không reset IP shared tùy tiện |

### 5.4 Results table – intentionally blank

| Run ID | Mode | Total | Checked | Blocked | Accepted | Mean latency ms | p95 ms | Recovery s | Commit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| | Baseline harness | | | | | | | | |
| | Defended harness | | | | | | | | |

Không điền số giả. Block rate = `blocked / total`, phải ghi denominator.

## 6. Experiment B – Clock Drift

### 6.1 Theory
`T = floor((UnixTime - T0) / X)`, website `X=30s`, `T0=0`. Window lớn hơn có thể chấp nhận drift nhiều hơn nhưng làm tăng số time-step được xét. Không chỉnh đồng hồ Windows; truyền timestamp giả lập vào Core.

### 6.2 Matrix từ TV5 V3
- Server time base: `300 + position_in_step`.
- Position: 0, 10, 29 giây.
- Client drift: −60, −30, −15, 0, +15, +30, +60 giây.
- Window: 0, 1, 2.
- Tổng tổ hợp dự kiến: 3 × 7 × 3 = 63.

Đây là số case dự kiến, không phải số case đã chạy. Mỗi case ghi `server_timestamp`, `client_timestamp`, `offset`, `server_step`, `client_step`, `window`, `matched_step`, `accepted`. OTP có thể trùng ngẫu nhiên giữa steps; nếu xảy ra phải ghi rõ, không suy luận sai.

### 6.3 Results table – intentionally blank

| Server position s | Drift s | Window | Server step | Client step | Matched step | Accepted | Run ID |
|---:|---:|---:|---:|---:|---:|---|---|
| | | | | | | | |

### 6.4 Analysis prompts
- Window 0/1/2 chấp nhận drift nào ở từng position?
- False rejection với user hợp lệ thay đổi thế nào?
- Số time-step có thể được chấp nhận tăng ra sao?
- Có OTP trùng giữa hai step không?
- Kết quả phụ thuộc clock source/test fixture không?

## 7. Experiment C – Replay Protection

### 7.1 Protocol
1. Dùng Credential synthetic ENABLED trong test DB.
2. Tạo OTP test ứng với một `matched_step`.
3. Gửi verify lần đầu.
4. Gửi lại cùng OTP/step tuần tự.
5. Gửi hai request đồng thời bằng hai PostgreSQL connections/DB Sessions độc lập.
6. Ghi accepted/rejected, Session count, `last_used_time_step`, transaction outcome; không log OTP/Secret.

### 7.2 Results table – intentionally blank

| Case ID | Mode | Attempts | Accepted | Rejected | Session count | DB state consistent? | Run ID |
|---|---|---:|---:|---:|---:|---|---|
| REPLAY-SEQ | Sequential | | | | | | |
| REPLAY-CONC | Concurrent | | | | | | |

Expected design property: cùng Credential/step tối đa một lần consume thành công. Actual phải xác minh bằng PostgreSQL test.

## 8. Metrics and definitions

| Metric | Definition | Notes |
|---|---|---|
| total | Tổng synthetic requests | Ghi phạm vi |
| checked | Requests thực sự qua verifier | Không đồng nghĩa accepted |
| blocked | Requests bị limiter từ chối trước verifier | Ghi HTTP/status |
| accepted | Requests được xác minh và xử lý thành công | Không phải tổng OTP đúng nếu transaction rollback |
| block_rate | blocked / total | Ghi denominator |
| mean_latency | Trung bình latency | ms, ghi số mẫu |
| p95_latency | 95th percentile | Ghi thuật toán percentile |
| recovery_time | Thời gian tới khi thử lại được | s |
| drift_acceptance | Accepted cases / valid cases | Trong ma trận xác định |

## 9. Results summary – chỉ điền sau measured runs

**Không có kết quả thực nghiệm nào được điền trong phiên tạo package này.** Sau khi chạy, ghi Run IDs, commit SHA, bảng raw đã lọc, summary, biểu đồ, ngoại lệ, lỗi môi trường, khác biệt simulation/measured và hạn chế tái lập.

## 10. Threat-to-mitigation discussion

- Rate Limiting giảm số lần thử trực tuyến; không bảo vệ khi Secret/Session bị đánh cắp.
- Replay Protection ngăn reuse step đã tiêu thụ trên server; không ngăn attacker sử dụng OTP trước nạn nhân trong real-time phishing/relay nếu không có phishing-resistant binding.
- Clock synchronization/window cân bằng usability và exposure; window rộng làm tăng tập giá trị được chấp nhận.
- Secret encryption bảo vệ dữ liệu lưu trữ ở mức phù hợp; compromise application/key vẫn có thể làm lộ Secret.
- TOTP là yếu tố sở hữu Secret trên Authenticator; không tự bảo vệ browser session/cookie sau Login.

## 11. Safety checklist
- [ ] Tất cả tài khoản/Secret là synthetic.
- [ ] DB target xác minh là test DB.
- [ ] Không có URL/IP mục tiêu ngoài lab.
- [ ] Defense app chính vẫn bật.
- [ ] Clock giả lập bằng parameter, không đổi OS time.
- [ ] Raw OTP/Secret/token/QR/password không ở logs/results.
- [ ] Mỗi measured run có run ID, commit, config, UTC timestamp.
- [ ] Không dùng số minh họa làm kết quả.

## 12. Sources
- `TV5_Dang_Nhat_Thanh_SecureAuth_Ban_giao_v3.docx`, Threat Model, Rate Limiting, Clock Drift, Replay, Metrics.
- `TV6_01_Nhan_xet_va_thiet_ke_Database_V2_Workflow.docx`, WF01–WF03.
- `TV2_Bai_03_Authentication_Design.docx`, DEC-AUTH-47/73–90/97–100.
- RFC 4226: https://www.rfc-editor.org/rfc/rfc4226
- RFC 6238: https://www.rfc-editor.org/rfc/rfc6238
- OWASP Authentication: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
- OWASP Logging: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
