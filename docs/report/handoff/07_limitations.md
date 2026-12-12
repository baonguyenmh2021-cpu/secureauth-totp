# 07. Giới hạn Thực nghiệm, Vận hành & Production

## 1. Giới hạn về thiết kế mật mã & chuẩn TOTP (Theo RFC 6238)

1. **Không chống được Real-time Phishing / Adversary-in-the-Middle (AiTM):** TOTP 6 chữ số không gắn ràng buộc mật mã với tên miền (origin-bound). Nếu người dùng nhập password và OTP hiện tại vào một proxy giả mạo theo thời gian thực, kẻ tấn công có thể chuyển tiếp ngay sang máy chủ thật trong cùng cửa sổ hiệu lực. Giải pháp khắc phục triệt để ở cấp ngành là FIDO2/WebAuthn (Passkey / Security Key).
2. **Đánh đổi giữa khả năng dung sai đồng hồ và bề mặt đoán mã:** Ở `window=1` (cấu hình runtime), thiết bị lệch > ±60s (hoặc > ±30s ở các ranh giới chu kỳ bất lợi) có thể bị từ chối; ngược lại mở rộng lên `window=2` chấp nhận tới 5 bước thời gian đồng thời, làm tăng xác suất trùng ngẫu nhiên khi không có Rate Limiting. Thiết bị người dùng được khuyến nghị bật đồng bộ NTP.
3. **Lưu giữ mật mã đối xứng tại server:** Backend phải giải mã `encrypted_secret` bằng `TOTP_ENCRYPTION_KEY` trong bộ nhớ để xác minh OTP (khác với password dùng băm một chiều Argon2id). Nếu kẻ tấn công chiếm quyền truy cập trực tiếp cả DB lẫn khóa môi trường trên host, bí mật TOTP có thể bị giải mã.

## 2. Giới hạn về phạm vi thực nghiệm (`EXP-01..03`)

1. **Tỷ lệ chấp nhận của `EXP-02` không đại diện phân bố người dùng thực tế:** Tỷ lệ `15.38%` (`W0`), `46.15%` (`W1`), `76.92%` (`W2`) được tính trên lưới offset tổng hợp `-90s..+90s` (bước `15s`) và 5 vị trí chu kỳ được chọn chủ đích để khảo sát hiệu ứng biên 30s — tuyệt đối không suy diễn thành tỷ lệ đăng nhập thành công ngoài đời thực (nơi máy khách chuẩn NTP thường lệch < 1–2 giây).
2. **Môi trường đo HTTP `EXP-01` là localhost `TestClient`:** Độ trễ `mean` ~`321.8 ms` và `p95` ~`353.3 ms` phản ánh chi phí Argon2id/TOTP + PostgreSQL trên một máy Windows local thông qua FastAPI `TestClient`; không phản ánh thông lượng hay độ trễ mạng internet dưới nhiều worker production.
3. **Trạng thái `dirty=true` ở giai đoạn review trước commit:** Bộ artifact hiện tại ghi nhận đúng trạng thái working tree trước commit (`working_tree_dirty: true`, `combined_source_sha256` kèm danh sách file chỉnh sửa/untracked). Sau khi nhóm duyệt và commit mã nguồn hoàn chỉnh, cần chạy lại `scripts/export_research_evidence.py` trên clean tree để thu provenance `dirty=false`.

## 3. Giới hạn vận hành local & chuẩn bị Production

1. **Cấu hình phát triển local vs Production:** Chế độ hiện tại sử dụng HTTP localhost cookie (`secureauth_session`) khi `APP_ENV=development` và Vite proxy `/api/*`. Ngoài `development`, `get_auth_policy()` ([dependencies.py](../../../backend/app/core/dependencies.py#L29-L49)) bắt buộc origin `https://` và cookie `__Host-secureauth_session`, đồng thời `ActivationGuard` không tự mở `/api/2fa/enable` nếu chưa cấu hình quy trình rollout hợp lệ.
2. **Proxy & Xác định IP nguồn:** Hệ thống hiện đọc trực tiếp ASGI peer address `request.client.host` và không tin header `X-Forwarded-For` để chống giả mạo IP né Rate Limit. Khi triển khai sau Nginx/Caddy/Cloudflare ở môi trường production, bắt buộc bổ sung cấu hình proxy allowlist chặt thay vì bật `--proxy-headers` mở rộng.
3. **Tính năng ngoài phạm vi ĐT16:** Chưa bao gồm recovery codes dự phòng khi mất điện thoại, xác minh quyền sở hữu email khi đăng ký, quy trình xoay khóa (*key rotation*) tự động cho `TOTP_ENCRYPTION_KEY`, hay job dọn dẹp định kỳ bảng `login_attempts` / `security_logs` theo chính sách lưu trữ dài hạn.
