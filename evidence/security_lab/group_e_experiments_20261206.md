# SecureAuth-TOTP — BE-07 Group E
Ngày: 06/12/2026. Baseline: 60aa20e.
Kết quả QA do thành viên cung cấp; chưa xác minh độc lập trên máy khác.
## Kết quả lần chạy trước commit
Run ID: 53a8bda7ca604050b88cacded97dc917; 2026-12-06T06:28:06.395813Z. dirty=true; patch SHA256: 3a03267b81c6fb658bf98a4f2017e87a73b23107a0897692e0913e88b37b7d1c.
- Rate limiter: 20 yêu cầu thất bại tổng hợp, trước phòng thủ 20 kiểm tra/0 chặn (đối chứng quy ước), sau phòng thủ 5 kiểm tra/15 chặn, 75%; p95 nearest-rank 0.025 ms trên 20 mẫu component trong bộ nhớ, không phải HTTP/DB latency.
- Clock drift: SHA1, 6 digits, period 30s, server 1800000015, offsets -90..90 bước 15s. W0: 2/13; W1: 6/13; W2: 10/13; tổng 18/39 chấp nhận. W0 nhận -15 và 0, W1 -45..30, W2 -75..60 trên lưới thử. Bất đối xứng do vị trí trong time-step; không khái quát tỷ lệ cho mọi thời điểm.
- Replay simulation: tuần tự và đồng thời mỗi nhóm 1/10 nhận, 9/10 từ chối; lock trong bộ nhớ, không phải DB.
