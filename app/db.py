"""SQLite storage (local stand-in).

Schema notes for PostgreSQL: table/column names and types are portable.
In PostgreSQL, `*_json` TEXT columns become JSONB, `id` TEXT primary keys
stay UUID/text, timestamps become TIMESTAMPTZ, and the UNIQUE constraints
below carry over unchanged. No SQLite-only SQL is used outside this file.
"""
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone

from .docstore import get_docstore


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def new_id():
    return uuid.uuid4().hex[:16]


SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, name TEXT NOT NULL,
    role TEXT NOT NULL, token TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, workflow_type TEXT NOT NULL,
    title TEXT, document_text TEXT NOT NULL, status TEXT NOT NULL,
    decision TEXT NOT NULL DEFAULT 'pending',
    extracted_json TEXT NOT NULL DEFAULT '{}',
    risk_flags_json TEXT NOT NULL DEFAULT '[]',
    idempotency_key TEXT, created_by TEXT, human_edited INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, idempotency_key));
CREATE TABLE IF NOT EXISTS steps (
    id TEXT PRIMARY KEY, case_id TEXT NOT NULL, step_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
    output_json TEXT NOT NULL DEFAULT '{}', last_error TEXT,
    updated_at TEXT NOT NULL, UNIQUE (case_id, step_name));
CREATE TABLE IF NOT EXISTS audit (
    id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, case_id TEXT,
    actor TEXT NOT NULL, action TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
"""

# Demo seed data only (synthetic). Tokens are for local demo use; a real
# deployment would use proper auth (OIDC/JWT) instead of static tokens.
DEMO_TENANTS = [("acme", "Acme (synthetic demo tenant)"),
                ("globex", "Globex (synthetic demo tenant)")]
DEMO_USERS = []
for _tenant in ("acme", "globex"):
    for _role in ("admin", "operator", "reviewer", "viewer"):
        DEMO_USERS.append((f"{_tenant}-{_role}", _tenant,
                           f"{_tenant} {_role}", _role, f"{_tenant}-{_role}-token"))


class Database:
    def __init__(self, path="opsflow.db", docstore=None):
        self.path = path
        self._lock = threading.Lock()
        # Audit/event documents also go to the document store
        # (MongoDB-ready interface, local JSON file by default --
        # see app/docstore.py). Injectable for tests.
        self.docstore = docstore if docstore is not None else get_docstore(path)
        self.docstore_last_error = None
        self.init()

    def connect(self):
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def init(self):
        with self._lock, self.connect() as conn:
            conn.executescript(SCHEMA)
            conn.executemany("INSERT OR IGNORE INTO tenants VALUES (?,?)",
                             DEMO_TENANTS)
            conn.executemany("INSERT OR IGNORE INTO users VALUES (?,?,?,?,?)",
                             DEMO_USERS)

    # -- generic helpers -------------------------------------------------
    def query(self, sql, params=()):
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def query_one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=()):
        with self._lock, self.connect() as conn:
            conn.execute(sql, params)

    def audit(self, tenant_id, case_id, actor, action, detail=None):
        event = {"_id": new_id(), "tenant_id": tenant_id,
                 "case_id": case_id, "actor": actor, "action": action,
                 "detail": detail or {}, "created_at": now_iso()}
        self.execute(
            "INSERT INTO audit VALUES (?,?,?,?,?,?,?)",
            (event["_id"], tenant_id, case_id, actor, action,
             json.dumps(event["detail"]), event["created_at"]))
        # Same event as a document in the docstore. SQLite stays the
        # source of truth for the API; a docstore failure is recorded,
        # never allowed to break case processing.
        try:
            self.docstore.insert("audit_events", event)
        except Exception as exc:  # noqa: BLE001 - deliberate containment
            self.docstore_last_error = str(exc)

    def user_by_token(self, token):
        if not token:
            return None
        return self.query_one("SELECT * FROM users WHERE token=?", (token,))


def case_to_dict(row):
    if row is None:
        return None
    out = dict(row)
    out["extracted"] = json.loads(out.pop("extracted_json") or "{}")
    out["risk_flags"] = json.loads(out.pop("risk_flags_json") or "[]")
    out["human_edited"] = bool(out["human_edited"])
    return out


def step_to_dict(row):
    out = dict(row)
    out["output"] = json.loads(out.pop("output_json") or "{}")
    return out


def audit_to_dict(row):
    out = dict(row)
    out["detail"] = json.loads(out.pop("detail_json") or "{}")
    return out
