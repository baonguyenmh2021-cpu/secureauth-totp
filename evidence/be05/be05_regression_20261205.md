# BE-05 — Database Regression Evidence

- Ngày nhận log full regression: 05/12/2026 ICT (10:30:54 ICT theo thời điểm gửi tin nhắn; không suy ra thời điểm bắt đầu test).
- Nguồn: terminal output do người triển khai cung cấp qua hội thoại BE-05.2–BE-05.9.1. Đây là bản tổng hợp, không phải log raw đầy đủ hoặc kết quả kiểm thử độc lập của reviewer.
- Baseline `da6e8e9bd85f126e6ad3334fba9cc22cf0a7737e`, branch `feature/database-setup`, worktree TV6.
- Python 3.11.9, PostgreSQL 18.6, FastAPI 0.165.0, SQLAlchemy 2.1.9, psycopg 3.3.9, Alembic 1.20.1, pytest 9.2.0, cryptography 50.0.2; pip check PASS. Isolation READ COMMITTED, timezone Asia/Bangkok.

## Kết quả thực tế

| Check | Kết quả | Thời gian |
|---|---|---:|
| Runtime/QA preflight | PASS, role secureauth_app, DB names distinct | — |
| Frozen DDL | 25/25 match | — |
| ORM/physical | 7 tables, 55 columns, 5 identity, 18 TIMESTAMPTZ; PASS | — |
| Runtime fingerprint | 7 tables, 55 columns, 87 constraints, 28 indexes, 3 triggers, 1 function, 5 sequences; PASS | — |
| Permission audit | Required access PASS, 4 findings OPEN | — |
| Engine/session | Single Engine, rollback/close, no implicit commit, checked-out 0; PASS | — |
| DB test collection | 17 collected | 4.05s |
| DB tests | 17 passed (12 integration, 5 concurrency) | 10.52s |
| DB test cleanup | QA schemas 0 -> 0, public table inventory 7 -> 7 unchanged | — |
| Migration audit | Head/base 0001_schema_v3; both UNVERSIONED, version tables absent | — |
| Full collection | 1185 tests collected | 9.74s |
| Full regression | 1185 passed, 1 warning; no fail/skip reported | 361.75s (0:06:01) |
| Full regression cleanup | Runtime/QA public catalog inventories unchanged; QA schemas 0 -> 0; version tables still absent | — |
| Source integrity | SHA256 unchanged, 1 file, 24 deletions | — |

Warning: StarletteDeprecationWarning về httpx với starlette.testclient, đề cập httpx2; đã gặp ở BE-04. Không đổi dependency. Không cộng 17 test vào 1185. Inventory kiểm tra tên/kind/OID quan hệ public và tên schema QA, không chứng minh nội dung bảng không đổi hoặc mọi đối tượng catalog đều không đổi.

## Lệnh kiểm thử chính (từ backend, sau khi xác minh đúng DB/role)

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/verify_baseline.py
.\.venv\Scripts\python.exe -m pytest tests/integration/test_database.py tests/integration/test_concurrency.py --collect-only -q
.\.venv\Scripts\python.exe -m pytest tests/integration/test_database.py tests/integration/test_concurrency.py -v -ra --tb=short
.\.venv\Scripts\python.exe -m pytest --collect-only -q
.\.venv\Scripts\python.exe -m pytest -q -ra --tb=short
```

Các lệnh trên là phần chính của wrapper đã chạy; wrapper còn xác minh target/role, QA CREATE, catalog trước/sau và source hash. Baseline verification đọc runtime catalog, tạo schema tham chiếu trong QA rồi rollback. Không chạy test ghi dữ liệu trên runtime; không thực hiện migration/stamp. Không dùng các lệnh này thay thế preflight/guard.

## Source fingerprint từ log full regression

| Path | SHA256 raw local trước và sau QA |
|---|---|
| `backend/app/database/connection.py` | `f2b054e57a5fe559f25006722eb1304718313279da449d3897f93671f94fc005` |

Hash raw bytes có thể khác Git blob do line endings. Git diff: 1 file changed, 24 deletions. BE-05.9.1 FULL REGRESSION: PASS. Formal owner review, permission hardening, migration adoption, backup/restore, fresh migration và activation rollout chưa được chứng nhận. Không chứa password, key, OTP, token hoặc dữ liệu nghiệp vụ.
