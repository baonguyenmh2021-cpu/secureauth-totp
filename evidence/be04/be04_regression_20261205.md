# BE-04 — Regression Evidence

- Ngày nhận báo cáo full regression: 05/12/2026 01:10 ICT (04/12 18:10 UTC); không suy ra chính xác thời điểm bắt đầu từ log bị cắt đầu.
- Baseline `d40fd0071ff44c5d4d8dc8f13217731cb801bc3d`, branch `feature/auth-backend`, 6 file BE-04 chưa commit tại thời điểm QA.
- Nguồn: terminal output do người triển khai cung cấp qua hội thoại, gồm log unit/startup/lifecycle và tệp Pasted text(20261204-181019).txt. Đây là bản tóm tắt evidence, không phải log raw đầy đủ hoặc kiểm thử độc lập của reviewer.
- Windows, Python 3.11.9, pytest 9.2.0, pluggy 1.7.0, anyio 4.16.0 (log pytest trước full regression).

## Kết quả thực tế đã báo cáo

| Test/check | Kết quả | Thời gian |
|---|---|---:|
| Local configuration/startup preflight | PASS; guard CLOSED | — |
| Unit collection | 72 collected | 1.48s |
| Unit | 72 passed | 1.47s |
| Startup collection | 19 collected | 4.27s |
| Startup integration | 19 passed, 1 warning | 5.02s |
| Combined 2 suites | 91 passed, 1 warning | 4.29s |
| Test DB/role/schema permission preflight | PASS | — |
| Real DB closed guard | 1 passed, 1 warning | 5.37s |
| Selected B10 + BE-03 lifecycle | 34 passed, 1 warning | 26.19s |
| Combined 3 readiness suites | 92 passed, 1 warning | 4.27s |
| Full collection | 1185 tests collected | 3.34s |
| Full regression | 1185 passed, 1 warning | 259.14s (0:04:19) |
| Source integrity | 6/6 unchanged per supplied terminal output | — |
| Final scope | 6 paths; BE-04 FULL REGRESSION: PASS | — |

Không cộng các suite overlap. Baseline BE-03 1093; +92 cases. Không có fail/skip được báo cáo trong full summary. Warning: StarletteDeprecationWarning về httpx/httpx2, không sửa dependency.

## Lệnh tái lập chính (từ backend, PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_activation_readiness.py -v -ra --tb=short
.\.venv\Scripts\python.exe -m pytest tests/integration/test_activation_startup.py -v -ra --tb=short
.\.venv\Scripts\python.exe -m pytest tests/security_lab/test_activation_lifecycle.py -v -ra --tb=short
.\.venv\Scripts\python.exe -m pytest tests/test_activation_readiness.py tests/integration/test_activation_startup.py tests/security_lab/test_activation_lifecycle.py -q -ra --tb=short
.\.venv\Scripts\python.exe -m pytest --collect-only -q
.\.venv\Scripts\python.exe -m pytest -q -ra --tb=short
```

DB test chỉ dùng `secureauth_test` với fixture schema riêng; preflight đã xác minh DB/role `secureauth_app` và CREATE trên test DB. Không chạy app DB migration. Activation Guard CLOSED; B10 positive flow QA-only. Test snapshot so sánh 7 bảng trước/sau một request bị từ chối, không phải chứng minh mọi trường hợp runtime.

## Fingerprint tại thời điểm cập nhật tài liệu

Log full regression được cung cấp bị cắt đầu, không chứa 6 giá trị SHA256 ban đầu. Log có `SOURCE INTEGRITY: PASS (6/6)` và 6 dòng `UNCHANGED`. Các hash sau được tính từ file local lúc chạy script tài liệu (raw bytes, có thể khác Git blob do CRLF); không phải hash được trích từ lần chạy pytest. Chỉ chứng minh 6 file được bảo toàn qua bước cập nhật tài liệu, không xác nhận độc lập rằng chúng giống bản đã test nếu có sửa giữa hai bước.

| Path | SHA256 raw local |
|---|---|
| `backend/.env.example` | `62f50673fa6faf398d01ec47d5263ac3d5e1f102f633e52b45789827c57e88e0` |
| `backend/app/core/activation_readiness.py` | `3770dbde974c0e781bff0f7f58853ae498f65363d1fde6b173ea438be0a1848f` |
| `backend/app/main.py` | `1d7bbd422fc394d9f855b65c626d487ce108af3157ea54d3d6e49e327dbca52c` |
| `backend/tests/integration/test_activation_startup.py` | `282f996e2e696b467b639f22059ffb4dd8fff08fe57a75949939d7ae57261969` |
| `backend/tests/security_lab/test_activation_lifecycle.py` | `0938be8df2bd863bbf6141b2cb1b7d6d5aa061750d7ce1fc1f8747c3fc3b15a8` |
| `backend/tests/test_activation_readiness.py` | `38031f7a224babf9a7633b90f03493a77edfd5decb6f5a24f295e0b05a746021` |

Formal owner review, DR-05, Database Acceptance, measured Group E, demo, rollout và merge BE-04 chưa được chứng nhận bằng evidence này.
