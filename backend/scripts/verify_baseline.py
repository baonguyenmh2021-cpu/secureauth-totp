"""Compare live app schema with frozen initial revision in a rollback-only QA schema.
Run from backend: python -m scripts.verify_baseline (or python scripts/verify_baseline.py).
No changes to app database; no stamp; no data reads from business tables.
"""
from pathlib import Path
import importlib.util
import sys
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.core.config import settings

REVISION = BACKEND / 'alembic' / 'versions' / '0001_schema_v3.py'
spec = importlib.util.spec_from_file_location('baseline_v3', REVISION)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
TABLES = {'users', 'totp_credentials', 'auth_challenges', 'sessions',
          'login_attempts', 'security_logs', 'rate_limit_states'}

QUERIES = {
    'tables': '''SELECT c.relname, c.relkind::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                 WHERE n.nspname=:s AND c.relkind IN ('r','p') AND c.relname <> 'alembic_version' ''',
    'columns': '''SELECT c.relname,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,
                         a.attidentity::text,a.attgenerated::text,pg_get_expr(d.adbin,d.adrelid)
                  FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
                  JOIN pg_namespace n ON n.oid=c.relnamespace
                  LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
                  WHERE n.nspname=:s AND c.relkind IN ('r','p') AND c.relname <> 'alembic_version'
                    AND a.attnum>0 AND NOT a.attisdropped''',
    'constraints': '''SELECT t.relname,c.conname,c.contype::text,c.convalidated,c.condeferrable,c.condeferred,
                             pg_get_constraintdef(c.oid)
                      FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
                      JOIN pg_namespace n ON n.oid=t.relnamespace
                      WHERE n.nspname=:s AND t.relname <> 'alembic_version' ''',
    'indexes': '''SELECT t.relname,x.relname,i.indisunique,i.indisvalid,i.indisready,pg_get_indexdef(x.oid)
                  FROM pg_index i JOIN pg_class t ON t.oid=i.indrelid JOIN pg_class x ON x.oid=i.indexrelid
                  JOIN pg_namespace n ON n.oid=t.relnamespace
                  WHERE n.nspname=:s AND t.relname <> 'alembic_version' ''',
    'triggers': '''SELECT t.relname,g.tgname,g.tgenabled::text,pg_get_triggerdef(g.oid)
                   FROM pg_trigger g JOIN pg_class t ON t.oid=g.tgrelid
                   JOIN pg_namespace n ON n.oid=t.relnamespace
                   WHERE n.nspname=:s AND NOT g.tgisinternal''',
    'functions': '''SELECT p.proname,pg_get_function_identity_arguments(p.oid),pg_get_functiondef(p.oid)
                    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname=:s''',
    'sequences': '''SELECT c.relname,format_type(q.seqtypid,NULL),q.seqstart,q.seqincrement,q.seqmax,q.seqmin,q.seqcache,q.seqcycle
                    FROM pg_sequence q JOIN pg_class c ON c.oid=q.seqrelid
                    JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=:s''',
}


def target(conn, db):
    actual = tuple(conn.execute(text('SELECT current_database(), current_user')).one())
    if actual != (db, 'secureauth_app'):
        raise RuntimeError(f'Unexpected connection: {actual}')


def fingerprint(conn, schema):
    # pg_catalog search path makes the deparser explicitly qualify user objects.
    conn.exec_driver_sql('SET LOCAL search_path TO pg_catalog')
    def normalize(value):
        if isinstance(value, str):
            return value.replace(f'"{schema}".', 'schema_ref.').replace(f'{schema}.', 'schema_ref.').replace('\r\n', '\n')
        return value
    return {key: {tuple(normalize(v) for v in row) for row in conn.execute(text(sql), {'s': schema})}
            for key, sql in QUERIES.items()}


def main():
    if settings.database_url.database != 'secureauth_app' or settings.test_database_url.database != 'secureauth_test':
        raise RuntimeError('Expected separate secureauth_app and secureauth_test databases')
    app = create_engine(settings.database_url, poolclass=NullPool)
    qa = create_engine(settings.test_database_url, poolclass=NullPool)
    try:
        with app.connect() as conn, conn.begin():
            conn.exec_driver_sql('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            target(conn, 'secureauth_app')
            actual = fingerprint(conn, 'public')
        schema = 'qa_baseline_' + uuid4().hex
        with qa.connect() as conn:
            tx = conn.begin()
            try:
                target(conn, 'secureauth_test')
                conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
                conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", pg_catalog')
                for ddl in module.DDL:
                    conn.exec_driver_sql(ddl.replace('public.', f'"{schema}".'))
                expected = fingerprint(conn, schema)
            finally:
                tx.rollback()
        if {r[0] for r in expected['tables']} != TABLES:
            raise RuntimeError('Invalid baseline table list')
        ok = True
        for key in QUERIES:
            missing = expected[key] - actual[key]
            extra = actual[key] - expected[key]
            passed = not missing and not extra
            print(f'{key.upper()}: {"PASS" if passed else "FAIL"} ({len(expected[key])} expected)')
            if not passed:
                ok = False
                for row in sorted(missing, key=repr): print('  Expected only:', row)
                for row in sorted(extra, key=repr): print('  Actual only:  ', row)
        if not ok:
            raise SystemExit('BASELINE: FAIL - do not stamp')
        print('BASELINE SCHEMA MATCH: PASS')
    finally:
        app.dispose()
        qa.dispose()


if __name__ == '__main__':
    main()
