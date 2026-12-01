"""Initial SQL-first V3 baseline (DB-01 approval required before adoption)."""
from alembic import op, context
from sqlalchemy import text

revision = "0001_schema_v3"
down_revision = None
branch_labels = None
depends_on = None

# Frozen copy of the canonical DDL; no GRANT, role switch or transaction wrapper.
DDL = (
    "CREATE TABLE public.users (\n    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,\n    username varchar(50) NOT NULL UNIQUE,\n    email varchar(254) NOT NULL UNIQUE,\n    password_hash text NOT NULL,\n    role varchar(20) NOT NULL DEFAULT 'user',\n    created_at timestamptz NOT NULL DEFAULT now(),\n    updated_at timestamptz NOT NULL DEFAULT now(),\n    CONSTRAINT ck_users_username CHECK (username ~ '^[a-z0-9_]{3,50}$'),\n    CONSTRAINT ck_users_email_normalized CHECK (email <> '' AND email = lower(btrim(email))),\n    CONSTRAINT ck_users_password_hash CHECK (length(password_hash) > 0),\n    CONSTRAINT ck_users_role CHECK (role IN ('user', 'admin'))\n);",
    "-- Missing credential row is equivalent to DISABLED. A disabled row may also exist.\n-- status is the single source of truth; do not duplicate a flag in users.\nCREATE TABLE public.totp_credentials (\n    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,\n    user_id bigint NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE CASCADE,\n    status varchar(16) NOT NULL DEFAULT 'DISABLED',\n    encrypted_secret text,\n    digits integer NOT NULL DEFAULT 6,\n    period integer NOT NULL DEFAULT 30,\n    algorithm varchar(16) NOT NULL DEFAULT 'SHA1',\n    pending_expires_at timestamptz,\n    last_used_time_step bigint,\n    verified_at timestamptz,\n    created_at timestamptz NOT NULL DEFAULT now(),\n    updated_at timestamptz NOT NULL DEFAULT now(),\n    CONSTRAINT ck_totp_status CHECK (status IN ('DISABLED', 'PENDING', 'ENABLED')),\n    CONSTRAINT ck_totp_parameters CHECK (digits = 6 AND period = 30 AND algorithm = 'SHA1'),\n    CONSTRAINT ck_totp_step CHECK (last_used_time_step >= 0),\n    CONSTRAINT ck_totp_secret_nonempty CHECK (encrypted_secret IS NULL OR length(encrypted_secret) > 0),\n    CONSTRAINT ck_totp_lifecycle CHECK (\n        (status = 'DISABLED' AND encrypted_secret IS NULL AND pending_expires_at IS NULL\n          AND last_used_time_step IS NULL AND verified_at IS NULL)\n        OR (status = 'PENDING' AND encrypted_secret IS NOT NULL AND pending_expires_at IS NOT NULL\n          AND last_used_time_step IS NULL AND verified_at IS NULL)\n        OR (status = 'ENABLED' AND encrypted_secret IS NOT NULL AND pending_expires_at IS NULL\n          AND last_used_time_step IS NOT NULL AND verified_at IS NOT NULL)\n    )\n);",
    "-- The public API challenge_id is an opaque random token, not this integer PK.\n-- Only its SHA-256 hex digest is persisted. Service enforces TTL and one-time use.\nCREATE TABLE public.auth_challenges (\n    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,\n    user_id bigint NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,\n    token_digest char(64) NOT NULL UNIQUE,\n    purpose varchar(24) NOT NULL DEFAULT 'LOGIN_OTP',\n    created_at timestamptz NOT NULL DEFAULT now(),\n    expires_at timestamptz NOT NULL DEFAULT (now() + interval '120 seconds'),\n    consumed_at timestamptz,\n    revoked_at timestamptz,\n    -- DB-REV-02: target key for the same-user composite FK.\n    CONSTRAINT uq_challenges_id_user UNIQUE (id, user_id),\n    CONSTRAINT ck_challenge_digest CHECK (token_digest ~ '^[0-9a-f]{64}$'),\n    CONSTRAINT ck_challenge_purpose CHECK (purpose = 'LOGIN_OTP'),\n    CONSTRAINT ck_challenge_expiry CHECK (expires_at > created_at),\n    CONSTRAINT ck_challenge_consumed CHECK (consumed_at IS NULL OR (consumed_at >= created_at AND consumed_at < expires_at)),\n    CONSTRAINT ck_challenge_revoked CHECK (revoked_at IS NULL OR revoked_at >= created_at),\n    CONSTRAINT ck_challenge_terminal CHECK (consumed_at IS NULL OR revoked_at IS NULL)\n);",
    'CREATE INDEX ix_challenges_user ON public.auth_challenges(user_id);',
    'CREATE INDEX ix_challenges_expiry ON public.auth_challenges(expires_at);',
    '-- DB-REV-01: expired challenges still count as open until revoked/consumed.\n-- Service must revoke old open challenges in the same transaction before insert.\nCREATE UNIQUE INDEX uq_challenges_one_open_per_user\nON public.auth_challenges(user_id)\nWHERE consumed_at IS NULL AND revoked_at IS NULL;',
    "-- Service validates consumed_at, purpose, expiry and credential state before issuing a session.\n-- Retain referenced challenges; remove sessions before challenge cleanup when necessary.\nCREATE TABLE public.sessions (\n    token_digest char(64) PRIMARY KEY,\n    user_id bigint NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,\n    -- DB-REV-02: NULL = password session; non-NULL = challenge evidence.\n    auth_challenge_id bigint,\n    created_at timestamptz NOT NULL DEFAULT now(),\n    expires_at timestamptz NOT NULL DEFAULT (now() + interval '8 hours'),\n    revoked_at timestamptz,\n    CONSTRAINT ck_sessions_digest CHECK (token_digest ~ '^[0-9a-f]{64}$'),\n    CONSTRAINT uq_sessions_auth_challenge UNIQUE (auth_challenge_id),\n    CONSTRAINT fk_sessions_challenge_user\n        FOREIGN KEY (auth_challenge_id, user_id)\n        REFERENCES public.auth_challenges(id, user_id)\n        MATCH SIMPLE ON DELETE NO ACTION ON UPDATE NO ACTION,\n    CONSTRAINT ck_sessions_expiry CHECK (expires_at > created_at),\n    CONSTRAINT ck_sessions_revoked CHECK (revoked_at IS NULL OR revoked_at >= created_at)\n);",
    'CREATE INDEX ix_sessions_user ON public.sessions(user_id);',
    'CREATE INDEX ix_sessions_expiry ON public.sessions(expires_at);',
    "-- One record per password/OTP/enrollment verification request, including blocked requests.\n-- identifier_digest is optional; prefer HMAC of normalized input with a separate server key.\nCREATE TABLE public.login_attempts (\n    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,\n    user_id bigint REFERENCES public.users(id) ON DELETE SET NULL,\n    identifier_digest char(64),\n    attempt_type varchar(24) NOT NULL,\n    outcome varchar(24) NOT NULL,\n    ip_address inet,\n    request_id uuid NOT NULL,\n    attempted_at timestamptz NOT NULL DEFAULT now(),\n    -- DB-REV-04: one row per request and attempt type.\n    CONSTRAINT uq_attempt_request_type UNIQUE (request_id, attempt_type),\n    CONSTRAINT ck_attempt_identifier CHECK (identifier_digest IS NULL OR identifier_digest ~ '^[0-9a-f]{64}$'),\n    CONSTRAINT ck_attempt_type CHECK (attempt_type IN ('PASSWORD', 'OTP', 'ENROLLMENT')),\n    CONSTRAINT ck_attempt_outcome CHECK (outcome IN ('SUCCESS', 'FAILED', 'BLOCKED'))\n);",
    'CREATE INDEX ix_attempt_user_type_time ON public.login_attempts(user_id, attempt_type, attempted_at DESC);',
    'CREATE INDEX ix_attempt_ip_type_time ON public.login_attempts(ip_address, attempt_type, attempted_at DESC);',
    'CREATE INDEX ix_attempt_identifier_time ON public.login_attempts(identifier_digest, attempted_at DESC);',
    'CREATE INDEX ix_attempt_time ON public.login_attempts(attempted_at);',
    "-- Security events, not a second copy of every login attempt. Never store raw secrets.\nCREATE TABLE public.security_logs (\n    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,\n    user_id bigint REFERENCES public.users(id) ON DELETE SET NULL,\n    event_type varchar(64) NOT NULL,\n    outcome varchar(24) NOT NULL,\n    reason varchar(100),\n    ip_address inet,\n    request_id uuid,\n    created_at timestamptz NOT NULL DEFAULT now(),\n    CONSTRAINT ck_log_event CHECK (event_type ~ '^[A-Z][A-Z0-9_]{0,63}$'),\n    CONSTRAINT ck_log_outcome CHECK (outcome IN ('SUCCESS', 'FAILED', 'BLOCKED', 'INFO')),\n    CONSTRAINT ck_log_reason CHECK (reason IS NULL OR reason ~ '^[A-Z][A-Z0-9_]{0,99}$')\n);",
    'CREATE INDEX ix_security_user_event_time ON public.security_logs(user_id, event_type, created_at DESC);',
    'CREATE INDEX ix_security_ip_event_time ON public.security_logs(ip_address, event_type, created_at DESC);',
    'CREATE INDEX ix_security_request ON public.security_logs(request_id);',
    'CREATE INDEX ix_security_time ON public.security_logs(created_at);',
    "-- scope_key namespace: user:<id>, identifier:<keyed digest>, ip:<canonical IP>.\n-- Fixed window starting at first failure; no FK because anonymous inputs/IP are supported.\nCREATE TABLE public.rate_limit_states (\n    scope varchar(24) NOT NULL,\n    scope_key varchar(128) NOT NULL,\n    failed_count integer NOT NULL DEFAULT 0,\n    window_started_at timestamptz,\n    blocked_until timestamptz,\n    updated_at timestamptz NOT NULL DEFAULT now(),\n    PRIMARY KEY (scope, scope_key),\n    -- DB-REV-03: independent ENROLLMENT scope; TV4/TV5 policy approval pending.\n    CONSTRAINT ck_rate_scope CHECK (scope IN ('PASSWORD', 'OTP', 'ENROLLMENT')),\n    CONSTRAINT ck_rate_key CHECK (scope_key ~ '^(user|identifier|ip):.+$'),\n    CONSTRAINT ck_rate_count CHECK (failed_count >= 0),\n    CONSTRAINT ck_rate_window CHECK ((failed_count = 0 AND window_started_at IS NULL) OR (failed_count > 0 AND window_started_at IS NOT NULL)),\n    CONSTRAINT ck_rate_block CHECK (blocked_until IS NULL OR (failed_count > 0 AND window_started_at IS NOT NULL AND blocked_until >= window_started_at))\n);",
    'CREATE INDEX ix_rate_updated ON public.rate_limit_states(updated_at);',
    'CREATE FUNCTION public.secureauth_v2_touch_updated_at() RETURNS trigger\nLANGUAGE plpgsql SET search_path = pg_catalog AS $$\nBEGIN\n    NEW.updated_at := statement_timestamp();\n    RETURN NEW;\nEND;\n$$;',
    'CREATE TRIGGER trg_users_updated BEFORE UPDATE ON public.users\nFOR EACH ROW EXECUTE FUNCTION public.secureauth_v2_touch_updated_at();',
    'CREATE TRIGGER trg_totp_updated BEFORE UPDATE ON public.totp_credentials\nFOR EACH ROW EXECUTE FUNCTION public.secureauth_v2_touch_updated_at();',
    'CREATE TRIGGER trg_rate_updated BEFORE UPDATE ON public.rate_limit_states\nFOR EACH ROW EXECUTE FUNCTION public.secureauth_v2_touch_updated_at();',
)


def upgrade():
    if not context.is_offline_mode():
        connection = op.get_bind()
        occupied = connection.scalar(text("""
            SELECT EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relname <> 'alembic_version'
                  AND NOT EXISTS (SELECT 1 FROM pg_index i JOIN pg_class t ON t.oid=i.indrelid
                                  WHERE i.indexrelid=c.oid AND t.relname='alembic_version'
                                    AND t.relnamespace=n.oid)
                UNION ALL
                SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname='public'
                UNION ALL
                SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
                WHERE n.nspname='public' AND t.typname NOT IN ('alembic_version','_alembic_version')
            )
        """))
        if occupied:
            raise RuntimeError("Public schema is occupied; verify and stamp existing V3 instead.")
    for statement in DDL:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Initial V3 downgrade intentionally blocked: it would delete application tables and data.")
