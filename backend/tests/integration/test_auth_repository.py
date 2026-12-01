"""TV2 UserRepository integration tests using TV6's isolated V3 QA schema.

The imported fixtures reject unexpected DB names/roles and roll back all data.
Run from backend with python -m pytest tests/integration/test_auth_repository.py.
"""
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.database.models import AuthChallenge, AuthSession, TotpCredential, User
from app.modules.auth.repository import UserRepository

# pytest discovers imported fixtures in this module. Reuse the TV6 safety guard,
# rather than create a second database initializer or touch the app database.
from .test_database import db, qa_connection  # noqa: F401


@pytest.fixture(scope="module")
def password_hash():
    return hash_password("QA-only-password-2026!")


def new_account(repo, password_hash):
    username = "qa_" + uuid4().hex
    return repo.create(
        username=username,
        email=f"{username}@example.com",
        password_hash=password_hash,
    )


def test_create_returns_identity_and_normal_role(db, password_hash):
    repo = UserRepository(db)
    user = new_account(repo, password_hash)
    assert user.id > 0
    assert user.role == "user"
    assert user.password_hash == password_hash
    assert user.created_at is not None
    assert user.updated_at is not None


def test_create_does_not_enroll_or_issue_session(db, password_hash):
    user = new_account(UserRepository(db), password_hash)
    for model in (TotpCredential, AuthChallenge, AuthSession):
        assert db.scalar(select(func.count()).select_from(model).where(
            model.user_id == user.id
        )) == 0


def test_find_existing_user(db, password_hash):
    repo = UserRepository(db)
    user = new_account(repo, password_hash)
    assert repo.find_by_id(user.id) is user
    assert repo.find_by_username(user.username) is user
    assert repo.find_by_email(user.email) is user


def test_find_missing_user(db):
    repo = UserRepository(db)
    missing = "qa_" + uuid4().hex
    assert repo.find_by_id(-1) is None
    assert repo.find_by_username(missing) is None
    assert repo.find_by_email(f"{missing}@example.com") is None


def test_login_lookup_does_not_fall_back_to_email(db, password_hash):
    repo = UserRepository(db)
    user = new_account(repo, password_hash)
    assert repo.find_by_username(user.email) is None
    assert repo.lock_by_username(user.email) is None


def test_lock_existing_and_missing_user(db, password_hash):
    repo = UserRepository(db)
    user = new_account(repo, password_hash)
    assert repo.lock_by_id(user.id) is user
    assert repo.lock_by_username(user.username) is user
    assert repo.lock_by_id(-1) is None
    assert repo.lock_by_username("qa_" + uuid4().hex) is None


def test_lock_refreshes_cached_state(db, password_hash):
    repo = UserRepository(db)
    user = new_account(repo, password_hash)
    new_email = f"qa_{uuid4().hex}@example.com"
    # Deliberately leave the ORM identity map stale, then lock and refresh it.
    db.execute(update(User).where(User.id == user.id).values(email=new_email),
               execution_options={"synchronize_session": False})
    assert user.email != new_email
    assert repo.lock_by_id(user.id).email == new_email


def test_duplicate_username_is_rejected(db, password_hash):
    repo = UserRepository(db)
    user = new_account(repo, password_hash)
    with pytest.raises(IntegrityError) as error:
        with db.begin_nested():
            repo.create(username=user.username,
                        email=f"qa_{uuid4().hex}@example.com",
                        password_hash=password_hash)
    assert error.value.orig.sqlstate == "23505"
    assert error.value.orig.diag.constraint_name == "users_username_key"
    assert repo.find_by_id(user.id) is not None


def test_duplicate_email_is_rejected(db, password_hash):
    repo = UserRepository(db)
    user = new_account(repo, password_hash)
    with pytest.raises(IntegrityError) as error:
        with db.begin_nested():
            repo.create(username="qa_" + uuid4().hex,
                        email=user.email, password_hash=password_hash)
    assert error.value.orig.sqlstate == "23505"
    assert error.value.orig.diag.constraint_name == "users_email_key"
    assert repo.find_by_id(user.id) is not None


def test_plaintext_is_rejected(db):
    repo = UserRepository(db)
    username = "qa_" + uuid4().hex
    with pytest.raises(ValueError, match="Argon2id"):
        repo.create(username=username, email=f"{username}@example.com",
                    password_hash="QA-only-plaintext")
    assert repo.find_by_username(username) is None


def test_caller_controls_rollback(db, password_hash):
    repo = UserRepository(db)
    nested = db.begin_nested()
    try:
        user = new_account(repo, password_hash)
        user_id = user.id
        assert nested.is_active  # repository must not commit
        assert repo.find_by_id(user_id) is not None
    finally:
        if nested.is_active:
            nested.rollback()
    assert repo.find_by_id(user_id) is None
