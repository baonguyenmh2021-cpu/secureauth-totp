"""Group D acceptance. PostgreSQL writes are restricted to private test schemas.

Artifact payloads are synthetic schema fixtures in pytest tmp_path, never measured
results and never written into data/experiments or the application database.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
from threading import Event
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.security import digest_token, generate_secure_token
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, RateLimitState, SecurityLog, TotpCredential, User
from app.database.session import get_db
from app.modules.auth.challenge_service import database_now
from app.modules.auth.session_service import SessionService
from app.modules.security_lab import service
from app.modules.security_lab.router import router

PATHS = ["/api/security/history", "/api/security/statistics"] + [
    "/api/lab/results/" + name for name in ("rate-limit", "clock-drift", "replay")]
CANARY = "TV5_SYNTHETIC_SECRET_D_DO_NOT_ECHO"


@pytest.fixture(autouse=True)
def forbid_application_database():
    from app.database.connection import engine
    def forbidden(*args, **kwargs):
        pytest.fail("Group D must never connect through the application engine")
    event.listen(engine, "engine_connect", forbidden)
    event.listen(engine, "do_connect", forbidden)
    try:
        yield
    finally:
        event.remove(engine, "engine_connect", forbidden)
        event.remove(engine, "do_connect", forbidden)


@pytest.fixture
def account(lab_db, lab_identity):
    with lab_db.session() as db, db.begin():
        user = User(**lab_identity, password_hash="synthetic-not-for-password-verification")
        other = User(username="other_" + uuid4().hex, email=uuid4().hex + "@example.com",
                     password_hash="synthetic-other-hash")
        db.add_all([user, other])
        db.flush()
        session = SessionService(db).issue_password_session(user.id)
        return user.id, other.id, session.token


@pytest.fixture
def client(lab_db, account, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.delenv("AUTH_ALLOWED_ORIGINS", raising=False)
    app = FastAPI()
    app.include_router(router)
    def provide_db():
        with lab_db.session() as db:
            yield db
    app.dependency_overrides[get_db] = provide_db
    with TestClient(app, client=("127.0.0.1", 50000)) as http:
        http.cookies.set("secureauth_session", account[2])
        yield http


def assert_response(response, status, code=None):
    assert response.status_code == status, response.text
    assert response.headers["Cache-Control"] == "no-store"
    request_id = response.headers["X-Request-ID"]
    assert str(UUID(request_id)) == request_id
    assert "set-cookie" not in response.headers
    if code is not None:
        assert response.json()["code"] == code
        assert response.json()["request_id"] == request_id
    assert CANARY not in response.text


def log(db, uid, when, *, event_type="PASSWORD_FAILED", outcome="FAILED",
        reason="INVALID_CREDENTIALS", request_id=None):
    row = SecurityLog(user_id=uid, created_at=when, request_id=request_id or uuid4(),
                      event_type=event_type, outcome=outcome, reason=reason, ip_address="127.0.0.1")
    db.add(row)
    db.flush()
    return row.id


def artifact(scenario):
    value = dict(source="simulation", component="simulation", run_id="tv5_d_schema_fixture",
                 commit="a" * 40, measured_at="2026-12-03T00:00:00Z", config={
        "profile": dict(algorithm="SHA1", digits=6, period=30, t0=0, window=1),
        "policy": dict(account_failures=5, ip_failures=30, window_seconds=60, block_seconds=60),
        "iterations": 1})
    if scenario == "rate-limit":
        value.update(before=dict(total=10, checked=10, blocked=0, accepted=0),
                     after=dict(total=10, checked=5, blocked=5, accepted=0), p95_ms=None)
    elif scenario == "clock-drift":
        value["rows"] = [dict(server_time=300, client_time=300, window=1,
                              matched_step=10, accepted=True)]
    else:
        value["rows"] = [dict(case_id="sequential", attempts=2, accepted=1, rejected=1)]
    return value


@pytest.fixture
def artifact_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "_ARTIFACT_ROOT", tmp_path)
    return tmp_path


def save_artifact(folder, scenario, value):
    path = folder / service._ARTIFACTS[scenario][0]
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("token_kind", ["missing", "malformed", "unknown", "challenge"])
def test_all_endpoints_require_persisted_full_session(client, lab_db, account, path, token_kind):
    client.cookies.clear()
    token = generate_secure_token()
    if token_kind == "malformed":
        token = CANARY
    if token_kind == "challenge":
        with lab_db.session() as db, db.begin():
            db.add(AuthChallenge(user_id=account[0], token_digest=digest_token(token)))
    if token_kind != "missing":
        client.cookies.set("secureauth_session", token)
    assert_response(client.get(path, headers={"X-Request-ID": CANARY}), 401, "UNAUTHENTICATED")


@pytest.mark.parametrize("state,expected", [
    ("revoked", 401), ("expired", 401), ("future", 401), ("enabled_password", 401),
    ("unconsumed", 401), ("challenge_revoked", 401), ("totp_disabled", 401), ("totp_valid", 200),
])
def test_session_lifecycle_and_totp_evidence(client, lab_db, account, state, expected):
    uid, _, token = account
    with lab_db.session() as db, db.begin():
        row = db.get(AuthSession, digest_token(token))
        now = database_now(db)
        if state == "revoked":
            row.revoked_at = now
        elif state == "expired":
            row.created_at, row.expires_at = now - timedelta(days=2), now - timedelta(days=1)
        elif state == "future":
            row.created_at, row.expires_at = now + timedelta(hours=1), now + timedelta(hours=2)
        else:
            if state != "totp_disabled":
                db.add(TotpCredential(user_id=uid, status="ENABLED", encrypted_secret=CANARY,
                                      last_used_time_step=1, verified_at=now))
            if state != "enabled_password":
                start = now - timedelta(seconds=10)
                challenge = AuthChallenge(user_id=uid, token_digest=digest_token(generate_secure_token()),
                    created_at=start, expires_at=now + timedelta(seconds=110),
                    consumed_at=None if state in {"unconsumed", "challenge_revoked"} else start + timedelta(seconds=1),
                    revoked_at=now if state == "challenge_revoked" else None)
                db.add(challenge)
                db.flush()
                row.auth_challenge_id = challenge.id
                row.created_at = now
    assert_response(client.get(PATHS[0]), expected, "UNAUTHENTICATED" if expected == 401 else None)


def test_history_stable_ties_new_insert_and_no_cross_user_data(client, lab_db, account):
    uid, other, _ = account
    with lab_db.session() as db, db.begin():
        now = database_now(db)
        ids = [log(db, uid, now, event_type=name, outcome="SUCCESS", reason=None)
               for name in ("REGISTER_SUCCESS", "LOGIN_SUCCESS", "LOGOUT_SUCCESS")]
        log(db, other, now, event_type="OTP_REPLAY_REJECTED", reason="OTP_REPLAY")
        log(db, None, now, event_type="OTP_BLOCKED", outcome="BLOCKED", reason="RATE_LIMITED")
    first = client.get(PATHS[0], params={"limit": 2})
    assert_response(first, 200)
    assert [x["event_type"] for x in first.json()["items"]] == ["LOGOUT_SUCCESS", "LOGIN_SUCCESS"]
    cursor = first.json()["next_cursor"]
    with lab_db.session() as db, db.begin():
        log(db, uid, now + timedelta(seconds=1), event_type="PASSWORD_SUCCESS", outcome="SUCCESS", reason=None)
    second = client.get(PATHS[0], params={"limit": 2, "cursor": cursor})
    assert_response(second, 200)
    assert [x["event_type"] for x in second.json()["items"]] == ["REGISTER_SUCCESS"]
    assert second.json()["next_cursor"] is None
    for item in first.json()["items"] + second.json()["items"]:
        assert set(item) == {"event_type", "created_at", "outcome", "reason"}
        assert item["created_at"].endswith("Z")


@pytest.mark.parametrize("role", ["user", "admin"])
def test_other_user_cursor_never_authorizes_cross_user_read(client, lab_db, account, role):
    with lab_db.session() as db, db.begin():
        db.get(User, account[0]).role = role
        now = database_now(db)
        foreign_id = log(db, account[1], now)
    cursor = service._encode_cursor(now, foreign_id)
    assert_response(client.get(PATHS[0], params={"cursor": cursor}), 422, "VALIDATION_ERROR")


def test_cursor_deleted_by_retention_requires_restart(client, lab_db, account):
    with lab_db.session() as db, db.begin():
        now = database_now(db)
        row_id = log(db, account[0], now)
    cursor = service._encode_cursor(now, row_id)
    with lab_db.session() as db, db.begin():
        db.execute(delete(SecurityLog).where(SecurityLog.id == row_id))
    assert_response(client.get(PATHS[0], params={"cursor": cursor}), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("query", [
    "limit=0", "limit=101", "limit=-1", "limit=true", "limit=1.5", "limit=", "limit=9999",
    "limit=1&limit=2", "user_id=2", "cursor=", "cursor=bad!", "cursor=W10", "cursor=bnVsbA",
    "cursor=" + base64.urlsafe_b64encode(b'["bad",1]').decode().rstrip("="),
])
def test_history_rejects_invalid_queries_without_echo(client, query):
    assert_response(client.get(PATHS[0] + "?" + query), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("path", PATHS[1:])
def test_non_history_endpoints_reject_user_id_or_arbitrary_file_queries(client, path):
    assert_response(client.get(path, params={"user_id": 2, "path": CANARY}), 422, "VALIDATION_ERROR")


def test_history_default_and_maximum_limits(client, lab_db, account):
    with lab_db.session() as db, db.begin():
        now = database_now(db)
        for _ in range(101):
            log(db, account[0], now)
    assert len(client.get(PATHS[0]).json()["items"]) == 20
    body = client.get(PATHS[0], params={"limit": 100}).json()
    assert len(body["items"]) == 100 and body["next_cursor"] is not None


def test_empty_history_and_statistics_are_zero(client):
    assert client.get(PATHS[0]).json() == {"items": [], "next_cursor": None}
    assert client.get(PATHS[1]).json() == dict(period_days=7, login_success=0,
        login_failed=0, otp_failed=0, rate_limited=0)


def test_statistics_utc_boundaries_scope_dedup_and_null_identity(client, lab_db, account, monkeypatch):
    uid, other, _ = account
    with lab_db.session() as db, db.begin():
        end = database_now(db)
        start = end - timedelta(days=7)
        for when in (start - timedelta(microseconds=1), start, end - timedelta(microseconds=1), end):
            log(db, uid, when, event_type="LOGIN_SUCCESS", outcome="SUCCESS", reason=None)
        # Two failed PASSWORD, three failed OTP (one replay), ENROLLMENT excluded.
        for scope, count in (("PASSWORD", 2), ("OTP", 3), ("ENROLLMENT", 4)):
            for _ in range(count):
                db.add(LoginAttempt(user_id=uid, request_id=uuid4(), attempt_type=scope,
                                    outcome="FAILED", attempted_at=start))
        log(db, uid, start, event_type="OTP_REPLAY_REJECTED", reason="OTP_REPLAY")
        shared, another = uuid4(), uuid4()
        for scope in ("PASSWORD", "OTP"):
            db.add(LoginAttempt(user_id=uid, request_id=shared, attempt_type=scope,
                                outcome="BLOCKED", attempted_at=start))
        for req in (shared, another):
            log(db, uid, start, request_id=req, event_type="OTP_BLOCKED", outcome="BLOCKED", reason="RATE_LIMITED")
        db.add(LoginAttempt(user_id=uid, request_id=uuid4(), attempt_type="OTP", outcome="BLOCKED", attempted_at=end))
        for identity in (other, None):
            log(db, identity, start, event_type="LOGIN_SUCCESS", outcome="SUCCESS", reason=None)
            log(db, identity, start, event_type="OTP_BLOCKED", outcome="BLOCKED", reason="RATE_LIMITED")
            db.add(LoginAttempt(user_id=identity, request_id=uuid4(), attempt_type="PASSWORD", outcome="FAILED", attempted_at=start))
        # A blocked legacy audit without request UUID cannot be deduplicated.
        db.add(SecurityLog(user_id=uid, created_at=start, event_type="OTP_BLOCKED", outcome="BLOCKED", reason="RATE_LIMITED"))
    monkeypatch.setattr(service, "database_now", lambda db: end)
    response = client.get(PATHS[1])
    assert_response(response, 200)
    assert response.json() == dict(period_days=7, login_success=2, login_failed=2, otp_failed=3, rate_limited=2)


@pytest.mark.parametrize("scenario", ["rate-limit", "clock-drift", "replay"])
def test_lab_http_missing_then_valid_synthetic_fixture(client, artifact_dir, scenario):
    path = "/api/lab/results/" + scenario
    assert_response(client.get(path), 404, "LAB_RESULT_NOT_FOUND")
    value = artifact(scenario)
    save_artifact(artifact_dir, scenario, value)
    response = client.get(path)
    assert_response(response, 200)
    assert response.json()["run_id"] == "tv5_d_schema_fixture"
    assert response.json()["source"] == "simulation"


@pytest.mark.parametrize("kind", ["empty", "json", "duplicate", "nan", "oversize", "directory", "secret", "nested_secret", "bad_counts", "bad_commit", "no_timezone", "non_utc", "bad_source", "dirty_without_hash", "hash_without_dirty", "infinite_latency", "bad_rows"])
def test_artifact_rejects_corruption_without_echo(artifact_dir, kind):
    value = artifact("rate-limit")
    path = artifact_dir / "rate_limit_results.json"
    if kind == "empty":
        path.write_bytes(b"")
    elif kind == "json":
        path.write_text(CANARY)
    elif kind == "duplicate":
        path.write_text('{"source":"simulation","source":"measured"}')
    elif kind == "nan":
        path.write_text('{"p95_ms":NaN}')
    elif kind == "oversize":
        path.write_bytes(b" " * (1024 * 1024 + 1))
    elif kind == "directory":
        path.mkdir()
    else:
        if kind == "secret": value["secret"] = CANARY
        elif kind == "nested_secret": value["config"]["profile"]["secret"] = CANARY
        elif kind == "bad_counts": value["after"]["checked"] = 9
        elif kind == "bad_commit": value["commit"] = CANARY
        elif kind == "no_timezone": value["measured_at"] = "2026-12-03T00:00:00"
        elif kind == "non_utc": value["measured_at"] = "2026-12-03T00:00:00+07:00"
        elif kind == "bad_source": value["source"] = "measured"
        elif kind == "dirty_without_hash": value["dirty"] = True
        elif kind == "hash_without_dirty": value["patch_sha256"] = "b" * 64
        elif kind == "infinite_latency": value["p95_ms"] = float("inf")
        elif kind == "bad_rows": value["rows"] = [{"secret": CANARY}]
        save_artifact(artifact_dir, "rate-limit", value)
    with pytest.raises(service.SecurityReadFailure) as err:
        service.read_lab_artifact("rate-limit")
    assert err.value.code == "SERVICE_UNAVAILABLE" and CANARY not in str(err.value)


@pytest.mark.parametrize("scenario", ["clock-drift", "replay"])
def test_rows_require_coherent_counts_and_match(artifact_dir, scenario):
    value = artifact(scenario)
    value["rows"][0]["accepted"] = False if scenario == "clock-drift" else 2
    save_artifact(artifact_dir, scenario, value)
    with pytest.raises(service.SecurityReadFailure, match="SERVICE_UNAVAILABLE"):
        service.read_lab_artifact(scenario)


def test_lab_corrupt_http_is_safe(client, artifact_dir, caplog):
    (artifact_dir / "rate_limit_results.json").write_text(CANARY)
    assert_response(client.get(PATHS[2]), 503, "SERVICE_UNAVAILABLE")
    assert CANARY not in caplog.text


def test_unknown_database_taxonomy_is_not_reflected(client, lab_db, account):
    with lab_db.session() as db, db.begin():
        log(db, account[0], database_now(db), event_type=CANARY)
    assert_response(client.get(PATHS[0]), 503, "SERVICE_UNAVAILABLE")


def test_sql_outage_returns_safe_503(client, lab_db, caplog):
    def fail(conn, cursor, statement, params, ctx, many):
        if statement.lstrip().upper().startswith("SELECT") and "security_logs" in statement:
            raise SQLAlchemyError(CANARY)
    event.listen(lab_db.engine, "before_cursor_execute", fail)
    try:
        assert_response(client.get(PATHS[0]), 503, "SERVICE_UNAVAILABLE")
    finally:
        event.remove(lab_db.engine, "before_cursor_execute", fail)
    assert CANARY not in caplog.text


def test_late_session_expiry_rejects_completed_read(client, lab_db, account, monkeypatch):
    with lab_db.session() as db, db.begin():
        expiry = db.get(AuthSession, digest_token(account[2])).expires_at
    monkeypatch.setattr(service, "database_now", lambda db: expiry)
    assert_response(client.get(PATHS[0]), 401, "UNAUTHENTICATED")


def test_gets_do_not_mutate_records_or_extend_session(client, lab_db, account, artifact_dir):
    models = (User, TotpCredential, AuthChallenge, AuthSession, LoginAttempt, SecurityLog, RateLimitState)
    with lab_db.session() as db, db.begin():
        before = [db.scalar(select(func.count()).select_from(model)) for model in models]
        expiry = db.get(AuthSession, digest_token(account[2])).expires_at
    for path in PATHS:
        response = client.get(path, headers={"X-Request-ID": CANARY, "X-Forwarded-For": CANARY})
        assert_response(response, 404 if "/lab/" in path else 200,
                        "LAB_RESULT_NOT_FOUND" if "/lab/" in path else None)
    with lab_db.session() as db, db.begin():
        assert before == [db.scalar(select(func.count()).select_from(model)) for model in models]
        assert db.get(AuthSession, digest_token(account[2])).expires_at == expiry


def test_authorization_rechecks_revocation_after_actual_user_lock_wait(lab_db, account):
    waiting = Event()
    reader_pid = []
    def observe(conn, cursor, statement, params, ctx, many):
        if "FROM users" in statement and "FOR UPDATE" in statement:
            reader_pid.append(conn.connection.driver_connection.info.backend_pid)
            waiting.set()
    with lab_db.session() as writer, ThreadPoolExecutor(max_workers=1) as pool:
        writer.begin()
        writer.scalar(select(User).where(User.id == account[0]).with_for_update())
        writer.get(AuthSession, digest_token(account[2])).revoked_at = database_now(writer)
        writer.flush()
        event.listen(lab_db.engine, "before_cursor_execute", observe)
        def read():
            with lab_db.session() as db:
                with pytest.raises(service.SecurityReadFailure, match="UNAUTHENTICATED"):
                    service.SecurityReadService(db).read(account[2], lambda uid: "must not return")
        future = pool.submit(read)
        try:
            assert waiting.wait(3), "Reader did not reach User lock"
            deadline = monotonic() + 3
            blocked = False
            with lab_db.session() as probe, probe.begin():
                while monotonic() < deadline:
                    blocked = probe.scalar(text("SELECT cardinality(pg_blocking_pids(:pid)) > 0"),
                                           {"pid": reader_pid[0]})
                    if blocked: break
                    sleep(0.01)
            assert blocked, "Expected real PostgreSQL lock wait"
            writer.commit()
            future.result(timeout=4)
        finally:
            writer.rollback()
            event.remove(lab_db.engine, "before_cursor_execute", observe)


def test_main_registers_all_five_routes_without_starting_application():
    from app.main import app
    documented = app.openapi()["paths"]
    assert all("get" in documented[path] for path in PATHS)
    params = documented[PATHS[0]]["get"]["parameters"]
    assert {p["name"] for p in params} == {"limit", "cursor"}
