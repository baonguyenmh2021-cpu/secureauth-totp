# 10. Trạng thái Nghiệm thu, Code Freeze & Checklist Bàn giao

## 1. Trạng thái Nghiệm thu Tổng thể (Pre-Commit Freeze)

| Hạng mục | Trạng thái | Chi tiết xác minh thực tế |
|---|---|---|
| **Git Base & Working Tree** | **PRE-COMMIT FREEZE** | Nhánh `develop` @ `71250b4aeab706b11e0c6206a0e21fb2715808c6`, `dirty=true` (chưa commit/push/merge) |
| **Final Code Review & Diff Check** | **PASS** | `git diff --check` trả `0` lỗi định dạng/conflict; 10 kịch bản `FE-08`, đồng nhất `algorithm` `GS-07`, provenance đầy đủ cả `scripts/` & `data/test_vectors/` |
| **Full Backend Pytest (`1210` tests)** | **PASS** | `1210 passed, 1 warning in 414.76s` trong 1 lệnh duy nhất trên `secureauth_test` (`0 failed`, `0 skipped`, `0 deselected`) |
| **Frontend Checks (`Vitest` / Lint / Build)** | **PASS** | `tsc --noEmit` PASS; `oxlint` 0 warning / 0 error (`55` file); `Vitest` 29/29 PASS; `vite build` PASS (`4.34s`) |
| **Reproducibility & `start_local.py`** | **PARTIAL PASS** | Khớp `46/46` specs lockfile, `npm ls` OK, dựng schema trống tạm `7` bảng / `55` cột OK, `start_local.py` khởi chạy & thu hồi cổng `8000`/`5173` sạch; **lưu ý:** `.venv` dev vẫn còn wheel dư `python-multipart` và chưa chạy tải mới toàn bộ package trên máy trống không mạng |
| **Browser E2E (Chrome Isolated Profile)** | **PASS (SYNTHETIC 2FA)** | `9/9` luồng UI PASS trên Chrome profile cô lập + schema `qa_tv5_*` tạm, `0` lỗi console/HTTP, Web Storage trống, responsive `390x844` overflow `0px`, đủ 12 PNG đã che dữ liệu nhạy cảm |
| **Điện thoại Authenticator thật** | **`MANUAL / PENDING`** | Thao tác quét QR bằng camera điện thoại thật và xác minh OTP vật lý chưa thực hiện tự động; cần chủ dự án thao tác theo checklist bên dưới |
| **Đóng gói nộp bài (`prepare_submission.py`)** | **`INCOMPLETE` (Thiếu file Word/Slide/Video)** | Gói cấu trúc kỹ thuật sạch (không `.env`, `.venv`, `node_modules`, cache); **chưa đủ điều kiện nộp chính thức** vì còn thiếu `BaoCao.pdf`, `Slide.pdf`/`Slide.pptx`, và video demo `<= 5 phút` |

## 2. Checklist kiểm thử thủ công bằng điện thoại thật (`MANUAL / PENDING`)

1. Mở terminal tại thư mục gốc repo, chạy `backend\.venv\Scripts\python.exe scripts/start_local.py --check-only`, rồi chạy `backend\.venv\Scripts\python.exe scripts/start_local.py`.
2. Mở trình duyệt tại `http://localhost:5173/register`, tạo tài khoản demo mới (không dùng mật khẩu cá nhân).
3. Đăng nhập tại `/login` để vào `/dashboard` (xác nhận `Phiên Password`).
4. Vào `/security` -> `Thiết lập TOTP` -> nhập mật khẩu -> mở ứng dụng Google Authenticator hoặc Microsoft Authenticator trên điện thoại quét QR trên màn hình. *(Tuyệt đối không chụp hay lưu QR / mã secret vào báo cáo).*
5. Nhập lại mật khẩu + mã OTP 6 chữ số từ điện thoại -> bấm `Xác nhận và bật TOTP` -> xác nhận bị thu hồi phiên về `/login`.
6. Đăng nhập lại ở `/login` -> xác nhận chuyển tới `/verify-otp` -> nhập OTP mới nhất từ điện thoại (chờ bước 30s mới so với lúc kích hoạt nếu vừa kích hoạt trong cùng step) -> vào `/dashboard` (`Phiên TOTP`).
7. Kiểm tra `/security/login-history` và `/security/lab`.
8. Vào `/security` -> `Tắt TOTP` -> nhập mật khẩu + OTP mới nhất từ điện thoại -> xác nhận thu hồi phiên về `/login`.
9. Đăng xuất sạch, dừng `start_local.py` bằng `Ctrl+C`.

## 3. Kế hoạch Commit Tách Biệt (Source vs Artifact) & Điều kiện Chốt Release

Để provenance của kết quả thực nghiệm đạt chuẩn `dirty=false` sau khi bạn duyệt toàn bộ diff:

1. **Bước 1 — Commit mã nguồn & tài liệu (`Commit 1..5`):** Review `git status` và commit theo 5 nhóm logic (`cleanup & dependencies`, `frontend AuthContext/UI & FE-08 tests`, `security_lab experiments/HTTP tests & scripts`, `docs & diagrams`, `handoff`).
2. **Bước 2 — Tái tạo Evidence trên Clean Tree:** Sau khi `git status --porcelain` sạch hoàn toàn ở phần source (`backend/`, `data/test_vectors/`, `scripts/`), chạy lại:
   - `backend\.venv\Scripts\python.exe scripts/export_research_evidence.py`
   *(Lúc này `run_id`, `commit` mới và `dirty=false`, `patch_sha256=null` sẽ được ghi trung thực).*
3. **Bước 3 — Commit bổ sung Artifact (`Commit 6`):** `docs(evidence): regenerate clean-tree security lab artifacts and charts` cho `data/experiments/`, `evidence/` và cập nhật tham chiếu `run_id`/`commit` mới vào `docs/report/research_evidence.md` + `docs/report/handoff/05_testing_results.md`.
4. **Bước 4 — Đóng gói bàn giao & Merge `develop -> main`:** Chỉ merge và nộp bài khi đã hoàn tất test điện thoại thật + bổ sung đủ `BaoCao.pdf`, `Slide.pdf`/`Slide.pptx`, và video demo `<= 5 phút` vào thư mục xuất từ `scripts/prepare_submission.py`.
