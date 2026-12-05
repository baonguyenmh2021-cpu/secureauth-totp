# TV6 — BE-05 Database Acceptance: Technical Review

- Ngày báo cáo: 05/12/2026 ICT. Owner: TV6 (Trúc); phối hợp TV2, TV4, TV5, TV1 và TV3 consumer.
- Branch `feature/database-setup`, baseline `da6e8e9bd85f126e6ad3334fba9cc22cf0a7737e`.
- Technical QA: PASS theo log local người triển khai cung cấp. Formal owner approval, commit/PR/merge: PENDING tại thời điểm lập báo cáo.

## 1. Phạm vi và kết quả

| Bước | Kết quả |
|---|---|
| BE-05.1–2 | Source audit; TV6 worktree fast-forward đúng baseline, clean trước sửa |
| BE-05.3 | Python 3.11.9, PostgreSQL 18.6, DB/role/config/ORM/pip check PASS |
| BE-05.4 | SQL/frozen DDL, ORM/physical, runtime fingerprint PASS |
| BE-05.5 | Required access PASS; 4 permission findings OPEN |
| BE-05.6 | Single Engine, session lifecycle, READ COMMITTED, pool return PASS |
| BE-05.7 | 12 integration + 5 concurrency = 17 PASS; QA inventory unchanged |
| BE-05.8 | Revision graph/current state audit PASS; both UNVERSIONED |
| BE-05.9.1 | 1185 collected, 1185 passed, 1 warning; source/catalog inventory unchanged |
| BE-05.9.2–10 | Documentation, review, commit/PR/merge cần xác minh tiếp |

Source duy nhất thay đổi trước QA: `backend/app/database/connection.py`, -24 dòng. Bỏ khai báo Engine/hàm health trùng, giữ cấu hình hiệu lực: READ COMMITTED, pre-ping True, pool_size 5, max_overflow 10, pool_timeout 30, echo False. Không đổi session.py, models, DDL, migration, dependency, security keys, API nghiệp vụ hoặc activation policy. Pool tối đa 15 checkout/Engine theo cấu hình, không phải kết quả load test. `get_db` rollback khi lỗi, close, không tự commit.

## 2. Schema và hành vi

Runtime: 7 tables, 55 columns, 5 identity, 18 TIMESTAMPTZ; type/nullability/PK PASS. Frozen DDL 25 statements khớp theo thứ tự với canonical SQL. Fingerprint runtime so với schema tham chiếu rollback-only QA: 87 constraints, 28 indexes, 3 triggers, 1 function, 5 sequences PASS. Không đồng nhất kiểm tra metadata ORM với chứng minh mọi biểu thức constraint/default tương đương.

17 test DB xác nhận các trường hợp được chọn của DB-REV-01–04, update triggers, rollback/savepoint và 5 tình huống concurrency (challenge uniqueness/consume, replay step, session uniqueness, counter increment). Đây không phải kiểm thử riêng mọi constraint/index hay formal approval DB-REV. Full regression giữ nguyên 1185 cases so với BE-04; không cộng 17 test overlap.

## 3. Permission findings

| ID đề xuất | Quan sát | Hướng xử lý / trạng thái |
|---|---|---|
| DB-F01 | Runtime role CREATE trên public | Review thu hẹp DDL; OPEN |
| DB-F02 | Runtime role owner 7 bảng (và 5 sequences) | Review owner NOLOGIN và runtime grants; OPEN |
| DB-F03 | Runtime role TRUNCATE 7 bảng | Review loại quyền dư thừa cùng ownership; OPEN |
| DB-F04 | Runtime/QA dùng chung login role | Review tách role và DB access; OPEN |

Runtime không có database CREATE, không sở hữu database, không có privileged membership được phát hiện; CRUD 7/7, PUBLIC object grants 0 trong phạm vi audit. QA có CREATE trên database; 7 bảng public tồn tại, không đọc nội dung hay xóa. Findings không phải bằng chứng đã bị khai thác. Audit chưa bao phủ toàn bộ ACL cấp cột/default privileges/đường thừa hưởng. Không thực hiện GRANT/REVOKE/ALTER ROLE/ownership. Phương án hardening trước Freeze là đề xuất, chưa phê duyệt.

## 4. Migration adoption

Head/base `0001_schema_v3`, một revision, down_revision None. Runtime và QA đều có public schema occupied, không có `alembic_version`, current NONE. Không upgrade trên schema hiện hữu; không stamp. Runtime fingerprint PASS; QA public chỉ kiểm inventory bảng. Fresh migration end-to-end, backup/restore, TV6/DB-01 approval và post-stamp verification chưa nghiệm thu. Fresh migration cần môi trường trống riêng được phép; không xóa 7 bảng QA hiện có.

## 5. Review gates

| Gate | Trạng thái |
|---|---|
| DB-01 / REV-02 / REV-03 | Formal approval PENDING |
| DB-F01–04 | OPEN; quyết định hardening PENDING |
| Fresh migration / backup / restore / adoption | PENDING; stamp NOT AUTHORIZED |
| AR-13 (BE-04) | Có evidence DB technical QA; formal acceptance/migration decision PENDING |
| AR-12 / DR-05 / AR-14 | PENDING; Activation Guard CLOSED theo BE-04 policy |
| TV1/TV2/TV4/TV5/TV6 owner review | PENDING formal sign-off |
| TV3 consumer contract / real authenticator demo / Group E / deployment / Freeze | Chưa nghiệm thu trong BE-05 |

Evidence: [BE-05 regression](../../evidence/be05/be05_regression_20261205.md). Technical QA PASS WITH OPEN REVIEW CONDITIONS; không tuyên bố production readiness hoặc cho phép rollout. Không sửa DB, migration hay guard để đóng review.
