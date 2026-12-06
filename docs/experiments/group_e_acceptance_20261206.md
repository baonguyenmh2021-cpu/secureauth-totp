# SecureAuth-TOTP — BE-07 Group E
Ngày: 06/12/2026. Baseline: 60aa20e.
Kết quả QA do thành viên cung cấp; chưa xác minh độc lập trên máy khác.
## Kết quả lần chạy trước commit
Run ID: 53a8bda7ca604050b88cacded97dc917; 2026-12-06T06:28:06.395813Z. dirty=true; patch SHA256: 3a03267b81c6fb658bf98a4f2017e87a73b23107a0897692e0913e88b37b7d1c.
- Rate limiter: 20 yêu cầu thất bại tổng hợp, trước phòng thủ 20 kiểm tra/0 chặn (đối chứng quy ước), sau phòng thủ 5 kiểm tra/15 chặn, 75%; p95 nearest-rank 0.025 ms trên 20 mẫu component trong bộ nhớ, không phải HTTP/DB latency.
- Clock drift: SHA1, 6 digits, period 30s, server 1800000015, offsets -90..90 bước 15s. W0: 2/13; W1: 6/13; W2: 10/13; tổng 18/39 chấp nhận. W0 nhận -15 và 0, W1 -45..30, W2 -75..60 trên lưới thử. Bất đối xứng do vị trí trong time-step; không khái quát tỷ lệ cho mọi thời điểm.
- Replay simulation: tuần tự và đồng thời mỗi nhóm 1/10 nhận, 9/10 từ chối; lock trong bộ nhớ, không phải DB.
## PostgreSQL repository QA
Hai test test_repository_replay[False/True] PASS. Mỗi test 4 lần consume cùng step 100, bắt đầu step 99; assertion sum(results)==1 và last_used_time_step==100. Suy ra 1 nhận/3 từ chối mỗi kịch bản. Fixture QA, không phải runtime DB hay HTTP benchmark.
## UI acceptance
Người kiểm thử xác nhận 6/6: p95 hiển thị, ma trận mới, không chồng nhãn, replay hiển thị, ba API HTTP 200, console không lỗi JS. Không có log HTTP/console độc lập kèm lần xác nhận này.
## Regression
Group E 7 passed in 3.78s; backend 1200 passed, 1 warning in 141.61s; frontend 10 files/17 tests passed, typecheck PASS, lint 0 warnings/errors, build PASS 1.93s. Warning StarletteDeprecationWarning về httpx.
## Review: PASS WITH CONDITIONS
Diff 9 source files, +222/-45; diff check không có lỗi whitespace, chỉ cảnh báo LF/CRLF. Không đổi schema/API/core/Group A-D trong diff. Runner hash chỉ phạm vi backend; exporter kiểm tra symlink trực tiếp, không bảo đảm mọi ancestor. Chưa có test riêng cho toàn bộ runner hoặc mọi trường hợp exporter. Không coi đây là chứng nhận production.
Cần commit source, sinh lại artifact, kiểm tra commit/dirty/patch_sha256, lưu kết quả mới và push. Không đưa artifact dirty vào nghiệm thu cuối. Không ghi đè tài liệu cũ chưa đọc.
