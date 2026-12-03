"""TV5 fixtures: private committed schema supports independent workers."""
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from tests.security_lab.lab_support import (
    FakeClock, LabDatabase, lab_ddl, validate_schema, validate_target,
    verify_connection,
)


@pytest.fixture
def fake_clock():
    return FakeClock()


@pytest.fixture
def lab_identity():
    # Identity data is synthetic. The password hash is supplied by each test
    # only if it needs real password verification; never use personal data.
    name = "tv5_" + uuid4().hex
    return {"username": name, "email": name + "@example.com"}


@pytest.fixture
def lab_db():
    # Import Settings only for DB tests, keeping offline unit tests independent.
    from app.core.config import settings

    validate_target(settings.DB_NAME, settings.test_database_url.database)
    schema = "qa_tv5_" + uuid4().hex
    validate_schema(schema)
    ddl_path = Path(__file__).resolve().parents[2] / "sql/schema/secureauth_schema_v3_app.sql"
    ddl = lab_ddl(ddl_path, schema)
    engine = create_engine(
        settings.test_database_url, isolation_level="READ COMMITTED",
        poolclass=NullPool, echo=False, hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
    created = False
    try:
        try:
            with engine.begin() as conn:
                verify_connection(conn)
                if not conn.scalar(text(
                    "SELECT has_database_privilege(current_user, current_database(), 'CREATE')"
                )):
                    pytest.fail("Lab role requires CREATE on secureauth_test")
                conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
                with conn.connection.driver_connection.cursor() as cursor:
                    cursor.execute(ddl, prepare=False)
                    while cursor.nextset():
                        pass
            created = True
        except SQLAlchemyError:
            pytest.fail("TV5 lab DB setup failed; check secureauth_test connection/DDL locally", pytrace=False)

        @event.listens_for(engine, "begin")
        def private_search_path(conn):
            conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", pg_catalog')
            conn.exec_driver_sql("SET LOCAL lock_timeout TO '5s'")
            conn.exec_driver_sql("SET LOCAL statement_timeout TO '10s'")

        yield LabDatabase(engine, schema)
    finally:
        try:
            if created:
                with engine.begin() as conn:
                    verify_connection(conn)
                    validate_schema(schema)
                    owner = conn.scalar(text(
                        "SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname=:s"
                    ), {"s": schema})
                    if owner != "secureauth_app":
                        raise ValueError("Refusing cleanup of schema not owned by lab role")
                    conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
                    if conn.scalar(text(
                        "SELECT count(*) FROM pg_namespace WHERE nspname=:s"
                    ), {"s": schema}) != 0:
                        raise RuntimeError("TV5 schema cleanup did not complete")
        finally:
            engine.dispose()
