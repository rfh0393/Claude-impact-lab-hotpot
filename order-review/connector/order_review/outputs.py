"""Session outputs: receipts, to-do list, change log and pick lists.

Formats follow skills/review-orders/references/formats.md. No output carries
partner contact details; the partner is named by partner ID only.
"""
from pathlib import Path

from .units import SPLIT, fmt_cases, line_lb, parse_cases, units
from .workingfile import APPLIED, _int

STORAGE_ORDER = ["Dry", "Refrigerated", "Frozen"]
MARKER_NOTE = {"auto": "From comment", "comment": "From comment", "prompt": "Facilitator",
               "call": "From a call"}


def _lb(wf, code):
    return _int(wf.food.get(code, {}).get("weight_per_case_lb"))


def _units(code, cases):
    """Single units for items pickers split (milk: gallons, R7); null for whole-case items."""
    return dict(units=units(code, cases), unit=SPLIT[code][2] if code in SPLIT else "")


def _qty_text(r, key="cases"):
    """Cases as the markdown shows them: '1.5 (6 gallons)' for a split item."""
    c = r[key]
    if r.get("unit") and c:
        return f"{fmt_cases(c)} ({units(r['item_code'], c)} {r['unit']})"
    return fmt_cases(c)


SCHEMA_VERSION = "1"


def _sync_state(wf, no):
    """synced, held (with reason) or not_checked, for the current approval."""
    sync = wf.sync if wf.sync and wf.approval and wf.sync.get("token") == wf.approval["token"] else None
    if not sync:
        return "not_checked", ""
    if no in sync["synced"]:
        return "synced", ""
    held = next((h["reason"] for h in sync["held"] if h["order_no"] == no), "")
    return ("held", held) if held else ("not_checked", "")


def _whole_pallet(wf, code):
    """A case that is a whole pallet (packing "1 PALLET"): picked by forklift."""
    return LAYER_OF.get(code) == "forklift" or "PALLET" in wf.food.get(code, {}).get("packing", "").upper()


def _order_header(wf, o):
    return dict(order_no=o["order_no"], partner_id=o["partner_id"],
                delivery_or_pickup=o["delivery_or_pickup"].lower(),
                requested_date=o["requested_date"], time=o["time_partner_chose"])


def _approval(wf):
    return dict(status="approved", approved_by=wf.approval["confirmed_by"],
                approved_at=wf.approval.get("at", ""))


def receipt_data(wf):
    """Structured receipts, one per order with an approved change (see ui-contract/).

    This is the data the printed receipt is filled from; receipts() renders the
    same data as markdown.
    """
    wf.require_approved("Receipts")
    out = {}
    for no in wf.changed_orders():
        o = wf.orders[no]
        rows, unchanged, unchanged_lb, total_lb, count = [], 0, 0, 0, 0
        for l in wf.lines(no):
            lb = line_lb(_lb(wf, l["item_code"]), l["cases"])
            base = dict(item_code=l["item_code"], description=l["description"])
            if l.get("removed"):
                rows.append(dict(base, change="removed", cases=0, cases_before=l["cases"], line_lb=0,
                                 units=None, unit=_units(l["item_code"], 0)["unit"],
                                 marker=wf.change(l["removed_by"])["marker"],
                                 source_label="Removed", source_text=l.get("source_text", ""),
                                 change_id=l["removed_by"]))
                continue
            count += 1
            total_lb += lb
            if l["marker"] == "partner" and "changed_by" not in l:
                unchanged += 1
                unchanged_lb += lb
                continue
            if "changed_by" in l:
                rows.append(dict(base, change="changed", cases=l["cases"],
                                 cases_before=l["cases_before"], line_lb=lb,
                                 **_units(l["item_code"], l["cases"]),
                                 marker=wf.change(l["changed_by"])["marker"],
                                 source_label=f"Changed from {fmt_cases(l['cases_before'])} cases",
                                 source_text=l.get("source_text", ""), change_id=l["changed_by"]))
            else:
                rows.append(dict(base, change="added", cases=l["cases"], cases_before=None,
                                 line_lb=lb, marker=l["marker"], **_units(l["item_code"], l["cases"]),
                                 source_label=MARKER_NOTE.get(l["marker"], "Added"),
                                 source_text=l.get("source_text", ""), change_id=l["change_id"]))
        sync_status, held_reason = _sync_state(wf, no)
        out[no] = dict(schema_version=SCHEMA_VERSION, kind="receipt", **_order_header(wf, o),
                       approval=_approval(wf), sync_status=sync_status, held_reason=held_reason,
                       changed_lines=rows,
                       unchanged=dict(lines=unchanged, lb=unchanged_lb),
                       totals=dict(lines=count, lb=total_lb))
    return out


def _header_text(d):
    return (f"{d['order_no']} ({d['partner_id']}, {d['delivery_or_pickup']} "
            f"{d['requested_date']}, {d['time']})")


def receipts(wf):
    """One markdown receipt per order the facilitator approved a change on."""
    out = {}
    for no, d in receipt_data(wf).items():
        rows = []
        for r in d["changed_lines"]:
            if r["change"] == "removed":
                rows.append(f"| {r['item_code']} | {r['description']} | 0 (was {_qty_text(r, 'cases_before')}) | 0 | "
                            f"Removed: \"{r['source_text']}\" |")
            else:
                rows.append(f"| {r['item_code']} | {r['description']} | {_qty_text(r)} | {r['line_lb']:,} | "
                            f"{r['source_label']}: \"{r['source_text']}\" |")
        u = d["unchanged"]
        rows.append(f"| | {u['lines']} listed lines, unchanged | | {u['lb']:,} | Partner's order |")
        out[no] = "\n".join([
            f"**Receipt: {_header_text(d)}**", "",
            "| Item | Description | Cases | Line lb | Source |",
            "| --- | --- | --- | --- | --- |", *rows, "",
            f"Order total: {d['totals']['lines']} lines, {d['totals']['lb']:,} lb. "
            f"Approved by {d['approval']['approved_by']}.",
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
            before, after = "", f"{c['item_code']} {desc} x{fmt_cases(c['cases'])}"
        elif c["action"] == "remove":
            before, after = f"{c['item_code']} {desc} x{fmt_cases(c['cases_before'])}", ""
        else:
            before = f"{c['item_code']} {desc} x{fmt_cases(c['cases_before'])}"
            after = f"{c['item_code']} {desc} x{fmt_cases(c['cases'])}"
        r = wf.requests.get(c["request_id"] or "", {})
        rows.append(dict(id=c["id"], change_id=c["id"], order_no=c["order_no"], action=c["action"],
                         line_before=before, line_after=after, status=c["status"],
                         marker=c["marker"], source=c["source"], source_text=c["source_text"],
                         rule=r.get("category", "Facilitator prompt" if c["source"] == "prompt"
                                    else "Call-in" if c["source"] == "call" else ""),
                         request_id=c["request_id"] or "", note=c.get("note", ""),
                         override_reason=c.get("override_reason", ""), at=c["created_at"]))
    return rows


# Stacking layers come from the stack-pallets skill's table
# (skills/stack-pallets/references/layers.md), the one place the warehouse
# corrects them. Items not in the table fall back to that skill's rule: cans and
# 2 lb bags at the base, totes and boxes in the middle, crushable on top.
LAYERS = ["base", "middle", "top", "non-food"]
ZONES = ["Dry", "Refrigerated", "Frozen", "Forklift"]
SHEET_COLUMN = {"Dry": "pallets_dry", "Refrigerated": "pallets_refrigerated",
                "Frozen": "pallets_frozen"}
PALLET_MAX_LB, PALLET_MAX_CASES = 1500, 60   # estimate when no delivery sheet has the order
LAYER_TABLE = Path(__file__).resolve().parents[2] / "skills" / "stack-pallets" / "references" / "layers.md"
TOP_CATEGORIES = {"Bakery", "Deli / prepared"}


def _layer_table(path=LAYER_TABLE):
    """item_code -> base, middle, top, non-food or forklift, from the skill's table."""
    out = {}
    if not path.exists():
        return out
    for row in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[1] and cells[1] != "Layer" and not cells[1].startswith("-"):
            out[cells[2]] = cells[1].lower()
    return out


LAYER_OF = _layer_table()


def layer(wf, code):
    if code in LAYER_OF and LAYER_OF[code] != "forklift":
        return LAYER_OF[code]
    f = wf.food.get(code, {})
    packing = f.get("packing", "").upper()
    if f.get("category", "").startswith("Non-food"):
        return "non-food"
    if f.get("category") in TOP_CATEGORIES:
        return "top"
    if "TOTE" in packing or "BOX" in packing or packing.startswith("1 CS"):
        return "middle"
    if packing.startswith(("24/", "48/", "12/2 LB", "8/", "9/", "4/1 GAL", "1/")):
        return "base"
    return "middle"


def pallet_count(wf, no, zone, cases, lb):
    """(count, source). The delivery sheet's count when it has one. A sheet that says 0
    for a zone with lines (a line added after the sheet was made) means plan 1 and
    tell Transportation; no sheet at all means an estimate."""
    if zone == "Forklift":
        return int(cases), "whole_pallets"
    sheet = wf.delivery.get(no)
    if sheet is not None:
        n = _int(sheet.get(SHEET_COLUMN[zone]))
        return (n, "delivery_sheet") if n > 0 else (1, "sheet_says_0")
    return int(max(1, -(-lb // PALLET_MAX_LB), -(-cases // PALLET_MAX_CASES))), "estimate"


def pick_list_data(wf, order_nos=None):
    """Structured pick lists, one per synced order (needs sync_check; see ui-contract/).

    Zones print Dry, Refrigerated (cooler), Frozen (freezer), then Forklift for
    whole-pallet items. Within a zone lines run base, middle, top, heaviest case
    first, so the list reads in stacking order.
    """
    sync = wf.require_synced("Pick lists")
    nos = [n for n in sync["synced"] if order_nos is None or n in set(order_nos)]
    nos.sort(key=lambda n: (wf.orders[n]["requested_date"], wf.orders[n]["time_partner_chose"], n))
    out = {}
    for no in nos:
        o = wf.orders[no]
        lines = [l for l in wf.lines(no) if not l.get("removed")]
        pallets, order_lb, comment_lb = [], 0, 0
        zone_of = {id(l): ("Forklift" if _whole_pallet(wf, l["item_code"]) else l["storage"])
                   for l in lines}
        zones = ZONES + sorted(set(zone_of.values()) - set(ZONES))
        for z in zones:
            block = [l for l in lines if zone_of[id(l)] == z]
            if not block:
                continue
            block.sort(key=lambda l: (LAYERS.index(layer(wf, l["item_code"])),
                                      -_lb(wf, l["item_code"]), l["item_code"]))
            rows, pallet_lb = [], 0
            for l in block:
                per = _lb(wf, l["item_code"])
                lb = line_lb(per, l["cases"])
                pallet_lb += lb
                note, change = "", None
                if l["marker"] != "partner":
                    note = f"{MARKER_NOTE.get(l['marker'], 'Added')}: {l.get('source_text', '')}"
                    comment_lb += lb
                    change = "added"
                elif "changed_by" in l:
                    note = f"Changed from {fmt_cases(l['cases_before'])} cases"
                    change = "changed"
                rows.append(dict(done=False, item_code=l["item_code"], description=l["description"],
                                 cases=l["cases"], lb_per_case=per, line_lb=lb,
                                 **_units(l["item_code"], l["cases"]),
                                 whole_pallet=z == "Forklift",
                                 layer=None if z == "Forklift" else layer(wf, l["item_code"]),
                                 marker=(wf.change(l["changed_by"])["marker"] if change == "changed"
                                         else l["marker"]),
                                 change=change, note=note))
            order_lb += pallet_lb
            cases = parse_cases(sum(l["cases"] for l in block))
            count, source = pallet_count(wf, no, z, cases, pallet_lb) \
                if z in SHEET_COLUMN or z == "Forklift" else (1, "estimate")
            pallets.append(dict(zone=z, pallet_count=count, pallet_count_source=source,
                                line_count=len(block), cases=cases, lb=pallet_lb, lines=rows))
        sheet = wf.delivery.get(no) or {}
        out[no] = dict(schema_version=SCHEMA_VERSION, kind="pick_list", **_order_header(wf, o),
                       window=sheet.get("window_given", ""), driver=sheet.get("driver", ""),
                       comment=o.get("comment_box", ""),
                       contact_redacted=o.get("contact_redacted") == "yes",
                       approval=_approval(wf),
                       sync=dict(status="synced", checked_at=sync.get("at", "")),
                       pallets=pallets,
                       totals=dict(cases=parse_cases(sum(l["cases"] for l in lines)), lb=order_lb,
                                   from_comments_lb=comment_lb))
    return out


ZONE_LABEL = {"Refrigerated": "Cooler", "Frozen": "Freezer"}


def pick_lists(wf, order_nos=None):
    """One markdown pick list per synced order, by zone and stacking layer."""
    out = {}
    for no, d in pick_list_data(wf, order_nos).items():
        when = (f"window {d['window']}, {d['driver']}" if d["window"]
                else f"time chosen {d['time']}, no driver window yet")
        parts = [f"**Pick list: {d['order_no']} ({d['partner_id']}, {d['delivery_or_pickup']} "
                 f"{d['requested_date']}, {when})**"]
        if d["comment"]:
            parts.append(f"Comment: \"{d['comment']}\"")
        for p in d["pallets"]:
            name = ZONE_LABEL.get(p["zone"], p["zone"])
            n = p["pallet_count"]
            unit = f"{n} pallet{'s' if n != 1 else ''}"
            if p["zone"] == "Forklift":
                unit = f"{n} whole pallet{'s' if n != 1 else ''}"
            elif p["pallet_count_source"] == "estimate":
                unit += " (estimate)"
            elif p["pallet_count_source"] == "sheet_says_0":
                unit += " (delivery sheet says 0: tell Transportation)"
            rows = [f"| ☐ | {r['layer'] or 'forklift'} | {r['item_code']} | {r['description']} | "
                    f"{_qty_text(r)} | {r['lb_per_case']} | {r['line_lb']:,} | {r['note']} |"
                    for r in p["lines"]]
            parts += ["", f"{name}: {unit}, {p['line_count']} lines, {p['lb']:,} lb", "",
                      "| Done | Layer | Item | Description | Cases | lb per case | Line lb | Note |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- |", *rows]
        t = d["totals"]
        parts += ["", f"Order total: {fmt_cases(t['cases'])} cases, {t['lb']:,} lb, of which "
                  f"{t['from_comments_lb']:,} lb come from comments or calls."]
        out[no] = "\n".join(parts)
    return out
