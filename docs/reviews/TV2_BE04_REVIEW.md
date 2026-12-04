# TV2 — BE-04 Activation Readiness: Technical Review

- Ngày báo cáo: 05/12/2026 ICT (log tổng hợp nhận lúc 01:10; các bước trước bắt đầu 04/12).
- Owner triển khai: TV2; phối hợp TV1, TV4, TV5, TV6; TV3 consumer.
- Branch: `feature/auth-backend`; baseline: `d40fd0071ff44c5d4d8dc8f13217731cb801bc3d`.
- Technical QA: PASS theo log local người triển khai cung cấp. Commit/PR/merge và formal owner approval: PENDING.

## 1. Policy và phạm vi

`ActivationReadiness` là frozen dataclass chứa 5 Boolean, không chứa raw key. Canonical Fernet/HMAC validation, so sánh key material sau decode, strict Boolean adapter/approval. `configuration_ready = valid Fernet AND valid HMAC AND separated`; `technical_ready = configuration_ready AND adapter_ready`; `activation_ready = technical_ready AND activation_approved`. Đây là đánh giá cấu hình/runtime wiring, không tự chứng nhận toàn bộ readiness checklist. Server wiring hiện truyền approval False cố định; không có client/env switch. Startup reset state, khởi tạo adapter, đánh giá policy; finally reset cả ba state. Giữ hành vi HMAC sai làm startup thất bại, HMAC thiếu không có adapter. Fernet sai/thiếu hoặc trùng key không mở gate nhưng không tự vô hiệu hóa adapter hợp lệ.

| File | Thay đổi |
|---|---|
| `backend/app/core/activation_readiness.py` | Policy mới |
| `backend/app/main.py` | Lifespan readiness/cleanup |
| `backend/.env.example` | Hướng dẫn key và guard |
| `backend/tests/test_activation_readiness.py` | 72 unit cases |
| `backend/tests/integration/test_activation_startup.py` | 19 startup/HTTP cases |
| `backend/tests/security_lab/test_activation_lifecycle.py` | 1 real PostgreSQL closed-guard case |

Không đổi router, service nghiệp vụ, schema, migration, dependencies, security keys hoặc public API. Không thay đổi source của TV1/4/5. 503 ở Enable với cookie đúng điều kiện HTTP xảy ra trước service; không coi cookie presence là xác thực session. Setup vẫn có thể tạo PENDING. B10 positive lifecycle dùng QA app riêng với gate test-only; BE-04 không tự mở gate runtime.

## 2. Technical QA

| Gate | Kết quả |
|---|---|
| Key/config separation và lifespan local smoke | PASS |
| Unit | 72 PASS / 1.47s |
| Startup/HTTP | 19 PASS / 5.02s |
| Combined unit + startup | 91 PASS / 4.29s |
| Real DB closed guard | 1 PASS / 5.37s; dữ liệu 7 bảng trước/sau request không đổi |
| B10 + BE-03 selected lifecycle | 34 PASS / 26.19s |
| Combined readiness | 92 PASS / 4.27s |
| Full collection | 1185 / 3.34s |
| Full regression | 1185 PASS / 259.14s; 1 warning |
| Source unchanged during QA | 6/6 PASS theo log |

Các lần chạy có overlap; chỉ 92 case mới so với baseline 1093. Warning StarletteDeprecationWarning (httpx/httpx2) đã biết, không đổi dependency. Evidence: [BE-04 regression](../../evidence/be04/be04_regression_20261205.md).

## 3. Readiness checklist và review còn mở

| ID | Điều kiện | Trạng thái |
|---|---|---|
| AR-01–04 | BE-01–03 merge, baseline regression | PASS kỹ thuật |
| AR-05–08 | Fernet/HMAC hợp lệ, khác material, adapter startup | PASS local theo log |
| AR-09–11 | Default CLOSED, cleanup, fail-closed QA | PASS kỹ thuật |
| AR-12 | Formal owner review và DR-05 | PENDING |
| AR-13 | TV6 Database Acceptance / migration decision | PENDING BE-05 |
| AR-14 | Quyết định activation rollout | PENDING, CLOSED |

| Owner | Nội dung cần xác nhận | Status |
|---|---|---|
| TV1 | Typed match/replay compatibility | PENDING |
| TV2 | Policy, startup, auth transaction, scope PR | PENDING formal sign-off |
| TV4 | Enable/Disable lifecycle, Fernet và guard | PENDING |
| TV5 | Adapter, HMAC, audit taxonomy, lịch sử audit và Group E | PENDING |
| TV6 | DB baseline, role, migration adoption, deployment và credential compatibility | PENDING |
| TV3 | D25/D09/D10 consumer contract, sau Backend Freeze | PENDING |

Historical audit compatibility (RV-BE03-05), Group E ambiguity (RV-BE03-06), DR-05, Google Authenticator demo, deployment và Backend Freeze vẫn chưa đóng. Không truy vấn/đổi dữ liệu runtime hoặc chạy Alembic để xử lý trong BE-04. Readiness PASS không thay thế phê duyệt rollout. Cần review, commit, PR base develop và kiểm merge SHA; chưa có evidence approval/merge BE-04.
