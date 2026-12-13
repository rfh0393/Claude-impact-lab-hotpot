"""Tool interface: one function per connector tool.

The MCP server (mcp_server.py) exposes the same names without the working file
argument, and the evals import this module directly. Every function either
returns plain data or raises RuleViolation / ApprovalError with a message the
facilitator can read.
"""
from . import outputs
from .errors import ApprovalError, OrderReviewError, RuleViolation  # noqa: F401 (re-export)
from .export import Export, read_export, read_export_files  # noqa: F401 (re-export)
from .redact import redact_export, redact_text
from .triage import triage_rows
from .units import parse_cases
from .workingfile import WorkingFile

def redact_contacts(text):
    """Void phone numbers and emails in one text. Returns (clean_text, redacted)."""
    clean, counts = redact_text(text)
    return clean, bool(counts["phone"] or counts["email"])


def triage(export):
    """Split and sort every comment request into tiers 1 to 4 (R1 to R8, R11)."""
    rows = triage_rows(export.orders, _lines(export), export.food)
    seen = {}
    out = []
    for r in rows:
        seen[r["order_no"]] = seen.get(r["order_no"], 0) + 1
        out.append(dict(
            request_id=f"{r['order_no']}-R{seen[r['order_no']]}", order_no=r["order_no"],
            comment=r["comment"], tier=int(r["tier"][0]), category=r["category"],
            item_code=r["item_code"] or None, cases=parse_cases(r["proposed_cases"]),
            action=r["proposed_action"], reason=r["staff_decides"], impact_rank=r["impact_rank"],
            approx_lbs=int(r["approx_lbs_ordered"] or 0), status_at_export=r["status"]))
    return out


def _lines(export):
    from collections import defaultdict
    d = defaultdict(list)
    d.update(export.lines_by_order)
    return d


def open_working_file(export, requests=None):
    """A fresh working file for an export, with the triage requests loaded."""
    wf = WorkingFile.from_export(export)
    wf.load_requests(requests if requests is not None else triage(export))
    return wf


def list_requests(wf, tier=None, status=None, order_no=None):
    return [r for _, r in sorted(wf.requests.items())
            if (tier is None or r["tier"] == tier) and (status is None or r["status"] == status)
            and (order_no is None or r["order_no"] == order_no)]


def show_order(wf, order_no, include_pending=True):
    o = wf.order(order_no)
    return dict(order=o, lines=wf.lines(order_no, include_pending=include_pending),
                requests=list_requests(wf, order_no=order_no))


def apply_tier1(wf, requests=None):
    """Apply Tier 1 requests as "auto" lines. With requests, loads any not yet loaded first."""
    if requests:
        new = [r for r in requests if r["request_id"] not in wf.requests]
        if new:
            wf.load_requests(new)
    return wf.apply_tier1()


def propose_change(wf, order_no, action, item_code=None, cases=None, source="prompt",
                   source_text="", request_id=None, override_reason=""):
    return wf.propose_change(order_no, action, item_code, cases, source, source_text,
                             request_id, override_reason)["id"]


def acknowledge_auto(wf, change_ids=None, exclude=None):
    return wf.acknowledge_auto(change_ids, exclude)


def approve_change(wf, change_id, note="", override_reason=""):
    return wf.approve_change(change_id, note, override_reason)["status"]


def reject_change(wf, change_id, note=""):
    return wf.reject_change(change_id, note)["status"]


def defer_change(wf, change_id, note=""):
    return wf.defer_change(change_id, note)["status"]


def close_request(wf, request_id, resolution, note=""):
    return wf.close_request(request_id, resolution, note)["status"]


def request_signoff(wf):
    return wf.request_signoff()


def approve_working_file(wf, token, confirmed_by):
    return wf.approve_working_file(token, confirmed_by)


def sync_check(wf, fresh_export):
    return wf.sync_check(fresh_export)


def build_sync_file(wf, fresh_export):
    return wf.build_sync_file(fresh_export)


def write_receipts(wf):
    return outputs.receipts(wf)


def receipt_data(wf):
    """Receipts as structured data for the printed receipt (ui-contract/receipt.schema.json)."""
    return outputs.receipt_data(wf)


def pick_list_data(wf, order_nos=None):
    """Pick lists as structured data for the printed pick list (ui-contract/pick_list.schema.json)."""
    return outputs.pick_list_data(wf, order_nos)


def write_todo(wf):
    return outputs.todo(wf)


def change_log(wf):
    return outputs.change_log(wf)


def pick_lists(wf, order_nos=None):
    return outputs.pick_lists(wf, order_nos)
