# Hướng dẫn chuẩn bị gói nộp bài & bàn giao sạch (REL-01)

| Thuộc tính | Giá trị |
|---|---|
| Đề tài | ĐT16 — Xác thực hai yếu tố bằng TOTP theo RFC 6238 |
| Phạm vi | Clean-clone startup, kiểm tra prerequisites và đóng gói thư mục nộp bài không chứa secrets/cache |

## 1. Cấu trúc gói nộp bài mục tiêu

```text
secureauth-totp-submission/
├── src/            # Ma nguon sạch (backend_app, backend_alembic, backend_sql, frontend_src, scripts)
├── config/         # backend.env.example, requirements*.txt, package*.json, vite/ts/oxlint configs
├── tests/          # backend_tests + frontend_tests
├── data/           # RFC test vectors + experiments JSON/CSV
├── evidence/       # Ket qua kiem thu, screenshots đã lọc và charts SVG/PNG
├── docs/           # Tai lieu ky thuat, diagrams, Threat Model, research_evidence.md
├── README.txt      # Huong dan chay va danh muc goi nop
├── BaoCao.pdf      # (Chủ dự án xuất từ bản Word báo cáo 20 trang và đặt vào đây)
├── Slide.pdf/pptx  # (Chủ dự án đặt slide thuyết trình tối đa 10 phút vào đây)
└── demo_video.mp4  # (Video quay màn hình tối đa 5 phút dự phòng lỗi môi trường)
```

## 2. Tạo gói nộp bài sạch tự động

Chạy lệnh sau để xuất thư mục nộp bài **ra ngoài** repo gốc (tự động loại trừ `.venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `dist`, `.git` và mọi file `.env`):

```powershell
backend\.venv\Scripts\python.exe scripts/prepare_submission.py --overwrite
```

Trước khi nén `.zip`, kiểm tra thủ công:
1. Tuyệt đối không có file `.env` thật, password, TOTP secret, QR chứa secret thật hoặc session token trong gói.
2. Đặt `BaoCao.pdf`, `Slide.pdf`/`Slide.pptx` và video demo (`<= 5 phút`) vào thư mục đích.
3. Thử trên máy sạch hoặc chế độ clean-clone theo `scripts/start_local.py --check-only` trước buổi chấm.
