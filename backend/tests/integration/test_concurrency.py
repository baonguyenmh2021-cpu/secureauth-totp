"""SecureAuth V3: concurrent PostgreSQL transaction contracts.

Only secureauth_test is allowed. Creates a unique, private QA schema and
commits its DDL so separate connections can see it. Drops only that schema
in finally. Never accesses the application database or existing public tables.
These tests exercise SQL primitives, not application services.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from time import monotonic, sleep
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from app.core.config import settings

TEST_DB = "secureauth_test"
TEST_ROLE = "secureauth_app"
SCHEMA_SQL = (
    Path(__file__).resolve().parents[2]
    / "sql" / "schema" / "secureauth_schema_v3_app.sql"
)


def digest():
    return uuid4().hex + uuid4().hex


def execute(conn, sql, **params):
    return conn.execute(text(sql), params)


def set_path(conn, schema):
    # schema is generated internally from uuid4().hex, not user input.
    assert schema.startswith("qa_con_") and len(schema) == 39
    conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", pg_catalog')
    conn.exec_driver_sql("SET LOCAL lock_timeout TO '8s'")
    conn.exec_driver_sql("SET LOCAL statement_timeout TO '12s'")


@pytest.fixture(scope="module")
def qa():
    url = settings.test_database_url
    if url.database != TEST_DB or settings.DB_NAME == TEST_DB:
        pytest.fail("Safety: use a separate secureauth_test database")
    engine = create_engine(url, isolation_level="READ COMMITTED", poolclass=NullPool)
    schema = "qa_con_" + uuid4().hex
    created = False
    try:
        with engine.begin() as conn:
            target = tuple(conn.execute(text("SELECT current_database(), current_user")).one())
            assert target == (TEST_DB, TEST_ROLE), target
            assert conn.scalar(text("SELECT has_database_privilege(current_user, current_database(), 'CREATE')"))
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
            set_path(conn, schema)
            source = SCHEMA_SQL.read_text(encoding="utf-8-sig")
            marker = "CREATE TABLE public.users ("
            assert source.count(marker) == 1 and source.rstrip().endswith("COMMIT;")
            ddl = source[source.index(marker):source.rindex("COMMIT;")]
            ddl = ddl.replace("public.", f'"{schema}".')
            with conn.connection.driver_connection.cursor() as cursor:
                cursor.execute(ddl, prepare=False)
                while cursor.nextset():
                    pass
            tables = set(execute(conn, "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname=:s", s=schema).scalars())
            assert tables == {"users", "totp_credentials", "auth_challenges", "sessions", "login_attempts", "security_logs", "rate_limit_states"}
        created = True
        yield engine, schema
    finally:
        try:
            if created:
                with engine.begin() as conn:
                    assert tuple(conn.execute(text("SELECT current_database(), current_user")).one()) == (TEST_DB, TEST_ROLE)
                    owner = execute(conn, "SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname=:s", s=schema).scalar_one()
                    assert owner == TEST_ROLE
                    # Only the randomly named schema created by this fixture.
                    conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        finally:
            engine.dispose()


def make_user(conn):
    name = "qa_" + uuid4().hex
    return execute(conn, "INSERT INTO users(username,email,password_hash) VALUES (:n,:e,'qa-placeholder') RETURNING id", n=name, e=name+"@example.com").scalar_one()


def make_challenge(conn, uid, consumed=False):
    return execute(conn, "INSERT INTO auth_challenges(user_id,token_digest,consumed_at) VALUES (:u,:d,CASE WHEN :consumed THEN now() ELSE NULL END) RETURNING id", u=uid, d=digest(), consumed=consumed).scalar_one()


def race(qa, sql_a, args_a, sql_b, args_b):
    """Hold A's write, prove B is blocked by A, commit A, observe B's result."""
    engine, schema = qa
    ready = Queue()

    def contender():
        try:
            with engine.begin() as conn:
                set_path(conn, schema)
                ready.put(conn.scalar(text("SELECT pg_backend_pid()")))
                result = execute(conn, sql_b, **args_b).rowcount
            return ("ok", result)
        except IntegrityError as exc:
            return ("constraint", exc.orig.diag.constraint_name)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with engine.connect() as first:
            tx = first.begin()
            try:
                set_path(first, schema)
                first_pid = first.scalar(text("SELECT pg_backend_pid()"))
                count_a = execute(first, sql_a, **args_a).rowcount
                future = pool.submit(contender)
                second_pid = ready.get(timeout=5)
                deadline = monotonic() + 4
                blocked = False
                while monotonic() < deadline:
                    blockers = execute(first, "SELECT pg_blocking_pids(:pid)", pid=second_pid).scalar_one()
                    if first_pid in blockers:
                        blocked = True
                        break
                    if future.done():
                        break
                    sleep(0.02)
                assert blocked, "Second connection did not wait for first transaction"
                tx.commit()
            finally:
                if tx.is_active:
                    tx.rollback()
            outcome = future.result(timeout=15)
    return count_a, outcome


def test_con01_one_open_challenge(qa):
    engine, schema = qa
    with engine.begin() as conn:
        set_path(conn, schema)
        uid = make_user(conn)
    sql = "INSERT INTO auth_challenges(user_id,token_digest) VALUES (:u,:d)"
    assert race(qa, sql, {"u":uid,"d":digest()}, sql, {"u":uid,"d":digest()}) == (1, ("constraint", "uq_challenges_one_open_per_user"))
    with engine.begin() as conn:
        set_path(conn, schema)
        assert execute(conn, "SELECT count(*) FROM auth_challenges WHERE user_id=:u AND consumed_at IS NULL AND revoked_at IS NULL", u=uid).scalar_one() == 1


def test_con02_consume_challenge_once(qa):
    engine, schema = qa
    with engine.begin() as conn:
        set_path(conn, schema)
        uid = make_user(conn)
        cid = make_challenge(conn, uid)
    sql = """UPDATE auth_challenges SET consumed_at=statement_timestamp()
        WHERE id=:id AND purpose='LOGIN_OTP' AND consumed_at IS NULL
          AND revoked_at IS NULL AND expires_at>statement_timestamp()"""
    assert race(qa, sql, {"id":cid}, sql, {"id":cid}) == (1, ("ok", 0))


def test_con03_reject_same_totp_step(qa):
    engine, schema = qa
    with engine.begin() as conn:
        set_path(conn, schema)
        uid = make_user(conn)
        execute(conn, """INSERT INTO totp_credentials(user_id,status,encrypted_secret,last_used_time_step,verified_at)
            VALUES (:u,'ENABLED','qa-placeholder-ciphertext',100,now())""", u=uid)
    sql = """UPDATE totp_credentials SET last_used_time_step=:step
        WHERE user_id=:u AND status='ENABLED' AND last_used_time_step<:step"""
    args = {"u":uid,"step":101}
    assert race(qa, sql, args, sql, args) == (1, ("ok", 0))
    with engine.begin() as conn:
        set_path(conn, schema)
        assert execute(conn, "SELECT last_used_time_step FROM totp_credentials WHERE user_id=:u", u=uid).scalar_one() == 101


def test_con04_one_session_per_challenge(qa):
    engine, schema = qa
    with engine.begin() as conn:
        set_path(conn, schema)
        uid = make_user(conn)
        cid = make_challenge(conn, uid, consumed=True)
    sql = "INSERT INTO sessions(token_digest,user_id,auth_challenge_id) VALUES (:d,:u,:c)"
    assert race(qa, sql, {"d":digest(),"u":uid,"c":cid}, sql, {"d":digest(),"u":uid,"c":cid}) == (1, ("constraint", "uq_sessions_auth_challenge"))


def test_con05_no_lost_rate_limit_increment(qa):
    engine, schema = qa
    key = "identifier:" + digest()
    with engine.begin() as conn:
        set_path(conn, schema)
        execute(conn, "INSERT INTO rate_limit_states(scope,scope_key,failed_count,window_started_at) VALUES ('PASSWORD',:k,1,now())", k=key)
    sql = "UPDATE rate_limit_states SET failed_count=failed_count+1 WHERE scope='PASSWORD' AND scope_key=:k"
    assert race(qa, sql, {"k":key}, sql, {"k":key}) == (1, ("ok", 1))
    with engine.begin() as conn:
        set_path(conn, schema)
        assert execute(conn, "SELECT failed_count FROM rate_limit_states WHERE scope='PASSWORD' AND scope_key=:k", k=key).scalar_one() == 3
