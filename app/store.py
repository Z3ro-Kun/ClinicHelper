import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

load_dotenv()

PREFIX = 'enc:v1:'


def _fernet():
    key = os.getenv('DATABASE_ENCRYPTION_KEY', '')
    if not key:
        if os.getenv('APP_ENV', 'development').lower() == 'production':
            raise RuntimeError('DATABASE_ENCRYPTION_KEY is required in production.')
        return None
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError):
        raise RuntimeError('DATABASE_ENCRYPTION_KEY must be a valid Fernet key.') from None


def encode(value):
    raw = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    cipher = _fernet()
    return PREFIX + cipher.encrypt(raw.encode()).decode() if cipher else raw


def decode(value):
    if value.startswith(PREFIX):
        cipher = _fernet()
        if not cipher:
            raise RuntimeError('The database is encrypted but DATABASE_ENCRYPTION_KEY is missing.')
        try:
            value = cipher.decrypt(value[len(PREFIX):].encode()).decode()
        except InvalidToken:
            raise RuntimeError('Database decryption failed. Check DATABASE_ENCRYPTION_KEY.') from None
    return json.loads(value)


@contextmanager
def transaction():
    connection = sqlite3.connect(os.getenv('DATABASE_PATH', 'clinichelper.db'), timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('BEGIN IMMEDIATE')
        connection.execute('CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        connection.execute('CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, case_id TEXT, actor TEXT, event TEXT, detail TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)')
        connection.execute('CREATE TABLE IF NOT EXISTS metrics (id INTEGER PRIMARY KEY, component TEXT NOT NULL, outcome TEXT NOT NULL, latency_ms REAL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)')
        columns = {row['name'] for row in connection.execute('PRAGMA table_info(cases)')}
        if 'updated_at' not in columns:
            connection.execute('ALTER TABLE cases ADD COLUMN updated_at TEXT')
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get(connection, case_id):
    row = connection.execute('SELECT payload FROM cases WHERE id=?', (case_id,)).fetchone()
    return decode(row['payload']) if row else None


def generate_case_id(connection, patient_alias: str) -> str:
    """Create a short, URL-safe, patient-alias-based case ID."""
    words = re.findall(r'[a-z0-9]+', (patient_alias or '').lower())
    filtered = [w for w in words if w not in ('synthetic', 'mr', 'mrs', 'ms', 'dr')] or words
    slug = '-'.join(filtered)[:18].strip('-') or 'case'
    for _ in range(20):
        candidate = f'{slug}-{secrets.randbelow(9000) + 1000}'
        if connection.execute('SELECT 1 FROM cases WHERE id=?', (candidate,)).fetchone() is None:
            return candidate
    return f'{slug}-{secrets.token_hex(3)}'


def save(connection, case):
    connection.execute('INSERT INTO cases(id,payload,updated_at) VALUES (?,?,CURRENT_TIMESTAMP) '
                       'ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated_at=CURRENT_TIMESTAMP',
                       (case['id'], encode(case)))


def audit(connection, case_id, actor, event, detail):
    connection.execute('INSERT INTO audit(case_id,actor,event,detail) VALUES(?,?,?,?)',
                       (case_id, actor, event, encode(detail)))


def audit_rows(connection, case_id=None):
    if case_id is None:
        rows = connection.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 500').fetchall()
    else:
        rows = connection.execute('SELECT * FROM audit WHERE case_id=? ORDER BY id', (case_id,)).fetchall()
    return [{**dict(row), 'detail': decode(row['detail'])} for row in rows]


def metric(component, outcome, latency_ms=None):
    try:
        with transaction() as connection:
            connection.execute('INSERT INTO metrics(component,outcome,latency_ms) VALUES(?,?,?)',
                               (component, outcome, latency_ms))
    except Exception:
        pass  # Observability must never expose data or break clinical workflow.


def metric_summary(connection):
    return [dict(row) for row in connection.execute(
        'SELECT component,outcome,COUNT(*) AS count,ROUND(AVG(latency_ms),1) AS avg_latency_ms '
        'FROM metrics GROUP BY component,outcome ORDER BY component,outcome')]


def delete_case(connection, case_id):
    connection.execute('DELETE FROM audit WHERE case_id=?', (case_id,))
    return connection.execute('DELETE FROM cases WHERE id=?', (case_id,)).rowcount


def purge_expired(connection, retention_days):
    rows = connection.execute("SELECT id FROM cases WHERE datetime(COALESCE(updated_at,'1970-01-01')) < datetime('now', ?)",
                              (f'-{int(retention_days)} days',)).fetchall()
    for row in rows:
        delete_case(connection, row['id'])
    return len(rows)


def encrypt_existing(connection):
    if not _fernet():
        raise RuntimeError('Set DATABASE_ENCRYPTION_KEY before encrypting existing data.')
    changed = 0
    for row in connection.execute('SELECT id,payload FROM cases').fetchall():
        if not row['payload'].startswith(PREFIX):
            connection.execute('UPDATE cases SET payload=? WHERE id=?', (encode(json.loads(row['payload'])), row['id']))
            changed += 1
    for row in connection.execute('SELECT id,detail FROM audit').fetchall():
        if not row['detail'].startswith(PREFIX):
            connection.execute('UPDATE audit SET detail=? WHERE id=?', (encode(json.loads(row['detail'])), row['id']))
            changed += 1
    return changed
