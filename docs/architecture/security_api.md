# Security API, Rate Limiting & Logging Contract

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D10 |
| Owner | TV5 – Đăng Nhật Thanh |
| Reviewer | TV2, TV4, TV6; TV3 là consumer |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – source-aligned; policy/interface còn chờ TV5 xác nhận** |
| Phụ thuộc | D02–D07, D09, D11, D13–D14, D25, D28 |

> D10 phân biệt Security Defense dùng trong nghiệp vụ thật với Security Lab cô lập. Không có endpoint cho phép Client tắt bảo vệ, gửi URL mục tiêu tùy ý hoặc chạy công cụ dò mã trên hệ thống bên ngoài.

## 1. Phạm vi module TV5

Target tree theo PROJECT_STRUCTURE V3:

```text
backend/app/modules/security_lab/
├── router.py
├── service.py
├── schemas.py
├── repository.py
├── defenses/
│   ├── rate_limiter.py
│   └── security_logger.py
├── experiments/
│   ├── otp_guessing_simulation.py
│   ├── clock_drift_experiment.py
│   └── replay_experiment.py
└── analysis/
    ├── metrics.py
    └── result_exporter.py
```

- `defenses/`: phòng thủ tích hợp vào Auth/2FA thật.
- `experiments/`: harness với tài khoản, Secret và Database test synthetic.
- `analysis/`: metrics và export đã lọc.
- `router.py`: API đọc dữ liệu; không khởi chạy attack/experiment theo request.

Cây trên là kiến trúc mục tiêu, không chứng minh module đã được tạo.

## 2. Rate Limit scope và key

DEC-AUTH-47/75 và BR-AUTH-171 của TV2 yêu cầu ba scope độc lập: `PASSWORD`, `OTP`, `ENROLLMENT`. Bàn giao TV5 V3 có đoạn mô tả Login OTP/Enrollment/Disable dùng chung OTP scope; đó là baseline cũ cần TV5 cập nhật theo quyết định mới hơn.

| Scope | Operation target | Key theo DEC-AUTH-75 | Lưu ý |
|---|---|---|---|
| PASSWORD | Login Password và Password re-auth | `identifier:<keyed_digest>` + IP | Cùng normalization/digest cho Login và re-auth |
| OTP | Login OTP | `user:<user_id>` + IP | Không dùng Challenge token làm key chính |
| ENROLLMENT | Enable TOTP | `user:<user_id>` + IP | Scope riêng OTP; Replay state vẫn dùng chung Credential |
| Disable | Password + fresh OTP | Mapping operation-to-scope cần TV4/TV5 xác nhận | Không tự gộp vào OTP/ENROLLMENT |
| Invalid Challenge | Challenge không hợp lệ | IP limit phù hợp | Canonical IP/trusted proxy còn chờ TV5/TV6 |

**Phân biệt:** Rate Limit scope ENROLLMENT độc lập không tách Replay state. Enrollment và Login vẫn chia sẻ `last_used_time_step` theo cùng Credential để ngăn dùng lại OTP đã tiêu thụ.

Không tin `X-Forwarded-For` từ Client tùy ý. Chỉ dùng forwarded address khi proxy được cấu hình trusted. Chính sách key IP, NAT/shared network và reset IP state cần TV5/TV6 xác nhận.

## 3. Threshold và semantics – chưa phải policy cuối

Bàn giao TV5 V3 đề xuất 5 lần sai trong cửa sổ 60 giây, block 60 giây từ lần sai thứ 5. Đây là baseline cần TV5 xác nhận, không phải mức bảo mật được chứng nhận.

| Tham số | Giá trị baseline | Trạng thái |
|---|---:|---|
| Failed attempts | 5 | Đề xuất TV5 V3; chờ xác nhận |
| Observation window | 60s từ lần sai đầu | Đề xuất; chờ xác nhận |
| Block duration | 60s từ lần sai thứ 5 | Đề xuất; chờ xác nhận |
| Active block response | HTTP 429 + `Retry-After` | BR-AUTH-172 yêu cầu; semantics cần chốt |
| Reset on success | Scope tương ứng theo policy | Không reset IP key dùng chung tùy tiện |
| New Challenge | Không reset OTP state | BR-AUTH-073/170 |
| Permanent lockout | Không | Tránh lockout vĩnh viễn/DoS |

Trong E2 TV5 V3, lần sai thứ 5 vẫn được xác minh và trả lỗi xác thực; các lần sau trong thời gian chặn mới bị 429. Đây là semantics baseline của tài liệu TV5, cần TV5 xác nhận lại cùng threshold account/IP, reset, Retry-After, invalid challenge path và trusted proxy trước khi tích hợp.

## 4. Atomic admission và interface chưa reconcile

Hai nguồn đang có hai interface proposal khác nhau.

**TV5 V3:**
```python
begin_attempt(db, scope, scope_key, now) -> decision
finish_attempt(db, reservation, success=False, now=now) -> None
get_retry_after(db, scope, scope_key, now)
```

**TV2 Design theo DEC-AUTH-75/76:**
```python
acquire_admission(db, *, keys: tuple[RateLimitKey, ...]) -> RateLimitDecision
record_failure(db, *, scope, keys, now) -> None
record_success(db, *, scope, keys, now) -> None
```

Không coi hai interface là tương đương hoặc cùng tồn tại. TV5/TV6/TV2/TV4 cần chốt một contract, reservation lifecycle, lock lifecycle, transaction owner và error behavior.

### 4.1 Concurrency invariants

- Xác định toàn bộ Rate Limit keys trước và sort theo `(scope, scope_key)`.
- DB-REV-03 phải cho phép `ENROLLMENT`.
- Dùng PostgreSQL atomic upsert/row lock hoặc cơ chế tương đương; không dùng Python global counter.
- Giữ lock đến khi outcome được ghi và transaction commit/rollback.
- Kiểm tra admission trước Password/OTP verification.
- Challenge mới không reset Rate Limit state.
- Expected authentication failure (401/429) commit counter/attempt/log theo contract; DB/system error rollback và không cấp Cookie.
- Application Service sở hữu commit; Limiter/Repository không tự commit.
- Nếu key chưa có row, xử lý race bằng `INSERT ... ON CONFLICT DO NOTHING` rồi lock row; TV6 xác nhận chi tiết.

### 4.2 Lock order chung

```text
Rate Limit keys (sorted)
  → User
    → Credential
      → Challenge
        → Session
```

Không lấy key mới ngược thứ tự sau khi đã khóa row nghiệp vụ. Pre-read chỉ xác định candidate, phải recheck dưới lock. Dùng UTC time mới sau khi lấy lock.

## 5. Login Attempts và Security Events

DEC-AUTH-76 tách hai loại dữ liệu:
- `login_attempts`: mỗi lần thử xác thực, có `attempt_type`, `outcome`, `request_id`, user/digest/IP/time phù hợp.
- `security_logs`: Security Events đã lọc, có `event_type`, `outcome`, `reason`, Request ID và metadata an toàn.

Target attempt types: `PASSWORD`, `OTP`, `ENROLLMENT`; outcomes: `SUCCESS`, `FAILED`, `BLOCKED`. DB-REV-04 yêu cầu `UNIQUE(request_id, attempt_type)`, không giữ unique request_id đơn lẻ.

Event taxonomy từ Design TV2 cần TV5 xác nhận/mapping. Bàn giao TV5 V3 còn dùng các nhãn cũ như `RATE_LIMIT_TRIGGERED`, `LOGIN_SUCCESS/LOGIN_FAILED` và `OTP_REPLAY_REJECTED`; Design TV2 đưa danh mục thống nhất bên dưới. Không ghi đồng thời hai event cho cùng một hành động. TV5/TV2 phải xác nhận mapping legacy → canonical trước khi code.

| Event type | Trigger target |
|---|---|
| `REGISTER_SUCCESS` | Register transaction thành công |
| `LOGIN_PASSWORD_FAILED` | Password verification thất bại |
| `CHALLENGE_CREATED` | Challenge được tạo và commit |
| `CHALLENGE_REJECTED` | Challenge không hợp lệ theo policy |
| `OTP_VERIFICATION_FAILED` | OTP không match |
| `OTP_REPLAY_REJECTED` | Matched step đã dùng |
| `LOGIN_SUCCESS` | Session đã tạo và commit |
| `LOGOUT_SUCCESS` | Logout hiện tại hoàn tất |
| `RATE_LIMIT_BLOCKED` | Request bị block |
| `TOTP_ENABLED` / `TOTP_DISABLED` | Credential lifecycle thành công |

Không ghi trùng event từ TV2 và TV4. `LOGIN_SUCCESS` chỉ ghi khi transaction tạo Session thành công. Không log raw Password, OTP, Secret, QR URI, Challenge/Session token, Fernet key hoặc toàn bộ request body. IP và retention cần policy riêng.

## 6. API đọc Security History và Statistics

Các route dưới đây lấy từ TV5 V3; là contract đề xuất, chờ TV5 xác nhận.

| API | Method + path | Mục đích | Access target |
|---|---|---|---|
| API-SEC-01 | `GET /api/security/history` | History của user hiện tại | Session đầy đủ; không nhận user_id tùy ý |
| API-SEC-02 | `GET /api/security/statistics` | Thống kê 7 ngày UTC | Session đầy đủ; chỉ user hiện tại |
| API-SEC-03 | `GET /api/security/rate-limit/status` | Trạng thái limiter | Optional; chỉ thêm nếu nhóm duyệt |

Target History response (shape minh họa từ TV5):

```json
{
  "items": [
    {"event_type":"RATE_LIMIT_BLOCKED","created_at":"2026-11-30T00:00:00Z","outcome":"BLOCKED","reason":"OTP_SCOPE_BLOCKED"}
  ],
  "next_cursor": null
}
```

TV3/TV5 V3 đề xuất limit mặc định 20, tối đa 100 và opaque cursor; cần TV5 chốt.

Target Statistics response:

```json
{
  "period_days": 7,
  "login_success": 0,
  "login_failed": 0,
  "otp_failed": 0,
  "rate_limited": 0
}
```

Các số 0 chỉ minh họa schema, không phải số liệu thật.

## 7. API đọc Lab Results

TV5 V3 đề xuất ba endpoint GET chỉ đọc:

| API | Kịch bản | Response target |
|---|---|---|
| `GET /api/lab/results/rate-limit` | Guessing/rate-limit | `source`, `run_id`, `commit`, `config`, `before`, `after`, `p95_ms`, `measured_at` |
| `GET /api/lab/results/clock-drift` | Clock drift | `source`, `run_id`, `commit`, `config`, `rows`, `measured_at` |
| `GET /api/lab/results/replay` | Replay | `source`, `run_id`, `commit`, `config`, `rows`, `measured_at` |

Không có API `POST /lab/run`, không nhận URL/IP/host mục tiêu và không thay đổi bảo vệ app chính. Nếu chưa có kết quả, TV5 V3 đề xuất 404 `LAB_RESULT_NOT_FOUND`; Frontend hiển thị “Chưa có dữ liệu”. `source` phân biệt `simulation` và `measured`; measured phải có run_id, commit, UTC timestamp và config.

## 8. Metrics

TV5 đề xuất theo dõi:
- `total`, `checked`, `blocked`, `accepted`.
- Block rate `blocked / total` (ghi rõ mẫu số).
- Mean latency và p95; ghi đơn vị, số mẫu, cách tính.
- Recovery time sau block.
- OTP acceptance theo clock offset/window.
- Replay attempts accepted/rejected.

Không diễn giải block rate thành tỷ lệ loại bỏ toàn bộ rủi ro. Không dùng số ví dụ 100/5/95 làm actual.

## 9. Lab isolation

- Chỉ dùng tài khoản giả, Secret test, synthetic request và Database test riêng.
- Không nhận URL mục tiêu tùy ý; không chạy vào dịch vụ/tài khoản bên ngoài.
- Không tắt Rate Limiter/Replay/CSRF của app chính để tạo baseline “before”; dùng harness cô lập.
- Không đổi đồng hồ OS; truyền timestamp cố định vào Core.
- Không xuất OTP, Secret, token, QR hoặc password vào CSV/JSON/log.
- Mỗi measured run có run ID, commit SHA, config, UTC time, iterations và output đã lọc.

## 10. Test plan TV5 – chưa chạy

| ID | Kịch bản | Expected |
|---|---|---|
| SEC-01 | Nhiều OTP sai | Block theo policy đã duyệt |
| SEC-02 | Trong/sau block | 429 + Retry-After; hết block có thể thử lại |
| SEC-03 | Request đồng thời | Không vượt ngưỡng do race |
| SEC-04 | Challenge mới | Không reset account OTP state |
| SEC-05 | IP khác | Không reset account state |
| SEC-06 | Backend restart | State bền vững theo DB |
| SEC-07 | Clock offsets | Matched step đúng Core/window |
| SEC-08 | Replay tuần tự/đồng thời | Tối đa một consume cùng step |
| SEC-09 | Challenge expired/consumed/revoked | Từ chối |
| SEC-10 | Pending gọi protected API | Từ chối |
| SEC-11 | Đọc history user khác | Không truy xuất được |
| SEC-12 | Log content scan | Không có secret/OTP/password/token |
| SEC-13 | Lab isolation | Không ảnh hưởng app chính |
| SEC-14 | CSV/JSON | Schema đúng, provenance rõ |
| SEC-15 | Repeat run | Config/commit/run ID/result thật |

## 11. Open items
1. Threshold, window, block, reset và semantics lần sai thứ 5.
2. Mapping Disable vào scope OTP hay scope khác.
3. Canonical IP, trusted proxy, NAT và reset behavior.
4. HMAC key cho identifier digest và normalization chung với TV2.
5. Invalid Challenge IP admission.
6. Chọn một interface limiter, không duy trì hai contract.
7. Event/reason taxonomy và retention.
8. API response/pagination cuối và policy truy cập Lab.

## 12. Nguồn
- `TV5_Dang_Nhat_Thanh_SecureAuth_Ban_giao_v3.docx`.
- `TV6_01_Nhan_xet_va_thiet_ke_Database_V2_Workflow.docx`.
- `TV2_Bai_03_Authentication_Design.docx`, DEC-AUTH-47, 75–78, 83–90.
- OWASP Authentication: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
- OWASP Logging: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html

## 13. Sơ đồ Rate Limiting

![D20 – Rate Limit Admission and Outcome](../diagrams/rate_limiting_flow.png)

Sơ đồ mô tả admission nguyên tử, nhánh block, verify, ghi outcome và commit ngoài cùng. Đây là flow thiết kế, không phải bằng chứng implementation.
