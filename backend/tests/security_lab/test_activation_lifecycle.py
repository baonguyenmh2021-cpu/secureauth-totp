
"""BE-04: actual application lifespan with isolated PostgreSQL.

Verify that a real authenticated QA account cannot enable 2FA
while activation approval remains closed.
"""

import base64
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from app.core.config import settings
from app.database.models import (
    AuthChallenge,
    AuthSession,
    LoginAttempt,
    RateLimitState,
    SecurityLog,
    TotpCredential,
    User,
)
from app.database.session import get_db
from app.main import app
from app.modules.auth.challenge_service import database_now
from app.modules.security_lab.service import SecurityAdapter
from app.modules.totp import generate_totp
from app.modules.two_factor.encryption import decrypt_secret
from app.modules.two_factor.secret_manager import decode_secret


# ==========================================================
# Synthetic QA configuration
# ==========================================================

FERNET_KEY = base64.urlsafe_b64encode(
    b"A" * 32
).decode("ascii")

HMAC_KEY = base64.urlsafe_b64encode(
    b"B" * 32
).decode("ascii")

PASSWORD = "BE04-QA-password-only!"

HEADERS = {
    "Origin": "http://localhost:5173",
    "X-CSRF-Guard": "1",
}

MODELS = (
    User,
    TotpCredential,
    AuthChallenge,
    AuthSession,
    LoginAttempt,
    SecurityLog,
    RateLimitState,
)


# ==========================================================
# Database snapshot
# ==========================================================

def database_snapshot(lab_db):
    """Capture all seven tables in the private QA schema."""

    snapshot = {}

    with lab_db.session() as db:
        for model in MODELS:
            table = model.__table__

            statement = (
                select(table)
                .order_by(*table.primary_key.columns)
            )

            snapshot[table.name] = tuple(
                tuple(row)
                for row in db.execute(statement)
            )

    return snapshot


# ==========================================================
# Real application lifecycle with closed activation
# ==========================================================

def test_real_session_cannot_enable_without_approval(
    lab_db,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "APP_ENV",
        "development",
    )

    monkeypatch.setattr(settings, "TOTP_ACTIVATION_APPROVED", False)

    monkeypatch.delenv(
        "AUTH_ALLOWED_ORIGINS",
        raising=False,
    )

    monkeypatch.setattr(
        settings,
        "TOTP_ENCRYPTION_KEY",
        SecretStr(FERNET_KEY),
    )

    monkeypatch.setattr(
        settings,
        "SECURITY_IDENTIFIER_HMAC_KEY",
        SecretStr(HMAC_KEY),
    )

    def provide_db():
        with lab_db.session() as db:
            yield db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        provide_db,
    )

    username = "qa_" + uuid4().hex

    with TestClient(
        app,
        base_url="http://localhost:8000",
        client=("127.0.0.1", 50000),
    ) as client:

        def post(path, payload):
            return client.post(
                path,
                json=payload,
                headers=HEADERS,
            )

        # --------------------------------------------------
        # 1. Real application startup
        # --------------------------------------------------

        assert isinstance(
            app.state.auth_security,
            SecurityAdapter,
        )

        readiness = app.state.activation_readiness

        assert readiness.configuration_ready is True
        assert readiness.technical_ready is True
        assert readiness.activation_approved is False
        assert readiness.activation_ready is False

        assert (
            app.state.two_factor_activation_ready
            is False
        )

        # --------------------------------------------------
        # 2. Register a QA account
        # --------------------------------------------------

        registered = post(
            "/api/auth/register",
            {
                "username": username,
                "email": username + "@example.com",
                "password": PASSWORD,
            },
        )

        assert registered.status_code == 201

        user_id = int(
            registered.json()["id"]
        )

        # --------------------------------------------------
        # 3. Create a real PASSWORD session
        # --------------------------------------------------

        login = post(
            "/api/auth/login",
            {
                "username": username,
                "password": PASSWORD,
            },
        )

        assert login.status_code == 200

        assert (
            login.json()["user"]["auth_level"]
            == "PASSWORD"
        )

        assert "secureauth_session" in client.cookies

        me = client.get("/api/auth/me")

        assert me.status_code == 200
        assert me.json()["id"] == str(user_id)

        # --------------------------------------------------
        # 4. Setup a pending TOTP credential
        # --------------------------------------------------

        setup = post(
            "/api/2fa/setup",
            {
                "password": PASSWORD,
            },
        )

        assert setup.status_code == 200
        assert setup.json()["status"] == "PENDING"

        status = client.get("/api/2fa/status")

        assert status.status_code == 200
        assert status.json()["status"] == "PENDING"
        assert status.json()["enabled"] is False

        # --------------------------------------------------
        # 5. Generate an OTP from synthetic QA secret
        # --------------------------------------------------

        with lab_db.session() as db:
            credential = db.scalar(
                select(TotpCredential).where(
                    TotpCredential.user_id == user_id
                )
            )

            assert credential is not None
            assert credential.status == "PENDING"
            assert credential.last_used_time_step is None
            assert credential.verified_at is None

            secret = decrypt_secret(
                credential.encrypted_secret,
                FERNET_KEY,
            )

            now = database_now(db)

            otp = generate_totp(
                decode_secret(secret),
                timestamp=now.timestamp(),
            )

        # --------------------------------------------------
        # 6. Capture database state
        # --------------------------------------------------

        before = database_snapshot(lab_db)

        # --------------------------------------------------
        # 7. Attempt enable while activation is closed
        # --------------------------------------------------

        response = post(
            "/api/2fa/enable",
            {
                "password": PASSWORD,
                "otp": otp,
            },
        )

        assert response.status_code == 503

        body = response.json()

        assert body["code"] == "SERVICE_UNAVAILABLE"

        assert (
            response.headers["Cache-Control"]
            == "no-store"
        )

        request_id = response.headers["X-Request-ID"]

        assert str(UUID(request_id)) == request_id
        assert body["request_id"] == request_id

        assert "set-cookie" not in response.headers

        assert FERNET_KEY not in response.text
        assert HMAC_KEY not in response.text
        assert secret not in response.text

        # --------------------------------------------------
        # 8. Verify that no persisted state changed
        # --------------------------------------------------

        after = database_snapshot(lab_db)

        # Avoid printing complete rows in an assertion diff.
        for table_name in before:
            if before[table_name] != after[table_name]:
                raise AssertionError(
                    "Unexpected mutation in QA table: "
                    + table_name
                )

        assert (
            app.state.two_factor_activation_ready
            is False
        )

        # --------------------------------------------------
        # 9. Credential and session remain valid
        # --------------------------------------------------

        status = client.get("/api/2fa/status")

        assert status.status_code == 200
        assert status.json()["status"] == "PENDING"
        assert status.json()["enabled"] is False

        me = client.get("/api/auth/me")

        assert me.status_code == 200
        assert me.json()["id"] == str(user_id)
        assert me.json()["auth_level"] == "PASSWORD"

        # --------------------------------------------------
        # 10. Logout
        # --------------------------------------------------

        logout = post("/api/auth/logout", {})

        assert logout.status_code == 204
        assert client.get("/api/auth/me").status_code == 401

    # ------------------------------------------------------
    # 11. Actual application shutdown
    # ------------------------------------------------------

    assert app.state.auth_security is None
    assert app.state.activation_readiness is None

    assert (
        app.state.two_factor_activation_ready
        is False
    )
