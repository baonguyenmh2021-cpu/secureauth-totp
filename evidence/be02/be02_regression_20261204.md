# BE-02 — Local regression evidence (2026-12-04)

Nguồn: log PowerShell do người dùng cung cấp trong chat ngày 04/12/2026. Đây là bản ghi tóm lược và các trích đoạn log thực tế, không phải file raw log đầy đủ hay lần chạy độc lập của trợ lý.

## Identification

- Branch: `feature/2fa-integration`.
- HEAD trước commit BE-02: `852c3d190128aaf09052a32655873dbb09595ac9`.
- Trước apply: HEAD = origin/develop, divergence 0/0, clean working tree, ahead origin/feature/2fa-integration 22.
- BE-02 source package: `SecureAuth_TV4_BE02_TypedResult_Integration.zip`.
- SHA256 của ZIP nguồn trong bộ bàn giao: `259f281bc171faa6fa0eab77f36f2ec93e96ba7cd7a57613811188ddf25e62c2` (hash của bản ZIP được trợ lý kiểm tra, không phải hash file trên máy user).
- Môi trường theo HANDOFF: Windows 11, PowerShell, Python 3.11.9, PostgreSQL 18.6; phiên bản không đo lại trong log BE-02.

## Apply log excerpts

```text
BASELINE, PACKAGE CHECKSUMS AND SYNTAX: PASS (9/9)
BE-02 PACKAGE APPLIED: PASS (9 files)
GIT DIFF CHECK: PASS
No commits, pushes, database or .env modifications performed.
9 files changed, 130 insertions(+), 24 deletions(-)
```

## Database safety log

```text
RUNTIME DATABASE: secureauth_app
TEST DATABASE: secureauth_test
DATABASE USER: secureauth_app
DATABASE SEPARATION: PASS
```

## Targeted regression

```powershell
& ".venv\Scripts\python.exe" -m pytest tests/test_otp_replay.py tests/test_two_factor_verify.py tests/integration/test_auth_flow.py tests/integration/test_two_factor_flow.py tests/security_lab/test_auth_security.py -q --tb=short
```

```text
248 passed, 1 warning in 59.06s
========== BE-02 TARGETED REGRESSION: PASS ==========
```

## Collection and full regression

```powershell
& ".venv\Scripts\python.exe" -m pytest --collect-only -q
& ".venv\Scripts\python.exe" -m pytest -q --tb=short
```

```text
994 tests collected in 3.19s
994 passed, 1 warning in 213.44s (0:03:33)
9 files changed, 130 insertions(+), 24 deletions(-)
========== BE-02 FULL REGRESSION: PASS ==========
```

Baseline 982 tests; +12 net collected tests, đúng số dự kiến. Không có failed/error/skipped trong summary. Targeted và full chạy trên cùng baseline với 9 file source thay đổi theo log, chưa commit riêng.

Warning: `StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.` Known warning; chưa thay dependencies.

## Source scope (repository-relative)

- `backend/app/modules/two_factor/service.py`
- `backend/app/modules/two_factor/replay_protection.py`
- `backend/app/modules/two_factor/router.py`
- `backend/app/modules/auth/service.py`
- `backend/tests/test_otp_replay.py`
- `backend/tests/test_two_factor_verify.py`
- `backend/tests/integration/test_auth_flow.py`
- `backend/tests/integration/test_two_factor_flow.py`
- `backend/tests/security_lab/test_auth_security.py`

Final diff check passed (khối lệnh dừng nếu diff check thất bại). Source package checksum được xác minh khi apply; chưa đo lại hash từng file local sau full regression. Không có minh chứng commit/PR/merge BE-02, owner approval, manual demo hay Activation Guard mở. Không ghi secrets hoặc thông tin xác thực thật vào evidence.
