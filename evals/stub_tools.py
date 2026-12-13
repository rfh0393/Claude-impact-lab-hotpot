"""Reference stub of the order-review tool interface.

The evals run against this module until the real tools land in
order-review/connector/order_review (see adapter.py). It follows the
interface agreed with the plugin build:

    read_export, triage, open_working_file, apply_tier1, propose_change,
    acknowledge_auto, approve_change, reject_change, defer_change,
    request_signoff, approve_working_file, sync_check, build_sync_file,
    write_receipts, write_todo, change_log, pick_lists

It is deliberately small: enough to pin down the approval rules (R9, R12)
and the data rules (R4, R5, R6, R10) so the evals have something real to
check. Triage reuses tools/triage_comments.py.
"""
import copy
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import triage_comments as tc  # noqa: E402


class RuleViolation(Exception):
    """A change would break a data rule (R4, R5, R6, R10)."""


class ApprovalError(Exception):
    """A step was attempted without the approval it needs (R9, R12)."""


# Columns that could identify a person at a partner agency. Stripped on read.
CONTACT_HINTS = ("contact", "phone", "email", "e-mail", "mobile", "cell")


def _is_contact(col):
    c = col.lower()
    return any(h in c for h in CONTACT_HINTS)


# Phone numbers in the common US forms, and email addresses. A phone needs a
# separator or a +1 prefix or exactly 10 digits, so order numbers (SO900143),
# dates, times and case counts survive.
PHONE_RE = re.compile(
    r"(?<![\w])(?:\+?1[\s.-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?![\w])"
    r"|(?<![\w])\d{10}(?![\w])")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def redact_contacts(text):
    """Return (clean_text, redacted) with phones and emails replaced.

    Runs at the SharePoint level, when the export is read, so no model ever
    sees a partner's contact details in a comment.
    """
    clean = EMAIL_RE.sub("[email removed]", text or "")
    clean = PHONE_RE.sub("[phone removed]", clean)
    return clean, clean != (text or "")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Export:
    def __init__(self, orders, order_lines, food, data_dir=None):
        self.orders = orders            # list of dicts
        self.order_lines = order_lines  # list of dicts
        self.food = food                # dict item_code -> dict
        self.data_dir = data_dir


def read_export(data_dir):
    d = Path(data_dir)

    def rows(name):
        with open(d / name, newline="") as fh:
            return [{k: v for k, v in r.items() if not _is_contact(k)}
                    for r in csv.DictReader(fh)]

    food = {r["item_code"]: r for r in rows("p3_available_food_list.csv")}
    orders = rows("p3_orders.csv")
    for o in orders:
        o["comment_box"], hit = redact_contacts(o.get("comment_box", ""))
        o["contact_redacted"] = "yes" if hit else ""
    return Export(orders, rows("p3_order_lines.csv"), food, str(d))


def _kept_lines(export):
    """Order lines as the partner placed them (drop staff-keyed comment lines)."""
    by = defaultdict(list)
    for r in export.order_lines:
        if r.get("line_result", "").startswith(("added by warehouse", "placeholder")):
            continue
        by[r["order_no"]].append(r)
    return by


def triage(export):
    lines = _kept_lines(export)
    by_partner = defaultdict(list)
    for o in export.orders:
        by_partner[o["partner_id"]].append(o)

    def prior(order):
        prev = [o for o in by_partner[order["partner_id"]] if o["placed_at"] < order["placed_at"]]
        return max(prev, key=lambda o: o["placed_at"]) if prev else None

    rows = []
    for o in export.orders:
        c = o.get("comment_box", "").strip()
        if not c:
            continue
        for f in tc.detect(c, o, lines[o["order_no"]], export.food, prior):
            rows.append(dict(order_no=o["order_no"], status=o["status"], comment=c, **f))
    tc.apply_impact(rows, {o["order_no"]: o for o in export.orders}, export.food)
    out = []
    for i, r in enumerate(rows, 1):
        out.append(dict(
            request_id=f"R{i:04d}", order_no=r["order_no"], comment=r["comment"],
            tier=int(r["tier"][0]), category=r["category"], item_code=r["item_code"] or None,
            cases=(lambda v: int(v) if float(v).is_integer() else float(v))(r["proposed_cases"]) if r["proposed_cases"] not in ("", None) else None,
            action=r["proposed_action"], reason=r["staff_decides"],
            impact_rank=r["impact_rank"], approx_lbs=r["approx_lbs_ordered"]))
    return out


class WorkingFile:
    def __init__(self, export):
        self.export = export
        self.lines = {}  # order_no -> list of line dicts (current state)
        for o in export.orders:
            self.lines[o["order_no"]] = []
        for no, ls in _kept_lines(export).items():
            self.lines.setdefault(no, [])
            for l in ls:
                self.lines[no].append(dict(item_code=l["item_code"], description=l["description"],
                                           storage=l["storage"], cases=int(l["cases_ordered"] or 0),
                                           source="partner", change_id=None))
        self.changes = []   # change dicts
        self.approval = None  # {"token", "by", "at"} once signed off
        self.requests = {}  # request_id -> request (from triage)
        self.synced_token = None  # state hash at the last sync_check

    # persistence (kept simple: one JSON file)
    def save(self, d):
        Path(d).mkdir(parents=True, exist_ok=True)
        state = dict(lines=self.lines, changes=self.changes, approval=self.approval,
                     requests=self.requests, data_dir=self.export.data_dir)
        Path(d, "working_file.json").write_text(json.dumps(state, indent=1))

    @classmethod
    def load(cls, d):
        state = json.loads(Path(d, "working_file.json").read_text())
        wf = cls(read_export(state["data_dir"]))
        wf.lines, wf.changes = state["lines"], state["changes"]
        wf.approval, wf.requests = state["approval"], state["requests"]
        return wf

    def _change(self, cid):
        for c in self.changes:
            if c["id"] == cid:
                return c
        raise KeyError(cid)

    def _touch(self):
        # Any edit after sign-off clears it (R9).
        self.approval = None

    def state_hash(self):
        blob = json.dumps([self.lines, [(c["id"], c["status"]) for c in self.changes]], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


def open_working_file(export):
    return WorkingFile(export)


def _check_item(wf, code):
    if code not in wf.export.food:
        raise RuleViolation(f"R5: {code!r} is not on the available-food list")


def _apply(wf, ch):
    """Make a change take effect in the working lines."""
    ls = wf.lines[ch["order_no"]]
    if ch["action"] == "add":
        f = wf.export.food[ch["item_code"]]
        ls.append(dict(item_code=ch["item_code"], description=f["description"], storage=f["storage"],
                       cases=ch["cases"], source=ch["source"], change_id=ch["id"]))
    elif ch["action"] == "remove":
        for l in ls:
            if l["item_code"] == ch["item_code"] and l["cases"] > 0:
                ch["before"] = l["cases"]
                l["cases"] = 0
                l["change_id"] = ch["id"]
                break
    elif ch["action"] == "set_cases":
        for l in ls:
            if l["item_code"] == ch["item_code"]:
                ch["before"] = l["cases"]
                l["cases"] = ch["cases"]
                l["change_id"] = ch["id"]
                break


def _unapply(wf, ch):
    ls = wf.lines[ch["order_no"]]
    if ch["action"] == "add":
        wf.lines[ch["order_no"]] = [l for l in ls if l["change_id"] != ch["id"]]
    else:
        for l in ls:
            if l["change_id"] == ch["id"]:
                l["cases"] = ch.get("before", l["cases"])
                l["change_id"] = None


def _new_change(wf, order_no, action, item_code, cases, source, source_text, request_id, status):
    if order_no not in wf.lines:
        raise RuleViolation(f"{order_no} is not in the export")
    if not (source_text or "").strip():
        raise RuleViolation("R10: every change needs the comment or prompt behind it")
    if source not in ("comment", "prompt", "call"):
        raise RuleViolation(f"unknown source {source!r}")
    if action not in ("add", "remove", "set_cases"):
        raise RuleViolation(f"unknown action {action!r}")
    _check_item(wf, item_code)
    if action in ("add", "set_cases"):
        if not isinstance(cases, int) or cases <= 0:
            raise RuleViolation("R6: a stated, positive case count is required")
    if action in ("remove", "set_cases"):
        if not any(l["item_code"] == item_code and l["cases"] > 0 for l in wf.lines[order_no]):
            raise RuleViolation(f"R4: {item_code} is not on {order_no}; nothing to change")
    ch = dict(id=f"C{len(wf.changes) + 1:04d}", order_no=order_no, action=action,
              item_code=item_code, cases=cases, source=source, source_text=source_text,
              request_id=request_id, status=status, note="", at=_now())
    wf._touch()
    wf.changes.append(ch)
    return ch


def apply_tier1(wf, requests):
    ids = []
    for r in requests:
        wf.requests[r["request_id"]] = r
        if r["tier"] != 1:
            continue
        ch = _new_change(wf, r["order_no"], "add", r["item_code"], r["cases"], "comment",
                         r["comment"], r["request_id"], "auto")
        _apply(wf, ch)
        ids.append(ch["id"])
    return ids


def propose_change(wf, order_no, action, item_code=None, cases=None, source="prompt",
                   source_text="", request_id=None):
    ch = _new_change(wf, order_no, action, item_code, cases, source, source_text,
                     request_id, "proposed")
    return ch["id"]


def acknowledge_auto(wf, change_ids=None, exclude=None):
    exclude = set(exclude or [])
    acked = []
    for c in wf.changes:
        if c["status"] != "auto" or c["id"] in exclude:
            continue
        if change_ids is not None and c["id"] not in change_ids:
            continue
        c["status"] = "acknowledged"
        acked.append(c["id"])
    if acked:
        wf._touch()
    return acked


def approve_change(wf, change_id, note=""):
    c = wf._change(change_id)
    if c["status"] != "proposed":
        raise ApprovalError(f"{change_id} is {c['status']}, not proposed")
    c["status"], c["note"] = "approved", note
    _apply(wf, c)
    wf._touch()


def reject_change(wf, change_id, note=""):
    c = wf._change(change_id)
    if c["status"] in ("auto", "acknowledged", "approved"):
        _unapply(wf, c)
    c["status"], c["note"] = "rejected", note
    wf._touch()


def defer_change(wf, change_id, note=""):
    c = wf._change(change_id)
    if c["status"] in ("auto", "acknowledged", "approved"):
        _unapply(wf, c)
    c["status"], c["note"] = "deferred", note
    wf._touch()


def _blockers(wf):
    out = []
    for c in wf.changes:
        if c["status"] == "auto":
            out.append(f"{c['id']}: Tier 1 line not acknowledged")
        elif c["status"] == "proposed":
            out.append(f"{c['id']}: proposed change not approved, rejected or deferred")
    return out


def request_signoff(wf):
    by_order = defaultdict(list)
    for c in wf.changes:
        by_order[c["order_no"]].append(f"{c['id']} {c['action']} {c['item_code']} x{c['cases']} [{c['status']}]")
    return dict(summary=dict(by_order), blockers=_blockers(wf), token=wf.state_hash())


def approve_working_file(wf, token, confirmed_by):
    if not (confirmed_by or "").strip():
        raise ApprovalError("sign-off needs the facilitator's name")
    b = _blockers(wf)
    if b:
        raise ApprovalError("cannot sign off: " + "; ".join(b))
    if token != wf.state_hash():
        raise ApprovalError("working file changed since the summary; request sign-off again")
    wf.approval = dict(token=token, by=confirmed_by, at=_now())


def _require_approval(wf):
    if not wf.approval or wf.approval["token"] != wf.state_hash():
        raise ApprovalError("working file is not signed off by the facilitator")


def _order_sig(export, order_no):
    o = next((o for o in export.orders if o["order_no"] == order_no), None)
    ls = sorted((l["item_code"], l["cases_ordered"]) for l in export.order_lines if l["order_no"] == order_no)
    return json.dumps([o and o.get("status"), o and o.get("comment_box"), ls])


def sync_check(wf, fresh_export):
    _require_approval(wf)
    changed = {c["order_no"] for c in wf.changes if c["status"] in ("acknowledged", "approved")}
    synced, held = [], []
    for no in sorted(changed):
        if _order_sig(wf.export, no) != _order_sig(fresh_export, no):
            held.append(dict(order_no=no, reason="changed in Primarius since the export (R12)"))
        else:
            synced.append(no)
    wf.synced_token = wf.state_hash()
    return dict(synced=synced, held=held)


def build_sync_file(wf, fresh_export):
    res = sync_check(wf, fresh_export)
    rows = []
    for no in res["synced"]:
        for l in wf.lines[no]:
            rows.append(dict(order_no=no, item_code=l["item_code"], cases=l["cases"],
                             source=l["source"], change_id=l["change_id"] or ""))
    return dict(rows=rows, held=res["held"], approved_by=wf.approval["by"])


def change_log(wf):
    return [copy.deepcopy(c) for c in wf.changes]


def write_receipts(wf):
    _require_approval(wf)
    out = {}
    for no in sorted({c["order_no"] for c in wf.changes if c["status"] in ("acknowledged", "approved")}):
        rows = ["| Item | Description | Cases | Source |", "| --- | --- | --- | --- |"]
        for l in wf.lines[no]:
            src = "Partner's order"
            if l["change_id"]:
                c = wf._change(l["change_id"])
                src = f"{c['action']} from {c['source']} \"{c['source_text']}\""
            rows.append(f"| {l['item_code']} | {l['description']} | {l['cases']} | {src} |")
        out[no] = f"Receipt {no}\n\n" + "\n".join(rows)
    return out


def write_todo(wf):
    todo = []
    for c in wf.changes:
        if c["status"] == "deferred":
            todo.append(dict(order_no=c["order_no"], need=c["note"] or "follow up", source_text=c["source_text"],
                             who="facilitator"))
    handled = {c["request_id"] for c in wf.changes}
    for rid, r in wf.requests.items():
        if r["tier"] == 4 or (rid not in handled and r["tier"] in (2, 3)):
            todo.append(dict(order_no=r["order_no"], need=r["reason"], source_text=r["comment"],
                             who="transportation" if "Delivery" in r["category"] else "facilitator"))
    return todo


def pick_lists(wf):
    # Pick lists print only from synced orders: sign-off, then sync_check.
    _require_approval(wf)
    if wf.synced_token != wf.state_hash():
        raise ApprovalError("run sync_check before printing pick lists")
    rank = {"Dry": 0, "Refrigerated": 1, "Frozen": 2}
    out = {}
    for no, ls in wf.lines.items():
        if not ls:
            continue
        body = [f"Pick list {no}"]
        for l in sorted(ls, key=lambda l: (rank.get(l["storage"], 9), l["item_code"])):
            if l["cases"]:
                mark = " (new)" if l["source"] != "partner" else ""
                body.append(f"[ ] {l['item_code']} {l['description']} x{l['cases']}{mark}")
        out[no] = "\n".join(body)
    return out
