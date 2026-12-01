-- SecureAuth-TOTP | PostgreSQL 18 | SQL First | Schema V3
-- Ban trien khai database ung dung secureauth_app (khong phai secureauth_test).
-- Mo pgAdmin Query Tool tai database secureauth_app bang tai khoan postgres.
-- Chay toan bo file mot lan. Chi dung de khoi tao schema moi, chua co cac bang nay.
-- Khong DROP, TRUNCATE, seed data, hay thay doi database khac.
-- DB-REV-01..04 duoc giu nguyen; DB-01/REV-02/03 chua co xac nhan owner day du.
-- Chua kiem thu runtime; khong tu y chay Alembic upgrade tren schema da tao.

BEGIN;

-- Bao ve duy nhat: khong cap quyen hay tao bang nham database.
DO $$
BEGIN
    IF current_database() <> 'secureauth_app' THEN
        RAISE EXCEPTION 'Open database secureauth_app in pgAdmin first (current: %).', current_database();
    END IF;
END;
$$;

-- postgres cap quyen tao doi tuong cho role Backend trong database hien tai.
-- Cac bang, identity sequence va function moi se thuoc secureauth_app.
GRANT USAGE, CREATE ON SCHEMA public TO secureauth_app;
SET LOCAL ROLE secureauth_app;

CREATE TABLE public.users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username varchar(50) NOT NULL UNIQUE,
    email varchar(254) NOT NULL UNIQUE,
    password_hash text NOT NULL,
    role varchar(20) NOT NULL DEFAULT 'user',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_users_username CHECK (username ~ '^[a-z0-9_]{3,50}$'),
    CONSTRAINT ck_users_email_normalized CHECK (email <> '' AND email = lower(btrim(email))),
    CONSTRAINT ck_users_password_hash CHECK (length(password_hash) > 0),
    CONSTRAINT ck_users_role CHECK (role IN ('user', 'admin'))
);

-- Missing credential row is equivalent to DISABLED. A disabled row may also exist.
-- status is the single source of truth; do not duplicate a flag in users.
CREATE TABLE public.totp_credentials (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE CASCADE,
    status varchar(16) NOT NULL DEFAULT 'DISABLED',
    encrypted_secret text,
    digits integer NOT NULL DEFAULT 6,
    period integer NOT NULL DEFAULT 30,
    algorithm varchar(16) NOT NULL DEFAULT 'SHA1',
    pending_expires_at timestamptz,
    last_used_time_step bigint,
    verified_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_totp_status CHECK (status IN ('DISABLED', 'PENDING', 'ENABLED')),
    CONSTRAINT ck_totp_parameters CHECK (digits = 6 AND period = 30 AND algorithm = 'SHA1'),
    CONSTRAINT ck_totp_step CHECK (last_used_time_step >= 0),
    CONSTRAINT ck_totp_secret_nonempty CHECK (encrypted_secret IS NULL OR length(encrypted_secret) > 0),
    CONSTRAINT ck_totp_lifecycle CHECK (
        (status = 'DISABLED' AND encrypted_secret IS NULL AND pending_expires_at IS NULL
          AND last_used_time_step IS NULL AND verified_at IS NULL)
        OR (status = 'PENDING' AND encrypted_secret IS NOT NULL AND pending_expires_at IS NOT NULL
          AND last_used_time_step IS NULL AND verified_at IS NULL)
        OR (status = 'ENABLED' AND encrypted_secret IS NOT NULL AND pending_expires_at IS NULL
          AND last_used_time_step IS NOT NULL AND verified_at IS NOT NULL)
    )
);

-- The public API challenge_id is an opaque random token, not this integer PK.
-- Only its SHA-256 hex digest is persisted. Service enforces TTL and one-time use.
CREATE TABLE public.auth_challenges (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    token_digest char(64) NOT NULL UNIQUE,
    purpose varchar(24) NOT NULL DEFAULT 'LOGIN_OTP',
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '120 seconds'),
    consumed_at timestamptz,
    revoked_at timestamptz,
    -- DB-REV-02: target key for the same-user composite FK.
    CONSTRAINT uq_challenges_id_user UNIQUE (id, user_id),
    CONSTRAINT ck_challenge_digest CHECK (token_digest ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_challenge_purpose CHECK (purpose = 'LOGIN_OTP'),
    CONSTRAINT ck_challenge_expiry CHECK (expires_at > created_at),
    CONSTRAINT ck_challenge_consumed CHECK (consumed_at IS NULL OR (consumed_at >= created_at AND consumed_at < expires_at)),
    CONSTRAINT ck_challenge_revoked CHECK (revoked_at IS NULL OR revoked_at >= created_at),
    CONSTRAINT ck_challenge_terminal CHECK (consumed_at IS NULL OR revoked_at IS NULL)
);
CREATE INDEX ix_challenges_user ON public.auth_challenges(user_id);
CREATE INDEX ix_challenges_expiry ON public.auth_challenges(expires_at);
-- DB-REV-01: expired challenges still count as open until revoked/consumed.
-- Service must revoke old open challenges in the same transaction before insert.
CREATE UNIQUE INDEX uq_challenges_one_open_per_user
ON public.auth_challenges(user_id)
WHERE consumed_at IS NULL AND revoked_at IS NULL;

-- Service validates consumed_at, purpose, expiry and credential state before issuing a session.
-- Retain referenced challenges; remove sessions before challenge cleanup when necessary.
CREATE TABLE public.sessions (
    token_digest char(64) PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    -- DB-REV-02: NULL = password session; non-NULL = challenge evidence.
    auth_challenge_id bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '8 hours'),
    revoked_at timestamptz,
    CONSTRAINT ck_sessions_digest CHECK (token_digest ~ '^[0-9a-f]{64}$'),
    CONSTRAINT uq_sessions_auth_challenge UNIQUE (auth_challenge_id),
    CONSTRAINT fk_sessions_challenge_user
        FOREIGN KEY (auth_challenge_id, user_id)
        REFERENCES public.auth_challenges(id, user_id)
        MATCH SIMPLE ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT ck_sessions_expiry CHECK (expires_at > created_at),
    CONSTRAINT ck_sessions_revoked CHECK (revoked_at IS NULL OR revoked_at >= created_at)
);
CREATE INDEX ix_sessions_user ON public.sessions(user_id);
CREATE INDEX ix_sessions_expiry ON public.sessions(expires_at);

-- One record per password/OTP/enrollment verification request, including blocked requests.
-- identifier_digest is optional; prefer HMAC of normalized input with a separate server key.
CREATE TABLE public.login_attempts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint REFERENCES public.users(id) ON DELETE SET NULL,
    identifier_digest char(64),
    attempt_type varchar(24) NOT NULL,
    outcome varchar(24) NOT NULL,
    ip_address inet,
    request_id uuid NOT NULL,
    attempted_at timestamptz NOT NULL DEFAULT now(),
    -- DB-REV-04: one row per request and attempt type.
    CONSTRAINT uq_attempt_request_type UNIQUE (request_id, attempt_type),
    CONSTRAINT ck_attempt_identifier CHECK (identifier_digest IS NULL OR identifier_digest ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_attempt_type CHECK (attempt_type IN ('PASSWORD', 'OTP', 'ENROLLMENT')),
    CONSTRAINT ck_attempt_outcome CHECK (outcome IN ('SUCCESS', 'FAILED', 'BLOCKED'))
);
CREATE INDEX ix_attempt_user_type_time ON public.login_attempts(user_id, attempt_type, attempted_at DESC);
CREATE INDEX ix_attempt_ip_type_time ON public.login_attempts(ip_address, attempt_type, attempted_at DESC);
CREATE INDEX ix_attempt_identifier_time ON public.login_attempts(identifier_digest, attempted_at DESC);
CREATE INDEX ix_attempt_time ON public.login_attempts(attempted_at);

-- Security events, not a second copy of every login attempt. Never store raw secrets.
CREATE TABLE public.security_logs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint REFERENCES public.users(id) ON DELETE SET NULL,
    event_type varchar(64) NOT NULL,
    outcome varchar(24) NOT NULL,
    reason varchar(100),
    ip_address inet,
    request_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_log_event CHECK (event_type ~ '^[A-Z][A-Z0-9_]{0,63}$'),
    CONSTRAINT ck_log_outcome CHECK (outcome IN ('SUCCESS', 'FAILED', 'BLOCKED', 'INFO')),
    CONSTRAINT ck_log_reason CHECK (reason IS NULL OR reason ~ '^[A-Z][A-Z0-9_]{0,99}$')
);
CREATE INDEX ix_security_user_event_time ON public.security_logs(user_id, event_type, created_at DESC);
CREATE INDEX ix_security_ip_event_time ON public.security_logs(ip_address, event_type, created_at DESC);
CREATE INDEX ix_security_request ON public.security_logs(request_id);
CREATE INDEX ix_security_time ON public.security_logs(created_at);

-- scope_key namespace: user:<id>, identifier:<keyed digest>, ip:<canonical IP>.
-- Fixed window starting at first failure; no FK because anonymous inputs/IP are supported.
CREATE TABLE public.rate_limit_states (
    scope varchar(24) NOT NULL,
    scope_key varchar(128) NOT NULL,
    failed_count integer NOT NULL DEFAULT 0,
    window_started_at timestamptz,
    blocked_until timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (scope, scope_key),
    -- DB-REV-03: independent ENROLLMENT scope; TV4/TV5 policy approval pending.
    CONSTRAINT ck_rate_scope CHECK (scope IN ('PASSWORD', 'OTP', 'ENROLLMENT')),
    CONSTRAINT ck_rate_key CHECK (scope_key ~ '^(user|identifier|ip):.+$'),
    CONSTRAINT ck_rate_count CHECK (failed_count >= 0),
    CONSTRAINT ck_rate_window CHECK ((failed_count = 0 AND window_started_at IS NULL) OR (failed_count > 0 AND window_started_at IS NOT NULL)),
    CONSTRAINT ck_rate_block CHECK (blocked_until IS NULL OR (failed_count > 0 AND window_started_at IS NOT NULL AND blocked_until >= window_started_at))
);
CREATE INDEX ix_rate_updated ON public.rate_limit_states(updated_at);

CREATE FUNCTION public.secureauth_v2_touch_updated_at() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    NEW.updated_at := statement_timestamp();
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_users_updated BEFORE UPDATE ON public.users
FOR EACH ROW EXECUTE FUNCTION public.secureauth_v2_touch_updated_at();
CREATE TRIGGER trg_totp_updated BEFORE UPDATE ON public.totp_credentials
FOR EACH ROW EXECUTE FUNCTION public.secureauth_v2_touch_updated_at();
CREATE TRIGGER trg_rate_updated BEFORE UPDATE ON public.rate_limit_states
FOR EACH ROW EXECUTE FUNCTION public.secureauth_v2_touch_updated_at();

COMMIT;
