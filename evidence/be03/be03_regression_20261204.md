# BE-03 Regression Evidence

Date: 2026-12-04

## Provenance

Summary of terminal output supplied by the user.
Not an independently executed test run or a complete raw log.

Branch: feature/security-lab
HEAD before merge commit: 383e392
MERGE_HEAD: 7601afc
Backup: backup/tv5-before-be03

## Database verification

```text
DATABASE: secureauth_test
ROLE: secureauth_app
TEST SCHEMA PERMISSION: PASS
DATABASE SEPARATION: PASS
```

## Targeted regression

Command, from backend:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/security_lab/ tests/integration/test_auth_flow.py tests/integration/test_two_factor_flow.py tests/test_otp_replay.py tests/test_totp_verify.py tests/test_two_factor_verify.py -q -ra --tb=short
```

Reported result:

```text
527 passed, 1 warning in 185.01s (0:03:05)
```

## Full regression

```powershell
.\.venv\Scripts\python.exe -m pytest --collect-only -q
.\.venv\Scripts\python.exe -m pytest -q -ra --tb=short
```

Reported result:

```text
1093 tests collected in 4.79s
1093 passed, 1 warning in 208.92s (0:03:28)
```

Warning: existing StarletteDeprecationWarning for httpx.

Previous baseline: 994 passed.
Net increase: 99 tests.

## Source fingerprint

SHA256 calculated from source bytes normalized to LF:

- `daf8fbd778736c9a9680d1124c04734fcce166f870687f640176d3e44176e959` - `backend/app/main.py`
- `c13daaee01a70fc2815c905110502c8f9bf22c7284b2ac30a5a631f1e8338051` - `backend/app/modules/security_lab/router.py`
- `311708d82ea81dabb9505cb1ddaba7090800cb1b963e90d5e6dfe6d749d36bde` - `backend/app/modules/security_lab/repository.py`
- `a1910ef1922f1288169cc963645e1dba72db7b1116be0b6310411baccca82a29` - `backend/app/modules/security_lab/schemas.py`
- `e49cdd5da1f9b75534b5a397573b92f0e2751cf60393f62299149450e31fe276` - `backend/app/modules/security_lab/service.py`
- `0a2de2beb8c133bedc5f4f76f53f36684c11cacf0070c675b366c2f0d86add85` - `backend/tests/security_lab/test_security_read_api.py`
- `10175b64ea98f730c9795188cee29ba9bdfb5c4e90d9832fd764d77a43addc21` - `backend/tests/security_lab/test_otp_login_integration.py`

## Limitations

- No Google Authenticator production/runtime demonstration.
- No measured Group E artifacts.
- No activation approval or migration adoption.
- Historical audit data compatibility remains pending.
- Formal owner review and PR merge remain pending.
