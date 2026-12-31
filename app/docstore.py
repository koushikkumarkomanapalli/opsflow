"""Document store for audit/event documents (MongoDB-ready).

OpsFlow's relational state (cases, steps, users) lives in SQLite
(app/db.py; PostgreSQL-ready schema). Audit/event records are also
written as documents through this repository interface:

    store.insert(collection, document) -> id
    store.find(collection, filters=None, limit=None) -> [document, ...]
    store.count(collection, filters=None) -> int

Filters are equality matches on top-level (or dotted) keys, e.g.
{"tenant_id": "acme", "case_id": "abc123"} -- the same shape a MongoDB
find() filter uses, so callers do not change when the backend does.

Backends:
- JsonFileDocumentStore: local JSON file, the default and the backend
  actually used/tested here. Path from OPSFLOW_DOCSTORE, else derived
  from the SQLite path (opsflow.db -> opsflow_docstore.json) so tests
  using a tmp DB get a tmp docstore automatically.
- MongoDocumentStore: used only when MONGODB_URI is set AND pymongo is
  installed. Honest status: pymongo is not installed in this
  environment and no MongoDB server is available, so this backend is
  written but NOT exercised. If the URI is set but pymongo is missing
  (or the connection fails), get_docstore() falls back to the JSON file
  store and reports backend "json_file_fallback".
"""
import json
import os
import threading
import uuid
from pathlib import Path


def _matches(document, filters):
    for key, expected in (filters or {}).items():
        value = document
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                return False
            value = value[part]
        if value != expected:
            return False
    return True


class JsonFileDocumentStore:
    """Append-only JSON-Lines document store: one
    {"collection": ..., "document": {...}} object per line, so insert is
    O(1) and a crash can lose at most the last line. Fine for local/demo
    scale; a production deployment would use MongoDB (below)."""

    backend = "json_file"

    def __init__(self, path):
        self.path = str(path)
        self._lock = threading.Lock()

    def insert(self, collection, document):
        doc = dict(document)
        doc.setdefault("_id", uuid.uuid4().hex)
        line = json.dumps({"collection": collection, "document": doc})
        with self._lock:
            path = Path(self.path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a") as fh:
                fh.write(line + "\n")
        return doc["_id"]

    def find(self, collection, filters=None, limit=None):
        out = []
        with self._lock:
            try:
                with open(self.path) as fh:
                    lines = fh.readlines()
            except FileNotFoundError:
                return []
        for line in lines:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue  # tolerate a torn last line after a crash
            if record.get("collection") != collection:
                continue
            doc = record.get("document") or {}
            if _matches(doc, filters):
                out.append(dict(doc))
                if limit and len(out) >= limit:
                    break
        return out

    def count(self, collection, filters=None):
        return len(self.find(collection, filters))


class MongoDocumentStore:
    """MongoDB backend (pymongo). Written, not exercised locally:
    no pymongo/server in this environment. Documents are stored as-is;
    the JSON-file store's `_id` convention matches MongoDB's."""

    backend = "mongodb"

    def __init__(self, uri, db_name=None):
        import pymongo  # optional dependency; caller checks availability
        self._client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=2000)
        self._client.admin.command("ping")
        self._db = self._client[db_name or os.environ.get(
            "MONGODB_DB", "opsflow")]

    def insert(self, collection, document):
        doc = dict(document)
        doc.setdefault("_id", uuid.uuid4().hex)
        self._db[collection].insert_one(doc)
        return doc["_id"]

    def find(self, collection, filters=None, limit=None):
        cursor = self._db[collection].find(filters or {})
        if limit:
            cursor = cursor.limit(limit)
        return [dict(d) for d in cursor]

    def count(self, collection, filters=None):
        return self._db[collection].count_documents(filters or {})


def default_docstore_path(db_path="opsflow.db"):
    env = os.environ.get("OPSFLOW_DOCSTORE")
    if env:
        return env
    p = Path(db_path)
    return str(p.with_name(p.stem + "_docstore.json"))


def get_docstore(db_path="opsflow.db"):
    """MongoDB when MONGODB_URI is set and pymongo works, else the local
    JSON-file store (labelled json_file_fallback when Mongo was asked
    for but unavailable, so /ready reports the truth)."""
    uri = os.environ.get("MONGODB_URI")
    if uri:
        try:
            return MongoDocumentStore(uri)
        except Exception:
            store = JsonFileDocumentStore(default_docstore_path(db_path))
            store.backend = "json_file_fallback"
            return store
    return JsonFileDocumentStore(default_docstore_path(db_path))
