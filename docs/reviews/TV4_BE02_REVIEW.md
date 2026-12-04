# BE-02 — Typed Result Integration: Technical Review

- Ngày: 04/12/2026 (ICT).
- Owner triển khai: TV4 — Thanh Việt; phối hợp TV1, TV2, TV5.
- Branch: `feature/2fa-integration`.
- Baseline: `852c3d190128aaf09052a32655873dbb09595ac9` (develop).
- Trạng thái: local implementation and QA PASS; owner approval and PR review/merge PENDING.
- Nguồn: README_BE02.md, manifest.json, BE02_review.patch của gói BE-02 và log local do người dùng cung cấp. Không phải biên bản phê duyệt độc lập của thành viên.
- Evidence: [BE-02 QA](../../evidence/be02/be02_regression_20261204.md).

## 1. Phạm vi và contract cần xác nhận

| Core TV1 | Lifecycle TV4 | Login TV4 | HTTP công khai | Audit TV5 |
|---|---|---|---|---|
| MATCHED | Tiếp tục kiểm tra replay/điều kiện nghiệp vụ | Tiếp tục kiểm tra replay/challenge | Theo kết quả nghiệp vụ | Theo kết quả nghiệp vụ |
| NO_MATCH | INVALID_OTP | INVALID_OTP | 401 INVALID_OTP | INVALID_OTP |
| AMBIGUOUS | OTP_AMBIGUOUS | AMBIGUOUS | 401 INVALID_OTP | INVALID_OTP |

Replay vẫn bị từ chối và ánh xạ 401 INVALID_OTP; audit replay giữ taxonomy OTP_REPLAY. Không thêm persisted ambiguity metrics, không tiết lộ trạng thái nội bộ. Không thay đổi API public, schema, migration, dependency, key hoặc Activation Guard trong gói này.

## 2. Review theo source patch

- `two_factor/service.py`: dùng `match_totp` với profile credential và window 1 cho Enable/Disable/Verify Login; kiểm tra kiểu/status trả về, từ chối NO_MATCH/AMBIGUOUS, chỉ xử lý step sau MATCHED; giữ kiểm tra expiry/challenge và replay. Lỗi kiểu/status không hợp lệ đi theo đường lỗi hệ thống hiện hành.
- `two_factor/replay_protection.py`: mở rộng LoginOtpResult với AMBIGUOUS; failure không được mang matched_step.
- `two_factor/router.py`, `auth/service.py`: ánh xạ lỗi nội bộ về INVALID_OTP hiện có.
- Năm file test: kiểm tra shape kết quả, giữ credential/step/challenge/session khi thất bại, lifecycle và login HTTP, audit/rate limit qua SecurityAdapter thật trong QA, blocked enrollment không gọi Core. Các test mới inject typed result tại service boundary; không phải demo app Authenticator thật. Test collision thực của TV1 vẫn thuộc suite baseline.

## 3. QA và kết luận

| Gate | Kết quả |
|---|---|
| Local apply / checksum / syntax | 9/9 PASS |
| Targeted regression | 248 passed, 1 warning, 59.06s |
| Collection | 994 tests, 3.19s |
| Full regression | 994 passed, 1 warning, 213.44s |
| Database separation | PASS: runtime secureauth_app, QA secureauth_test |
| Diff | 9 files, +130/-24, diff check PASS |

Kết luận kỹ thuật: PASS trên working tree BE-02 tại baseline trên; chưa có commit riêng BE-02. Warning StarletteDeprecationWarning về httpx/httpx2 được ghi nhận, không sửa dependency trong BE-02. Không suy ra kết quả cho TV5 Group D/E chưa merge, manual demo, migration adoption hoặc deployment.

## 4. Review gate còn mở

| Owner | Nội dung xác nhận | Trạng thái |
|---|---|---|
| TV1 | Typed result contract và tương thích Core | PENDING owner confirmation |
| TV4 | Lifecycle/login mapping, replay, expiry, transaction boundaries | PENDING owner confirmation |
| TV2 | Auth failure mapping, challenge/session, API contract | PENDING owner confirmation |
| TV5 | Audit INVALID_OTP cho ambiguity, counter và taxonomy; Group D clock-drift compatibility | PENDING owner confirmation |

- [ ] Owner review/confirmation được lưu bằng minh chứng thực tế.
- [ ] Kiểm tra develop mới nhất, diff đúng phạm vi và source/evidence tương ứng trước commit.
- [ ] Commit, push feature branch, tạo PR base develop và review/merge theo quy trình nhóm.
- [ ] Xác nhận merge SHA; đánh giá DR-05 theo kết quả review tích hợp. DR-05 chưa đóng tại thời điểm lập tài liệu.

Activation Readiness Guard: giữ CLOSED theo chủ trương bàn giao; chưa thực hiện BE-04 và không coi QA fixture là bằng chứng runtime activation. BE-03 chỉ tiếp tục sau BE-02 theo roadmap, Group E vẫn do TV5 thực hiện song song.
