"""OpsFlow API + single-page UI.

Run:  uvicorn app.main:app --reload   (from the project root)
UI:   http://127.0.0.1:8000/          Docs: /docs

Auth (local demo): send `Authorization: Bearer <token>`. Seeded synthetic
users: <tenant>-<role>-token for tenants acme/globex and roles
admin/operator/reviewer/viewer. Every query is tenant-scoped, so a user
can never read or act on another tenant's cases.
"""
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .cache import Cache
from .db import Database, audit_to_dict, case_to_dict
from .engine import Engine
from .workflows import WORKFLOWS

DB_PATH = os.environ.get("OPSFLOW_DB", "opsflow.db")
db = Database(DB_PATH)
engine = Engine(db)
cache = Cache()

app = FastAPI(title="OpsFlow", description="Configurable approval workflows "
              "with extraction, human review, resumable steps and audit.")

STATIC = Path(__file__).parent / "static"
# If a React build exists at frontend/dist (built separately), it is
# served at /; otherwise the bundled vanilla UI is. Checked per request
# so a build appearing after startup is picked up without a restart.
FRONTEND_DIST = Path(__file__).parent.parent / "frontend" / "dist"


class CaseIn(BaseModel):
    workflow_type: str
    document_text: str
    title: str | None = None
    idempotency_key: str | None = None
    process: bool = True


class ReviewIn(BaseModel):
    decision: str  # approve | reject
    edited_fields: dict | None = None


def current_user(authorization: str | None = Header(default=None)):
    token = (authorization or "").removeprefix("Bearer ").strip()
    user = db.user_by_token(token)
    if not user:
        raise HTTPException(401, "missing or invalid token")
    return user


def require(user, *roles):
    if user["role"] not in roles:
        raise HTTPException(403, f"role {user['role']} cannot do this; "
                                 f"needs one of {roles}")


@app.get("/health")
def health():
    """Liveness: process is up. Does not touch dependencies."""
    return {"status": "ok", "cache_backend": cache.backend,
            "docstore_backend": db.docstore.backend,
            "frontend": ("react_build" if (FRONTEND_DIST / "index.html").exists()
                         else "vanilla"),
            "workflows": list(WORKFLOWS)}


@app.get("/ready")
def ready():
    """Readiness: DB reachable (and docstore readable). 503 if not."""
    checks = {}
    try:
        db.query_one("SELECT 1 AS ok")
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["database"] = f"error: {exc}"
    try:
        db.docstore.count("audit_events")
        checks["docstore"] = f"ok ({db.docstore.backend})"
    except Exception as exc:  # noqa: BLE001
        checks["docstore"] = f"error: {exc}"
    ok = checks["database"] == "ok" and checks["docstore"].startswith("ok")
    return JSONResponse({"status": "ready" if ok else "not_ready",
                         "checks": checks},
                        status_code=200 if ok else 503)


@app.get("/")
def index():
    react_index = FRONTEND_DIST / "index.html"
    if react_index.exists():
        return FileResponse(react_index)
    return FileResponse(STATIC / "index.html")


@app.get("/assets/{asset_path:path}")
def react_asset(asset_path: str):
    """Static assets of the React build, when present."""
    target = (FRONTEND_DIST / "assets" / asset_path).resolve()
    assets_root = (FRONTEND_DIST / "assets").resolve()
    if assets_root not in target.parents or not target.is_file():
        raise HTTPException(404, "asset not found")
    return FileResponse(target)


@app.get("/api/workflows")
def workflows(user=Depends(current_user)):
    return {"workflows": WORKFLOWS}


@app.post("/api/cases")
def create_case(body: CaseIn, request: Request, user=Depends(current_user)):
    require(user, "admin", "operator")
    key = body.idempotency_key or request.headers.get("idempotency-key")
    try:
        case, created = engine.create_case(
            user["tenant_id"], user["id"], body.workflow_type,
            body.document_text, title=body.title, idempotency_key=key)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if created and body.process:
        case = engine.process_case(user["tenant_id"], user["id"], case["id"])
    return JSONResponse({**case, "duplicate": not created},
                        status_code=201 if created else 200)


@app.get("/api/cases")
def list_cases(status: str | None = None, workflow_type: str | None = None,
               user=Depends(current_user)):
    sql = "SELECT * FROM cases WHERE tenant_id=?"
    params = [user["tenant_id"]]
    if status:
        sql += " AND status=?"
        params.append(status)
    if workflow_type:
        sql += " AND workflow_type=?"
        params.append(workflow_type)
    rows = db.query(sql + " ORDER BY created_at DESC", params)
    return {"cases": [case_to_dict(r) for r in rows]}


def _case_or_404(user, case_id):
    case = engine.get_case(user["tenant_id"], case_id)
    if case is None:  # also covers cross-tenant access: it looks absent
        raise HTTPException(404, "case not found")
    return case


@app.get("/api/cases/{case_id}")
def get_case(case_id: str, user=Depends(current_user)):
    case = _case_or_404(user, case_id)
    audit = [audit_to_dict(r) for r in db.query(
        "SELECT * FROM audit WHERE case_id=? AND tenant_id=? "
        "ORDER BY created_at", (case_id, user["tenant_id"]))]
    return {**case, "steps": engine.get_steps(case_id), "audit": audit}


@app.post("/api/cases/{case_id}/process")
def process_case(case_id: str, user=Depends(current_user)):
    require(user, "admin", "operator")
    _case_or_404(user, case_id)
    return engine.process_case(user["tenant_id"], user["id"], case_id)


@app.post("/api/cases/{case_id}/review")
def review_case(case_id: str, body: ReviewIn, user=Depends(current_user)):
    require(user, "admin", "reviewer")
    _case_or_404(user, case_id)
    try:
        return engine.review_case(user["tenant_id"], user["id"], case_id,
                                  body.decision, body.edited_fields)
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.get("/api/review-queue")
def review_queue(user=Depends(current_user)):
    rows = db.query(
        "SELECT * FROM cases WHERE tenant_id=? AND status='needs_review' "
        "ORDER BY created_at", (user["tenant_id"],))
    return {"cases": [case_to_dict(r) for r in rows]}


@app.get("/api/audit")
def audit_log(case_id: str | None = None, user=Depends(current_user)):
    sql = "SELECT * FROM audit WHERE tenant_id=?"
    params = [user["tenant_id"]]
    if case_id:
        sql += " AND case_id=?"
        params.append(case_id)
    rows = db.query(sql + " ORDER BY created_at DESC LIMIT 200", params)
    return {"audit": [audit_to_dict(r) for r in rows]}


@app.get("/api/metrics")
def metrics(user=Depends(current_user)):
    tenant = user["tenant_id"]
    cases = [case_to_dict(r) for r in db.query(
        "SELECT * FROM cases WHERE tenant_id=?", (tenant,))]
    by_status, by_workflow = {}, {}
    for c in cases:
        by_status[c["status"]] = by_status.get(c["status"], 0) + 1
        by_workflow[c["workflow_type"]] = by_workflow.get(
            c["workflow_type"], 0) + 1
    completed = [c for c in cases if c["status"] == "completed"]
    auto = [c for c in completed if c["decision"] == "auto_approved"]
    return {
        "tenant": tenant,
        "total_cases": len(cases),
        "by_status": by_status,
        "by_workflow": by_workflow,
        "needs_review": by_status.get("needs_review", 0),
        "completed": len(completed),
        "auto_approved": len(auto),
        "human_edited": sum(1 for c in cases if c["human_edited"]),
        "audit_events": db.query_one(
            "SELECT COUNT(*) AS n FROM audit WHERE tenant_id=?",
            (tenant,))["n"],
        "note": "Synthetic demo data only.",
    }
