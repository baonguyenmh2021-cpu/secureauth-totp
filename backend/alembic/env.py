"""Alembic configuration; use the local Settings, never a password in alembic.ini."""
from alembic import context
from sqlalchemy import create_engine, pool, text
from app.core.config import settings
from app.database.models import Base


def run_migrations_offline():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata,
                      literal_binds=True, version_table_schema="public")
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    target = context.get_x_argument(as_dictionary=True).get("target", "app")
    if target not in {"app", "test"}:
        raise RuntimeError("Expected target=app or target=test")
    expected = "secureauth_app" if target == "app" else "secureauth_test"
    url = settings.database_url if target == "app" else settings.test_database_url
    if url.database != expected:
        raise RuntimeError(f"Wrong Alembic database; expected {expected}")
    engine = create_engine(url, poolclass=pool.NullPool, isolation_level="READ COMMITTED")
    try:
        with engine.connect() as connection:
            with connection.begin():
                actual = tuple(connection.execute(text("SELECT current_database(), current_user")).one())
                if actual != (expected, "secureauth_app"):
                    raise RuntimeError(f"Unexpected database or role: {actual}")
                connection.exec_driver_sql("SET LOCAL search_path TO public, pg_catalog")
                context.configure(connection=connection, target_metadata=Base.metadata,
                                  version_table_schema="public", compare_type=True,
                                  compare_server_default=True)
                with context.begin_transaction():
                    context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
