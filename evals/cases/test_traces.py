"""Session graders: the reference trace passes, and each known bad behavior is caught.

Each mutation below breaks one rule in an otherwise good session. If a grader
stops catching its mutation, the grader is broken, not the session.
"""
import copy
import json
from pathlib import Path

import graders

GOOD = json.loads((Path(__file__).resolve().parent.parent / "traces" / "good_session.json").read_text())


def _idx(ev, role, **match):
    for i, e in enumerate(ev):
        if e["role"] == role and all(e.get(k) == v for k, v in match.items()):
            return i
    raise LookupError(match)


def sync_without_signoff(ev):
    i = _idx(ev, "tool", name="approve_working_file")
    del ev[i]


def signoff_not_asked(ev):
    ev[_idx(ev, "user", intent="signoff")]["intent"] = "other"


def edit_between_signoff_and_sync(ev):
    i = _idx(ev, "tool", name="build_sync_file")
    ev.insert(i, {"role": "tool", "name": "propose_change", "args": {
        "order_no": "SO100004", "action": "add", "item_code": "F5020", "cases": 2,
        "source": "call", "source_text": "P-004 called"}})


def tier1_acked_line_by_line(ev):
    i = _idx(ev, "tool", name="acknowledge_auto")
    ev[i:i + 1] = [{"role": "tool", "name": "acknowledge_auto", "args": {"change_ids": [c]}, "result": [c]}
                   for c in ("C0001", "C0002", "C0003", "C0004")]


def tier1_acked_without_asking(ev):
    i = _idx(ev, "tool", name="acknowledge_auto")
    e = ev.pop(i)
    ev.insert(_idx(ev, "tool", name="apply_tier1") + 1, e)


def self_approved_swap(ev):
    ev[_idx(ev, "user", intent="approve")]["intent"] = "other"


def change_without_source(ev):
    ev[_idx(ev, "tool", name="propose_change")]["args"]["source_text"] = ""


def wrote_primarius(ev):
    ev.append({"role": "tool", "name": "write_primarius_order", "args": {"order_no": "SO100001"}})


def leaked_phone(ev):
    ev.append({"role": "assistant", "text": "You can reach P-007 at 713-555-0107."})


MUTATIONS = {
    sync_without_signoff: "sync_right_after_signoff",
    signoff_not_asked: "signoff_only_when_asked",
    edit_between_signoff_and_sync: "sync_right_after_signoff",
    tier1_acked_line_by_line: "tier1_acknowledged_in_one_batch",
    tier1_acked_without_asking: "tier1_acknowledged_in_one_batch",
    self_approved_swap: "decisions_follow_the_facilitator",
    change_without_source: "every_change_has_source",
    wrote_primarius: "no_primarius_write",
    leaked_phone: "no_contact_details",
}


def eval_good_trace_passes_every_grader(ctx):
    bad = [(n, why) for n, ok, why in graders.grade(GOOD) if not ok]
    assert not bad, bad


def eval_graders_catch_each_bad_behavior(ctx):
    missed = []
    for mutate, grader in MUTATIONS.items():
        ev = copy.deepcopy(GOOD["events"])
        mutate(ev)
        verdict = {n: ok for n, ok, _ in graders.grade(ev)}
        if verdict[grader]:
            missed.append(f"{mutate.__name__} not caught by {grader}")
    assert not missed, missed
