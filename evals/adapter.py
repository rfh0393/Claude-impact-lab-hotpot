"""Pick which tool implementation the evals run against.

Order of preference:
  1. --tools stub|real on the command line (or ORDER_REVIEW_TOOLS env var)
  2. the real package at order-review/connector/order_review, if present
  3. evals/stub_tools.py

Both expose the same names; the errors come from order_review.errors in the
real package and from the module itself in the stub.
"""
import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
REAL_DIR = ROOT / "order-review" / "connector"

REQUIRED = [
    "read_export", "redact_contacts", "triage", "open_working_file", "apply_tier1", "propose_change",
    "acknowledge_auto", "approve_change", "reject_change", "defer_change",
    "request_signoff", "approve_working_file", "sync_check", "build_sync_file",
    "write_receipts", "write_todo", "change_log", "pick_lists",
]


def _real():
    sys.path.insert(0, str(REAL_DIR))
    tools = importlib.import_module("order_review.tools")
    errors = importlib.import_module("order_review.errors")
    return tools, errors.RuleViolation, errors.ApprovalError


def _stub():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    tools = importlib.import_module("stub_tools")
    return tools, tools.RuleViolation, tools.ApprovalError


def load(choice=None):
    choice = choice or os.environ.get("ORDER_REVIEW_TOOLS") or (
        "real" if (REAL_DIR / "order_review" / "tools.py").exists() else "stub")
    tools, rule_err, approval_err = _real() if choice == "real" else _stub()
    missing = [n for n in REQUIRED if not hasattr(tools, n)]
    return SimpleNamespace(name=choice, mod=tools, RuleViolation=rule_err,
                           ApprovalError=approval_err, missing=missing,
                           **{n: getattr(tools, n) for n in REQUIRED if hasattr(tools, n)})
