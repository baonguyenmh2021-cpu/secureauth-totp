# 09. Danh mục Hình ảnh, Sơ đồ & Biểu đồ Báo cáo

> Toàn bộ ảnh đã kiểm tra trực quan, độ phân giải rõ nét, không chứa QR bí mật, mật khẩu bản rõ, OTP thật hay session token.

## 1. Sơ đồ Kiến trúc & Cơ sở dữ liệu (Chương 2 & Chương 3)

| STT | Hình ảnh (PNG/SVG) | Tệp nguồn chỉnh sửa | Chú thích đề xuất | Chương |
|---|---|---|---|---|
| H1 | [use_case.png](../../diagrams/use_case.png) | [use_case.mmd](../../diagrams/use_case.mmd) | Sơ đồ Use Case tổng quát của hệ thống SecureAuth-TOTP | Chương 3 |
| H2 | [system_architecture.png](../../diagrams/system_architecture.png) | [system_architecture.mmd](../../diagrams/system_architecture.mmd) | Kiến trúc Modular Monolith và phân lớp ứng dụng | Chương 3 |
| H3 | [erd.png](../../database/erd.png) | [erd.dbml](../../database/erd.dbml) | Mô hình thực thể kết hợp (ERD) 7 bảng PostgreSQL Schema V3 | Chương 3 |
| H4 | [totp_algorithm_flow.png](../../diagrams/totp_algorithm_flow.png) | [totp_algorithm_flow.mmd](../../diagrams/totp_algorithm_flow.mmd) | Lưu đồ thuật toán sinh và kiểm chứng TOTP theo RFC 6238 | Chương 2 |
| H5 | [authentication_flow.png](../../diagrams/authentication_flow.png) | [authentication_flow.mmd](../../diagrams/authentication_flow.mmd) | Biểu đồ trình tự đăng nhập hai yếu tố (`LOGIN_OTP` challenge) | Chương 3 |
| H6 | [two_factor_setup_flow.png](../../diagrams/two_factor_setup_flow.png) | [two_factor_setup_flow.mmd](../../diagrams/two_factor_setup_flow.mmd) | Biểu đồ trình tự đăng ký và kích hoạt 2FA qua QR Code | Chương 3 |
| H7 | [rate_limiting_flow.png](../../diagrams/rate_limiting_flow.png) | [rate_limiting_flow.mmd](../../diagrams/rate_limiting_flow.mmd) | Cơ chế giới hạn tần suất bền vững nhiều scope trên PostgreSQL | Chương 3 |
| H8 | [replay_protection_flow.png](../../diagrams/replay_protection_flow.png) / [.svg](../../diagrams/replay_protection_flow.svg) | [replay_protection_flow.mmd](../../diagrams/replay_protection_flow.mmd) | Cơ chế chống dùng lại OTP dưới khóa `FOR UPDATE` và rollback | Chương 3 |
| H9 | [threat_model_boundaries.png](../../diagrams/threat_model_boundaries.png) / [.svg](../../diagrams/threat_model_boundaries.svg) | [threat_model_boundaries.mmd](../../diagrams/threat_model_boundaries.mmd) | Bốn ranh giới tin cậy `TB1..TB4` và mô hình mối đe dọa | Chương 4 |
| H10 | [git_workflow.png](../../diagrams/git_workflow.png) | — | Quy trình nhánh tích hợp `feature/* -> develop -> main` | Phụ lục |

## 2. Biểu đồ Kết quả Thực nghiệm cho Word (Chương 4)

| STT | Biểu đồ PNG / SVG | Dữ liệu nguồn JSON / CSV | Chú thích đề xuất | Chương |
|---|---|---|---|---|
| B1 | [rate_limit_comparison.png](../../../evidence/security_lab/charts/rate_limit_comparison.png) / [.svg](../../../evidence/security_lab/charts/rate_limit_comparison.svg) | [rate_limit_results.csv](../../../data/experiments/rate_limit_results.csv) | Đối chứng EXP-01 giữa mô phỏng không phòng thủ, component `RateLimiter` và HTTP 429 + PostgreSQL | Chương 4 |
| B2 | [clock_drift_heatmap.png](../../../evidence/security_lab/charts/clock_drift_heatmap.png) / [.svg](../../../evidence/security_lab/charts/clock_drift_heatmap.svg) | [clock_drift_results.csv](../../../data/experiments/clock_drift_results.csv) | Ma trận heatmap EXP-02 tại 5 vị trí chu kỳ (`195` mẫu) theo window & offset | Chương 4 |
| B3 | [clock_drift_window_comparison.png](../../../evidence/security_lab/charts/clock_drift_window_comparison.png) / [.svg](../../../evidence/security_lab/charts/clock_drift_window_comparison.svg) | [clock_drift_results.csv](../../../data/experiments/clock_drift_results.csv) | So sánh số ca chấp nhận/từ chối và tỷ lệ theo cửa sổ `W0`, `W1`, `W2` | Chương 4 |
| B4 | [replay_protection_levels.png](../../../evidence/security_lab/charts/replay_protection_levels.png) / [.svg](../../../evidence/security_lab/charts/replay_protection_levels.svg) | [replay_results.csv](../../../data/experiments/replay_results.csv) | Kết quả chống Replay trên 3 cấp độ: Simulation, PostgreSQL Repo & HTTP | Chương 4 |

## 3. Ảnh chụp Giao diện Thực tế (`evidence/frontend/screenshots/`)

| STT | Tệp ảnh màn hình | Trạng thái che dữ liệu / Ghi chú thực nghiệm | Chương |
|---|---|---|---|
| U1 | [01_register.png](../../../evidence/frontend/screenshots/01_register.png) | Biểu mẫu đăng ký (`/register`), chưa điền mật khẩu bản rõ | Chương 3 |
| U2 | [02_login.png](../../../evidence/frontend/screenshots/02_login.png) | Biểu mẫu đăng nhập (`/login`) trước bước nhập mật khẩu | Chương 3 |
| U3 | [03_dashboard.png](../../../evidence/frontend/screenshots/03_dashboard.png) | Bảng điều khiển `/dashboard` tài khoản demo tổng hợp ở trạng thái `PASSWORD` | Chương 3 |
| U4 | [04_security_settings.png](../../../evidence/frontend/screenshots/04_security_settings.png) | Cài đặt bảo mật `/security` đọc trực tiếp từ Backend | Chương 3 |
| U5 | [05_totp_setup.png](../../../evidence/frontend/screenshots/05_totp_setup.png) | Thiết lập 2FA `/security/setup`: **QR đã được che kín bằng lớp mặt nạ an toàn trước khi chụp** | Chương 3 |
| U6 | [06_verify_otp.png](../../../evidence/frontend/screenshots/06_verify_otp.png) | Trang xác minh OTP `/verify-otp` trên schema `qa_tv5_*` cô lập với secret QA thử nghiệm *(không phải ảnh quét điện thoại thật)* | Chương 3 |
| U7 | [07_login_history.png](../../../evidence/frontend/screenshots/07_login_history.png) | Lịch sử sự kiện `/security/login-history` phân trang bằng cursor | Chương 3 |
| U8 | [08_security_lab_overview.png](../../../evidence/frontend/screenshots/08_security_lab_overview.png) | Tổng quan Security Lab & biểu đồ thống kê 7 ngày theo tài khoản | Chương 4 |
| U9 | [09_rate_limiting.png](../../../evidence/frontend/screenshots/09_rate_limiting.png) | Biểu đồ EXP-01 Rate Limiting hiển thị trên giao diện Web | Chương 4 |
| U10 | [10_clock_drift.png](../../../evidence/frontend/screenshots/10_clock_drift.png) | Heatmap đa vị trí & biểu đồ so sánh cửa sổ EXP-02 trên Web | Chương 4 |
| U11 | [11_replay_protection.png](../../../evidence/frontend/screenshots/11_replay_protection.png) | Biểu đồ EXP-03 Replay Protection trên Web | Chương 4 |
| U12 | [12_logout.png](../../../evidence/frontend/screenshots/12_logout.png) | Trạng thái chuyển hướng về `/login` và chặn truy cập `/dashboard` sau khi đăng xuất | Chương 3 |
