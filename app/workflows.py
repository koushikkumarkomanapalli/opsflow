"""Configurable workflow definitions.

Adding a workflow is a config change here plus extraction patterns for its
fields (app/extraction.py) and, if needed, a validation rule in
app/engine.py. Rules live in code/config only -- document text submitted
with a case is data and can never change these rules.
"""

STEPS = ["extract", "validate", "decide", "finalize"]

WORKFLOWS = {
    "invoice": {
        "label": "Invoice approval",
        "description": (
            "Paste/upload an invoice -> extract fields -> validate totals, "
            "missing fields and duplicates -> human review with editable "
            "fields beside the document -> approve/reject -> audit log."
        ),
        "fields": ["vendor", "invoice_number", "amount", "tax", "total",
                   "currency", "due_date"],
        "required": ["vendor", "invoice_number", "amount", "total"],
        "numeric_fields": ["amount", "tax", "total"],
        # Cases above this total always go to a human reviewer.
        "auto_approve_max_total": 10000,
        "steps": STEPS,
    },
    "refund": {
        "label": "Refund approval",
        "description": "Extract customer/order/amount/reason, validate, "
                       "route large refunds to review.",
        "fields": ["customer", "order_id", "amount", "reason"],
        "required": ["customer", "order_id", "amount"],
        "numeric_fields": ["amount"],
        "auto_approve_max_total": 500,
        "steps": STEPS,
    },
    "vendor_onboarding": {
        "label": "Vendor onboarding",
        "description": "Extract vendor identity/tax/bank details, validate, "
                       "route incomplete records to review.",
        "fields": ["vendor_name", "tax_id", "contact_email",
                   "bank_account_last4"],
        "required": ["vendor_name", "tax_id", "contact_email"],
        "numeric_fields": [],
        "auto_approve_max_total": None,
        "steps": STEPS,
    },
}
