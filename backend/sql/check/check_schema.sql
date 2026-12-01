-- SecureAuth-TOTP | Sprint 04 | Read-only schema verification
-- Run in secureauth_app as secureauth_app or postgres. No data writes or DDL.
-- Expected contract derived from secureauth_schema_v3_app.sql.
BEGIN READ ONLY;
SELECT current_database() AS database_name, current_user AS login_role;

-- 1. Column names, SQL types, nullability and identity generation.
WITH expected(table_name, column_name, sql_type, not_null, identity_kind) AS (VALUES
    ('users', 'id', 'bigint', true, 'a'),
    ('users', 'username', 'character varying(50)', true, ''),
    ('users', 'email', 'character varying(254)', true, ''),
    ('users', 'password_hash', 'text', true, ''),
    ('users', 'role', 'character varying(20)', true, ''),
    ('users', 'created_at', 'timestamp with time zone', true, ''),
    ('users', 'updated_at', 'timestamp with time zone', true, ''),
    ('totp_credentials', 'id', 'bigint', true, 'a'),
    ('totp_credentials', 'user_id', 'bigint', true, ''),
    ('totp_credentials', 'status', 'character varying(16)', true, ''),
    ('totp_credentials', 'encrypted_secret', 'text', false, ''),
    ('totp_credentials', 'digits', 'integer', true, ''),
    ('totp_credentials', 'period', 'integer', true, ''),
    ('totp_credentials', 'algorithm', 'character varying(16)', true, ''),
    ('totp_credentials', 'pending_expires_at', 'timestamp with time zone', false, ''),
    ('totp_credentials', 'last_used_time_step', 'bigint', false, ''),
    ('totp_credentials', 'verified_at', 'timestamp with time zone', false, ''),
    ('totp_credentials', 'created_at', 'timestamp with time zone', true, ''),
    ('totp_credentials', 'updated_at', 'timestamp with time zone', true, ''),
    ('auth_challenges', 'id', 'bigint', true, 'a'),
    ('auth_challenges', 'user_id', 'bigint', true, ''),
    ('auth_challenges', 'token_digest', 'character(64)', true, ''),
    ('auth_challenges', 'purpose', 'character varying(24)', true, ''),
    ('auth_challenges', 'created_at', 'timestamp with time zone', true, ''),
    ('auth_challenges', 'expires_at', 'timestamp with time zone', true, ''),
    ('auth_challenges', 'consumed_at', 'timestamp with time zone', false, ''),
    ('auth_challenges', 'revoked_at', 'timestamp with time zone', false, ''),
    ('sessions', 'token_digest', 'character(64)', true, ''),
    ('sessions', 'user_id', 'bigint', true, ''),
    ('sessions', 'auth_challenge_id', 'bigint', false, ''),
    ('sessions', 'created_at', 'timestamp with time zone', true, ''),
    ('sessions', 'expires_at', 'timestamp with time zone', true, ''),
    ('sessions', 'revoked_at', 'timestamp with time zone', false, ''),
    ('login_attempts', 'id', 'bigint', true, 'a'),
    ('login_attempts', 'user_id', 'bigint', false, ''),
    ('login_attempts', 'identifier_digest', 'character(64)', false, ''),
    ('login_attempts', 'attempt_type', 'character varying(24)', true, ''),
    ('login_attempts', 'outcome', 'character varying(24)', true, ''),
    ('login_attempts', 'ip_address', 'inet', false, ''),
    ('login_attempts', 'request_id', 'uuid', true, ''),
    ('login_attempts', 'attempted_at', 'timestamp with time zone', true, ''),
    ('security_logs', 'id', 'bigint', true, 'a'),
    ('security_logs', 'user_id', 'bigint', false, ''),
    ('security_logs', 'event_type', 'character varying(64)', true, ''),
    ('security_logs', 'outcome', 'character varying(24)', true, ''),
    ('security_logs', 'reason', 'character varying(100)', false, ''),
    ('security_logs', 'ip_address', 'inet', false, ''),
    ('security_logs', 'request_id', 'uuid', false, ''),
    ('security_logs', 'created_at', 'timestamp with time zone', true, ''),
    ('rate_limit_states', 'scope', 'character varying(24)', true, ''),
    ('rate_limit_states', 'scope_key', 'character varying(128)', true, ''),
    ('rate_limit_states', 'failed_count', 'integer', true, ''),
    ('rate_limit_states', 'window_started_at', 'timestamp with time zone', false, ''),
    ('rate_limit_states', 'blocked_until', 'timestamp with time zone', false, ''),
    ('rate_limit_states', 'updated_at', 'timestamp with time zone', true, '')
), actual AS (
    SELECT c.relname::text AS table_name, a.attname::text AS column_name,
           format_type(a.atttypid, a.atttypmod) AS sql_type,
           a.attnotnull AS not_null, a.attidentity::text AS identity_kind
    FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
    JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind IN ('r','p')
      AND a.attnum>0 AND NOT a.attisdropped
), differences AS (
    SELECT coalesce(e.table_name,a.table_name) AS table_name,
           coalesce(e.column_name,a.column_name) AS column_name,
           e.sql_type AS expected_type, a.sql_type AS actual_type,
           e.not_null AS expected_not_null, a.not_null AS actual_not_null,
           e.identity_kind AS expected_identity, a.identity_kind AS actual_identity
    FROM expected e FULL JOIN actual a USING (table_name,column_name)
    WHERE (e.sql_type,e.not_null,e.identity_kind)
          IS DISTINCT FROM (a.sql_type,a.not_null,a.identity_kind)
)
SELECT 'COLUMNS (55)' AS check_name,
       CASE WHEN count(*)=0 THEN 'PASS' ELSE 'FAIL' END AS status,
       count(*) AS discrepancies, coalesce(jsonb_agg(to_jsonb(differences)),'[]'::jsonb) AS details
FROM differences;

-- 2. Constraint names, categories and validated status (not full expression equivalence).
WITH expected(table_name, constraint_name, kind) AS (VALUES
    ('users', 'users_pkey', 'p'),
    ('users', 'users_username_key', 'u'),
    ('users', 'users_email_key', 'u'),
    ('users', 'ck_users_username', 'c'),
    ('users', 'ck_users_email_normalized', 'c'),
    ('users', 'ck_users_password_hash', 'c'),
    ('users', 'ck_users_role', 'c'),
    ('totp_credentials', 'totp_credentials_pkey', 'p'),
    ('totp_credentials', 'totp_credentials_user_id_key', 'u'),
    ('totp_credentials', 'totp_credentials_user_id_fkey', 'f'),
    ('totp_credentials', 'ck_totp_status', 'c'),
    ('totp_credentials', 'ck_totp_parameters', 'c'),
    ('totp_credentials', 'ck_totp_step', 'c'),
    ('totp_credentials', 'ck_totp_secret_nonempty', 'c'),
    ('totp_credentials', 'ck_totp_lifecycle', 'c'),
    ('auth_challenges', 'auth_challenges_pkey', 'p'),
    ('auth_challenges', 'auth_challenges_user_id_fkey', 'f'),
    ('auth_challenges', 'auth_challenges_token_digest_key', 'u'),
    ('auth_challenges', 'uq_challenges_id_user', 'u'),
    ('auth_challenges', 'ck_challenge_digest', 'c'),
    ('auth_challenges', 'ck_challenge_purpose', 'c'),
    ('auth_challenges', 'ck_challenge_expiry', 'c'),
    ('auth_challenges', 'ck_challenge_consumed', 'c'),
    ('auth_challenges', 'ck_challenge_revoked', 'c'),
    ('auth_challenges', 'ck_challenge_terminal', 'c'),
    ('sessions', 'sessions_pkey', 'p'),
    ('sessions', 'sessions_user_id_fkey', 'f'),
    ('sessions', 'ck_sessions_digest', 'c'),
    ('sessions', 'uq_sessions_auth_challenge', 'u'),
    ('sessions', 'ck_sessions_expiry', 'c'),
    ('sessions', 'ck_sessions_revoked', 'c'),
    ('login_attempts', 'login_attempts_pkey', 'p'),
    ('login_attempts', 'login_attempts_user_id_fkey', 'f'),
    ('login_attempts', 'uq_attempt_request_type', 'u'),
    ('login_attempts', 'ck_attempt_identifier', 'c'),
    ('login_attempts', 'ck_attempt_type', 'c'),
    ('login_attempts', 'ck_attempt_outcome', 'c'),
    ('security_logs', 'security_logs_pkey', 'p'),
    ('security_logs', 'security_logs_user_id_fkey', 'f'),
    ('security_logs', 'ck_log_event', 'c'),
    ('security_logs', 'ck_log_outcome', 'c'),
    ('security_logs', 'ck_log_reason', 'c'),
    ('rate_limit_states', 'ck_rate_scope', 'c'),
    ('rate_limit_states', 'ck_rate_key', 'c'),
    ('rate_limit_states', 'ck_rate_count', 'c'),
    ('rate_limit_states', 'ck_rate_window', 'c'),
    ('rate_limit_states', 'ck_rate_block', 'c'),
    ('rate_limit_states', 'rate_limit_states_pkey', 'p')
), actual AS (
    SELECT t.relname::text AS table_name, c.conname::text AS constraint_name,
           c.contype::text AS kind, c.convalidated AS validated
    FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
    JOIN pg_namespace n ON n.oid=t.relnamespace
    WHERE n.nspname='public' AND c.contype IN ('p','u','f','c')
), differences AS (
    SELECT e.*, a.kind AS actual_kind, a.validated
    FROM expected e LEFT JOIN actual a USING (table_name,constraint_name)
    WHERE e.kind IS DISTINCT FROM a.kind OR a.validated IS DISTINCT FROM true
)
SELECT 'EXPECTED CONSTRAINTS (48)' AS check_name,
       CASE WHEN count(*)=0 THEN 'PASS' ELSE 'FAIL' END AS status,
       count(*) AS discrepancies, coalesce(jsonb_agg(to_jsonb(differences)),'[]'::jsonb) AS details
FROM differences;

-- 3. Explicit indexes: expected table, uniqueness, valid and ready.
WITH expected(table_name,index_name,is_unique) AS (VALUES
    ('auth_challenges', 'ix_challenges_user', false),
    ('auth_challenges', 'ix_challenges_expiry', false),
    ('auth_challenges', 'uq_challenges_one_open_per_user', true),
    ('sessions', 'ix_sessions_user', false),
    ('sessions', 'ix_sessions_expiry', false),
    ('login_attempts', 'ix_attempt_user_type_time', false),
    ('login_attempts', 'ix_attempt_ip_type_time', false),
    ('login_attempts', 'ix_attempt_identifier_time', false),
    ('login_attempts', 'ix_attempt_time', false),
    ('security_logs', 'ix_security_user_event_time', false),
    ('security_logs', 'ix_security_ip_event_time', false),
    ('security_logs', 'ix_security_request', false),
    ('security_logs', 'ix_security_time', false),
    ('rate_limit_states', 'ix_rate_updated', false)
), actual AS (
    SELECT t.relname::text AS table_name, x.relname::text AS index_name,
           i.indisunique AS is_unique, i.indisvalid AS valid, i.indisready AS ready
    FROM pg_index i JOIN pg_class t ON t.oid=i.indrelid
    JOIN pg_class x ON x.oid=i.indexrelid JOIN pg_namespace n ON n.oid=t.relnamespace
    WHERE n.nspname='public'
), differences AS (
    SELECT e.*, a.is_unique AS actual_unique, a.valid, a.ready
    FROM expected e LEFT JOIN actual a USING (table_name,index_name)
    WHERE e.is_unique IS DISTINCT FROM a.is_unique
       OR a.valid IS DISTINCT FROM true OR a.ready IS DISTINCT FROM true
)
SELECT 'EXPLICIT INDEXES (14)' AS check_name,
       CASE WHEN count(*)=0 THEN 'PASS' ELSE 'FAIL' END AS status,
       count(*) AS discrepancies, coalesce(jsonb_agg(to_jsonb(differences)),'[]'::jsonb) AS details
FROM differences;

-- 4. Trigger attachment, event, timing, enabled mode, function schema/name.
WITH expected(table_name,trigger_name) AS (VALUES
    ('users','trg_users_updated'),
    ('totp_credentials','trg_totp_updated'),
    ('rate_limit_states','trg_rate_updated')
), actual AS (
    SELECT t.relname::text AS table_name, g.tgname::text AS trigger_name,
           g.tgenabled::text AS enabled, g.tgtype::integer AS trigger_type,
           ns.nspname::text AS function_schema, p.proname::text AS function_name
    FROM pg_trigger g JOIN pg_class t ON t.oid=g.tgrelid
    JOIN pg_namespace n ON n.oid=t.relnamespace
    JOIN pg_proc p ON p.oid=g.tgfoid JOIN pg_namespace ns ON ns.oid=p.pronamespace
    WHERE n.nspname='public' AND NOT g.tgisinternal
), differences AS (
    SELECT e.*, a.enabled, a.trigger_type, a.function_schema, a.function_name
    FROM expected e LEFT JOIN actual a USING(table_name,trigger_name)
    WHERE a.enabled IS DISTINCT FROM 'O' OR a.trigger_type IS DISTINCT FROM 19
       OR a.function_schema IS DISTINCT FROM 'public'
       OR a.function_name IS DISTINCT FROM 'secureauth_v2_touch_updated_at'
)
SELECT 'UPDATE TRIGGERS (3)' AS check_name,
       CASE WHEN count(*)=0 THEN 'PASS' ELSE 'FAIL' END AS status,
       count(*) AS discrepancies, coalesce(jsonb_agg(to_jsonb(differences)),'[]'::jsonb) AS details
FROM differences;

-- 5. Inspect actual DB-REV definitions (manual review, not behavioral test).
SELECT 'REV-01' AS revision, pg_get_indexdef(i.indexrelid) AS definition
FROM pg_index i JOIN pg_class x ON x.oid=i.indexrelid
JOIN pg_namespace n ON n.oid=x.relnamespace
WHERE n.nspname='public' AND x.relname='uq_challenges_one_open_per_user';
SELECT CASE WHEN c.conname='ck_rate_scope' THEN 'REV-03'
            WHEN c.conname='uq_attempt_request_type' THEN 'REV-04' ELSE 'REV-02' END AS revision,
       c.conname AS object_name, pg_get_constraintdef(c.oid) AS definition
FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
JOIN pg_namespace n ON n.oid=t.relnamespace
WHERE n.nspname='public' AND c.conname IN ('uq_challenges_id_user','uq_sessions_auth_challenge',
    'fk_sessions_challenge_user','ck_rate_scope','uq_attempt_request_type')
ORDER BY revision,object_name;
SELECT pg_get_functiondef(p.oid) AS trigger_function_definition
FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
WHERE n.nspname='public' AND p.proname='secureauth_v2_touch_updated_at' AND p.pronargs=0;
ROLLBACK;
