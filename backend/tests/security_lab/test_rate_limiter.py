"""TV5 Group B: real PostgreSQL state, admission and transaction acceptance."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4
from queue import Queue
from time import monotonic, sleep
import subprocess
import sys

import pytest
from sqlalchemy import func, select, text

from app.database.models import LoginAttempt, RateLimitState, User
from app.modules.auth.service import RequestContext
from app.modules.security_lab.defenses.rate_limiter import RateLimiter, canonical_ip, decode_identifier_key
from app.modules.security_lab.schemas import RateLimitPolicy
from app.modules.security_lab.service import SecurityAdapter

KEY = bytes(range(32))  # public synthetic test key; never runtime configuration


def context(ip="127.0.0.1"):
    return RequestContext(uuid4(), ip)


def seed_user(lab_db, name="tv5_user"):
    with lab_db.session() as db, db.begin():
        user = User(username=name, email=name + "@example.com", password_hash="synthetic-placeholder")
        db.add(user)
        db.flush()
        return user.id


def attempt(lab_db, adapter, uid, outcome="FAILED", ip="127.0.0.1", scope="OTP"):
    ctx = context(ip)
    with lab_db.session() as db, db.begin():
        if scope == "OTP":
            gate = adapter.check_otp(db, user_id=uid, context=ctx)
        else:
            gate = adapter.check_reauth(db, username="tv5_user", user_id=uid,
                                         context=ctx, scope=scope).otp
        adapter.record_otp(db, user_id=uid, context=ctx, scope=scope,
                           outcome=outcome if gate.allowed else "BLOCKED")
        return gate


def state(lab_db, scope, key):
    with lab_db.session() as db, db.begin():
        row = db.get(RateLimitState, (scope, key))
        return row.failed_count, row.window_started_at, row.blocked_until


@pytest.fixture
def adapter(fake_clock):
    return SecurityAdapter(KEY, clock=lambda db: fake_clock.now())


@pytest.mark.parametrize("encoded", ["", "change_me", "a" * 42, "!" * 43, "A" * 42 + "B"])
def test_reject_invalid_hmac_configuration(encoded):
    with pytest.raises(ValueError):
        decode_identifier_key(encoded)


def test_key_decoding_normalization_and_domain_separation():
    encoded = base64.urlsafe_b64encode(KEY).decode()
    assert decode_identifier_key(encoded) == decode_identifier_key(encoded.rstrip("=")) == KEY
    a = RateLimiter(KEY).password_keys("  TV5_User  ", "::ffff:127.0.0.1")
    b = RateLimiter(KEY).password_keys("tv5_user", "127.0.0.1")
    assert a == b and a[1].scope_key == "ip:127.0.0.1"
    assert "tv5_user" not in a[0].scope_key
    assert a != RateLimiter(bytes(reversed(KEY))).password_keys("tv5_user", "127.0.0.1")


@pytest.mark.parametrize("ip", ["127.0.0.1, 8.8.8.8", "not-an-ip", "fe80::1%eth0"])
def test_ip_spoofing_is_not_an_ip(ip):
    with pytest.raises(ValueError):
        canonical_ip(ip)


def test_fifth_failure_then_block_cooldown_and_retry_ceiling(lab_db, adapter, fake_clock):
    uid = seed_user(lab_db)
    for _ in range(5):
        assert attempt(lab_db, adapter, uid).allowed
    before = state(lab_db, "OTP", f"user:{uid}")
    assert before == (5, fake_clock.now(), fake_clock.now() + timedelta(seconds=60))
    fake_clock.advance(0.01)
    assert attempt(lab_db, adapter, uid).retry_after == 60
    fake_clock.advance(58.99)
    assert attempt(lab_db, adapter, uid).retry_after == 1
    assert state(lab_db, "OTP", f"user:{uid}") == before  # no sliding lockout
    fake_clock.advance(1)
    assert attempt(lab_db, adapter, uid).allowed
    assert state(lab_db, "OTP", f"user:{uid}")[0] == 1


def test_active_block_survives_observation_window_end(lab_db, adapter, fake_clock):
    uid = seed_user(lab_db)
    assert attempt(lab_db, adapter, uid).allowed
    fake_clock.advance(50)
    for _ in range(4):
        assert attempt(lab_db, adapter, uid).allowed
    fake_clock.advance(10)
    assert attempt(lab_db, adapter, uid).retry_after == 50


def test_window_resets_at_exact_boundary_without_block(lab_db, adapter, fake_clock):
    uid = seed_user(lab_db)
    for _ in range(4):
        attempt(lab_db, adapter, uid)
    fake_clock.advance(60)
    assert attempt(lab_db, adapter, uid).allowed
    assert state(lab_db, "OTP", f"user:{uid}")[0] == 1


def test_success_resets_account_but_not_ip_or_other_scope(lab_db, adapter):
    uid = seed_user(lab_db)
    for _ in range(4):
        attempt(lab_db, adapter, uid)
    attempt(lab_db, adapter, uid, scope="ENROLLMENT")
    assert attempt(lab_db, adapter, uid, outcome="SUCCESS").allowed
    assert state(lab_db, "OTP", f"user:{uid}")[0] == 0
    assert state(lab_db, "OTP", "ip:127.0.0.1")[0] == 4
    assert state(lab_db, "ENROLLMENT", f"user:{uid}")[0] == 1


def test_retry_after_uses_longest_active_key_block(lab_db, adapter, fake_clock):
    uid = seed_user(lab_db)
    with lab_db.session() as db, db.begin():
        for key, seconds in [(f"user:{uid}", 10), ("ip:127.0.0.1", 40)]:
            db.add(RateLimitState(scope="OTP", scope_key=key, failed_count=30,
                window_started_at=fake_clock.now(),
                blocked_until=fake_clock.now() + timedelta(seconds=seconds)))
    assert attempt(lab_db, adapter, uid).retry_after == 40


def test_cannot_record_success_for_blocked_admission(lab_db, adapter):
    uid = seed_user(lab_db)
    for _ in range(5):
        attempt(lab_db, adapter, uid)
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        request_ctx = context()
        assert not adapter.check_otp(db, user_id=uid, context=request_ctx).allowed
        adapter.record_otp(db, user_id=uid, context=request_ctx, scope="OTP", outcome="SUCCESS")
    assert state(lab_db, "OTP", f"user:{uid}")[0] == 5


def test_new_request_challenge_ip_and_adapter_cannot_reset_account(lab_db, adapter, fake_clock):
    uid = seed_user(lab_db)
    for _ in range(5):
        attempt(lab_db, adapter, uid)
    restarted = SecurityAdapter(KEY, clock=lambda db: fake_clock.now())
    assert not attempt(lab_db, restarted, uid, ip="127.0.0.2").allowed
    assert state(lab_db, "OTP", f"user:{uid}")[0] == 5


def test_persisted_block_is_visible_from_fresh_python_process(lab_db, adapter, fake_clock):
    uid = seed_user(lab_db)
    for _ in range(5):
        attempt(lab_db, adapter, uid)
    # No URL/password/key from .env is printed or passed in the command line.
    script = '''
import sys
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.core.config import settings
from app.modules.auth.service import RequestContext
from app.modules.security_lab.service import SecurityAdapter
from tests.security_lab.lab_support import validate_target, validate_schema, verify_connection
schema, user_id, stamp = sys.argv[1:]
validate_target(settings.DB_NAME, settings.test_database_url.database)
validate_schema(schema)
engine = create_engine(settings.test_database_url, hide_parameters=True, connect_args={"connect_timeout":5})
@event.listens_for(engine, "begin")
def path(conn):
    conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", pg_catalog')
try:
    with Session(engine) as db, db.begin():
        verify_connection(db.connection())
        now = datetime.fromtimestamp(float(stamp), timezone.utc)
        gate = SecurityAdapter(bytes(range(32)), clock=lambda db: now).check_otp(
            db, user_id=int(user_id), context=RequestContext(uuid4(), "127.0.0.2"))
        assert not gate.allowed and gate.retry_after == 60
    print("BLOCK_PERSISTED")
finally:
    engine.dispose()
'''
    result = subprocess.run([sys.executable, "-c", script, lab_db.schema,
        str(uid), str(fake_clock.timestamp())], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, "Fresh-process persistence check failed (details intentionally not echoed)"
    assert result.stdout.strip() == "BLOCK_PERSISTED"


def test_ip_limits_unknown_challenges_without_account(lab_db, adapter):
    for n in range(31):
        ctx = context()
        with lab_db.session() as db, db.begin():
            gate = adapter.check_otp(db, user_id=None, context=ctx)
            assert gate.allowed is (n < 30)
            adapter.record_invalid_challenge(db, context=ctx,
                outcome="FAILED" if gate.allowed else "BLOCKED")
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(RateLimitState)) == 1
        assert db.scalar(select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.user_id.is_(None))) == 31


def test_password_unknown_user_normalization_and_scope_independence(lab_db, adapter):
    for n in range(6):
        ctx = context()
        with lab_db.session() as db, db.begin():
            gate = adapter.check_password(db, username=" Missing_User ", context=ctx)
            assert gate.allowed is (n < 5)
            adapter.record_password(db, username="missing_user", user_id=None,
                context=ctx, outcome="FAILED" if gate.allowed else "BLOCKED")
    uid = seed_user(lab_db)
    assert attempt(lab_db, adapter, uid).allowed
    assert attempt(lab_db, adapter, uid, scope="ENROLLMENT").allowed


def test_outcome_requires_original_admission_context(lab_db, adapter):
    uid = seed_user(lab_db)
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        adapter.record_otp(db, user_id=uid, scope="OTP", context=context(), outcome="FAILED")
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        ctx = context()
        adapter.check_otp(db, user_id=uid, context=ctx)
        adapter.record_otp(db, user_id=uid, scope="OTP", context=context(), outcome="FAILED")


def test_duplicate_record_rolls_back_counter_and_attempt(lab_db, adapter):
    uid = seed_user(lab_db)
    ctx = context()
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        adapter.check_otp(db, user_id=uid, context=ctx)
        adapter.record_otp(db, user_id=uid, context=ctx, scope="OTP", outcome="FAILED")
        adapter.record_otp(db, user_id=uid, context=ctx, scope="OTP", outcome="FAILED")
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 0
        assert db.scalar(select(func.count()).select_from(RateLimitState)) == 0


def test_savepoint_rollback_allows_failure_after_staged_success(lab_db, adapter):
    uid = seed_user(lab_db)
    ctx = context()
    with lab_db.session() as db, db.begin():
        gates = adapter.check_reauth(db, username="tv5_user", user_id=uid,
                                     context=ctx, scope="ENROLLMENT")
        assert gates.password.allowed and gates.otp.allowed
        adapter.record_password(db, username="tv5_user", user_id=uid, context=ctx, outcome="SUCCESS")
        try:
            with db.begin_nested():
                adapter.record_otp(db, user_id=uid, context=ctx, scope="ENROLLMENT", outcome="SUCCESS")
                raise ValueError("Synthetic late expiry")
        except ValueError:
            pass
        adapter.record_otp(db, user_id=uid, context=ctx, scope="ENROLLMENT", outcome="FAILED")
    assert state(lab_db, "ENROLLMENT", f"user:{uid}")[0] == 1
    with lab_db.session() as db, db.begin():
        rows = db.scalars(select(LoginAttempt).where(LoginAttempt.request_id == ctx.request_id)).all()
        assert {(r.attempt_type, r.outcome) for r in rows} == {("PASSWORD", "SUCCESS"), ("ENROLLMENT", "FAILED")}


def test_admission_context_removed_after_commit_and_rollback(lab_db, adapter):
    uid = seed_user(lab_db)
    with lab_db.session() as db:
        for rollback in (False, True, False):
            ctx = context()
            tx = db.begin()
            adapter.check_otp(db, user_id=uid, context=ctx)
            adapter.record_otp(db, user_id=uid, scope="OTP", context=ctx, outcome="FAILED")
            (tx.rollback if rollback else tx.commit)()
            assert "tv5_rate_admission" not in db.info
    assert state(lab_db, "OTP", f"user:{uid}")[0] == 2


def test_reject_second_lock_acquisition(lab_db, adapter):
    uid = seed_user(lab_db)
    with pytest.raises(RuntimeError), lab_db.session() as db, db.begin():
        adapter.check_otp(db, user_id=uid, context=context())
        adapter.check_password(db, username="tv5_user", context=context())


def test_concurrent_initial_account_rows_never_exceed_five(lab_db, adapter):
    uid = seed_user(lab_db)
    ready = Barrier(12)

    def worker(index):
        ready.wait(timeout=10)
        return attempt(lab_db, adapter, uid, ip=f"127.0.0.{index + 1}").allowed

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(worker, range(12)))
    assert sum(results) == 5
    assert state(lab_db, "OTP", f"user:{uid}")[0] == 5
    with lab_db.session() as db, db.begin():
        assert db.scalar(select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.outcome == "BLOCKED")) == 7


def test_concurrent_shared_ip_budget_with_different_accounts(lab_db, adapter):
    # 36 independent requests, six at a time; IP cap must hold across accounts.
    users = [seed_user(lab_db, f"tv5_{i}") for i in range(36)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda uid: attempt(lab_db, adapter, uid).allowed, users))
    assert sum(results) == 30
    assert state(lab_db, "OTP", "ip:127.0.0.1")[0] == 30


def test_reauth_and_password_use_one_sorted_lock_order(lab_db, adapter):
    uid = seed_user(lab_db)
    ready = Barrier(8)

    def worker(index):
        ctx = context()
        ready.wait(timeout=10)
        with lab_db.session() as db, db.begin():
            if index % 2:
                gates = adapter.check_reauth(db, username="tv5_user", user_id=uid,
                                             context=ctx, scope="ENROLLMENT")
                gate = gates.password
            else:
                gate = adapter.check_password(db, username="tv5_user", context=ctx)
            adapter.record_password(db, username="tv5_user", user_id=uid, context=ctx,
                                    outcome="FAILED" if gate.allowed else "BLOCKED")
            return gate.allowed
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(worker, range(8))) == 5


def test_server_clock_is_read_after_waiting_for_key(lab_db):
    # A controllable server clock is read only once the repository has every key.
    from threading import Event
    from app.modules.auth.challenge_service import database_now
    from app.modules.security_lab.repository import lock_states
    key = RateLimiter(KEY).password_keys("tv5_user", "127.0.0.1")
    entered, release, read = Event(), Event(), Event()
    waiter_pid = Queue()

    def holder():
        with lab_db.session() as db, db.begin():
            lock_states(db, key)
            entered.set()
            assert release.wait(4)

    def waiter():
        assert entered.wait(4)
        def clock(db):
            read.set()
            return database_now(db)
        a = SecurityAdapter(KEY, clock=clock)
        with lab_db.session() as db, db.begin():
            waiter_pid.put(db.scalar(text("SELECT pg_backend_pid()")))
            return a.check_password(db, username="tv5_user", context=context()).allowed

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(holder)
        second = pool.submit(waiter)
        try:
            assert entered.wait(4)
            pid = waiter_pid.get(timeout=4)
            deadline, blocked = monotonic() + 3, False
            with lab_db.session() as observer, observer.begin():
                while monotonic() < deadline:
                    if observer.scalar(text("SELECT cardinality(pg_blocking_pids(:pid))"), {"pid": pid}):
                        blocked = True
                        break
                    sleep(.01)
            assert blocked and not read.is_set()
        finally:
            release.set()
        first.result(timeout=6)
        assert second.result(timeout=6) and read.is_set()
