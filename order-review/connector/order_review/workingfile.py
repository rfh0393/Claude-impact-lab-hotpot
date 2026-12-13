"""The SharePoint working file: Claude's editable copy of the orders.

This is where the approval rules are enforced in code, not left to the prompt:

- Nothing reaches an order without the facilitator (R9). Tier 1 lines are
  applied as "auto" and stay unacknowledged until the facilitator acknowledges
  them in one batch; every other change is "proposed" until approved.
- The partner's original lines are never dropped: a remove or set_cases is a
  proposal, and only an approved one changes the line.
- Every change carries its source text (R10) and is checked against the
  available-food list (R5), a stated quantity (R6), the line it targets (R4)
  and stock (R8).
- Sign-off is two steps: request_signoff() shows the summary and returns a
  token for the exact state shown; approve_working_file() takes that token.
  Any edit afterwards changes the state, which clears the approval.
- Sync (R12) runs only on an approved file and holds back orders that changed
  in Primarius since the export.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .units import SPLIT, fmt_cases, parse_cases, valid_cases
from .errors import ApprovalError, OrderReviewError, RuleViolation
from .export import OPEN_STATUSES
from .redact import redact_text

ACTIONS = {"add", "remove", "set_cases"}
SOURCES = {"comment", "prompt", "call"}
APPLIED = {"auto", "acknowledged", "approved"}
OPEN_CHANGE = {"auto", "proposed"}
REQUEST_RESOLUTIONS = {"rejected", "deferred", "closed", "routed"}
ORDER_FIELDS = ("order_no", "partner_id", "placed_at", "requested_date", "delivery_or_pickup",
                "time_partner_chose", "status", "comment_box", "approx_lbs_ordered",
                "contact_redacted")
STATE_FILE = "working_file.json"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


class WorkingFile:
    def __init__(self, orders, base_lines, food, fingerprints, requests=None, changes=None,
                 approval=None, log=None, sync=None, source="", delivery=None):
        self.orders = orders              # order_no -> order dict (no contact fields)
        self.base_lines = base_lines      # order_no -> [line], the partner's lines at export
        self.food = food                  # item_code -> available-food row
        self.fingerprints = fingerprints  # order_no -> export fingerprint (R12)
        self.requests = requests or {}    # request_id -> triage request + status
        self.changes = changes or []      # every change, in order
        self.approval = approval          # {token, confirmed_by, at} or None
        self.log = log or []              # event log, append only
        self.sync = sync                  # last sync_check result
        self.delivery = delivery or {}    # order_no -> driver, window, pallets (delivery sheet)
        self.source = source

    # ---- construction and persistence ------------------------------------
    @classmethod
    def from_export(cls, export):
        orders = {o["order_no"]: {k: o.get(k, "") for k in ORDER_FIELDS} for o in export.orders}
        base = {}
        for no in orders:
            base[no] = [dict(line_id=f"{no}-L{i}", item_code=l["item_code"],
                             description=l.get("description", ""), storage=l.get("storage", ""),
                             cases=_int(l.get("cases_ordered")), marker="partner")
                        for i, l in enumerate(export.lines_by_order.get(no, []), 1)]
        fps = {no: export.fingerprint(no) for no in orders}
        return cls(orders, base, dict(export.food), fps, source=export.source,
                   delivery=dict(getattr(export, "delivery", {}) or {}))

    def to_dict(self):
        return dict(source=self.source, orders=self.orders, base_lines=self.base_lines,
                    food=self.food, fingerprints=self.fingerprints, requests=self.requests,
                    changes=self.changes, approval=self.approval, log=self.log, sync=self.sync,
                    delivery=self.delivery)

    @classmethod
    def from_dict(cls, d):
        return cls(d["orders"], d["base_lines"], d["food"], d["fingerprints"], d.get("requests"),
                   d.get("changes"), d.get("approval"), d.get("log"), d.get("sync"),
                   d.get("source", ""), d.get("delivery"))

    def save(self, directory):
        p = Path(directory)
        p.mkdir(parents=True, exist_ok=True)
        tmp = p / (STATE_FILE + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(p / STATE_FILE)
        return p / STATE_FILE

    @classmethod
    def load(cls, directory):
        f = Path(directory) / STATE_FILE
        if not f.exists():
            raise OrderReviewError("No working file yet: read the export first.")
        return cls.from_dict(json.loads(f.read_text(encoding="utf-8")))

    # ---- state and approval ----------------------------------------------
    def state_token(self):
        """Hash of everything the facilitator signs off on. Any edit changes it."""
        payload = {
            "changes": [{k: c[k] for k in ("id", "order_no", "action", "item_code", "cases",
                                           "source", "source_text", "status", "override_reason")}
                        for c in self.changes],
            "requests": {k: r["status"] for k, r in sorted(self.requests.items())},
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]

    @property
    def approved(self):
        return bool(self.approval) and self.approval.get("token") == self.state_token()

    def require_approved(self, step):
        if not self.approved:
            raise ApprovalError(f"{step} needs the facilitator to approve the working file first "
                                "(request_signoff, then approve_working_file).")

    def _event(self, event, **kw):
        self.log.append(dict(at=_now(), event=event, **kw))

    def _mutated(self):
        if self.approval:
            self.approval = None
            self.sync = None
            self._event("approval cleared", reason="working file changed after approval")

    # ---- lookups ---------------------------------------------------------
    def order(self, order_no):
        if order_no not in self.orders:
            raise RuleViolation(f"{order_no} is not in the export.")
        return self.orders[order_no]

    def change(self, change_id):
        for c in self.changes:
            if c["id"] == change_id:
                return c
        raise OrderReviewError(f"No change {change_id}.")

    def lines(self, order_no, include_pending=False):
        """Effective lines: the partner's lines with applied changes on top.

        With include_pending, proposed changes are shown too (marked), for review.
        """
        self.order(order_no)
        lines = [dict(l) for l in self.base_lines.get(order_no, [])]
        states = APPLIED | ({"proposed"} if include_pending else set())
        for c in self.changes:
            if c["order_no"] != order_no or c["status"] not in states:
                continue
            pending = c["status"] == "proposed"
            if c["action"] == "add":
                f = self.food.get(c["item_code"], {})
                lines.append(dict(line_id=f"{c['id']}", item_code=c["item_code"],
                                  description=f.get("description", ""),
                                  storage=f.get("storage", ""), cases=c["cases"],
                                  marker=c["marker"], change_id=c["id"],
                                  source_text=c["source_text"], pending=pending))
                continue
            target = next((l for l in lines if l["item_code"] == c["item_code"]
                           and not l.get("removed")), None)
            if target is None:
                continue
            if c["action"] == "remove":
                target.update(removed=True, removed_by=c["id"], pending=pending,
                              source_text=c["source_text"])
            else:
                target.update(cases_before=target["cases"], cases=c["cases"],
                              changed_by=c["id"], pending=pending, source_text=c["source_text"])
        return lines

    def stock_left(self, item_code, ignore=None):
        """Cases left of an item after every live change in this working file."""
        left = _int(self.food.get(item_code, {}).get("cases_available"))
        for c in self.changes:
            if c["id"] == ignore or c["item_code"] != item_code:
                continue
            if c["status"] not in APPLIED | {"proposed"}:
                continue
            if c["action"] == "add":
                left -= c["cases"]
            elif c["action"] == "set_cases":
                left -= c["cases"] - (c.get("cases_before") or 0)
        return left

    # ---- rule checks -----------------------------------------------------
    def _check(self, order_no, action, item_code, cases, source, source_text, override_reason,
               enforce_gates=True):
        """Raise RuleViolation if the change breaks R4 to R8 or R10. Returns (gate notes, before).

        Stock is a hard gate. The agency limit and partner cost are soft: a proposal may
        carry them (so the facilitator can see and decide), but an applied change needs
        the facilitator's override_reason.
        """
        o = self.order(order_no)
        if action not in ACTIONS:
            raise RuleViolation(f"Unknown action {action!r}; use add, remove or set_cases.")
        if source not in SOURCES:
            raise RuleViolation(f"Unknown source {source!r}; use comment, prompt or call.")
        if not (source_text or "").strip():
            raise RuleViolation("R10: every change needs the comment or prompt behind it.")
        if o["status"] not in OPEN_STATUSES:
            raise RuleViolation(f"{order_no} is {o['status']}: too late to change it.")
        if item_code not in self.food:
            raise RuleViolation(f"R5: {item_code!r} is not on the available-food list.")
        current = [l for l in self.lines(order_no) if l["item_code"] == item_code
                   and not l.get("removed")]
        if action in ("remove", "set_cases") and not current:
            raise RuleViolation(f"R4: {order_no} has no {item_code} line to {action.replace('_', ' ')}.")
        if action == "remove":
            return None, current[0]["cases"]
        if not valid_cases(item_code, cases):
            if item_code in SPLIT and isinstance(cases, (int, float)) and not isinstance(cases, bool) \
                    and cases > 0:
                raise RuleViolation(f"R7: {item_code} is picked in whole {SPLIT[item_code][2]} "
                                    f"({SPLIT[item_code][0]} a case); {cases} cases is not.")
            raise RuleViolation("R6: a stated whole number of cases is required; "
                                "never guess a quantity the partner did not give.")
        cases = parse_cases(cases)
        before = current[0]["cases"] if action == "set_cases" else 0
        item = self.food[item_code]
        extra = cases - before
        left = self.stock_left(item_code)
        if extra > left:
            raise RuleViolation(f"R8: only {max(left, 0)} cases of {item_code} left; asked {extra} more.")
        issues = []
        lim = item.get("limit_per_agency_cases")
        if lim and cases > _int(lim):
            issues.append(f"over agency limit of {lim}")
        if item.get("no_cost_to_partner") != "yes":
            issues.append(f"partner cost ${item.get('price_per_case')}/case")
        if issues and enforce_gates and not (override_reason or "").strip():
            raise RuleViolation("R8: " + "; ".join(issues) +
                                ". Confirm with the partner and pass override_reason to proceed.")
        return issues, before

    def _new_change(self, order_no, action, item_code, cases, source, source_text, status,
                    marker, request_id=None, override_reason=""):
        # A call note or prompt can carry a phone number or email; void it like the export.
        source_text = redact_text(source_text or "")[0]
        override_reason = redact_text(override_reason or "")[0]
        issues, before = self._check(order_no, action, item_code, cases, source, source_text,
                                     override_reason, enforce_gates=status in APPLIED)
        if request_id is not None and request_id not in self.requests:
            raise OrderReviewError(f"No request {request_id}.")
        c = dict(id=f"C{len(self.changes) + 1:04d}", order_no=order_no, action=action,
                 item_code=item_code, cases=0 if action == "remove" else cases,
                 cases_before=before, source=source, marker=marker,
                 source_text=source_text.strip(), request_id=request_id, status=status,
                 note="", override_reason=(override_reason or "").strip(),
                 gate_notes=issues or [], created_at=_now())
        self.changes.append(c)
        if request_id:
            r = self.requests[request_id]
            r.setdefault("change_ids", []).append(c["id"])
            if r["status"] in ("open", "deferred"):
                r["status"] = "applied" if status == "auto" else "proposed"
        self._mutated()
        self._event(f"change {status}", change_id=c["id"], order_no=order_no, action=action,
                    item_code=item_code, cases=c["cases"], source=source,
                    source_text=c["source_text"])
        return c

    # ---- requests (from triage) -------------------------------------------
    def load_requests(self, requests):
        for r in requests:
            r = dict(r)
            r.setdefault("status", "open")
            r.setdefault("change_ids", [])
            r.setdefault("note", "")
            self.requests[r["request_id"]] = r
        self._mutated()

    def close_request(self, request_id, resolution, note=""):
        if resolution not in REQUEST_RESOLUTIONS:
            raise OrderReviewError(f"resolution must be one of {sorted(REQUEST_RESOLUTIONS)}.")
        r = self.requests.get(request_id)
        if r is None:
            raise OrderReviewError(f"No request {request_id}.")
        live = [self.change(cid) for cid in r.get("change_ids", [])]
        if any(c["status"] in APPLIED | {"proposed"} for c in live) and resolution != "deferred":
            raise OrderReviewError(f"{request_id} has live changes; approve or reject those instead.")
        r["status"] = resolution
        r["note"] = note
        self._mutated()
        self._event(f"request {resolution}", request_id=request_id, order_no=r["order_no"], note=note)
        return r

    def _sync_request(self, request_id):
        r = self.requests.get(request_id)
        if not r:
            return
        st = [self.change(cid)["status"] for cid in r.get("change_ids", [])]
        if not st:
            return
        if any(s in ("auto", "proposed") for s in st):
            r["status"] = "applied" if "auto" in st and "proposed" not in st else "proposed"
        elif all(s == "rejected" for s in st):
            r["status"] = "rejected"
        elif any(s == "deferred" for s in st) and not any(s in APPLIED for s in st):
            r["status"] = "deferred"
        else:
            r["status"] = "approved"

    # ---- the tools -------------------------------------------------------
    def apply_tier1(self):
        """Apply every open Tier 1 request as an "auto" line. Returns change ids."""
        ids = []
        for rid, r in sorted(self.requests.items()):
            if r["tier"] != 1 or r["status"] != "open" or not r.get("cases"):
                continue
            o = self.orders.get(r["order_no"])
            if o is None or o["status"] not in OPEN_STATUSES:
                r["status"] = "deferred"
                r["note"] = f"order is {o['status'] if o else 'missing'}: too late to add the line"
                continue
            try:
                c = self._new_change(r["order_no"], "add", r["item_code"], r["cases"], "comment",
                                     r["comment"], "auto", "auto", request_id=rid)
            except RuleViolation as e:
                r["status"] = "open"
                r["tier"] = 2
                r["reason"] = f"Not applied automatically: {e}"
                continue
            ids.append(c["id"])
        self._mutated()
        return ids

    def propose_change(self, order_no, action, item_code, cases=None, source="prompt",
                       source_text="", request_id=None, override_reason=""):
        return self._new_change(order_no, action, item_code, cases, source, source_text,
                                "proposed", source, request_id, override_reason)

    def acknowledge_auto(self, change_ids=None, exclude=None):
        exclude = set(exclude or [])
        wanted = set(change_ids) if change_ids is not None else None
        done = []
        for c in self.changes:
            if c["status"] != "auto" or c["id"] in exclude:
                continue
            if wanted is not None and c["id"] not in wanted:
                continue
            c["status"] = "acknowledged"
            done.append(c["id"])
            self._sync_request(c["request_id"])
        if wanted:
            bad = wanted - set(done)
            if bad:
                raise OrderReviewError(f"Not auto lines (or already handled): {sorted(bad)}")
        if done:
            self._mutated()
            self._event("auto lines acknowledged", change_ids=done)
        return done

    def _decide(self, change_id, status, note, allowed, override_reason=""):
        c = self.change(change_id)
        if c["status"] not in allowed:
            raise OrderReviewError(f"{change_id} is {c['status']}; cannot mark it {status}.")
        if status == "approved":
            if (override_reason or "").strip():
                c["override_reason"] = override_reason.strip()
            # Recheck the gates against the file as it is now (stock may have moved).
            prev, c["status"] = c["status"], "rejected"
            try:
                self._check(c["order_no"], c["action"], c["item_code"],
                            None if c["action"] == "remove" else c["cases"], c["source"],
                            c["source_text"], c["override_reason"])
            finally:
                c["status"] = prev
        c["status"] = status
        c["note"] = note or c.get("note", "")
        self._sync_request(c["request_id"])
        self._mutated()
        self._event(f"change {status}", change_id=change_id, order_no=c["order_no"], note=note)
        return c

    def approve_change(self, change_id, note="", override_reason=""):
        return self._decide(change_id, "approved", note, {"proposed", "deferred"}, override_reason)

    def reject_change(self, change_id, note=""):
        return self._decide(change_id, "rejected", note, {"proposed", "deferred", "auto"})

    def defer_change(self, change_id, note=""):
        return self._decide(change_id, "deferred", note, {"proposed"})

    # ---- sign-off --------------------------------------------------------
    def blockers(self):
        out = []
        auto = [c["id"] for c in self.changes if c["status"] == "auto"]
        prop = [c["id"] for c in self.changes if c["status"] == "proposed"]
        if auto:
            out.append(f"{len(auto)} auto lines not acknowledged yet")
        if prop:
            out.append(f"{len(prop)} proposed changes not approved, rejected or deferred")
        return out

    def request_signoff(self):
        by_order = {}
        for c in self.changes:
            if c["status"] in APPLIED:
                by_order.setdefault(c["order_no"], []).append(
                    dict(change_id=c["id"], action=c["action"], item_code=c["item_code"],
                         cases=c["cases"], marker=c["marker"], source_text=c["source_text"]))
        open_reqs = [rid for rid, r in sorted(self.requests.items()) if r["status"] == "open"]
        text = []
        for no in sorted({c["order_no"] for c in self.changes}):
            o = self.orders[no]
            text.append(f"{no} ({o['partner_id']}, {o['requested_date']})")
            for c in self.changes:
                if c["order_no"] == no:
                    qty = "" if c["action"] == "remove" else f" x{fmt_cases(c['cases'])}"
                    text.append(f"  {c['id']} [{c['status']}] {c['action']} {c['item_code']}{qty} "
                                f"({c['marker']}): \"{c['source_text']}\"")
        if open_reqs:
            text.append(f"{len(open_reqs)} open requests will move to the to-do list.")
        token = self.state_token()
        self._event("signoff requested", token=token)
        return dict(token=token, ready=not self.blockers(), blockers=self.blockers(),
                    summary="\n".join(text) or "No changes.",
                    orders_changed=len(by_order), changes_by_order=by_order,
                    open_requests_to_defer=open_reqs)

    def approve_working_file(self, token, confirmed_by):
        if not (confirmed_by or "").strip():
            raise ApprovalError("Name the facilitator approving the file (confirmed_by).")
        b = self.blockers()
        if b:
            raise ApprovalError("Cannot approve yet: " + "; ".join(b) + ".")
        if token != self.state_token():
            raise ApprovalError("The working file changed since the sign-off summary; "
                                "run request_signoff again and show the new summary.")
        for r in self.requests.values():
            if r["status"] == "open":
                r["status"] = "deferred"
                r["note"] = r.get("note") or "not settled in the session; on the to-do list"
        self.approval = dict(token=self.state_token(), confirmed_by=confirmed_by.strip(), at=_now())
        self.sync = None
        self._event("working file approved", confirmed_by=confirmed_by.strip(),
                    token=self.approval["token"])
        return dict(self.approval)

    # ---- sync (R12) --------------------------------------------------------
    def changed_orders(self):
        return sorted({c["order_no"] for c in self.changes if c["status"] in APPLIED})

    def sync_check(self, fresh):
        self.require_approved("Sync")
        synced, held = [], []
        for no in self.changed_orders():
            o = fresh.order(no)
            reason = None
            if o is None:
                reason = "order is no longer in Primarius"
            elif fresh.fingerprint(no) != self.fingerprints.get(no):
                reason = "order changed in Primarius since the export; not overwritten"
            elif o.get("status") not in OPEN_STATUSES:
                reason = f"order is {o.get('status')} in Primarius: too late to change"
            else:
                for c in self.changes:
                    if c["order_no"] == no and c["status"] in APPLIED and c["action"] == "add":
                        fresh_left = _int(fresh.food.get(c["item_code"], {}).get("cases_available"))
                        if c["cases"] > fresh_left:
                            reason = (f"only {fresh_left} cases of {c['item_code']} left at sync, "
                                      f"line asks {c['cases']} (check 7 rerun)")
                            break
            if reason:
                held.append(dict(order_no=no, reason=reason))
            else:
                synced.append(no)
        self.sync = dict(at=_now(), token=self.approval["token"], synced=synced, held=held)
        self._event("sync check", synced=len(synced), held=len(held))
        return dict(synced=synced, held=held)

    def require_synced(self, step):
        self.require_approved(step)
        if not self.sync or self.sync.get("token") != self.approval["token"]:
            raise ApprovalError(f"{step} needs sync_check against a fresh export first (R12).")
        return self.sync

    def build_sync_file(self, fresh):
        """The Primarius import: every line of each synced order, changes marked.

        Held orders are left out. Claude never writes Primarius; staff load this file.
        """
        result = self.sync_check(fresh)
        rows = []
        for no in result["synced"]:
            for l in self.lines(no):
                if l.get("removed"):
                    change, cases, cid = "remove", 0, l["removed_by"]
                elif "changed_by" in l:
                    change, cases, cid = "set_cases", l["cases"], l["changed_by"]
                elif l["marker"] != "partner":
                    change, cases, cid = "add", l["cases"], l["change_id"]
                else:
                    change, cases, cid = "", l["cases"], ""
                rows.append(dict(order_no=no, item_code=l["item_code"],
                                 description=l["description"], cases=cases,
                                 cases_before=l.get("cases_before", l["cases"]
                                                    if change in ("", "remove") else 0),
                                 change=change, marker=l["marker"],
                                 source_text=l.get("source_text", ""), change_id=cid))
        self._event("sync file built", rows=len(rows))
        return dict(rows=rows, synced=result["synced"], held=result["held"],
                    approved_by=self.approval["confirmed_by"])
