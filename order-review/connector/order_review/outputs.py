"""Session outputs: receipts, to-do list, change log and pick lists.

Formats follow skills/review-orders/references/formats.md. No output carries
partner contact details; the partner is named by partner ID only.
"""
from .workingfile import APPLIED, _int

STORAGE_ORDER = ["Dry", "Refrigerated", "Frozen"]
MARKER_NOTE = {"auto": "From comment", "comment": "From comment", "prompt": "Facilitator",
               "call": "From a call"}


def _lb(wf, code):
    return _int(wf.food.get(code, {}).get("weight_per_case_lb"))


def _header(o):
    return (f"{o['order_no']} ({o['partner_id']}, {o['delivery_or_pickup'].lower()} "
            f"{o['requested_date']}, {o['time_partner_chose']})")


def _source_label(line):
    if line.get("marker", "partner") == "partner":
        return "Partner's order"
    return f"{MARKER_NOTE.get(line['marker'], 'Added')}: \"{line.get('source_text', '')}\""


def receipts(wf):
    """One markdown receipt per order the facilitator approved a change on."""
    wf.require_approved("Receipts")
    out = {}
    for no in wf.changed_orders():
        o = wf.orders[no]
        lines = wf.lines(no)
        rows, unchanged, unchanged_lb, total_lb, count = [], 0, 0, 0, 0
        for l in lines:
            lb = _lb(wf, l["item_code"]) * l["cases"]
            if l.get("removed"):
                rows.append(f"| {l['item_code']} | {l['description']} | 0 (was {l['cases']}) | 0 | "
                            f"Removed: \"{l.get('source_text', '')}\" |")
                continue
            count += 1
            total_lb += lb
            if l["marker"] == "partner" and "changed_by" not in l:
                unchanged += 1
                unchanged_lb += lb
                continue
            src = _source_label(l)
            if "changed_by" in l:
                src = f"Changed from {l['cases_before']} cases: \"{l.get('source_text', '')}\""
            rows.append(f"| {l['item_code']} | {l['description']} | {l['cases']} | {lb:,} | {src} |")
        rows.append(f"| | {unchanged} listed lines, unchanged | | {unchanged_lb:,} | Partner's order |")
        out[no] = "\n".join([
            f"**Receipt: {_header(o)}**", "",
            "| Item | Description | Cases | Line lb | Source |",
            "| --- | --- | --- | --- | --- |", *rows, "",
            f"Order total: {count} lines, {total_lb:,} lb. Approved by {wf.approval['confirmed_by']}.",
        ])
    return out


def todo(wf):
    """Everything not settled in the session. Names the order and who acts; no contacts."""
    items = []
    for rid, r in sorted(wf.requests.items(), key=lambda kv: (kv[1]["order_no"], kv[0])):
        if r["status"] not in ("open", "deferred", "routed"):
            continue
        o = wf.orders.get(r["order_no"], {})
        cat = r.get("category", "")
        if r["tier"] == 4 and cat.startswith("Delivery"):
            who, need = "Transportation", r.get("action") or "Delivery note"
        elif r["tier"] == 4:
            who, need = "Facilitator", r.get("action") or "Answer the partner's question"
        else:
            who = "Facilitator"
            need = "; ".join(x for x in (r.get("reason"), r.get("note")) if x) \
                or "Confirm with the partner"
        items.append(dict(order_no=r["order_no"], requested_date=o.get("requested_date", ""),
                          request_id=rid, request=r["comment"], category=cat, needed=need,
                          who_acts=who, suggestion="Call the partner agency" if who == "Facilitator"
                          else "Add to the delivery sheet"))
    for h in (wf.sync or {}).get("held", []):
        o = wf.orders.get(h["order_no"], {})
        items.append(dict(order_no=h["order_no"], requested_date=o.get("requested_date", ""),
                          request_id="", request="", category="Held at sync", needed=h["reason"],
                          who_acts="Facilitator", suggestion="Reload the order and redo its changes"))
    return items


def change_log(wf):
    rows = []
    for c in wf.changes:
        desc = wf.food.get(c["item_code"], {}).get("description", "")
        if c["action"] == "add":
            before, after = "", f"{c['item_code']} {desc} x{c['cases']}"
        elif c["action"] == "remove":
            before, after = f"{c['item_code']} {desc} x{c['cases_before']}", ""
        else:
            before = f"{c['item_code']} {desc} x{c['cases_before']}"
            after = f"{c['item_code']} {desc} x{c['cases']}"
        r = wf.requests.get(c["request_id"] or "", {})
        rows.append(dict(id=c["id"], change_id=c["id"], order_no=c["order_no"], action=c["action"],
                         line_before=before, line_after=after, status=c["status"],
                         marker=c["marker"], source=c["source"], source_text=c["source_text"],
                         rule=r.get("category", "Facilitator prompt" if c["source"] == "prompt"
                                    else "Call-in" if c["source"] == "call" else ""),
                         request_id=c["request_id"] or "", note=c.get("note", ""),
                         override_reason=c.get("override_reason", ""), at=c["created_at"]))
    return rows


def pick_lists(wf, order_nos=None):
    """One pick list per synced order, by pallet, heaviest case first (needs sync_check)."""
    sync = wf.require_synced("Pick lists")
    nos = [n for n in sync["synced"] if order_nos is None or n in set(order_nos)]
    nos.sort(key=lambda n: (wf.orders[n]["requested_date"], wf.orders[n]["time_partner_chose"], n))
    out = {}
    for no in nos:
        o = wf.orders[no]
        lines = [l for l in wf.lines(no) if not l.get("removed")]
        parts = [f"**Pick list: {_header(o)}**"]
        if o.get("comment_box"):
            parts.append(f"Comment: \"{o['comment_box']}\"")
        order_lb, comment_lb = 0, 0
        storages = STORAGE_ORDER + sorted({l["storage"] for l in lines} - set(STORAGE_ORDER))
        for s in storages:
            block = [l for l in lines if l["storage"] == s]
            if not block:
                continue
            block.sort(key=lambda l: (-_lb(wf, l["item_code"]), l["item_code"]))
            rows, pallet_lb = [], 0
            for l in block:
                per = _lb(wf, l["item_code"])
                lb = per * l["cases"]
                pallet_lb += lb
                note = ""
                if l["marker"] != "partner":
                    note = f"{MARKER_NOTE.get(l['marker'], 'Added')}: {l.get('source_text', '')}"
                    comment_lb += lb
                elif "changed_by" in l:
                    note = f"Changed from {l['cases_before']} cases"
                rows.append(f"| ☐ | {l['item_code']} | {l['description']} | {l['cases']} | {per} | "
                            f"{lb:,} | {note} |")
            order_lb += pallet_lb
            parts += ["", f"{s} pallet: {len(block)} lines, {pallet_lb:,} lb", "",
                      "| Done | Item | Description | Cases | lb per case | Line lb | Note |",
                      "| --- | --- | --- | --- | --- | --- | --- |", *rows]
        parts += ["", f"Order total: {order_lb:,} lb, of which {comment_lb:,} lb come from comments or calls."]
        out[no] = "\n".join(parts)
    return out
