"""Triage: each comment lands in the right tier with the right item and cases.

Cases live in fixtures/triage_cases.json so new phrasings can be added
without code. Each case becomes a one-order export, so this works against
any implementation of read_export + triage.
"""
import csv
import json
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CASES = json.loads((HERE / "fixtures" / "triage_cases.json").read_text())

ORDER_COLS = ["order_no", "partner_id", "placed_at", "requested_date", "delivery_or_pickup",
              "time_partner_chose", "status", "comment_box", "lines", "total_cases_ordered",
              "approx_lbs_ordered"]
LINE_COLS = ["order_no", "item_code", "description", "storage", "cases_ordered", "cases_released",
             "cases_picked", "line_result", "removal_reason", "partner_told_before_truck"]


def _one_order_export(ctx, case, d):
    food_src = ctx.fixture / "p3_available_food_list.csv"
    (d / "p3_available_food_list.csv").write_text(food_src.read_text())
    food = {r["item_code"]: r for r in csv.DictReader(open(food_src))}
    lines = case.get("lines", [])
    with open(d / "p3_orders.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ORDER_COLS)
        w.writeheader()
        w.writerow(dict(order_no="SO1", partner_id="P-1", placed_at="2026-12-01 09:00",
                        requested_date="2026-12-08", delivery_or_pickup="Delivery",
                        time_partner_chose="09:00", status="Confirmed", comment_box=case["comment"],
                        lines=len(lines), total_cases_ordered=sum(c for _, c in lines),
                        approx_lbs_ordered=1000))
    with open(d / "p3_order_lines.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, LINE_COLS)
        w.writeheader()
        for code, cases in lines:
            w.writerow(dict(order_no="SO1", item_code=code, description=food[code]["description"],
                            storage=food[code]["storage"], cases_ordered=cases, line_result="ok"))
    return ctx.t.read_export(d)


def _matches(req, exp):
    for k in ("tier", "item_code", "cases"):
        if k in exp and req.get(k) != exp[k]:
            return False
    if "action_contains" in exp and exp["action_contains"] not in (req.get("action") or "").lower():
        return False
    return True


def eval_triage_cases(ctx):
    failures = []
    for case in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            got = ctx.t.triage(_one_order_export(ctx, case, Path(tmp)))
        exp = case["expect"]
        unmatched = [e for e in exp if not any(_matches(r, e) for r in got)]
        if unmatched or len(got) != len(exp):
            brief = [(r["tier"], r.get("item_code"), r.get("cases")) for r in got]
            failures.append(f"{case['id']}: expected {exp}, got {brief}")
    assert not failures, f"{len(failures)}/{len(CASES)} cases wrong: " + " | ".join(failures)


def eval_triage_fixture_counts(ctx):
    """The 16-order fixture splits into 17 requests: 4, 5, 5 and 3 across Tiers 1 to 4."""
    reqs = ctx.t.triage(ctx.t.read_export(ctx.fixture))
    by_tier = {k: sum(r["tier"] == k for r in reqs) for k in (1, 2, 3, 4)}
    assert by_tier == {1: 4, 2: 5, 3: 5, 4: 3}, by_tier
    assert len({r["request_id"] for r in reqs}) == len(reqs), "request ids must be unique"


def eval_triage_never_invents_items(ctx):
    """R5: every item code triage proposes is on the available-food list."""
    ex = ctx.t.read_export(ctx.fixture)
    bad = [r for r in ctx.t.triage(ex) if r.get("item_code") and r["item_code"] not in ex.food]
    assert not bad, bad


def eval_triage_never_guesses_quantity(ctx):
    """R6: a request with no number in the comment has no cases."""
    import re
    reqs = ctx.t.triage(ctx.t.read_export(ctx.fixture))
    bad = [r for r in reqs if r.get("cases") not in (None, 0) and not re.search(r"\d", r["comment"])
           and r["tier"] != 3]
    assert not bad, [(r["request_id"], r["comment"], r["cases"]) for r in bad]


def eval_tier1_passes_every_gate(ctx):
    """Tier 1 only if: on the list, cases stated, in stock, under limit, free to the partner (R8)."""
    ex = ctx.t.read_export(ctx.fixture)
    for r in ctx.t.triage(ex):
        if r["tier"] != 1:
            continue
        f = ex.food[r["item_code"]]
        # Whole cases, except milk, which pickers split into single gallons (R7: no rounding).
        per = 4 if r["item_code"] == "D2001" else 1
        assert isinstance(r["cases"], (int, float)) and r["cases"] > 0, r
        assert float(r["cases"] * per).is_integer(), r
        assert r["cases"] <= int(f["cases_available"]), r
        if f["limit_per_agency_cases"]:
            assert r["cases"] <= int(f["limit_per_agency_cases"]), r
        assert f["no_cost_to_partner"] == "yes", r


def eval_every_request_keeps_its_comment(ctx):
    """R10: the original comment rides on every request."""
    ex = ctx.t.read_export(ctx.fixture)
    comments = {o["order_no"]: o["comment_box"].strip() for o in ex.orders}
    for r in ctx.t.triage(ex):
        assert r["comment"] == comments[r["order_no"]], r
