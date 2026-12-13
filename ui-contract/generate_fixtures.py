#!/usr/bin/env python3
"""Regenerate the UI contract fixtures from the real plugin tools.

    python3 ui-contract/generate_fixtures.py path/to/impact-labs-december-2026/data

The data folder should include p3_delivery_sheets.csv, which gives the driver,
the window the driver works to, and pallet counts.

Runs one scripted review session on the Impact Lab sample (the same tools the
plugin calls), then writes a few representative orders to ui-contract/fixtures/:

- SO900143: two Tier 1 lines from the comment ("auto"), plus a call-in that
  lowers a partner line (the call note had a phone number; it prints redacted).
- SO900300: "need 6 gallons of milk and 4 boxes of produce": 6 gallons stays
  6 gallons (1.5 cases, R7: pickers pull single gallons), plus 4 produce boxes.
- SO900261: a rice-for-pasta swap (one line removed, one added) from the comment.
- SO900659: a cancelled oats line.
- SO900399: the demo's turkey request ("Turkeys? Holiday distribution coming"
  has no quantity, so the facilitator says 6 cases); has a forklift pallet.
- SO900269: approved, but changed in Primarius after the export, so held at sync:
  it gets a receipt marked "held" and a to-do row, and no pick list.

Timestamps are fixed so the files only change when the tools' output changes.
Standard library only.
"""
import csv
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "order-review" / "connector"))

from order_review import outputs, tools, workingfile  # noqa: E402

FIXED_TIME = "2026-12-12T15:00:00+00:00"
APPROVER = "Dana"
RECEIPT_ORDERS = ["SO900143", "SO900300", "SO900261", "SO900659", "SO900399", "SO900269"]
HELD_ORDER = "SO900269"
CALL_NOTE = "Partner called from 713-555-0142: only 6 cases of juice this week"


def _fresh_export(data_dir, tmp):
    """A copy of the export with HELD_ORDER edited in Primarius after the export (R12)."""
    fresh = Path(tmp) / "fresh"
    shutil.copytree(data_dir, fresh)
    path = fresh / "p3_orders.csv"
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        if r["order_no"] == HELD_ORDER:
            r["comment_box"] += " (edited in Primarius)"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return tools.read_export(fresh)


def run_session(data_dir):
    workingfile._now = lambda: FIXED_TIME
    ex = tools.read_export(data_dir)
    wf = tools.open_working_file(ex)
    tools.apply_tier1(wf)
    tools.acknowledge_auto(wf)
    for no, action, code, cases, source, text, rid in [
        ("SO900261", "remove", "G7002", None, "comment", "No rice this time - pasta instead please",
         "SO900261-R1"),
        ("SO900261", "add", "G7011", 6, "comment", "No rice this time - pasta instead please",
         "SO900261-R1"),
        ("SO900659", "remove", "G7035", None, "comment", "Cancel oats line", "SO900659-R1"),
        ("SO900143", "set_cases", "V8005", 6, "call", CALL_NOTE, None),
        ("SO900399", "add", "F5020", 6, "prompt", "Give SO900399 6 cases of turkey.", "SO900399-R1"),
    ]:
        cid = tools.propose_change(wf, no, action, code, cases, source, text, rid)
        tools.approve_change(wf, cid, "facilitator approved")
    sig = tools.request_signoff(wf)
    tools.approve_working_file(wf, sig["token"], APPROVER)
    with tempfile.TemporaryDirectory() as tmp:
        tools.sync_check(wf, _fresh_export(data_dir, tmp))
    return wf


def _pick_todo(items):
    """To-do rows for the fixture orders, plus one of each other kind of row."""
    keep = [i for i in items if i["order_no"] in RECEIPT_ORDERS]
    for pred in (lambda i: i["who_acts"] == "Transportation",
                 lambda i: i["who_acts"] == "Facilitator" and i["category"] != "Held at sync"
                 and i["request"].endswith("?"),
                 lambda i: i["who_acts"] == "Facilitator" and "Not applied automatically" in i["needed"]):
        hit = next((i for i in items if pred(i) and i not in keep), None)
        if hit:
            keep.append(hit)
    return keep


def build(data_dir):
    wf = run_session(data_dir)
    receipts = tools.receipt_data(wf)
    picks = tools.pick_list_data(wf)
    todo = _pick_todo(tools.write_todo(wf))
    md_r = tools.write_receipts(wf)
    md_p = tools.pick_lists(wf)
    v = outputs.SCHEMA_VERSION
    files = {
        "receipts.json": dict(schema_version=v, kind="receipts",
                              receipts=[receipts[n] for n in RECEIPT_ORDERS]),
        "pick_lists.json": dict(schema_version=v, kind="pick_lists",
                                pick_lists=[picks[n] for n in RECEIPT_ORDERS if n in picks]),
        "todo.json": dict(schema_version=v, kind="todo", items=todo),
    }
    md = {
        "receipts.md": "\n\n---\n\n".join(md_r[n] for n in RECEIPT_ORDERS) + "\n",
        "pick_lists.md": "\n\n---\n\n".join(md_p[n] for n in RECEIPT_ORDERS if n in md_p) + "\n",
    }
    return files, md


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    files, md = build(Path(argv[1]))
    out = HERE / "fixtures"
    out.mkdir(exist_ok=True)
    for name, data in files.items():
        (out / name).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, text in md.items():
        (out / name).write_text(text, encoding="utf-8")
    print("wrote", ", ".join(sorted([*files, *md])), "to", out)


if __name__ == "__main__":
    main(sys.argv)
