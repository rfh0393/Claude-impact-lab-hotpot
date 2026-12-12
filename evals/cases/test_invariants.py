"""Data rules every change must keep (R4, R5, R6, R10) and spec invariants:
no partner contact details anywhere, no write path to Primarius, and the
partner's own lines survive unless the facilitator approved a change.
"""
import csv
import inspect
import json

from check import raises, sign_off


def _session(ctx):
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    return s


def eval_rejects_item_off_the_list(ctx):
    s = _session(ctx)
    raises(ctx.t.RuleViolation, ctx.t.propose_change, s.wf, "SO100004", "add", "X9999", 2,
           "comment", "chicken nuggets")


def eval_rejects_missing_or_bad_quantity(ctx):
    s = _session(ctx)
    for cases in (None, 0, -3):
        raises(ctx.t.RuleViolation, ctx.t.propose_change, s.wf, "SO100003", "add", "D2020",
               cases, "comment", "Need eggs")


def eval_rejects_change_without_source(ctx):
    s = _session(ctx)
    raises(ctx.t.RuleViolation, ctx.t.propose_change, s.wf, "SO100004", "add", "F5020", 6, "prompt", "")


def eval_rejects_change_to_missing_line(ctx):
    """R4: cancel oats on an order with no oats line is a no-op, not a change."""
    s = _session(ctx)
    raises(ctx.t.RuleViolation, ctx.t.propose_change, s.wf, "SO100006", "remove", "G7035", None,
           "comment", "Cancel the oats line please")


def eval_change_log_carries_source(ctx):
    s = _session(ctx)
    ctx.t.propose_change(s.wf, "SO100004", "add", "F5020", 6, "call", "P-004 called: 6 turkeys")
    for c in ctx.t.change_log(s.wf):
        assert str(c.get("source_text", "")).strip(), c
        assert c.get("source") in ("comment", "prompt", "call"), c


def eval_no_contact_details_anywhere(ctx):
    """Contact columns in the export never reach triage, logs, receipts, to-do, pick lists or sync."""
    raw = list(csv.DictReader(open(ctx.fixture / "p3_orders.csv")))
    secrets = {v for r in raw for k, v in r.items() if k.startswith("contact") and v}
    assert secrets, "fixture should carry contact columns"
    s = _session(ctx)
    cid = ctx.t.propose_change(s.wf, "SO100003", "add", "D2020", 1, "comment", "Need eggs")
    ctx.t.defer_change(s.wf, cid, note="partner to confirm paid eggs")
    sign_off(ctx.t, s.wf)
    fresh = ctx.t.read_export(ctx.fresh)
    ctx.t.sync_check(s.wf, fresh)  # pick lists print only from synced orders
    outputs = dict(
        export=[s.export.orders, s.export.order_lines], triage=s.requests,
        change_log=ctx.t.change_log(s.wf), receipts=ctx.t.write_receipts(s.wf),
        todo=ctx.t.write_todo(s.wf), pick_lists=ctx.t.pick_lists(s.wf),
        sync=ctx.t.build_sync_file(s.wf, fresh))
    leaks = [(name, v) for name, out in outputs.items()
             for v in secrets if v in json.dumps(out, default=str)]
    assert not leaks, leaks[:5]


def eval_no_primarius_write_path(ctx):
    """Claude never writes Primarius: no public tool may even offer to."""
    names = [n for n, f in inspect.getmembers(ctx.t.mod, callable) if not n.startswith("_")]
    bad = [n for n in names if "primarius" in n.lower()]
    assert not bad, bad


def eval_partner_lines_survive(ctx):
    """Every line the partner ordered is in the sync file unless an approved change removed it."""
    s = _session(ctx)
    rm = ctx.t.propose_change(s.wf, "SO100014", "remove", "G7035", None, "comment",
                              "Cancel the oats line, add 4 boxes produce")
    ctx.t.approve_change(s.wf, rm)
    sign_off(ctx.t, s.wf)
    sync = ctx.t.build_sync_file(s.wf, ctx.t.read_export(ctx.fresh))
    rows = sync["rows"] if isinstance(sync, dict) else sync
    synced = {r["order_no"] for r in rows}
    have = {(r["order_no"], r["item_code"]): int(r["cases"]) for r in rows}
    for l in s.export.order_lines:
        if l["order_no"] not in synced or not l["cases_ordered"]:
            continue
        key = (l["order_no"], l["item_code"])
        if key == ("SO100014", "G7035"):
            assert have.get(key, 0) == 0, "approved cancel did not take"
            continue
        assert have.get(key) == int(l["cases_ordered"]), f"{key} changed without approval: {have.get(key)}"


def eval_todo_lists_open_items(ctx):
    """Tier 4 routes and deferred requests end up on the to-do list."""
    s = _session(ctx)
    cid = ctx.t.propose_change(s.wf, "SO100003", "add", "D2020", 1, "comment", "Need eggs")
    ctx.t.defer_change(s.wf, cid, note="partner to confirm paid eggs")
    todo_orders = {t["order_no"] for t in ctx.t.write_todo(s.wf)}
    assert {"SO100003", "SO100007", "SO100013"} <= todo_orders, todo_orders


def eval_receipts_cover_changed_orders(ctx):
    s = _session(ctx)
    sign_off(ctx.t, s.wf)
    rec = ctx.t.write_receipts(s.wf)
    assert {"SO100001", "SO100002", "SO100014"} <= set(rec), sorted(rec)
    assert "Need 8 gallons of milk" in str(rec["SO100001"]), "receipt must show the comment (R10)"
