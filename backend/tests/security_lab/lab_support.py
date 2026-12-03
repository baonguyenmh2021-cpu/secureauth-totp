"""Test-only support. Never imported by application startup."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
import re

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass
class FakeClock:
    instant: datetime = datetime(2026, 12, 2, tzinfo=timezone.utc)

    def __post_init__(self):
        if self.instant.tzinfo is None or self.instant.utcoffset() is None:
            raise ValueError("Clock requires a timezone-aware datetime")
        self.instant = self.instant.astimezone(timezone.utc)

    def now(self) -> datetime:
        return self.instant

    def timestamp(self) -> float:
        return self.instant.timestamp()

    def advance(self, seconds: float) -> None:
        if type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0:
            raise ValueError("Advance must be finite and non-negative")
        self.instant += timedelta(seconds=seconds)


def validate_target(app_name: str, test_name: str) -> None:
    if test_name != "secureauth_test" or app_name == test_name:
        raise ValueError("Lab requires a separate secureauth_test database")


def validate_schema(schema: str) -> None:
    if not re.fullmatch(r"qa_tv5_[0-9a-f]{32}", schema):
        raise ValueError("Expected a generated TV5 schema")


def lab_ddl(path: Path, schema: str) -> str:
    """Reuse TV6 DDL body, excluding app guard/GRANT/ROLE/outer COMMIT."""
    validate_schema(schema)
    source = path.read_text(encoding="utf-8-sig")
    marker = "CREATE TABLE public.users ("
    if source.count(marker) != 1 or not source.rstrip().endswith("COMMIT;"):
        raise ValueError("Schema layout changed; review lab DDL extraction")
    body = source[source.index(marker):source.rindex("COMMIT;")]
    if re.search(r"\b(GRANT|SET\s+ROLE|DROP\s+SCHEMA|TRUNCATE)\b", body, re.I):
        raise ValueError("Unexpected administrative SQL in schema body")
    return body.replace("public.", f'"{schema}".')


@dataclass(frozen=True)
class LabDatabase:
    engine: object
    schema: str

    @contextmanager
    def session(self):
        """Each call gets an independent Session/connection for concurrency."""
        with Session(self.engine, autoflush=False, expire_on_commit=False) as db:
            try:
                yield db
            finally:
                db.rollback()


def verify_connection(conn) -> None:
    target = conn.execute(text("SELECT current_database(), current_user")).one()
    if tuple(target) != ("secureauth_test", "secureauth_app"):
        raise ValueError("Unexpected lab database or role")
