# 10. Trạng thái Nghiệm thu, Code Freeze & Checklist Bàn giao

## 1. Trạng thái Nghiệm thu Tổng thể (Clean Source Freeze & Evidence Provenance)

| Hạng mục | Trạng thái | Chi tiết xác minh thực tế |
|---|---|---|
| **Source Commit & Provenance** | **CLEAN (`dirty=false`)** | Nhánh `develop` Source Commit `4377f57a04821d817eb896f7d78ba11bf0e62a9a`; `run_id = 1e7e86e9d6f2449d93e749b750123706`, `patch_sha256 = null` |
| **Final Code Review & Diff Check** | **PASS** | `git diff --check` trả `0` lỗi định dạng/conflict; 10 kịch bản `FE-08`, đồng nhất `algorithm` `GS-07`, provenance đầy đủ cả `scripts/` & `data/test_vectors/` |
| **Full Backend Pytest (`1210` tests)** | **PASS (Clean Tree)** | `1210 passed, 1 warning in 404.66s` trong 1 lệnh duy nhất trên `secureauth_test` (`0 failed`, `0 skipped`, `0 deselected`) |
| **Frontend Checks (`Vitest` / Lint / Build)** | **PASS (Clean Tree)** | `tsc --noEmit` PASS; `oxlint` 0 warning / 0 error (`55` file, `74ms`); `Vitest` 29/29 PASS (`22.75s`); `vite build` PASS (`4.58s`) |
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

## 3. Trạng thái Tách Commit & Điều kiện Chốt Release

1. **Commits 1–5 (Source Freeze — hoàn tất tại `4377f57a04821d817eb896f7d78ba11bf0e62a9a`):** Đã tách 5 commit sạch trên `develop`.
2. **Evidence Clean-Tree (`run_id = 1e7e86e9d6f2449d93e749b750123706`):** Đã chạy `scripts/export_research_evidence.py` trên clean tree, xác nhận `dirty=false`, `patch_sha256=null`.
3. **Artifact Commit (`Commit 6`):** Đóng gói `data/experiments/`, `evidence/` và cập nhật tham chiếu số liệu trong `docs/report/`.
4. **Điều kiện còn lại trước merge `develop -> main` & nộp chính thức:** Hoàn thành test điện thoại thật (`MANUAL / PENDING`) + bổ sung đủ `BaoCao.pdf`, `Slide.pdf`/`Slide.pptx`, và video demo `<= 5 phút` vào thư mục xuất từ `scripts/prepare_submission.py`.
