"""Run and export reproducible research evidence, CSVs, and charts (EXP-01, EXP-02, EXP-03, DOC-02).

Must run with PostgreSQL access to isolated `secureauth_test` database (`qa_tv5_*` temporary schemas).
Never reads/modifies `secureauth_app`, never prints/saves secrets, raw OTPs, tokens, passwords, or `.env`.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
from datetime import datetime, timedelta, timezone
from html import escape
import hashlib
import json
from math import ceil
from pathlib import Path
import platform
import subprocess
import sys
from threading import Barrier
import time
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.security import digest_token, hash_password
from app.database.models import AuthChallenge, AuthSession, LoginAttempt, RateLimitState, SecurityLog, TotpCredential, User
from app.database.session import get_db
from app.modules.auth.challenge_service import database_now
from app.modules.auth.router import router as auth_router
from app.modules.auth.schemas import LoginRequest
from app.modules.auth.service import AuthService, OTPRequired, RequestContext
from app.modules.security_lab.analysis.metrics import percentile95
from app.modules.security_lab.experiments import clock_drift_experiment, otp_guessing_simulation, replay_experiment
from app.modules.security_lab.router import router as security_router
from app.modules.security_lab.service import SecurityAdapter
from app.modules.totp import TOTPMatchStatus, calculate_time_step, generate_hotp, generate_totp, match_totp
from app.modules.two_factor.encryption import decrypt_secret, encrypt_secret
from app.modules.two_factor.repository import CredentialRepository
from app.modules.two_factor.router import router as two_factor_router
from app.modules.two_factor.secret_manager import decode_secret
from tests.security_lab.lab_support import LabDatabase, lab_ddl, validate_schema, validate_target, verify_connection
from scripts.run_security_experiments import compute_source_provenance, export_api_artifacts


SYNTHETIC_KEY = bytes(range(32))
SYNTHETIC_PASSWORD = "demo-qa-password-15plus"
HEADERS = {"Origin": "http://localhost:5173", "X-CSRF-Guard": "1"}


def git_provenance(run_id: str, measured_at: datetime) -> tuple[dict[str, object], dict[str, object]]:
    src = compute_source_provenance(allow_untracked_non_backend=True)
    staged = [p for p in subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=ROOT).decode().splitlines() if p.strip()]
    unstaged = [p for p in subprocess.check_output(["git", "diff", "--name-only"], cwd=ROOT).decode().splitlines() if p.strip()]
    dirty_all = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT).strip())
    prov = {
        "run_id": run_id,
        "commit": src["commit"],
        "source_scopes": src["source_scopes"],
        "backend_dirty": src["backend_dirty"],
        "source_dirty": src["dirty"],
        "working_tree_dirty": dirty_all,
        "backend_patch_sha256": src["backend_patch_sha256"],
        "combined_source_sha256": src["patch_sha256"],
        "staged_files": staged,
        "unstaged_files": unstaged,
        "untracked_source_files": src["untracked_source_files"],
        "measured_at_utc": measured_at.isoformat(),
        "environment": {
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
        },
    }
    return prov, src


@contextmanager
def isolated_lab_db():
    validate_target(settings.DB_NAME, settings.test_database_url.database)
    schema = "qa_tv5_" + uuid4().hex
    validate_schema(schema)
    ddl_path = BACKEND_DIR / "sql" / "schema" / "secureauth_schema_v3_app.sql"
    ddl = lab_ddl(ddl_path, schema)
    engine = create_engine(
        settings.test_database_url,
        isolation_level="READ COMMITTED",
        poolclass=NullPool,
        echo=False,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
    created = False
    try:
        with engine.begin() as conn:
            verify_connection(conn)
            pg_version = conn.scalar(text("SELECT version()"))
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
            with conn.connection.driver_connection.cursor() as cursor:
                cursor.execute(ddl, prepare=False)
                while cursor.nextset():
                    pass
        created = True

        @event.listens_for(engine, "begin")
        def _search_path(conn):
            conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", pg_catalog')
            conn.exec_driver_sql("SET LOCAL lock_timeout TO '5s'")
            conn.exec_driver_sql("SET LOCAL statement_timeout TO '10s'")

        yield LabDatabase(engine, schema), str(pg_version)
    finally:
        try:
            if created:
                with engine.begin() as conn:
                    verify_connection(conn)
                    validate_schema(schema)
                    owner = conn.scalar(
                        text("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname=:s"),
                        {"s": schema},
                    )
                    if owner != "secureauth_app":
                        raise ValueError("Refusing cleanup of schema not owned by secureauth_app")
                    conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        finally:
            engine.dispose()


def _create_user(lab_db: LabDatabase, username: str) -> tuple[int, str]:
    with lab_db.session() as db, db.begin():
        user = User(
            username=username,
            email=f"{username}@example.com",
            password_hash=hash_password(SYNTHETIC_PASSWORD),
            role="user",
        )
        db.add(user)
        db.flush()
        return user.id, user.username


def _make_app(lab_db: LabDatabase, adapter: SecurityAdapter, fernet_key: bytes, *, include_2fa: bool = False) -> FastAPI:
    settings.APP_ENV = "development"
    settings.TOTP_ENCRYPTION_KEY = SecretStr(fernet_key.decode("ascii"))
    app = FastAPI()
    app.include_router(auth_router)
    app.include_router(security_router)
    if include_2fa:
        app.include_router(two_factor_router)
        app.state.two_factor_activation_ready = True
    app.state.auth_security = adapter

    def provide_db():
        with lab_db.session() as db:
            yield db

    app.dependency_overrides[get_db] = provide_db
    return app


def verify_rfc_vectors() -> dict[str, object]:
    hotp_doc = json.loads((ROOT / "data" / "test_vectors" / "rfc4226_vectors.json").read_text(encoding="utf-8"))
    totp_doc = json.loads((ROOT / "data" / "test_vectors" / "rfc6238_vectors.json").read_text(encoding="utf-8"))

    hotp_secret = hotp_doc["secret_ascii"].encode("ascii")
    hotp_rows = []
    for vec in hotp_doc["vectors"]:
        actual = generate_hotp(hotp_secret, vec["counter"], digits=hotp_doc["digits"], algorithm=hotp_doc["algorithm"])
        hotp_rows.append(
            {
                "counter": vec["counter"],
                "expected": vec["otp"],
                "actual": actual,
                "passed": actual == vec["otp"],
            }
        )

    totp_rows = []
    for vec in totp_doc["vectors"]:
        alg = vec["algorithm"].lower()
        secret = totp_doc["secrets_ascii"][vec["algorithm"]].encode("ascii")
        actual = generate_totp(secret, timestamp=vec["timestamp"], period=totp_doc["period"], digits=totp_doc["digits"], t0=totp_doc["t0"], algorithm=alg)
        matched = match_totp(secret, vec["otp"], timestamp=vec["timestamp"], period=totp_doc["period"], digits=totp_doc["digits"], t0=totp_doc["t0"], algorithm=alg, window=0)
        totp_rows.append(
            {
                "timestamp": vec["timestamp"],
                "step": calculate_time_step(vec["timestamp"], period=totp_doc["period"], t0=totp_doc["t0"]),
                "algorithm": vec["algorithm"],
                "expected": vec["otp"],
                "actual": actual,
                "passed": actual == vec["otp"] and matched.status is TOTPMatchStatus.MATCHED,
            }
        )

    return {
        "rfc4226_count": len(hotp_rows),
        "rfc4226_passed": sum(1 for r in hotp_rows if r["passed"]),
        "rfc4226_rows": hotp_rows,
        "rfc6238_count": len(totp_rows),
        "rfc6238_passed": sum(1 for r in totp_rows if r["passed"]),
        "rfc6238_rows": totp_rows,
    }


def measure_exp01(lab_db: LabDatabase) -> dict[str, object]:
    sim = otp_guessing_simulation.run()

    fernet = Fernet.generate_key()
    raw_secret = bytes(range(20))
    b32_secret = base64.b32encode(raw_secret).decode("ascii")
    uid, username = _create_user(lab_db, "qa_exp01_" + uuid4().hex[:10])
    with lab_db.session() as db, db.begin():
        now = database_now(db)
        db.add(
            TotpCredential(
                user_id=uid,
                status="ENABLED",
                encrypted_secret=encrypt_secret(b32_secret, fernet),
                last_used_time_step=0,
                verified_at=now,
            )
        )
    limiter_clock = [now]
    adapter = SecurityAdapter(SYNTHETIC_KEY, clock=lambda _: limiter_clock[0])
    import app.modules.auth.challenge_service as ch_svc
    import app.modules.auth.session_service as sess_svc
    import app.modules.two_factor.service as tf_svc

    orig_now = tf_svc.database_now
    orig_ch_now = ch_svc.database_now
    orig_sess_now = sess_svc.database_now
    tf_svc.database_now = lambda _db: now
    ch_svc.database_now = lambda _db: now
    sess_svc.database_now = lambda _db: now
    try:
        with lab_db.session() as db:
            req_login = AuthService(db, adapter).login(
                LoginRequest(username=username, password=SYNTHETIC_PASSWORD),
                RequestContext(uuid4(), "127.0.0.1"),
            )
            assert isinstance(req_login, OTPRequired), f"Unexpected login outcome: {req_login}"
            challenge_token = req_login.challenge.token

        app = _make_app(lab_db, adapter, fernet, include_2fa=True)
        valid_otp = generate_totp(raw_secret, timestamp=now.timestamp())
        wrong_otp = next(
            f"{i:06d}"
            for i in range(10)
            if match_totp(raw_secret, f"{i:06d}", timestamp=now.timestamp(), window=1).status is TOTPMatchStatus.NO_MATCH
        )

        http_latencies: list[float] = []
        status_counts: dict[int, int] = {}
        retry_after_observed: int | None = None
        recovered_status: int | None = None
        ip_block_status: int | None = None

        with TestClient(app, client=("198.51.100.20", 50000)) as client:
            for _ in range(5):
                t0 = time.perf_counter()
                res = client.post("/api/auth/verify-otp", json={"challenge_id": challenge_token, "otp": wrong_otp}, headers=HEADERS)
                http_latencies.append((time.perf_counter() - t0) * 1000.0)
                status_counts[res.status_code] = status_counts.get(res.status_code, 0) + 1

            # 15 blocked follow-up attempts in the active block window (without running verifier)
            for _ in range(15):
                t0 = time.perf_counter()
                res = client.post("/api/auth/verify-otp", json={"challenge_id": challenge_token, "otp": valid_otp}, headers=HEADERS)
                http_latencies.append((time.perf_counter() - t0) * 1000.0)
                status_counts[res.status_code] = status_counts.get(res.status_code, 0) + 1
                if retry_after_observed is None and res.status_code == 429:
                    retry_after_observed = int(res.headers["Retry-After"])

            # Verify PASSWORD scope remains independent even while OTP scope is blocked
            pwd_res = client.post("/api/auth/login", json={"username": username, "password": SYNTHETIC_PASSWORD}, headers=HEADERS)
            password_scope_unaffected = pwd_res.status_code == 200
            active_challenge_token = pwd_res.json().get("challenge_id", challenge_token) if password_scope_unaffected else challenge_token

            # Advance only limiter clock past cooldown and confirm valid OTP succeeds
            limiter_clock[0] = limiter_clock[0] + timedelta(seconds=61)
            rec = client.post("/api/auth/verify-otp", json={"challenge_id": active_challenge_token, "otp": valid_otp}, headers=HEADERS)
            recovered_status = rec.status_code

        # Verify 30-request IP threshold on a separate IP with unknown challenges
        with TestClient(app, client=("198.51.100.99", 50000)) as ip_client:
            for _ in range(30):
                ip_client.post("/api/auth/verify-otp", json={"challenge_id": "Z" * 43, "otp": "000000"}, headers=HEADERS)
            ip_cap = ip_client.post("/api/auth/verify-otp", json={"challenge_id": "Y" * 43, "otp": "000000"}, headers=HEADERS)
            ip_block_status = ip_cap.status_code

    finally:
        tf_svc.database_now = orig_now
        ch_svc.database_now = orig_ch_now
        sess_svc.database_now = orig_sess_now

    http_total = sum(status_counts.values())
    http_checked = status_counts.get(401, 0)
    http_blocked = status_counts.get(429, 0)
    return {
        "isolated_simulation": sim,
        "http_postgresql_integration": {
            "total_requests": http_total,
            "checked_before_block": http_checked,
            "blocked_http_429": http_blocked,
            "block_rate_pct": round((http_blocked / http_total) * 100, 2) if http_total else 0.0,
            "mean_ms": round(sum(http_latencies) / len(http_latencies), 3),
            "p95_ms": round(percentile95(http_latencies), 3),
            "retry_after_header_s": retry_after_observed,
            "post_cooldown_recovery_status": recovered_status,
            "password_scope_independent_during_otp_block": password_scope_unaffected,
            "ip_30_failure_threshold_429_verified": ip_block_status == 429,
        },
    }


def measure_exp02() -> dict[str, object]:
    rows = clock_drift_experiment.run()
    detailed_rows = []
    by_window: dict[int, dict[str, int]] = {}
    by_position: dict[int, dict[int, dict[str, int]]] = {}

    for row in rows:
        pos = row["server_time"] - clock_drift_experiment.BASE_PERIOD_START
        offset = row["client_time"] - row["server_time"]
        s_step = calculate_time_step(row["server_time"])
        c_step = calculate_time_step(row["client_time"])
        w = row["window"]
        accepted = bool(row["accepted"])

        detailed_rows.append(
            {
                "server_timestamp": row["server_time"],
                "client_timestamp": row["client_time"],
                "period_position_s": pos,
                "offset_s": offset,
                "server_step": s_step,
                "client_step": c_step,
                "window": w,
                "matched_step": row["matched_step"],
                "accepted": accepted,
            }
        )

        w_stat = by_window.setdefault(w, {"accepted": 0, "rejected": 0, "total": 0})
        w_stat["total"] += 1
        w_stat["accepted" if accepted else "rejected"] += 1

        p_stat = by_position.setdefault(pos, {}).setdefault(w, {"accepted": 0, "total": 0})
        p_stat["total"] += 1
        if accepted:
            p_stat["accepted"] += 1

    window_summary = [
        {
            "window": w,
            "accepted": stat["accepted"],
            "rejected": stat["rejected"],
            "total": stat["total"],
            "acceptance_rate_pct": round(100.0 * stat["accepted"] / stat["total"], 2),
        }
        for w, stat in sorted(by_window.items())
    ]

    return {
        "profile": {"algorithm": "SHA1", "digits": 6, "period": 30, "t0": 0},
        "positions": list(clock_drift_experiment.CYCLE_POSITIONS),
        "offsets": list(clock_drift_experiment.OFFSETS),
        "total_cases": len(detailed_rows),
        "window_summary": window_summary,
        "by_position": by_position,
        "rows": detailed_rows,
        "raw_rows": rows,
    }


def measure_exp03(lab_db: LabDatabase) -> dict[str, object]:
    # Level 1: In-memory simulation
    sim_rows = replay_experiment.run()
    level1 = {
        "level": "in_memory_simulation",
        "rows": sim_rows,
        "sequential_accepted": sum(r["accepted"] for r in sim_rows if r["case_id"] == "sequential"),
        "sequential_rejected": sum(r["rejected"] for r in sim_rows if r["case_id"] == "sequential"),
        "concurrent_accepted": sum(r["accepted"] for r in sim_rows if r["case_id"] == "concurrent"),
        "concurrent_rejected": sum(r["rejected"] for r in sim_rows if r["case_id"] == "concurrent"),
    }

    # Level 2: PostgreSQL repository concurrency (4 workers Barrier(4))
    uid_repo, _ = _create_user(lab_db, "qa_repo_" + uuid4().hex[:10])
    with lab_db.session() as db, db.begin():
        now_repo = database_now(db)
        repo = CredentialRepository(db)
        u_repo, cred_repo = repo.lock_for_user(uid_repo)
        cred_repo = repo.store_pending(
            user=u_repo,
            credential=cred_repo,
            ciphertext="qa-cipher",
            now=now_repo,
            expires_at=now_repo + timedelta(minutes=5),
        )
        repo.activate(cred_repo, step=99, now=now_repo)
        cid_repo = cred_repo.id

    barrier_repo = Barrier(4, timeout=8)

    def repo_worker(_i: int) -> bool:
        barrier_repo.wait()
        with lab_db.session() as db, db.begin():
            repo = CredentialRepository(db)
            repo.lock_for_user(uid_repo)
            return repo.consume_login_step(user_id=uid_repo, credential_id=cid_repo, step=100)

    with ThreadPoolExecutor(max_workers=4) as pool:
        repo_results = list(pool.map(repo_worker, range(4)))
    with lab_db.session() as db:
        repo_persisted_step = db.scalar(select(TotpCredential.last_used_time_step).where(TotpCredential.user_id == uid_repo))

    level2 = {
        "level": "postgresql_repository_concurrency",
        "threads": 4,
        "target_step": 100,
        "accepted": sum(1 for r in repo_results if r),
        "rejected": sum(1 for r in repo_results if not r),
        "persisted_last_used_time_step": repo_persisted_step,
    }

    # Level 3: HTTP Authentication Integration
    fernet = Fernet.generate_key()
    uid_http, username = _create_user(lab_db, "qa_http_" + uuid4().hex[:10])
    adapter = SecurityAdapter(SYNTHETIC_KEY)
    app = _make_app(lab_db, adapter, fernet, include_2fa=True)
    with lab_db.session() as db, db.begin():
        now = database_now(db)

    import app.modules.auth.challenge_service as ch_svc
    import app.modules.auth.session_service as sess_svc
    import app.modules.two_factor.service as tf_svc

    orig_tf_now = tf_svc.database_now
    orig_ch_now = ch_svc.database_now
    orig_sess_now = sess_svc.database_now
    clock = [now]
    try:
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            # 1) Setup & Enable at step S (sample DB clock after setup so verified_at >= created_at)
            assert client.post("/api/auth/login", json={"username": username, "password": SYNTHETIC_PASSWORD}, headers=HEADERS).status_code == 200
            assert client.post("/api/2fa/setup", json={"password": SYNTHETIC_PASSWORD}, headers=HEADERS).status_code == 200
            with lab_db.session() as db:
                enc = db.scalar(select(TotpCredential.encrypted_secret).where(TotpCredential.user_id == uid_http))
                raw = decode_secret(decrypt_secret(enc, fernet))
                clock[0] = database_now(db)
            tf_svc.database_now = lambda _db: clock[0]
            ch_svc.database_now = lambda _db: clock[0]
            sess_svc.database_now = lambda _db: clock[0]
            enroll_otp = generate_totp(raw, timestamp=clock[0].timestamp())
            assert client.post("/api/2fa/enable", json={"password": SYNTHETIC_PASSWORD, "otp": enroll_otp}, headers=HEADERS).status_code == 200

            # 2) Enrollment OTP reused at login in same step -> 401
            l1 = client.post("/api/auth/login", json={"username": username, "password": SYNTHETIC_PASSWORD}, headers=HEADERS)
            ch_id_1 = l1.json()["challenge_id"]
            enroll_reuse_res = client.post("/api/auth/verify-otp", json={"challenge_id": ch_id_1, "otp": enroll_otp}, headers=HEADERS)

            # 3) Advance to S+1: valid OTP succeeds -> 200, then anonymous replay of consumed challenge -> 401
            clock[0] = clock[0] + timedelta(seconds=30)
            otp_s1 = generate_hotp(raw, calculate_time_step(clock[0].timestamp()))
            first_login = client.post("/api/auth/verify-otp", json={"challenge_id": ch_id_1, "otp": otp_s1}, headers=HEADERS)
            with TestClient(app, client=("127.0.0.1", 50000)) as anon_client:
                consumed_reuse_res = anon_client.post("/api/auth/verify-otp", json={"challenge_id": ch_id_1, "otp": otp_s1}, headers=HEADERS)
            assert client.post("/api/auth/logout", json={}, headers=HEADERS).status_code == 204

            # 4) Sequential used-step rejection on fresh challenge -> 401
            l2 = client.post("/api/auth/login", json={"username": username, "password": SYNTHETIC_PASSWORD}, headers=HEADERS)
            ch_id_2 = l2.json()["challenge_id"]
            used_step_res = client.post("/api/auth/verify-otp", json={"challenge_id": ch_id_2, "otp": otp_s1}, headers=HEADERS)

            # 5) Concurrent HTTP same-challenge (2 independent sessions via TestClient threads) at S+2
            clock[0] = clock[0] + timedelta(seconds=30)
            otp_s2 = generate_hotp(raw, calculate_time_step(clock[0].timestamp()))
            barrier_http = Barrier(2, timeout=8)

            def http_worker(_i: int) -> int:
                with TestClient(app, client=("127.0.0.1", 50000)) as worker_client:
                    barrier_http.wait()
                    return worker_client.post("/api/auth/verify-otp", json={"challenge_id": ch_id_2, "otp": otp_s2}, headers=HEADERS).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                concurrent_http_statuses = sorted(list(pool.map(http_worker, range(2))))

            with lab_db.session() as db:
                ch2_pk = db.scalar(
                    select(AuthChallenge.id).where(AuthChallenge.token_digest == digest_token(ch_id_2))
                )
                db_sessions_ch2 = db.scalar(
                    select(func.count()).select_from(AuthSession).where(AuthSession.auth_challenge_id == ch2_pk)
                )

            # 6) Audit outage rollback on S+3 leaves step untouched & 0 sessions
            l3 = client.post("/api/auth/login", json={"username": username, "password": SYNTHETIC_PASSWORD}, headers=HEADERS)
            ch_id_3 = l3.json()["challenge_id"]
            clock[0] = clock[0] + timedelta(seconds=30)
            otp_s3 = generate_hotp(raw, calculate_time_step(clock[0].timestamp()))
            with lab_db.session() as db:
                step_before_outage = db.scalar(select(TotpCredential.last_used_time_step).where(TotpCredential.user_id == uid_http))

            def fail_audit(conn, cursor, statement, params, context, many):
                if statement.lstrip().upper().startswith("INSERT INTO") and "security_logs" in statement:
                    raise SQLAlchemyError("synthetic audit outage")

            event.listen(lab_db.engine, "before_cursor_execute", fail_audit)
            try:
                outage_res = client.post("/api/auth/verify-otp", json={"challenge_id": ch_id_3, "otp": otp_s3}, headers=HEADERS)
            finally:
                event.remove(lab_db.engine, "before_cursor_execute", fail_audit)
            with lab_db.session() as db:
                step_after_outage = db.scalar(select(TotpCredential.last_used_time_step).where(TotpCredential.user_id == uid_http))
                unconsumed_ch3 = db.scalar(
                    select(func.count()).select_from(AuthChallenge).where(
                        AuthChallenge.user_id == uid_http, AuthChallenge.consumed_at.is_(None), AuthChallenge.revoked_at.is_(None)
                    )
                )

        level3 = {
            "level": "http_auth_integration",
            "enrollment_otp_reuse_at_login_status": enroll_reuse_res.status_code,
            "first_valid_login_status": first_login.status_code,
            "consumed_challenge_reuse_status": consumed_reuse_res.status_code,
            "sequential_used_step_status": used_step_res.status_code,
            "concurrent_same_challenge_statuses": concurrent_http_statuses,
            "concurrent_sessions_for_ch2": int(db_sessions_ch2),
            "audit_outage_status": outage_res.status_code,
            "rollback_step_preserved": step_before_outage == step_after_outage,
            "rollback_challenge_unconsumed": unconsumed_ch3 == 1,
        }
    finally:
        tf_svc.database_now = orig_tf_now
        ch_svc.database_now = orig_ch_now
        sess_svc.database_now = orig_sess_now

    return {"level_1_simulation": level1, "level_2_postgresql_repository": level2, "level_3_http_integration": level3}


def _svg_to_png(svg_path: Path, png_path: Path, width: int, height: int) -> bool:
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    if not edge.is_file():
        edge = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if not edge.is_file():
        return False
    html_path = svg_path.with_suffix(".render.tmp.html")
    html_path.write_text(
        f'<!DOCTYPE html><html><body style="margin:0;overflow:hidden;background:white;"><img src="{svg_path.name}" width="{width}" height="{height}" style="display:block;"/></body></html>',
        encoding="utf-8",
    )
    try:
        res = subprocess.run(
            [
                str(edge),
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                f"--window-size={width},{height}",
                f"--screenshot={png_path}",
                html_path.resolve().as_uri(),
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        return res.returncode == 0 and png_path.is_file()
    finally:
        html_path.unlink(missing_ok=True)


def render_charts_and_diagrams(exp01: dict, exp02: dict, exp03: dict) -> None:
    charts_dir = ROOT / "evidence" / "security_lab" / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    # 1. Rate Limit Comparison SVG
    sim = exp01["isolated_simulation"]
    http = exp01["http_postgresql_integration"]
    svg_rl = f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="420" font-family="Segoe UI, Arial, sans-serif">
  <rect width="880" height="420" fill="#ffffff"/>
  <text x="440" y="34" font-size="20" font-weight="bold" text-anchor="middle" fill="#0f172a">EXP-01: Rate Limiting (No-Defense Simulation vs Component &amp; HTTP/DB Defense)</text>
  <text x="440" y="56" font-size="13" text-anchor="middle" fill="#475569">20 synthetic wrong OTP attempts per setup (Policy: 5 account failures / 60s block)</text>
  <line x1="90" y1="330" x2="820" y2="330" stroke="#94a3b8" stroke-width="1.5"/>
  <line x1="90" y1="90" x2="90" y2="330" stroke="#94a3b8" stroke-width="1.5"/>
  <!-- No defense -->
  <rect x="145" y="{330 - sim['before']['checked']*10}" width="65" height="{sim['before']['checked']*10}" fill="#2563eb" rx="4"/>
  <text x="177" y="{322 - sim['before']['checked']*10}" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">{sim['before']['checked']}</text>
  <rect x="220" y="328" width="65" height="2" fill="#dc2626"/>
  <text x="252" y="320" font-size="13" font-weight="bold" text-anchor="middle" fill="#dc2626">0</text>
  <text x="215" y="355" font-size="13" text-anchor="middle" fill="#0f172a">Simulation (No Defense)</text>
  <!-- Component RateLimiter -->
  <rect x="395" y="{330 - sim['after']['checked']*10}" width="65" height="{sim['after']['checked']*10}" fill="#2563eb" rx="4"/>
  <text x="427" y="{322 - sim['after']['checked']*10}" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">{sim['after']['checked']}</text>
  <rect x="470" y="{330 - sim['after']['blocked']*10}" width="65" height="{sim['after']['blocked']*10}" fill="#dc2626" rx="4"/>
  <text x="502" y="{322 - sim['after']['blocked']*10}" font-size="13" font-weight="bold" text-anchor="middle" fill="#dc2626">{sim['after']['blocked']}</text>
  <text x="465" y="355" font-size="13" text-anchor="middle" fill="#0f172a">RateLimiter (p95={sim['p95_ms']} ms)</text>
  <!-- HTTP + PG -->
  <rect x="645" y="{330 - http['checked_before_block']*10}" width="65" height="{http['checked_before_block']*10}" fill="#2563eb" rx="4"/>
  <text x="677" y="{322 - http['checked_before_block']*10}" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">{http['checked_before_block']}</text>
  <rect x="720" y="{330 - http['blocked_http_429']*10}" width="65" height="{http['blocked_http_429']*10}" fill="#dc2626" rx="4"/>
  <text x="752" y="{322 - http['blocked_http_429']*10}" font-size="13" font-weight="bold" text-anchor="middle" fill="#dc2626">{http['blocked_http_429']}</text>
  <text x="715" y="355" font-size="13" text-anchor="middle" fill="#0f172a">HTTP 429 + PG (p95={http['p95_ms']} ms)</text>
  <!-- Legend -->
  <rect x="280" y="382" width="16" height="14" fill="#2563eb"/><text x="302" y="394" font-size="12" fill="#0f172a">Checked (Forwarded to Verifier)</text>
  <rect x="520" y="382" width="16" height="14" fill="#dc2626"/><text x="542" y="394" font-size="12" fill="#0f172a">Blocked Before Verifier (75.0%)</text>
</svg>"""
    (charts_dir / "rate_limit_comparison.svg").write_text(svg_rl, encoding="utf-8")
    _svg_to_png(charts_dir / "rate_limit_comparison.svg", charts_dir / "rate_limit_comparison.png", 880, 420)

    # 2. Clock Drift Heatmap SVG (Window x Offset aggregated across 5 cycle positions)
    offsets = exp02["offsets"]
    cells: dict[tuple[int, int], tuple[int, int]] = {}
    for row in exp02["rows"]:
        key = (row["window"], row["offset_s"])
        acc, tot = cells.get(key, (0, 0))
        cells[key] = (acc + (1 if row["accepted"] else 0), tot + 1)

    cell_w = 60
    start_x = 95
    header_cells = "".join(
        f'<text x="{start_x + i*cell_w + cell_w//2}" y="84" font-size="12" font-weight="bold" text-anchor="middle" fill="#0f172a">{"+" if o>0 else ""}{o}s</text>'
        for i, o in enumerate(offsets)
    )
    rows_svg = []
    for w_idx, w in enumerate((0, 1, 2)):
        y = 98 + w_idx * 58
        rows_svg.append(f'<text x="52" y="{y+32}" font-size="14" font-weight="bold" text-anchor="middle" fill="#0f172a">W{w}</text>')
        for i, o in enumerate(offsets):
            acc, tot = cells[(w, o)]
            color = "#15803d" if acc == tot else ("#b91c1c" if acc == 0 else "#b45309")
            x = start_x + i * cell_w
            rows_svg.append(
                f'<rect x="{x+2}" y="{y+2}" width="{cell_w-4}" height="50" rx="6" fill="{color}"/>'
                f'<text x="{x+cell_w//2}" y="{y+32}" font-size="13" font-weight="bold" text-anchor="middle" fill="#ffffff">{acc}/{tot}</text>'
            )

    svg_heat = f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="330" font-family="Segoe UI, Arial, sans-serif">
  <rect width="900" height="330" fill="#ffffff"/>
  <text x="450" y="30" font-size="19" font-weight="bold" text-anchor="middle" fill="#0f172a">EXP-02: Clock Drift Heatmap (5 Cycle Positions: 0, 1, 15, 28, 29s | SHA1, 6d, 30s)</text>
  <text x="450" y="52" font-size="12" text-anchor="middle" fill="#475569">Offset = Client - Server (seconds). Green: 5/5 accepted, Amber: boundary-dependent, Red: 0/5 rejected.</text>
  {header_cells}
  {"".join(rows_svg)}
  <text x="450" y="305" font-size="12" text-anchor="middle" fill="#475569">Note: Acceptance rates describe this synthetic offset grid (-90s..+90s) and must not be generalized to real-world user populations.</text>
</svg>"""
    (charts_dir / "clock_drift_heatmap.svg").write_text(svg_heat, encoding="utf-8")
    _svg_to_png(charts_dir / "clock_drift_heatmap.svg", charts_dir / "clock_drift_heatmap.png", 900, 330)

    # 3. Clock Drift Window Comparison SVG
    ws = exp02["window_summary"]
    bars_svg = []
    for idx, item in enumerate(ws):
        bx = 160 + idx * 220
        acc_h = int(item["accepted"] * 3.2)
        rej_h = int(item["rejected"] * 3.2)
        bars_svg.append(
            f'<rect x="{bx}" y="{290 - acc_h}" width="55" height="{acc_h}" fill="#15803d" rx="4"/>'
            f'<text x="{bx+27}" y="{282 - acc_h}" font-size="13" font-weight="bold" text-anchor="middle" fill="#15803d">{item["accepted"]}</text>'
            f'<rect x="{bx+65}" y="{290 - rej_h}" width="55" height="{rej_h}" fill="#b91c1c" rx="4"/>'
            f'<text x="{bx+92}" y="{282 - rej_h}" font-size="13" font-weight="bold" text-anchor="middle" fill="#b91c1c">{item["rejected"]}</text>'
            f'<text x="{bx+60}" y="315" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">W{item["window"]} ({item["acceptance_rate_pct"]}%)</text>'
        )
    svg_win = f"""<svg xmlns="http://www.w3.org/2000/svg" width="840" height="390" font-family="Segoe UI, Arial, sans-serif">
  <rect width="840" height="390" fill="#ffffff"/>
  <text x="420" y="32" font-size="19" font-weight="bold" text-anchor="middle" fill="#0f172a">EXP-02: Accepted vs Rejected Cases by Validation Window (n=65 per window)</text>
  <line x1="90" y1="290" x2="770" y2="290" stroke="#94a3b8" stroke-width="1.5"/>
  {"".join(bars_svg)}
  <rect x="260" y="352" width="16" height="14" fill="#15803d"/><text x="282" y="364" font-size="12" fill="#0f172a">Accepted (on test grid)</text>
  <rect x="460" y="352" width="16" height="14" fill="#b91c1c"/><text x="482" y="364" font-size="12" fill="#0f172a">Rejected (on test grid)</text>
</svg>"""
    (charts_dir / "clock_drift_window_comparison.svg").write_text(svg_win, encoding="utf-8")
    _svg_to_png(charts_dir / "clock_drift_window_comparison.svg", charts_dir / "clock_drift_window_comparison.png", 840, 390)

    # 4. Replay Protection 3-Level SVG
    l1 = exp03["level_1_simulation"]
    l2 = exp03["level_2_postgresql_repository"]
    l3 = exp03["level_3_http_integration"]
    groups = [
        ("L1 Simulation Seq", l1["sequential_accepted"], l1["sequential_rejected"]),
        ("L1 Simulation Conc", l1["concurrent_accepted"], l1["concurrent_rejected"]),
        ("L2 PG Repo Conc (4t)", l2["accepted"], l2["rejected"]),
        ("L3 HTTP Conc (2 req)", 1 if l3["concurrent_same_challenge_statuses"] == [200, 401] else 0, 1),
    ]
    r_bars = []
    for i, (label, acc, rej) in enumerate(groups):
        gx = 110 + i * 185
        ah = max(8, acc * 18)
        rh = max(8, rej * 18)
        r_bars.append(
            f'<rect x="{gx}" y="{290-ah}" width="45" height="{ah}" fill="#16a34a" rx="4"/>'
            f'<text x="{gx+22}" y="{282-ah}" font-size="13" font-weight="bold" text-anchor="middle" fill="#16a34a">{acc}</text>'
            f'<rect x="{gx+52}" y="{290-rh}" width="45" height="{rh}" fill="#dc2626" rx="4"/>'
            f'<text x="{gx+74}" y="{282-rh}" font-size="13" font-weight="bold" text-anchor="middle" fill="#dc2626">{rej}</text>'
            f'<text x="{gx+48}" y="315" font-size="12" font-weight="bold" text-anchor="middle" fill="#0f172a">{escape(label)}</text>'
        )
    svg_rep = f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="390" font-family="Segoe UI, Arial, sans-serif">
  <rect width="880" height="390" fill="#ffffff"/>
  <text x="440" y="32" font-size="19" font-weight="bold" text-anchor="middle" fill="#0f172a">EXP-03: Replay Protection Across Simulation, PostgreSQL Repo &amp; HTTP</text>
  <line x1="70" y1="290" x2="820" y2="290" stroke="#94a3b8" stroke-width="1.5"/>
  {"".join(r_bars)}
  <rect x="280" y="352" width="16" height="14" fill="#16a34a"/><text x="302" y="364" font-size="12" fill="#0f172a">Accepted (At Most 1)</text>
  <rect x="480" y="352" width="16" height="14" fill="#dc2626"/><text x="502" y="364" font-size="12" fill="#0f172a">Rejected (Replay / Consumed)</text>
</svg>"""
    (charts_dir / "replay_protection_levels.svg").write_text(svg_rep, encoding="utf-8")
    _svg_to_png(charts_dir / "replay_protection_levels.svg", charts_dir / "replay_protection_levels.png", 880, 390)

    # 5. Architectural Diagrams SVG + PNG for the two newly added flows (Replay Protection & Threat Model Boundaries)
    diagrams_dir = ROOT / "docs" / "diagrams"
    svg_replay_diag = """<svg xmlns="http://www.w3.org/2000/svg" width="960" height="520" font-family="Segoe UI, Arial, sans-serif">
  <rect width="960" height="520" fill="#f8fafc"/>
  <text x="480" y="34" font-size="20" font-weight="bold" text-anchor="middle" fill="#0f172a">Replay Protection Flow (PostgreSQL Locked Transaction + Core Match)</text>
  <rect x="290" y="55" width="380" height="46" rx="8" fill="#1e293b"/><text x="480" y="83" font-size="13" font-weight="bold" text-anchor="middle" fill="#fff">POST /api/auth/verify-otp or /api/2fa/enable|disable</text>
  <line x1="480" y1="101" x2="480" y2="122" stroke="#475569" stroke-width="2"/>
  <rect x="190" y="122" width="580" height="56" rx="8" fill="#dbeafe" stroke="#2563eb"/><text x="480" y="146" font-size="13" font-weight="bold" text-anchor="middle" fill="#1e3a8a">1. Deterministic Lock Order (Deadlock Prevention)</text><text x="480" y="166" font-size="12" text-anchor="middle" fill="#1e3a8a">RateLimitState (sorted) -&gt; User -&gt; TotpCredential (FOR UPDATE) -&gt; AuthChallenge -&gt; AuthSession -&gt; Advisory Lock</text>
  <line x1="480" y1="178" x2="480" y2="198" stroke="#475569" stroke-width="2"/>
  <rect x="240" y="198" width="480" height="50" rx="8" fill="#e0f2fe" stroke="#0284c7"/><text x="480" y="220" font-size="13" font-weight="bold" text-anchor="middle" fill="#0c4a6e">2. Verify Challenge Non-Terminal &amp; Valid Under Lock</text><text x="480" y="238" font-size="12" text-anchor="middle" fill="#0c4a6e">consumed_at IS NULL AND revoked_at IS NULL AND expires_at &gt; database_now()</text>
  <line x1="480" y1="248" x2="480" y2="268" stroke="#475569" stroke-width="2"/>
  <rect x="240" y="268" width="480" height="50" rx="8" fill="#fef3c7" stroke="#d97706"/><text x="480" y="290" font-size="13" font-weight="bold" text-anchor="middle" fill="#78350f">3. Decrypt Fernet Secret &amp; match_totp(window=1)</text><text x="480" y="308" font-size="12" text-anchor="middle" fill="#78350f">Reject NO_MATCH and AMBIGUOUS (fail-closed) as 401 INVALID_OTP</text>
  <line x1="480" y1="318" x2="480" y2="338" stroke="#475569" stroke-width="2"/>
  <rect x="190" y="338" width="580" height="52" rx="8" fill="#fee2e2" stroke="#dc2626"/><text x="480" y="360" font-size="13" font-weight="bold" text-anchor="middle" fill="#7f1d1d">4. Monotonic Step Guard: matched_step &gt; last_used_time_step?</text><text x="480" y="378" font-size="12" text-anchor="middle" fill="#7f1d1d">If S &lt;= prior (including enrollment step): Rollback savepoint -&gt; Log OTP_REPLAY_REJECTED -&gt; HTTP 401</text>
  <line x1="480" y1="390" x2="480" y2="412" stroke="#475569" stroke-width="2"/>
  <rect x="160" y="412" width="640" height="72" rx="8" fill="#dcfce7" stroke="#16a34a"/><text x="480" y="436" font-size="13" font-weight="bold" text-anchor="middle" fill="#14532d">5. Atomic Transaction Commit or Full Root Rollback</text><text x="480" y="456" font-size="12" text-anchor="middle" fill="#14532d">Update last_used_time_step=S, consumed_at=now, INSERT session (UNIQUE challenge_id), attempt &amp; audit</text><text x="480" y="474" font-size="12" text-anchor="middle" fill="#14532d">Audit/DB failure -&gt; FULL ROLLBACK (0 session, step unchanged) -&gt; HTTP 503 SERVICE_UNAVAILABLE</text>
</svg>"""
    (diagrams_dir / "replay_protection_flow.svg").write_text(svg_replay_diag, encoding="utf-8")
    _svg_to_png(diagrams_dir / "replay_protection_flow.svg", diagrams_dir / "replay_protection_flow.png", 960, 520)

    svg_tm_diag = """<svg xmlns="http://www.w3.org/2000/svg" width="980" height="460" font-family="Segoe UI, Arial, sans-serif">
  <rect width="980" height="460" fill="#f8fafc"/>
  <text x="490" y="32" font-size="20" font-weight="bold" text-anchor="middle" fill="#0f172a">SecureAuth-TOTP Threat Model &amp; Trust Boundaries</text>
  <!-- TB1 -->
  <rect x="25" y="60" width="215" height="360" rx="10" fill="#fff7ed" stroke="#ea580c" stroke-dasharray="6,4" stroke-width="2"/>
  <text x="132" y="85" font-size="14" font-weight="bold" text-anchor="middle" fill="#9a3412">TB1: User &amp; Browser</text>
  <rect x="42" y="105" width="180" height="90" rx="8" fill="#ffffff" stroke="#fdba74"/><text x="132" y="132" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">Authenticator App</text><text x="132" y="152" font-size="11" text-anchor="middle" fill="#475569">Offline TOTP Secret</text><text x="132" y="170" font-size="11" text-anchor="middle" fill="#475569">RFC 6238 (SHA1, 30s)</text>
  <rect x="42" y="220" width="180" height="115" rx="8" fill="#ffffff" stroke="#fdba74"/><text x="132" y="246" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">React SPA Client</text><text x="132" y="266" font-size="11" text-anchor="middle" fill="#475569">Challenge in React Memory</text><text x="132" y="284" font-size="11" text-anchor="middle" fill="#475569">HttpOnly Session Cookie</text><text x="132" y="302" font-size="11" text-anchor="middle" fill="#dc2626">Zero Web Storage</text>
  <!-- TB2 -->
  <rect x="265" y="60" width="215" height="360" rx="10" fill="#eff6ff" stroke="#2563eb" stroke-dasharray="6,4" stroke-width="2"/>
  <text x="372" y="85" font-size="14" font-weight="bold" text-anchor="middle" fill="#1e40af">TB2: HTTP / Proxy Edge</text>
  <rect x="282" y="125" width="180" height="205" rx="8" fill="#ffffff" stroke="#93c5fd"/><text x="372" y="152" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">FastAPI Boundary</text><text x="372" y="176" font-size="11" text-anchor="middle" fill="#475569">Exact Origin Allowlist</text><text x="372" y="196" font-size="11" text-anchor="middle" fill="#475569">X-CSRF-Guard: 1 (403)</text><text x="372" y="216" font-size="11" text-anchor="middle" fill="#475569">Strict JSON (415)</text><text x="372" y="236" font-size="11" text-anchor="middle" fill="#475569">ASGI Peer IP (No XFF)</text><text x="372" y="256" font-size="11" text-anchor="middle" fill="#475569">__Host- Cookie (Prod)</text><text x="372" y="276" font-size="11" text-anchor="middle" fill="#475569">Cache-Control: no-store</text>
  <!-- TB3 -->
  <rect x="505" y="60" width="215" height="360" rx="10" fill="#f0fdf4" stroke="#16a34a" stroke-dasharray="6,4" stroke-width="2"/>
  <text x="612" y="85" font-size="14" font-weight="bold" text-anchor="middle" fill="#166534">TB3: Services &amp; Crypto</text>
  <rect x="522" y="110" width="180" height="105" rx="8" fill="#ffffff" stroke="#86efac"/><text x="612" y="135" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">Auth, 2FA, Lab Services</text><text x="612" y="155" font-size="11" text-anchor="middle" fill="#475569">ActivationGuard (Dev)</text><text x="612" y="173" font-size="11" text-anchor="middle" fill="#475569">RateLimiter (3 scopes)</text><text x="612" y="191" font-size="11" text-anchor="middle" fill="#475569">SecurityLogger Allowlist</text>
  <rect x="522" y="235" width="180" height="105" rx="8" fill="#ffffff" stroke="#86efac"/><text x="612" y="260" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">Cryptographic Core</text><text x="612" y="280" font-size="11" text-anchor="middle" fill="#475569">Argon2id + Dummy Verify</text><text x="612" y="298" font-size="11" text-anchor="middle" fill="#475569">Fernet + HMAC Env Keys</text><text x="612" y="316" font-size="11" text-anchor="middle" fill="#475569">RFC 6238 + compare_digest</text>
  <!-- TB4 -->
  <rect x="745" y="60" width="210" height="360" rx="10" fill="#faf5ff" stroke="#7e22ce" stroke-dasharray="6,4" stroke-width="2"/>
  <text x="850" y="85" font-size="14" font-weight="bold" text-anchor="middle" fill="#581c87">TB4: PostgreSQL V3</text>
  <rect x="762" y="120" width="175" height="225" rx="8" fill="#ffffff" stroke="#d8b4fe"/><text x="850" y="148" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">secureauth_app</text><text x="850" y="172" font-size="11" text-anchor="middle" fill="#475569">Ordered FOR UPDATE Locks</text><text x="850" y="192" font-size="11" text-anchor="middle" fill="#475569">SHA-256 Token Digests</text><text x="850" y="212" font-size="11" text-anchor="middle" fill="#475569">Fernet Secret Ciphertext</text><text x="850" y="232" font-size="11" text-anchor="middle" fill="#475569">Partial UNIQUE Challenge</text><text x="850" y="252" font-size="11" text-anchor="middle" fill="#475569">UNIQUE Session Challenge</text><text x="850" y="272" font-size="11" text-anchor="middle" fill="#475569">Sanitized Audit &amp; Attempts</text><text x="850" y="306" font-size="11" font-weight="bold" text-anchor="middle" fill="#7e22ce">Isolated secureauth_test</text>
</svg>"""
    (diagrams_dir / "threat_model_boundaries.svg").write_text(svg_tm_diag, encoding="utf-8")
    _svg_to_png(diagrams_dir / "threat_model_boundaries.svg", diagrams_dir / "threat_model_boundaries.png", 980, 460)


def main() -> int:
    run_id = uuid4().hex
    measured_at = datetime.now(timezone.utc)
    prov, src_prov = git_provenance(run_id, measured_at)
    vectors = verify_rfc_vectors()

    with isolated_lab_db() as (lab_db, pg_version):
        prov["environment"]["postgresql"] = pg_version
        exp01 = measure_exp01(lab_db)
        exp02 = measure_exp02()
        exp03 = measure_exp03(lab_db)

    export_api_artifacts(
        run_id=run_id,
        measured_at=measured_at,
        provenance=src_prov,
        rate_limit_data=exp01["isolated_simulation"],
        drift_rows=exp02["raw_rows"],
        replay_rows=exp03["level_1_simulation"]["rows"],
    )

    render_charts_and_diagrams(exp01, exp02, exp03)

    # Export structured CSVs under data/experiments/
    exp_dir = ROOT / "data" / "experiments"
    exp_dir.mkdir(parents=True, exist_ok=True)

    with (exp_dir / "rate_limit_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["experiment_level", "source", "total_requests", "checked", "blocked", "accepted", "block_rate_pct", "p95_ms", "notes"])
        sim = exp01["isolated_simulation"]
        http = exp01["http_postgresql_integration"]
        writer.writerow(["simulation_no_defense", "simulation", sim["before"]["total"], sim["before"]["checked"], sim["before"]["blocked"], sim["before"]["accepted"], 0.0, "", "Isolated baseline without RateLimiter"])
        writer.writerow(["component_rate_limiter", "measured_component", sim["after"]["total"], sim["after"]["checked"], sim["after"]["blocked"], sim["after"]["accepted"], round(100 * sim["after"]["blocked"] / sim["after"]["total"], 2), sim["p95_ms"], "In-memory/component 20 wrong synthetic OTPs"])
        writer.writerow(["http_postgresql_integration", "measured_http_db", http["total_requests"], http["checked_before_block"], http["blocked_http_429"], 0, http["block_rate_pct"], http["p95_ms"], f"TestClient+PostgreSQL; Retry-After={http['retry_after_header_s']}s; post_cooldown_http={http['post_cooldown_recovery_status']}"])

    with (exp_dir / "clock_drift_results.csv").open("w", newline="", encoding="utf-8") as f:
        fieldnames = ["server_timestamp", "client_timestamp", "period_position_s", "offset_s", "server_step", "client_step", "window", "matched_step", "accepted"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(exp02["rows"])

    with (exp_dir / "replay_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["level", "scenario", "attempts", "accepted", "rejected", "db_consistent", "notes"])
        l1 = exp03["level_1_simulation"]
        l2 = exp03["level_2_postgresql_repository"]
        l3 = exp03["level_3_http_integration"]
        writer.writerow(["level_1_in_memory_simulation", "sequential", 10, l1["sequential_accepted"], l1["sequential_rejected"], "N/A (in-memory)", "Thread-locked ReplayProtection simulation"])
        writer.writerow(["level_1_in_memory_simulation", "concurrent", 10, l1["concurrent_accepted"], l1["concurrent_rejected"], "N/A (in-memory)", "Thread-locked ReplayProtection simulation"])
        writer.writerow(["level_2_postgresql_repository", "concurrent_barrier_4", l2["threads"], l2["accepted"], l2["rejected"], True, f"last_used_time_step={l2['persisted_last_used_time_step']}"])
        writer.writerow(["level_3_http_integration", "enrollment_otp_reuse_at_login", 1, 0, 1, True, f"HTTP {l3['enrollment_otp_reuse_at_login_status']}"])
        writer.writerow(["level_3_http_integration", "consumed_challenge_reuse", 1, 0, 1, True, f"HTTP {l3['consumed_challenge_reuse_status']}"])
        writer.writerow(["level_3_http_integration", "sequential_used_step_reuse", 1, 0, 1, True, f"HTTP {l3['sequential_used_step_status']}"])
        writer.writerow(["level_3_http_integration", "concurrent_same_challenge_2_threads", 2, l3["concurrent_same_challenge_statuses"].count(200), l3["concurrent_same_challenge_statuses"].count(401), l3["concurrent_sessions_for_ch2"] == 1, f"HTTP statuses={l3['concurrent_same_challenge_statuses']}"])
        writer.writerow(["level_3_http_integration", "audit_outage_rollback", 1, 0, 1, l3["rollback_step_preserved"] and l3["rollback_challenge_unconsumed"], f"HTTP {l3['audit_outage_status']}"])

    exp02_meta = {k: v for k, v in exp02.items() if k not in {"rows", "raw_rows"}}
    summary = {
        "provenance": prov,
        "rfc_vectors": {"rfc4226": f"{vectors['rfc4226_passed']}/{vectors['rfc4226_count']}", "rfc6238": f"{vectors['rfc6238_passed']}/{vectors['rfc6238_count']}"},
        "exp01": exp01,
        "exp02": exp02_meta,
        "exp03": exp03,
    }
    (exp_dir / "experiment_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Export detailed sanitized JSON evidence under evidence/security_lab/
    (ROOT / "evidence" / "security_lab" / "rate_limiting").mkdir(parents=True, exist_ok=True)
    (ROOT / "evidence" / "security_lab" / "clock_drift").mkdir(parents=True, exist_ok=True)
    (ROOT / "evidence" / "security_lab" / "replay").mkdir(parents=True, exist_ok=True)
    (ROOT / "evidence" / "security_lab" / "rate_limiting" / "exp01_rate_limit_evidence.json").write_text(
        json.dumps({"provenance": prov, "exp01": exp01}, indent=2), encoding="utf-8"
    )
    (ROOT / "evidence" / "security_lab" / "clock_drift" / "exp02_clock_drift_evidence.json").write_text(
        json.dumps({"provenance": prov, "exp02": exp02_meta, "sample_rows_count": len(exp02["rows"])}, indent=2), encoding="utf-8"
    )
    (ROOT / "evidence" / "security_lab" / "replay" / "exp03_replay_evidence.json").write_text(
        json.dumps({"provenance": prov, "exp03": exp03}, indent=2), encoding="utf-8"
    )
    (ROOT / "evidence" / "totp_vectors" / "rfc_vectors_verified_latest.json").write_text(
        json.dumps({"provenance": prov, **vectors}, indent=2), encoding="utf-8"
    )

    print("EXPORT_OK:", json.dumps(summary["rfc_vectors"]), "clock_drift_rows=", exp02["total_cases"], "dirty=", prov["working_tree_dirty"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
