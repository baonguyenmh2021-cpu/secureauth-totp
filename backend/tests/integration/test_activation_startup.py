
"""BE-04 startup and fail-closed HTTP integration tests.

Use the actual FastAPI application and lifespan.
All security keys and session tokens are synthetic.
No runtime database access or activation approval.
"""

import base64
from uuid import UUID

import pytest

from fastapi.testclient import TestClient
from pydantic import SecretStr

import app.main as main_module

from app.core.activation_readiness import ActivationReadiness
from app.core.config import settings
from app.database.session import get_db
from app.modules.security_lab.service import SecurityAdapter
from app.modules.two_factor import router as two_factor_routes


# ==========================================================
# Test configuration
# ==========================================================

app = main_module.app

KEY_A = base64.urlsafe_b64encode(
    b"A" * 32
).decode("ascii")

KEY_B = base64.urlsafe_b64encode(
    b"B" * 32
).decode("ascii")

COOKIE = "secureauth_session"
TOKEN = "a" * 43

HEADERS = {
    "Origin": "http://localhost:5173",
    "X-CSRF-Guard": "1",
}

ENABLE_PAYLOAD = {
    "password": "test-only",
    "otp": "012345",
}


def configure_keys(
    monkeypatch,
    encryption=KEY_A,
    identifier=KEY_B,
):
    monkeypatch.setattr(
        settings,
        "TOTP_ENCRYPTION_KEY",
        SecretStr(encryption)
        if encryption is not None
        else None,
    )

    monkeypatch.setattr(
        settings,
        "SECURITY_IDENTIFIER_HMAC_KEY",
        SecretStr(identifier)
        if identifier is not None
        else None,
    )


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch):
    """Use test-only settings and prevent real DB access."""

    monkeypatch.setattr(
        settings,
        "APP_ENV",
        "development",
    )

    monkeypatch.delenv(
        "AUTH_ALLOWED_ORIGINS",
        raising=False,
    )

    monkeypatch.setattr(settings, "TOTP_ACTIVATION_APPROVED", False)
    configure_keys(monkeypatch)

    def provide_db():
        yield object()

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        provide_db,
    )


def make_client():
    return TestClient(
        app,
        base_url="http://localhost:8000",
        client=("127.0.0.1", 50000),
    )


def assert_closed():
    assert app.state.two_factor_activation_ready is False


def assert_cleaned_up():
    assert_closed()
    assert app.state.auth_security is None
    assert app.state.activation_readiness is None


def assert_error(response, status, code):
    assert response.status_code == status

    body = response.json()

    assert body["code"] == code

    assert response.headers["Cache-Control"] == "no-store"

    request_id = response.headers["X-Request-ID"]

    assert str(UUID(request_id)) == request_id
    assert body["request_id"] == request_id

    assert "set-cookie" not in response.headers


@pytest.fixture
def forbid_enable_service(monkeypatch):
    """Enable must not reach the service while gated."""

    calls = []

    def forbidden(*args, **kwargs):
        calls.append(True)
        pytest.fail(
            "Enable reached service while guard was closed"
        )

    monkeypatch.setattr(
        two_factor_routes,
        "_service",
        forbidden,
    )

    return calls


# ==========================================================
# Group A - Startup configuration (7 tests)
# ==========================================================

@pytest.mark.parametrize(
    "encryption,identifier,expected",
    [
        pytest.param(
            KEY_A,
            KEY_B,
            (True, True, True, True),
            id="valid-padded",
        ),
        pytest.param(
            KEY_A,
            KEY_B.rstrip("="),
            (True, True, True, True),
            id="valid-unpadded-hmac",
        ),
        pytest.param(
            None,
            KEY_B,
            (False, True, False, True),
            id="missing-fernet",
        ),
        pytest.param(
            "invalid",
            KEY_B,
            (False, True, False, True),
            id="invalid-fernet",
        ),
        pytest.param(
            KEY_A,
            None,
            (True, False, False, False),
            id="missing-hmac",
        ),
        pytest.param(
            KEY_A,
            KEY_A,
            (True, True, False, True),
            id="duplicate-padded",
        ),
        pytest.param(
            KEY_A,
            KEY_A.rstrip("="),
            (True, True, False, True),
            id="duplicate-unpadded",
        ),
    ],
)
def test_startup_configuration(
    monkeypatch,
    encryption,
    identifier,
    expected,
):
    configure_keys(
        monkeypatch,
        encryption,
        identifier,
    )

    with make_client() as client:
        readiness = app.state.activation_readiness

        assert isinstance(
            readiness,
            ActivationReadiness,
        )

        actual = (
            readiness.encryption_key_valid,
            readiness.identifier_key_valid,
            readiness.key_material_separated,
            readiness.adapter_ready,
        )

        assert actual == expected

        assert (
            readiness.configuration_ready
            is all(expected[:3])
        )

        assert (
            readiness.technical_ready
            is all(expected)
        )

        if expected[3]:
            assert isinstance(
                app.state.auth_security,
                SecurityAdapter,
            )
        else:
            assert app.state.auth_security is None

        assert readiness.activation_approved is False
        assert readiness.activation_ready is False

        assert_closed()

        response = client.get("/api/health")
        assert response.status_code == 200

    assert_cleaned_up()


# ==========================================================
# Group B - Invalid HMAC startup (3 tests)
# ==========================================================

@pytest.mark.parametrize(
    "identifier",
    [
        pytest.param("", id="empty"),
        pytest.param("invalid", id="malformed"),
        pytest.param(KEY_B + "=", id="extra-padding"),
    ],
)
def test_invalid_hmac_aborts_startup(
    monkeypatch,
    identifier,
):
    configure_keys(
        monkeypatch,
        identifier=identifier,
    )

    with pytest.raises(ValueError):
        with make_client():
            pytest.fail(
                "Invalid HMAC must abort startup"
            )

    assert_cleaned_up()


# ==========================================================
# Group C - Adapter initialization failure (1 test)
# ==========================================================

def test_adapter_initialization_failure(monkeypatch):

    def broken_adapter(*args, **kwargs):
        raise RuntimeError(
            "QA_ADAPTER_INIT_FAILURE"
        )

    monkeypatch.setattr(
        main_module,
        "SecurityAdapter",
        broken_adapter,
    )

    with pytest.raises(
        RuntimeError,
        match="QA_ADAPTER_INIT_FAILURE",
    ):
        with make_client():
            pytest.fail(
                "Adapter failure must abort startup"
            )

    assert_cleaned_up()


# ==========================================================
# Group D - Restart and stale state (1 test)
# ==========================================================

def test_restart_resets_stale_activation_state():

    # Simulate stale state before startup.
    # No HTTP requests occur while this state is set.
    app.state.auth_security = object()
    app.state.activation_readiness = object()
    app.state.two_factor_activation_ready = True

    with make_client():
        first_adapter = app.state.auth_security

        assert isinstance(
            first_adapter,
            SecurityAdapter,
        )

        assert app.state.activation_readiness.technical_ready
        assert_closed()

    assert_cleaned_up()

    # Simulate stale state before another startup.
    app.state.two_factor_activation_ready = True

    with make_client():
        second_adapter = app.state.auth_security

        assert isinstance(
            second_adapter,
            SecurityAdapter,
        )

        assert second_adapter is not first_adapter

        assert app.state.activation_readiness.technical_ready

        assert_closed()

    assert_cleaned_up()


# ==========================================================
# Group E - HTTP fail-closed (4 tests)
# ==========================================================

@pytest.mark.parametrize(
    "encryption,identifier",
    [
        pytest.param(
            KEY_A,
            KEY_B,
            id="ready-not-approved",
        ),
        pytest.param(
            None,
            KEY_B,
            id="missing-fernet",
        ),
        pytest.param(
            KEY_A,
            None,
            id="missing-adapter",
        ),
        pytest.param(
            KEY_A,
            KEY_A,
            id="duplicate-key",
        ),
    ],
)
def test_enable_blocked_before_service(
    monkeypatch,
    forbid_enable_service,
    encryption,
    identifier,
):
    configure_keys(
        monkeypatch,
        encryption,
        identifier,
    )

    with make_client() as client:
        client.cookies.set(COOKIE, TOKEN)

        response = client.post(
            "/api/2fa/enable",
            json=ENABLE_PAYLOAD,
            headers=HEADERS,
        )

        assert_error(
            response,
            503,
            "SERVICE_UNAVAILABLE",
        )

        assert forbid_enable_service == []
        assert_closed()

        assert KEY_A not in response.text
        assert KEY_B not in response.text
        assert TOKEN not in response.text

    assert_cleaned_up()


# ==========================================================
# Group F - Client cannot approve activation (1 test)
# ==========================================================

def test_client_cannot_override_activation(
    forbid_enable_service,
):
    with make_client() as client:
        client.cookies.set(COOKIE, TOKEN)

        response = client.post(
            "/api/2fa/enable",
            json={
                **ENABLE_PAYLOAD,
                "activation_approved": True,
                "two_factor_activation_ready": True,
            },
            headers=HEADERS,
        )

        assert_error(
            response,
            422,
            "VALIDATION_ERROR",
        )

        response = client.post(
            "/api/2fa/enable",
            json=ENABLE_PAYLOAD,
            headers={
                **HEADERS,
                "X-Activation-Approved": "true",
                "X-Activation-Ready": "true",
            },
            params={
                "activation_approved": "true",
            },
        )

        assert_error(
            response,
            503,
            "SERVICE_UNAVAILABLE",
        )

        assert forbid_enable_service == []
        assert_closed()

    assert_cleaned_up()


# ==========================================================
# Group G - Missing session cookie (1 test)
# ==========================================================

def test_enable_without_cookie(
    forbid_enable_service,
):
    with make_client() as client:
        response = client.post(
            "/api/2fa/enable",
            json=ENABLE_PAYLOAD,
            headers=HEADERS,
        )

        assert_error(
            response,
            401,
            "UNAUTHENTICATED",
        )

        assert forbid_enable_service == []
        assert_closed()

    assert_cleaned_up()


# ==========================================================
# Group H - No readiness exposure in Health API (1 test)
# ==========================================================

def test_health_contract_unchanged():
    with make_client() as client:
        response = client.get("/api/health")

        assert response.status_code == 200

        body = response.json()

        assert set(body) == {
            "status",
            "service",
            "version",
        }

        assert body["status"] == "ok"

        assert KEY_A not in response.text
        assert KEY_B not in response.text

        assert "activation_readiness" not in body
        assert "activation_approved" not in body
        assert "technical_ready" not in body

        assert_closed()

    assert_cleaned_up()


@pytest.mark.parametrize("env,approved,encryption,identifier,expected", [
    ("development", True, KEY_A, KEY_B, True),
    ("development", False, KEY_A, KEY_B, False),
    ("production", True, KEY_A, KEY_B, False),
    ("development", True, None, KEY_B, False),
    ("development", True, "invalid", KEY_B, False),
    ("development", True, KEY_A, None, False),
    ("development", True, KEY_A, KEY_A, False),
])
def test_local_rollout_policy(monkeypatch, env, approved, encryption, identifier, expected):
    monkeypatch.setattr(settings, "APP_ENV", env)
    monkeypatch.setattr(settings, "TOTP_ACTIVATION_APPROVED", approved)
    configure_keys(monkeypatch, encryption, identifier)
    with make_client():
        assert app.state.activation_readiness.activation_approved is (env == "development" and approved)
        assert app.state.activation_readiness.activation_ready is expected
        assert app.state.two_factor_activation_ready is expected
    assert_cleaned_up()


def test_approved_gate_reaches_service(monkeypatch):
    from app.modules.two_factor.service import LifecycleFailure
    monkeypatch.setattr(settings, "TOTP_ACTIVATION_APPROVED", True)
    calls = []
    class Service:
        def enable(self, *args, **kwargs):
            calls.append(True)
            return LifecycleFailure("INVALID_OTP")
    monkeypatch.setattr(two_factor_routes, "_service", lambda *a, **kw: Service())
    with make_client() as client:
        client.cookies.set(COOKIE, TOKEN)
        response = client.post("/api/2fa/enable", json=ENABLE_PAYLOAD, headers=HEADERS)
        assert_error(response, 401, "INVALID_OTP")
        assert calls == [True]
    assert_cleaned_up()
