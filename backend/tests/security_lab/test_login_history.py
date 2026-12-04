
"""HTTP tests for the authenticated login-history endpoint."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.dependencies import get_db
from app.core.security import digest_token
from app.database.models import AuthSession, LoginAttempt, SecurityLog, User
from app.modules.auth.router import router as auth_router
from app.modules.security_lab.router import router as security_router
from tests.integration.test_auth_service import PASSWORD, TestOnlySecurity, account


COOKIE = "secureauth_session"


@pytest.fixture
def history_client(lab_db):
    app = FastAPI()
    app.include_router(auth_router)
    app.include_router(security_router)
    app.state.auth_security = TestOnlySecurity()

    def override_db():
        with lab_db.session() as db:
            yield db

    app.dependency_overrides[get_db] = override_db

    with TestClient(
        app,
        base_url="http://localhost:8000",
        client=("127.0.0.1", 50000),
    ) as client:
        yield client


def create_account_and_login(client, username=None):
    """Create a synthetic QA account and obtain its authenticated cookie."""
    from app.core.security import hash_password
    from app.database.models import User

    name = username or "history_" + uuid4().hex

    # Use the isolated test schema, not the application database.
    # The client fixture's DB override is used by HTTP requests.
    db_override = client.app.dependency_overrides[get_db]
    db = next(db_override())

    try:
        user = User(
            username=name,
            email=f"{name}@example.com",
            password_hash=hash_password(PASSWORD),
            role="user",
        )
        db.add(user)
        db.commit()
    finally:
        db.close()

    response = client.post(
        "/api/auth/login",
        json={"username": name, "password": PASSWORD},
        headers={
            "Origin": "http://localhost:5173",
            "X-CSRF-Guard": "1",
        },
    )
    assert response.status_code == 200, response.text
    return name


def add_history_rows(lab_db, username, other_username):
    """Insert synthetic history for two accounts."""
    from sqlalchemy import select

    with lab_db.session() as db:
        user = db.scalar(select(User).where(User.username == username))
        other = db.scalar(select(User).where(User.username == other_username))
        assert user is not None and other is not None

        now = datetime.now(timezone.utc)

        db.add_all([
            LoginAttempt(
                user_id=user.id,
                identifier_digest=digest_token("synthetic-identifier"),
                attempt_type="PASSWORD",
                outcome="SUCCESS",
                ip_address="192.0.2.10",
                request_id=uuid4(),
                attempted_at=now - timedelta(minutes=2),
            ),
            LoginAttempt(
                user_id=user.id,
                identifier_digest=digest_token("synthetic-identifier"),
                attempt_type="PASSWORD",
                outcome="FAILED",
                ip_address="192.0.2.11",
                request_id=uuid4(),
                attempted_at=now - timedelta(minutes=1),
            ),
            SecurityLog(
                user_id=user.id,
                event_type="LOGIN_SUCCESS",
                outcome="SUCCESS",
                reason="QA_TEST",
                ip_address="192.0.2.10",
                request_id=uuid4(),
                created_at=now,
            ),
            LoginAttempt(
                user_id=other.id,
                identifier_digest=digest_token("other-synthetic-identifier"),
                attempt_type="PASSWORD",
                outcome="FAILED",
                ip_address="192.0.2.20",
                request_id=uuid4(),
                attempted_at=now,
            ),
            SecurityLog(
                user_id=other.id,
                event_type="LOGIN_SUCCESS",
                outcome="SUCCESS",
                reason="QA_OTHER",
                ip_address="192.0.2.20",
                request_id=uuid4(),
                created_at=now,
            ),
        ])
        db.commit()


def test_login_history_requires_authentication(history_client):
    response = history_client.get("/api/security/login-history")
    assert response.status_code == 401


def test_login_history_rejects_invalid_cookie(history_client):
    history_client.cookies.set(COOKIE, "invalid-synthetic-token")
    response = history_client.get("/api/security/login-history")
    assert response.status_code == 401

def test_login_history_only_returns_current_users_rows(history_client, lab_db):
    first = create_account_and_login(history_client)
    first_token = history_client.cookies.get(COOKIE)

    # Ghi nhận lịch sử được tạo bởi lần đăng nhập.
    baseline = history_client.get("/api/security/login-history")
    assert baseline.status_code == 200, baseline.text
    initial_total = baseline.json()["total"]

    history_client.cookies.clear()
    second = create_account_and_login(history_client)

    add_history_rows(lab_db, first, second)

    history_client.cookies.clear()
    history_client.cookies.set(COOKIE, first_token)

    response = history_client.get("/api/security/login-history")
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["total"] == initial_total + 3
    assert len(body["items"]) == min(initial_total + 3, 20)

    serialized = str(body)
    assert "192.0.2.20" not in serialized
    assert "QA_OTHER" not in serialized
    assert "identifier_digest" not in serialized
    assert "reason" not in serialized

def test_login_history_pagination(history_client, lab_db):
    username = create_account_and_login(history_client)

    baseline = history_client.get("/api/security/login-history")
    assert baseline.status_code == 200, baseline.text
    initial_total = baseline.json()["total"]

    with lab_db.session() as db:
        from sqlalchemy import select

        user = db.scalar(select(User).where(User.username == username))
        assert user is not None

        now = datetime.now(timezone.utc)
        db.add_all([
            LoginAttempt(
                user_id=user.id,
                identifier_digest=digest_token("pagination-test"),
                attempt_type="PASSWORD",
                outcome="FAILED",
                ip_address="192.0.2.30",
                request_id=uuid4(),
                attempted_at=now - timedelta(minutes=index),
            )
            for index in range(1, 4)
        ])
        db.commit()

    response = history_client.get(
        "/api/security/login-history",
        params={"limit": 2, "offset": 0},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == initial_total + 3
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert len(body["items"]) == 2

    next_page = history_client.get(
        "/api/security/login-history",
        params={"limit": 2, "offset": 2},
    )
    assert next_page.status_code == 200, next_page.text
    assert len(next_page.json()["items"]) == 2


@pytest.mark.parametrize("params", [
    {"limit": 0},
    {"limit": 101},
    {"offset": -1},
])
def test_login_history_rejects_invalid_pagination(history_client, params):
    # Authentication is needed before checking the endpoint's query validation.
    username = "pagination_" + uuid4().hex

    from app.core.security import hash_password

    db_override = history_client.app.dependency_overrides[get_db]
    db = next(db_override())
    try:
        db.add(User(
            username=username,
            email=f"{username}@example.com",
            password_hash=hash_password(PASSWORD),
            role="user",
        ))
        db.commit()
    finally:
        db.close()

    login = history_client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
        headers={
            "Origin": "http://localhost:5173",
            "X-CSRF-Guard": "1",
        },
    )
    assert login.status_code == 200, login.text

    response = history_client.get(
        "/api/security/login-history",
        params=params,
    )
    assert response.status_code == 422
