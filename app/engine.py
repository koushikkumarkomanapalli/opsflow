"""Resumable workflow engine.

Each step's state is persisted in the `steps` table before/after it runs,
so a crashed or interrupted worker can resume: completed steps are skipped,
the interrupted step is re-run (handlers are idempotent).

Retries: a step that raises TransientError is retried up to MAX_ATTEMPTS
with exponential backoff. Backoff delays are scaled down for local demo
(0.01s base, recorded in the audit log); production would use seconds.
"""
import json
import time

from .db import case_to_dict, new_id, now_iso, step_to_dict
from .extraction import detect_injection, extract
from .workflows import WORKFLOWS

MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 0.01  # demo scale; delays double each retry


class TransientError(Exception):
    """Retryable step failure (e.g. a flaky downstream call)."""


class SimulatedCrash(Exception):
    """Raised by tests/benchmark to simulate a killed worker mid-step."""


class Engine:
    def __init__(self, db):
        self.db = db

    # -- case creation ---------------------------------------------------
    def create_case(self, tenant_id, actor, workflow_type, document_text,
                    title=None, idempotency_key=None):
        """Returns (case_dict, created_bool). Duplicate idempotency keys
        within a tenant return the existing case instead of creating one."""
        if workflow_type not in WORKFLOWS:
            raise ValueError(f"unknown workflow: {workflow_type}")
        if idempotency_key:
            existing = self.db.query_one(
                "SELECT * FROM cases WHERE tenant_id=? AND idempotency_key=?",
                (tenant_id, idempotency_key))
            if existing:
                self.db.audit(tenant_id, existing["id"], actor,
                              "duplicate_submit_ignored",
                              {"idempotency_key": idempotency_key})
                return case_to_dict(existing), False
        case_id = new_id()
        self.db.execute(
            "INSERT INTO cases (id, tenant_id, workflow_type, title, "
            "document_text, status, idempotency_key, created_by, "
            "created_at, updated_at) VALUES (?,?,?,?,?,'pending',?,?,?,?)",
            (case_id, tenant_id, workflow_type, title, document_text,
             idempotency_key, actor, now_iso(), now_iso()))
        for step in WORKFLOWS[workflow_type]["steps"]:
            self.db.execute(
                "INSERT INTO steps (id, case_id, step_name, updated_at) "
                "VALUES (?,?,?,?)", (new_id(), case_id, step, now_iso()))
        self.db.audit(tenant_id, case_id, actor, "case_created",
                      {"workflow_type": workflow_type})
        return self.get_case(tenant_id, case_id), True

    def get_case(self, tenant_id, case_id):
        row = self.db.query_one(
            "SELECT * FROM cases WHERE id=? AND tenant_id=?",
            (case_id, tenant_id))
        return case_to_dict(row)

    def get_steps(self, case_id):
        rows = self.db.query(
            "SELECT * FROM steps WHERE case_id=? ORDER BY rowid", (case_id,))
        return [step_to_dict(r) for r in rows]

    # -- processing --------------------------------------------------------
    def process_case(self, tenant_id, actor, case_id, crash_at_step=None,
                     transient_failures=None):
        """Run/resume pending steps. `crash_at_step` and
        `transient_failures={step: count}` exist for tests/benchmark to
        simulate a killed worker and flaky downstream calls."""
        case = self.get_case(tenant_id, case_id)
        if case is None:
            raise KeyError(case_id)
        if case["status"] in ("completed", "rejected", "needs_review"):
            return case
        transient_failures = dict(transient_failures or {})
        self._set_case(case_id, status="processing")
        self.db.audit(tenant_id, case_id, actor, "processing_started", {})

        for step_row in self.get_steps(case_id):
            step = step_row["step_name"]
            if step_row["status"] == "done":
                continue  # resume: never re-run a completed step
            if step == "finalize" and self.get_case(tenant_id, case_id)["status"] == "needs_review":
                break  # waiting on a human; finalize runs after review
            self._run_step(tenant_id, actor, case_id, step,
                           crash_at_step, transient_failures)
            current = self.get_case(tenant_id, case_id)
            if current["status"] in ("needs_review", "failed"):
                break
        return self.get_case(tenant_id, case_id)

    def _run_step(self, tenant_id, actor, case_id, step,
                  crash_at_step, transient_failures):
        attempt = 0
        while True:
            attempt += 1
            self.db.execute(
                "UPDATE steps SET status='running', attempts=attempts+1, "
                "updated_at=? WHERE case_id=? AND step_name=?",
                (now_iso(), case_id, step))
            try:
                if crash_at_step == step:
                    raise SimulatedCrash(f"worker killed during {step}")
                if transient_failures.get(step, 0) >= attempt:
                    raise TransientError(f"simulated flaky call in {step}")
                output = self._execute(tenant_id, actor, case_id, step)
            except TransientError as exc:
                delay = BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
                self.db.audit(tenant_id, case_id, actor, "step_retry",
                              {"step": step, "attempt": attempt,
                               "backoff_seconds": delay, "error": str(exc)})
                if attempt >= MAX_ATTEMPTS:
                    self.db.execute(
                        "UPDATE steps SET status='failed', last_error=?, "
                        "updated_at=? WHERE case_id=? AND step_name=?",
                        (str(exc), now_iso(), case_id, step))
                    self._set_case(case_id, status="failed")
                    self.db.audit(tenant_id, case_id, actor, "step_failed",
                                  {"step": step, "attempts": attempt})
                    return
                time.sleep(delay)
                continue
            except SimulatedCrash:
                # Step stays 'running' in the DB, exactly like a real kill.
                self.db.audit(tenant_id, case_id, actor, "worker_interrupted",
                              {"step": step})
                raise
            self.db.execute(
                "UPDATE steps SET status='done', output_json=?, "
                "last_error=NULL, updated_at=? WHERE case_id=? AND step_name=?",
                (json.dumps(output), now_iso(), case_id, step))
            self.db.audit(tenant_id, case_id, actor, "step_completed",
                          {"step": step, "attempt": attempt})
            return

    def _execute(self, tenant_id, actor, case_id, step):
        case = self.get_case(tenant_id, case_id)
        cfg = WORKFLOWS[case["workflow_type"]]
        if step == "extract":
            fields, extractor = extract(case["workflow_type"],
                                        case["document_text"])
            self._set_case(case_id, extracted_json=json.dumps(fields))
            return {"extractor": extractor, "fields": fields}
        if step == "validate":
            flags = self._validate(tenant_id, case, cfg)
            self._set_case(case_id, risk_flags_json=json.dumps(flags))
            return {"risk_flags": flags}
        if step == "decide":
            flags = case["risk_flags"]
            if flags:
                self._set_case(case_id, status="needs_review")
                self.db.audit(tenant_id, case_id, actor, "routed_to_review",
                              {"risk_flags": flags})
                return {"route": "human_review", "risk_flags": flags}
            self._set_case(case_id, decision="auto_approved")
            return {"route": "auto_approve"}
        if step == "finalize":
            self._set_case(case_id, status="completed")
            self.db.audit(tenant_id, case_id, actor, "case_completed",
                          {"decision": case["decision"]})
            return {"status": "completed"}
        raise ValueError(f"unknown step {step}")

    def _validate(self, tenant_id, case, cfg):
        fields, flags = case["extracted"], []
        for required in cfg["required"]:
            if fields.get(required) in (None, ""):
                flags.append(f"missing_{required}")
        if detect_injection(case["document_text"]):
            flags.append("injection_attempt")
        wf = case["workflow_type"]
        if wf == "invoice":
            amount, tax, total = (fields.get("amount"), fields.get("tax"),
                                  fields.get("total"))
            if None not in (amount, total) and tax is not None:
                if abs((amount + tax) - total) > 0.01:
                    flags.append("total_mismatch")
            if total is not None and total > cfg["auto_approve_max_total"]:
                flags.append("amount_over_threshold")
            if fields.get("invoice_number") and self._is_duplicate_invoice(
                    tenant_id, case):
                flags.append("duplicate_invoice")
        elif wf == "refund":
            amount = fields.get("amount")
            if amount is not None and amount > cfg["auto_approve_max_total"]:
                flags.append("amount_over_threshold")
            if amount is not None and amount <= 0:
                flags.append("invalid_amount")
        elif wf == "vendor_onboarding":
            email = fields.get("contact_email") or ""
            if email and "@" not in email:
                flags.append("invalid_email")
        return flags

    def _is_duplicate_invoice(self, tenant_id, case):
        number = case["extracted"].get("invoice_number")
        rows = self.db.query(
            "SELECT id, extracted_json FROM cases WHERE tenant_id=? "
            "AND workflow_type='invoice' AND id<>?", (tenant_id, case["id"]))
        return any(json.loads(r["extracted_json"] or "{}")
                   .get("invoice_number") == number for r in rows)

    # -- human review --------------------------------------------------------
    def review_case(self, tenant_id, actor, case_id, decision,
                    edited_fields=None):
        case = self.get_case(tenant_id, case_id)
        if case is None:
            raise KeyError(case_id)
        if case["status"] != "needs_review":
            raise ValueError(f"case is {case['status']}, not needs_review")
        if decision not in ("approve", "reject"):
            raise ValueError("decision must be approve or reject")
        edited = {}
        if edited_fields:
            allowed = WORKFLOWS[case["workflow_type"]]["fields"]
            merged = dict(case["extracted"])
            for key, value in edited_fields.items():
                if key in allowed and merged.get(key) != value:
                    edited[key] = {"from": merged.get(key), "to": value}
                    merged[key] = value
            if edited:
                self._set_case(case_id, extracted_json=json.dumps(merged),
                               human_edited=1)
        if decision == "approve":
            self._set_case(case_id, status="completed",
                           decision="human_approved")
            self.db.execute(
                "UPDATE steps SET status='done', output_json=?, updated_at=? "
                "WHERE case_id=? AND step_name='finalize'",
                (json.dumps({"status": "completed", "via": "human_review"}),
                 now_iso(), case_id))
        else:
            self._set_case(case_id, status="rejected",
                           decision="human_rejected")
        self.db.audit(tenant_id, case_id, actor, f"review_{decision}d",
                      {"edited_fields": edited,
                       "risk_flags": case["risk_flags"]})
        return self.get_case(tenant_id, case_id)

    def _set_case(self, case_id, **columns):
        columns["updated_at"] = now_iso()
        assignments = ", ".join(f"{k}=?" for k in columns)
        self.db.execute(f"UPDATE cases SET {assignments} WHERE id=?",
                        (*columns.values(), case_id))
