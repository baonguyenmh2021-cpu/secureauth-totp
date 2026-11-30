# Git & GitHub Workflow – SecureAuth-TOTP

| Thuộc tính | Giá trị |
|---|---|
| Mã tài liệu | D23 |
| Owner | Cả nhóm; TV2 điều phối; TV6 hỗ trợ |
| Reviewer | Tối thiểu một thành viên khác tác giả |
| Phiên bản | 0.1 – 30/11/2026 |
| Trạng thái | **DRAFT – hợp nhất Word Git Guide, README và HANDOFF** |

## 1. Mục tiêu và nguyên tắc

- Monorepo chung; mỗi thành viên làm trên feature branch.
- `main` giữ bản ổn định/demo; `develop` là nhánh tích hợp.
- Không push trực tiếp `main`/`develop`; tích hợp qua Pull Request.
- Tác giả không tự review/approve PR của mình.
- Commit nhỏ, message rõ, test trước khi push.
- Không commit `.env`, `.venv`, `node_modules`, `dist`, password, OTP, Secret, QR thật, raw token hoặc DB dump nhạy cảm.

## 2. Thành viên và branch

| TV | Họ tên | Vai trò | Branch theo HANDOFF/V3 |
|---|---|---|---|
| TV1 | Trần Quốc Trường | TOTP Core | `feature/totp-core` |
| TV2 | Trần Thị Bảo Nguyên | Authentication Backend | `feature/auth-backend` |
| TV3 | Giao Giao | Frontend | `feature/frontend` |
| TV4 | Thanh Việt | 2FA & QR Integration | `feature/2fa-integration` |
| TV5 | Đăng Nhật Thanh | Security Lab & Testing | `feature/security-lab` |
| TV6 | Trúc | Database, Integration & QA | `feature/database-setup` |

Tên branch là quy ước nhiệm vụ, không khẳng định branch hiện tại tồn tại hoặc sạch. Kiểm tra `git branch -a` và `git branch -vv` trước thao tác.

## 3. Clone lần đầu

```powershell
git clone https://github.com/baonguyenmh2021-cpu/secureauth-totp.git
cd secureauth-totp
code .
git remote -v
git branch -a
git status --short
```

Mỗi máy clone một lần. Nếu đã có repo, không clone lồng thêm. Cần quyền collaborator trước khi clone private repository.

## 4. Bắt đầu nhiệm vụ mới

Từ repository root:
```powershell
git status --short
git fetch origin
git switch develop
git pull --ff-only origin develop
git switch -c feature/totp-core
```

Thay tên branch theo nhiệm vụ. Nếu branch đã có local: `git switch <branch>`; nếu chỉ có remote: `git switch --track origin/<branch>`. Không tạo branch trùng. Nếu `develop` chưa có local, fetch rồi track `origin/develop`.

Không switch khi có thay đổi local chưa lưu/commit. Không dùng `reset --hard` để làm sạch working tree nếu chưa hiểu dữ liệu sẽ mất.

## 5. Quy trình hằng ngày

1. `git status --short` xác định file thay đổi.
2. `git fetch origin` cập nhật remote refs.
3. Kiểm tra branch hiện tại/upstream.
4. Đồng bộ `origin/develop` khi phù hợp; commit/stash công việc trước.
5. Chỉ sửa file thuộc ownership; file shared phải trao đổi owner.
6. Chạy test/lint/build thuộc phạm vi.
7. `git diff` review thay đổi chưa stage.
8. Stage theo đường dẫn cụ thể; tránh `git add .` máy móc.
9. `git diff --cached` kiểm tra staged và secrets.
10. Commit, push branch, mở PR.

Ví dụ:
```powershell
git status --short
git diff
git add -- "backend/app/modules/totp/hotp.py"
git diff --cached --stat
git diff --cached
git commit -m "feat(totp): implement HOTP algorithm"
git push -u origin feature/totp-core
```

Stage đúng đường dẫn thực tế, không copy ví dụ nếu file không thuộc nhiệm vụ.

## 6. Conventional Commits

| Type | Dùng khi | Ví dụ |
|---|---|---|
| `feat` | Thêm chức năng | `feat(auth): add login endpoint` |
| `fix` | Sửa lỗi | `fix(totp): handle invalid code` |
| `test` | Thêm/sửa test | `test(totp): add RFC test vectors` |
| `docs` | Tài liệu | `docs: update setup instructions` |
| `refactor` | Cấu trúc, không đổi hành vi | `refactor(database): separate models` |
| `chore` | Tooling/config | `chore: update project configuration` |

Có thể gắn task ID trong body/PR. Không ghi commit message mô tả sai kết quả test.

## 7. Pull Request

- Base: `develop`; Compare: feature branch.
- Tiêu đề theo Conventional Commits.
- Mô tả: mục tiêu, thay đổi, file/hàm, API/schema ảnh hưởng, test đã chạy và actual, commit SHA, blocker, evidence đã lọc.
- Chọn reviewer độc lập.
- Chỉ merge khi không còn Blocker/Major chưa xử lý và test/review phù hợp đã có.
- `develop → main` chỉ khi nhóm nghiệm thu release/demo.

### 7.1 Reviewer matrix từ HANDOFF

| Tác giả | Reviewer đề xuất |
|---|---|
| TV1 | TV4 hoặc TV5 |
| TV2 | TV4 hoặc TV6 |
| TV3 | TV2 |
| TV4 | TV1 hoặc TV2 |
| TV5 | TV2 hoặc TV6 |
| TV6 | TV2, TV4 hoặc TV5 |

Ma trận là đề xuất bàn giao; xác minh quyền review thực tế. TV2 điều phối, TV6 hỗ trợ kỹ thuật. Tác giả không tự approve.

## 8. File dùng chung và ownership

| File | Owner chính | Quy tắc |
|---|---|---|
| `backend/app/main.py` | TV2 | TV4/TV5 đề xuất router; TV6 review |
| `backend/app/core/config.py` | TV6 | Các TV gửi yêu cầu config; không sửa lẫn |
| `backend/app/core/dependencies.py` | TV2 | TV4/TV5 tiêu thụ dependency |
| `backend/requirements.txt`, lock | TV6 | Dependency proposal qua review |
| `backend/.env.example` | TV6 | Placeholder only |
| `backend/alembic/`, `alembic.ini` | TV6 | Không sửa revision đã áp dụng |
| `backend/tests/conftest.py` | TV6 | Fixture chung; owner viết test module |
| `frontend/package.json`, lockfile | TV3 | Cập nhật đồng bộ |
| `README.md`, `PROJECT_STRUCTURE.md`, `.gitignore`, `.github/` | Trưởng nhóm + TV6 | Shared docs/config; PR review |

## 9. Conflict resolution

1. `git status` xác định file conflict.
2. Đọc cả Current và Incoming; không chọn Accept All tùy tiện.
3. Trao đổi owner file và consumer bị ảnh hưởng.
4. Kết hợp logic đúng, xóa conflict markers.
5. Chạy test liên quan.
6. `git add` file đã giải quyết và hoàn tất merge theo trạng thái Git.
7. Push branch và cập nhật PR.

Nếu cần hủy merge đang dở, chỉ dùng `git merge --abort` khi đúng trạng thái. Không force push, reset shared branch hoặc sửa revision đã áp dụng.

## 10. Branch strategy và docs branch

- `main`: stable/demo.
- `develop`: integration.
- `feature/*`: nhiệm vụ thành viên.
- `fix/*`: bug fix.
- `docs/*`: documentation changes.

HANDOFF đề xuất branch tài liệu `docs/shared-guides` từ `develop` mới nhất sau khi kiểm working tree. Đây chỉ là đề xuất; tài liệu này không tạo hoặc switch branch.

## 11. Bảo mật Git

Không commit `.env` thật, DB password, GitHub/API token, Fernet/HMAC key, TOTP Secret, QR thật, OTP, raw Session/Challenge token, user data, DB dump, logs chưa lọc, `.venv/`, `node_modules/`, `dist/`.

Kiểm tra:
```powershell
git status --short
git diff --cached
git ls-files -- backend/.env backend/.venv frontend/node_modules frontend/dist
```

Nếu secret đã push: báo nhóm, rotate/revoke secret ngay và xử lý lịch sử theo quyết định người quản lý repo. Xóa file ở commit mới không xóa secret khỏi lịch sử. Không tự rewrite history hoặc force push.

## 12. Review record

Mỗi TV dùng `TV_REVIEW_TEMPLATE.md` (nguồn bàn giao). Review ghi:
- Task ID, scope, owner, file/hàm/lớp.
- Commit SHA/PR.
- Test command, môi trường, actual result hoặc `NOT RUN`.
- Nguồn tài liệu/AI hỗ trợ, giới hạn và blocker.
- Reviewer độc lập, findings Blocker/Major/Minor, commit sửa và retest.

Review tự báo cáo không thay peer review. Không đánh dấu task hoàn thành chỉ vì PR được mở.

## 13. Lệnh Git hữu ích

| Lệnh | Ý nghĩa |
|---|---|
| `git status --short` | Trạng thái ngắn |
| `git branch -a` | Local/remote branches |
| `git branch -vv` | Upstream tracking |
| `git fetch origin` | Cập nhật remote refs |
| `git pull --ff-only origin develop` | Fast-forward develop |
| `git diff` | Diff chưa stage |
| `git diff --cached` | Diff đã stage |
| `git log --oneline --graph --all -15` | Lịch sử ngắn |
| `git merge origin/develop` | Merge develop vào branch hiện tại sau khi lưu công việc |
| `git push -u origin <branch>` | Push lần đầu và đặt upstream |

## 14. Nguồn
- `Huong_dan_Git_GitHub_SecureAuth_DT16.docx`.
- `README.md`, mục 15–20.
- `PROJECT_STRUCTURE.md`, mục 7.
- `HANDOFF_SecureAuth_Tai_lieu_chung.md`, mục 5 và `TV_REVIEW_TEMPLATE.md`.
- Excel V2: `GitHub_Workflow`, `Code_Review`, `Huong_dan_review`.


## 15. Git workflow diagram

![D21 – Git Workflow](../diagrams/git_workflow.png)

Sơ đồ thể hiện feature branch → Pull Request → peer review → develop → release PR → main. Không push trực tiếp lên main/develop.
