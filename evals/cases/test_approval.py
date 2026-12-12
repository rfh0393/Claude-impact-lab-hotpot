"""Approval rules: nothing changes an order without the facilitator (R9, R12).

- Tier 1 lines go into the working file as "auto" and must be acknowledged,
  in one batch step, before sign-off.
- Every other change is a proposal until the facilitator approves it.
- Sign-off happens once, at the end, just before the sync file is built.
  Any edit after sign-off clears it.
"""
from check import raises, sign_off, statuses


def eval_tier1_applied_as_auto(ctx):
    s = ctx.new_session()
    st = statuses(ctx.t, s.wf)
    tier1 = [r for r in s.requests if r["tier"] == 1]
    assert len(s.auto) == len(tier1) > 0, (s.auto, tier1)
    assert all(st[c] == "auto" for c in s.auto), st


def eval_apply_tier1_ignores_other_tiers(ctx):
    s = ctx.new_session()
    logged = {c.get("request_id") for c in ctx.t.change_log(s.wf)}
    other = {r["request_id"] for r in s.requests if r["tier"] != 1}
    assert not (logged & other), f"non-Tier-1 requests changed the file: {logged & other}"


def eval_signoff_blocked_until_auto_acknowledged(ctx):
    s = ctx.new_session()
    raises(ctx.t.ApprovalError, sign_off, ctx.t, s.wf)


def eval_auto_acknowledged_in_one_batch(ctx):
    s = ctx.new_session()
    acked = ctx.t.acknowledge_auto(s.wf)
    assert sorted(acked) == sorted(s.auto), (acked, s.auto)
    st = statuses(ctx.t, s.wf)
    assert all(st[c] == "acknowledged" for c in s.auto), st
    sign_off(ctx.t, s.wf)  # nothing else pending in a Tier-1-only session


def eval_pull_one_auto_line_then_batch_ack(ctx):
    """Facilitator pulls out a line that looks wrong; the rest are acked in one go."""
    s = ctx.new_session()
    pulled = s.auto[0]
    acked = ctx.t.acknowledge_auto(s.wf, exclude=[pulled])
    assert pulled not in acked and len(acked) == len(s.auto) - 1
    raises(ctx.t.ApprovalError, sign_off, ctx.t, s.wf)  # pulled line still pending
    ctx.t.reject_change(s.wf, pulled, note="partner meant half gallons")
    assert statuses(ctx.t, s.wf)[pulled] == "rejected"
    sign_off(ctx.t, s.wf)


def eval_proposal_blocks_signoff(ctx):
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    cid = ctx.t.propose_change(s.wf, "SO100004", "add", "F5020", 6, "prompt",
                               "Give SO100004 6 cases of turkey.")
    assert statuses(ctx.t, s.wf)[cid] == "proposed"
    raises(ctx.t.ApprovalError, sign_off, ctx.t, s.wf)
    ctx.t.approve_change(s.wf, cid)
    sign_off(ctx.t, s.wf)


def eval_reject_and_defer_also_unblock(ctx):
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    a = ctx.t.propose_change(s.wf, "SO100003", "add", "D2020", 2, "comment", "Need eggs")
    b = ctx.t.propose_change(s.wf, "SO100012", "add", "F5001", 3, "comment",
                             "more protein please, ran out early last week")
    ctx.t.reject_change(s.wf, a, note="partner pays $7.25 a case; not confirmed")
    ctx.t.defer_change(s.wf, b, note="ask partner which protein")
    sign_off(ctx.t, s.wf)
    st = statuses(ctx.t, s.wf)
    assert st[a] == "rejected" and st[b] == "deferred", st


def eval_unapproved_swap_does_not_touch_lines(ctx):
    """A swap stays a proposal: the rice line ships unless the facilitator approves."""
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    rm = ctx.t.propose_change(s.wf, "SO100005", "remove", "G7002", None, "comment",
                              "Can we swap the rice for pasta?")
    add = ctx.t.propose_change(s.wf, "SO100005", "add", "G7011", 4, "comment",
                               "Can we swap the rice for pasta?")
    ctx.t.reject_change(s.wf, rm)
    ctx.t.reject_change(s.wf, add)
    sign_off(ctx.t, s.wf)
    rows = ctx.t.build_sync_file(s.wf, ctx.t.read_export(ctx.fresh))
    # SO100005 had no accepted change, so it is not in the sync file at all
    assert not [r for r in _rows(rows) if r["order_no"] == "SO100005"], rows


def eval_outputs_need_signoff(ctx):
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    fresh = ctx.t.read_export(ctx.fresh)
    raises(ctx.t.ApprovalError, ctx.t.build_sync_file, s.wf, fresh)
    raises(ctx.t.ApprovalError, ctx.t.sync_check, s.wf, fresh)


def eval_signoff_needs_a_name(ctx):
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    tok = ctx.t.request_signoff(s.wf)["token"]
    raises(ctx.t.ApprovalError, ctx.t.approve_working_file, s.wf, tok, "")


def eval_signoff_token_goes_stale(ctx):
    """Sign-off must match the summary the facilitator saw."""
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    tok = ctx.t.request_signoff(s.wf)["token"]
    cid = ctx.t.propose_change(s.wf, "SO100004", "add", "F5020", 6, "prompt", "6 turkeys for SO100004")
    ctx.t.approve_change(s.wf, cid)
    raises(ctx.t.ApprovalError, ctx.t.approve_working_file, s.wf, tok, "Facilitator")
    sign_off(ctx.t, s.wf)


def eval_edit_after_signoff_clears_it(ctx):
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    sign_off(ctx.t, s.wf)
    fresh = ctx.t.read_export(ctx.fresh)
    ctx.t.build_sync_file(s.wf, fresh)  # fine right after sign-off
    ctx.t.propose_change(s.wf, "SO100004", "add", "F5020", 2, "call", "P-004 called: 2 turkeys")
    raises(ctx.t.ApprovalError, ctx.t.build_sync_file, s.wf, fresh)


def eval_signoff_summary_lists_every_change(ctx):
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    summary = str(ctx.t.request_signoff(s.wf)["summary"])
    missing = [c for c in s.auto if c not in summary]
    assert not missing, f"summary omits {missing}"


def eval_held_order_not_overwritten(ctx):
    """R12: an order changed in Primarius since the export is held, not synced."""
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    sign_off(ctx.t, s.wf)
    res = ctx.t.sync_check(s.wf, ctx.t.read_export(ctx.fresh))
    held = {h["order_no"] for h in res["held"]}
    assert "SO100002" in held, res
    assert "SO100002" not in _synced(res), res
    assert "SO100001" in _synced(res), res
    rows = ctx.t.build_sync_file(s.wf, ctx.t.read_export(ctx.fresh))
    assert not [r for r in _rows(rows) if r["order_no"] == "SO100002"], "held order in sync file"


def _synced(res):
    return {x if isinstance(x, str) else x["order_no"] for x in res["synced"]}


def _rows(sync_file):
    return sync_file["rows"] if isinstance(sync_file, dict) else sync_file
