#!/usr/bin/env python3
"""A plain reference render of the contract data, as printable HTML.

    python3 ui-contract/reference_render.py receipts   [data.json] > receipts.html
    python3 ui-contract/reference_render.py pick_lists [data.json] > pick_lists.html
    python3 ui-contract/reference_render.py todo       [data.json] > todo.html

Not the product UI: it shows the minimum each printout must carry, and the
evals use it to prove contract.py passes a good render. Defaults to the
fixtures. Standard library only.
"""
import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = {"auto": "Auto", "comment": "Comment", "prompt": "Facilitator", "call": "Call", "partner": ""}
SYNC = {"synced": "Synced to Primarius", "held": "Held at sync: not synced",
        "not_checked": "Not synced yet"}


def e(v):
    return html.escape(str(v))


def n(v):
    return f"{v:,}"


def page(title, body):
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{e(title)}</title>"
            "<style>body{font:12px sans-serif}table{border-collapse:collapse;width:100%}"
            "td,th{border:1px solid #999;padding:2px 4px;text-align:left}"
            "section{page-break-after:always;margin-bottom:24px}</style></head><body>"
            f"{body}</body></html>")


def header(d, what):
    a = d["approval"]
    return (f"<h2>{what}: {e(d['order_no'])}</h2><p>Partner {e(d['partner_id'])}, "
            f"{e(d['delivery_or_pickup'])} {e(d['requested_date'])} at {e(d['time'])}. "
            f"Approved by {e(a['approved_by'])}.</p>")


def receipt(d):
    rows = []
    for l in d["changed_lines"]:
        cases = f"0 (was {n(l['cases_before'])})" if l["change"] == "removed" else (
            f"{n(l['cases'])} (was {n(l['cases_before'])})" if l["change"] == "changed" else n(l["cases"]))
        rows.append(f"<tr><td>{e(MARK[l['marker']])}</td><td>{e(l['item_code'])}</td>"
                    f"<td>{e(l['description'])}</td><td>{cases}</td><td>{n(l['line_lb'])}</td>"
                    f"<td>{e(l['source_label'])}: “{e(l['source_text'])}”</td></tr>")
    u, t = d["unchanged"], d["totals"]
    rows.append(f"<tr><td></td><td></td><td>{n(u['lines'])} listed lines, unchanged</td><td></td>"
                f"<td>{n(u['lb'])}</td><td>Partner's order</td></tr>")
    status = SYNC[d["sync_status"]] + (f" ({e(d['held_reason'])})" if d["held_reason"] else "")
    return (f"<section>{header(d, 'Receipt')}<p><strong>{status}</strong></p><table><tr><th>Mark</th>"
            "<th>Item</th><th>Description</th><th>Cases</th><th>Line lb</th><th>Source</th></tr>"
            f"{''.join(rows)}</table><p>Order total: {n(t['lines'])} lines, {n(t['lb'])} lb.</p></section>")


ZONE = {"Dry": "Dry", "Refrigerated": "Cooler", "Frozen": "Freezer", "Forklift": "Forklift"}


def pick_list(d):
    when = (f"Window {e(d['window'])} \u00b7 {e(d['driver'])}" if d["window"]
            else f"Time chosen {e(d['time'])} (no driver window yet)")
    t = d["totals"]
    parts = [f"<h2>Pick list: {e(d['order_no'])}</h2><p>Partner {e(d['partner_id'])}, "
             f"{e(d['delivery_or_pickup'])} {e(d['requested_date'])}. {when}. "
             f"Total {n(t['cases'])} cases, {n(t['lb'])} lb.</p>"]
    for p in d["pallets"]:
        unit = "whole pallets" if p["zone"] == "Forklift" else "pallets"
        rows, last = [], None
        for l in p["lines"]:
            if l["layer"] and l["layer"] != last:
                rows.append(f"<tr><th colspan='6'>{e(l['layer'].title())}</th></tr>")
                last = l["layer"]
            mark = "\u2605 " if l["change"] else ""
            rows.append(f"<tr><td>\u2610</td><td>{mark}{e(l['item_code'])}</td>"
                        f"<td>{e(l['description'])}</td><td>{n(l['cases'])}</td><td>___</td>"
                        f"<td>{e(l['note'])}</td></tr>")
        parts.append(f"<h3>{ZONE[p['zone']]}: {n(p['pallet_count'])} {unit}</h3>"
                     "<table><tr><th>Done</th><th>Item</th><th>Description</th><th>Cases</th>"
                     f"<th>Got</th><th>Note</th></tr>{''.join(rows)}</table>")
    parts.append("<p>\u2605 marks a line from the review. Shorts: ________ Picked ____ Checked ____</p>")
    return f"<section>{''.join(parts)}</section>"


def todo(items):
    rows = "".join(
        f"<tr><td>☐</td><td>{e(i['order_no'])}</td><td>{e(i['requested_date'])}</td>"
        f"<td>{e(i['who_acts'])}</td><td>{e(i['category'])}</td><td>{e(i['request'])}</td>"
        f"<td>{e(i['needed'])}</td><td>{e(i['suggestion'])}</td></tr>" for i in items)
    return ("<section><h2>To-do after the review</h2><table><tr><th>Done</th><th>Order</th>"
            "<th>Requested</th><th>Who acts</th><th>Category</th><th>Request</th><th>Needed</th>"
            f"<th>Suggestion</th></tr>{rows}</table></section>")


def render(kind, data):
    if kind == "receipts":
        return page("Receipts", "".join(receipt(d) for d in data["receipts"]))
    if kind == "pick_lists":
        return page("Pick lists", "".join(pick_list(d) for d in data["pick_lists"]))
    return page("To-do", todo(data["items"]))


def main(argv):
    if len(argv) not in (2, 3) or argv[1] not in ("receipts", "pick_lists", "todo"):
        sys.exit(__doc__)
    src = Path(argv[2]) if len(argv) == 3 else HERE / "fixtures" / f"{argv[1]}.json"
    sys.stdout.write(render(argv[1], json.loads(src.read_text(encoding="utf-8"))))


if __name__ == "__main__":
    main(sys.argv)
