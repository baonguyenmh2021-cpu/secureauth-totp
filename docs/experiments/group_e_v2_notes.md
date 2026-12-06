# Group E V2 — phạm vi và nghiệm thu

Rate limiting: 20 yêu cầu thất bại tổng hợp, trạng thái bộ nhớ, đồng hồ cố định; p95 nearest-rank đo decide và finish (nếu được phép), không phải HTTP hoặc PostgreSQL latency. Clock drift: TOTP core với 39 mẫu, ba window, offset giây; ma trận lấy số đếm thực tế. Replay artifact vẫn là simulation; test repository PostgreSQL riêng xác minh conditional update với 4 lần thử tuần tự hoặc đồng thời, không đại diện toàn bộ HTTP login.

Kết quả V1 đã xác nhận: 3 test PASS, 3 artifact sinh thành công, UI hiển thị. V2: chưa chạy trên môi trường nhóm; ghi kết quả thực tế sau pytest, typecheck, lint, test và build. Không lưu bí mật hoặc dữ liệu tài khoản. Database test dùng fixture Group A, schema riêng và cleanup. Không thay đổi API/schema.
