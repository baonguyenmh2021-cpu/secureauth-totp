"""Group A acceptance: clock, DB guards, isolation and worker fixtures."""
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import text

from app.database.models import User
from tests.security_lab.lab_support import FakeClock, lab_ddl, validate_schema, validate_target


def test_fake_clock_advances_across_step_without_touching_system_clock(fake_clock):
    original = fake_clock.timestamp()
    fake_clock.advance(29)
    assert int(fake_clock.timestamp()) // 30 == int(original) // 30
    fake_clock.advance(1)
    assert int(fake_clock.timestamp()) // 30 == int(original) // 30 + 1
    assert fake_clock.now().tzinfo is timezone.utc
    assert FakeClock().timestamp() == original


@pytest.mark.parametrize("seconds", [-1, float("nan"), float("inf"), True])
def test_clock_rejects_invalid_advances(fake_clock, seconds):
    with pytest.raises(ValueError):
        fake_clock.advance(seconds)


def test_clock_rejects_naive_datetime():
    with pytest.raises(ValueError):
        FakeClock(datetime(2026, 12, 2))


@pytest.mark.parametrize("app,test", [
    ("secureauth_app", "secureauth_app"), ("secureauth_test", "secureauth_test"),
    ("secureauth_app", "postgres"), ("secureauth_dev", "secureauth_dev"),
])
def test_reject_wrong_database_before_connection(app, test):
    with pytest.raises(ValueError):
        validate_target(app, test)


@pytest.mark.parametrize("schema", ["public", "qa_tv5_", 'qa_tv5_x"; DROP SCHEMA public;--'])
def test_reject_unowned_or_injected_schema(schema):
    with pytest.raises(ValueError):
        validate_schema(schema)


def test_schema_body_redirects_all_public_objects():
    path = Path(__file__).resolve().parents[2] / "sql/schema/secureauth_schema_v3_app.sql"
    schema = "qa_tv5_" + "a" * 32
    body = lab_ddl(path, schema)
    assert "public." not in body
    assert "SET LOCAL ROLE" not in body
    assert "GRANT USAGE" not in body
    assert body.count("CREATE TABLE ") == 7


def test_lab_schema_and_independent_sessions(lab_db, lab_identity):
    with lab_db.session() as first, lab_db.session() as second:
        with first.begin():
            assert first.scalar(text("SELECT current_database()")) == "secureauth_test"
            assert first.scalar(text("SELECT current_schema()")) == lab_db.schema
            first_pid = first.scalar(text("SELECT pg_backend_pid()"))
            # Commit in the private schema so another connection can see it.
            first.add(User(**lab_identity, password_hash="synthetic-fixture-not-a-real-hash"))
        with second.begin():
            assert second.scalar(text("SELECT pg_backend_pid()")) != first_pid
            assert second.scalar(text("SELECT current_schema()")) == lab_db.schema
            assert second.scalar(text("SELECT count(*) FROM users")) == 1
            assert second.scalar(text("SELECT current_setting('transaction_isolation')")) == "read committed"
        with first.begin():
            first.execute(text("INSERT INTO rate_limit_states(scope,scope_key) VALUES ('OTP','ip:127.0.0.1')"))
            first.rollback()
        with second.begin():
            assert second.scalar(text("SELECT count(*) FROM rate_limit_states")) == 0


def test_new_lab_schema_starts_empty(lab_db):
    with lab_db.session() as db, db.begin():
        assert db.scalar(text("SELECT count(*) FROM users")) == 0
        assert db.scalar(text("SELECT count(*) FROM rate_limit_states")) == 0
