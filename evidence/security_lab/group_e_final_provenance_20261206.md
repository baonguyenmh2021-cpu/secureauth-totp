# BE-07 Final Artifact Provenance

Source commit: fb2475ca2d5fb1be357eaba6c09fea769025558b

Backend regression: 1200 passed, 1 warning
Frontend tests: 17 passed
Group E tests: 7 passed
UI acceptance: 6/6 PASS

## clock_drift_results.json
- Source: measured
- Component: core_totp
- Run ID: 1ffe8d1de89e4c29a56d27fae9d13734
- Measured at: 2026-12-06T06:38:32.397739Z
- Commit match: True
- Dirty: False
- Patch null: True
- SHA256: 33E2EABFF35B8721A36EF876427114BD5649398AD8EB98F90C66B835E45821C7

## rate_limit_results.json
- Source: measured
- Component: rate_limiter
- Run ID: 1ffe8d1de89e4c29a56d27fae9d13734
- Measured at: 2026-12-06T06:38:32.397739Z
- Commit match: True
- Dirty: False
- Patch null: True
- SHA256: A586876EF2D05D078D78E0E0AD7DB62BCAFBA5B9718A1083B46A5B03F3915BAE
- p95_ms: 0.0159

## replay_results.json
- Source: simulation
- Component: simulation
- Run ID: 1ffe8d1de89e4c29a56d27fae9d13734
- Measured at: 2026-12-06T06:38:32.397739Z
- Commit match: True
- Dirty: False
- Patch null: True
- SHA256: A3661B87ACE8BD34029C504196989AC9E58D666B07663D9CAD845DC38FF83D95

