"""TV4 replay policy and PostgreSQL login primitive tests.

Real limiter and session issuance remain TV5/TV2 integration responsibilities.
No live credentials. DB fixtures use only secureauth_test, not secureauth_app.
"""
import pytest

from app.modules.two_factor.replay_protection import LoginOtpResult, MAX_DB_STEP, is_new_step


@pytest.mark.parametrize("step,last,expected", [
    (0, 0, False), (1, 0, True), (100, 100, False), (99, 100, False),
    (101, 100, True), (MAX_DB_STEP, MAX_DB_STEP - 1, True),
    (MAX_DB_STEP, MAX_DB_STEP, False),
])
def test_monotonic_step(step, last, expected):
    assert is_new_step(step, last) is expected


@pytest.mark.parametrize("bad", [-1, MAX_DB_STEP + 1, True, False, None, "1", 1.0])
@pytest.mark.parametrize("position", [0, 1])
def test_invalid_step(bad, position):
    args = [1, 0]
    args[position] = bad
    with pytest.raises(ValueError):
        is_new_step(*args)


@pytest.mark.parametrize("status,step", [("VERIFIED", 0), ("VERIFIED", 1),
    ("INVALID_OTP", None), ("AMBIGUOUS", None), ("REPLAY", None), ("INVALID_CHALLENGE", None)])
def test_result_shape(status, step):
    result = LoginOtpResult(status, step)
    assert result.status == status and result.matched_step == step


@pytest.mark.parametrize("status,step", [("VERIFIED", None), ("VERIFIED", True),
    ("VERIFIED", -1), ("REPLAY", 1), ("INVALID_OTP", 0), ("AMBIGUOUS", 0), ("OTHER", None)])
def test_result_rejects_invalid_shape(status, step):
    with pytest.raises(ValueError):
        LoginOtpResult(status, step)


# DB_CASES_START
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from queue import Queue
from time import monotonic, sleep

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.security import digest_token, generate_secure_token
from app.database.models import AuthChallenge, AuthSession, TotpCredential
from app.modules.auth.challenge_service import ChallengeService, database_now
from app.modules.two_factor.encryption import SecretEncryptionError, encrypt_secret
from app.modules.two_factor.repository import CredentialRepository
from app.modules.two_factor.secret_manager import generate_secret, decode_secret
from app.modules.two_factor.service import TwoFactorService
from app.modules.totp import calculate_time_step, generate_hotp, match_totp_step
from tests.test_two_factor_setup import db, qa_connection, key, account, credential
from tests.test_two_factor_verify import prepare_otp, wrong_otp
from tests.integration.test_concurrency import qa, set_path, make_user


def login_case(db, key, monkeypatch):
    uid, _, secret = account(db, key, "ENABLED")
    issued = ChallengeService(db).issue(uid)
    db.commit()
    otp, step, now = prepare_otp(db, uid, secret, monkeypatch)
    db.commit()
    return uid, issued, secret, otp, step, now


def verify(db, key, uid, token, otp):
    return TwoFactorService(db, encryption_key=key).verify_login_otp(
        user_id=uid, challenge_token=token, otp=otp)


def test_login_requires_caller_transaction(db, key):
    assert not db.in_transaction()
    with pytest.raises(RuntimeError):
        verify(db, key, 1, generate_secure_token(), "123456")
    assert not db.in_transaction()


def test_verified_does_not_consume_challenge_or_issue_session(db, key, monkeypatch):
    uid, issued, _, otp, step, _ = login_case(db, key, monkeypatch)
    before = set(db.scalars(select(AuthSession.token_digest).where(AuthSession.user_id == uid)))
    db.commit()
    with db.begin():
        assert verify(db, key, uid, issued.token, otp) == LoginOtpResult("VERIFIED", step)
        assert credential(db, uid).last_used_time_step == step
        assert db.get(AuthChallenge, issued.challenge_id).consumed_at is None
        assert set(db.scalars(select(AuthSession.token_digest).where(AuthSession.user_id == uid))) == before
    with db.begin():
        assert verify(db, key, uid, issued.token, otp) == LoginOtpResult("REPLAY")


@pytest.mark.parametrize("relation", ["same", "older"])
def test_enrollment_step_cannot_be_reused(db, key, monkeypatch, relation):
    uid, issued, _, otp, step, _ = login_case(db, key, monkeypatch)
    row = credential(db, uid)
    row.last_used_time_step = step if relation == "same" else step + 1
    db.commit()
    with db.begin():
        assert verify(db, key, uid, issued.token, otp) == LoginOtpResult("REPLAY")
        assert credential(db, uid).last_used_time_step == (step if relation == "same" else step+1)


def test_bad_otp_preserves_replay_state(db, key, monkeypatch):
    uid, issued, secret, _, _, now = login_case(db, key, monkeypatch)
    with db.begin():
        assert verify(db, key, uid, issued.token, wrong_otp(secret, now)) == LoginOtpResult("INVALID_OTP")
        assert credential(db, uid).last_used_time_step == 0


@pytest.mark.parametrize("kind", ["unknown", "malformed", "revoked", "consumed", "expired", "other_user"])
def test_invalid_challenge(db, key, monkeypatch, kind):
    uid, issued, _, otp, _, now = login_case(db, key, monkeypatch)
    token = issued.token
    row = db.get(AuthChallenge, issued.challenge_id)
    if kind == "unknown": token = generate_secure_token()
    elif kind == "malformed": token = "short"
    elif kind == "revoked": row.revoked_at = now
    elif kind == "consumed": row.consumed_at = now
    elif kind == "expired":
        row.created_at = now - timedelta(minutes=3)
        row.expires_at = now - timedelta(minutes=1)
    db.commit()
    if kind == "other_user":
        uid, _, _ = account(db, key, "ENABLED")
    with db.begin():
        assert verify(db, key, uid, token, otp) == LoginOtpResult("INVALID_CHALLENGE")
        assert credential(db, uid).last_used_time_step == 0


@pytest.mark.parametrize("which", ["missing", "wrong"])
def test_decryption_error_not_wrong_otp(db, key, monkeypatch, which):
    from cryptography.fernet import Fernet
    uid, issued, _, otp, _, _ = login_case(db, key, monkeypatch)
    with pytest.raises(SecretEncryptionError):
        with db.begin():
            verify(db, None if which == "missing" else Fernet.generate_key(), uid, issued.token, otp)
    with db.begin():
        assert credential(db, uid).last_used_time_step == 0


@pytest.mark.parametrize("status,expected", [("NO_MATCH", "INVALID_OTP"), ("AMBIGUOUS", "AMBIGUOUS")])
def test_typed_core_failure_rejected(db, key, monkeypatch, status, expected):
    from app.modules.totp import TOTPMatchResult, TOTPMatchStatus
    uid, issued, _, otp, _, _ = login_case(db, key, monkeypatch)
    before = set(db.scalars(select(AuthSession.token_digest).where(AuthSession.user_id == uid)))
    db.commit()
    match = TOTPMatchResult(TOTPMatchStatus(status))
    monkeypatch.setattr("app.modules.two_factor.service.match_totp", lambda *args, **kwargs: match)
    with db.begin():
        assert verify(db, key, uid, issued.token, otp) == LoginOtpResult(expected)
        assert credential(db, uid).last_used_time_step == 0
        assert db.get(AuthChallenge, issued.challenge_id).consumed_at is None
        assert set(db.scalars(select(AuthSession.token_digest).where(AuthSession.user_id == uid))) == before


def test_outer_success_savepoint_rollback(db, key, monkeypatch):
    uid, issued, _, otp, step, _ = login_case(db, key, monkeypatch)
    with db.begin():
        with pytest.raises(RuntimeError, match="QA late failure"):
            with db.begin_nested():
                assert verify(db, key, uid, issued.token, otp) == LoginOtpResult("VERIFIED", step)
                raise RuntimeError("QA late failure")
        assert credential(db, uid).last_used_time_step == 0
        assert db.get(AuthChallenge, issued.challenge_id).consumed_at is None


def test_late_challenge_expiry_undoes_step(db, key, monkeypatch):
    uid, issued, _, otp, _, now = login_case(db, key, monkeypatch)
    times = iter([now, now, issued.expires_at])
    monkeypatch.setattr("app.modules.two_factor.service.database_now", lambda _: next(times))
    with db.begin():
        assert verify(db, key, uid, issued.token, otp) == LoginOtpResult("INVALID_CHALLENGE")
        assert credential(db, uid).last_used_time_step == 0


def test_conditional_update_rejects_wrong_owner_and_stale_step(db, key):
    uid, _, _ = account(db, key, "ENABLED")
    other, _, _ = account(db, key, "ENABLED")
    with db.begin():
        repo = CredentialRepository(db)
        _, row = repo.lock_for_user(uid)
        assert not repo.consume_login_step(user_id=other, credential_id=row.id, step=1)
        assert not repo.consume_login_step(user_id=uid, credential_id=row.id, step=0)
        assert repo.consume_login_step(user_id=uid, credential_id=row.id, step=1)
        assert not repo.consume_login_step(user_id=uid, credential_id=row.id, step=1)
        assert credential(db, uid).last_used_time_step == 1
        assert credential(db, other).last_used_time_step == 0


def test_concurrent_replay_update_only_one_winner(qa, key):
    """Two real PostgreSQL transactions, same credential/step. No app DB."""
    engine, schema = qa
    with engine.begin() as conn:
        set_path(conn, schema)
        uid = make_user(conn)
        cid = conn.scalar(text("""INSERT INTO totp_credentials
            (user_id,status,encrypted_secret,last_used_time_step,verified_at)
            VALUES (:u,'ENABLED',:secret,0,clock_timestamp()) RETURNING id"""),
            {"u": uid, "secret": encrypt_secret(generate_secret(), key)})
    ready = Queue()

    def contender():
        with Session(engine) as db:
            with db.begin():
                set_path(db.connection(), schema)
                ready.put(db.scalar(text("SELECT pg_backend_pid()")))
                repo = CredentialRepository(db)
                repo.lock_for_user(uid)
                return repo.consume_login_step(user_id=uid, credential_id=cid, step=1)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with Session(engine) as db:
            with db.begin():
                set_path(db.connection(), schema)
                first_pid = db.scalar(text("SELECT pg_backend_pid()"))
                repo = CredentialRepository(db)
                repo.lock_for_user(uid)
                assert repo.consume_login_step(user_id=uid, credential_id=cid, step=1)
                future = pool.submit(contender)
                second_pid = ready.get(timeout=5)
                deadline = monotonic() + 4
                blocked = False
                while monotonic() < deadline:
                    blockers = db.scalar(text("SELECT pg_blocking_pids(:pid)"), {"pid": second_pid})
                    if first_pid in blockers:
                        blocked = True
                        break
                    if future.done():
                        break
                    sleep(0.02)
                assert blocked, "second transaction did not wait for parent User lock"
            assert future.result(timeout=15) is False
    with engine.begin() as conn:
        set_path(conn, schema)
        assert conn.scalar(text("SELECT last_used_time_step FROM totp_credentials WHERE id=:id"),
                           {"id": cid}) == 1
