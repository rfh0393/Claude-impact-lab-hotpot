"""Contact details are removed at the SharePoint level, before any model sees them.

redact_contacts runs when the export is read, so triage, tool results, the
change log, receipts, the to-do list, pick lists and the sync file only ever
hold the cleaned comment. The original stays in Primarius.
"""
import csv
import json
import re

from check import sign_off

PHONES = ["713-555-0199", "(713) 555-0199", "713.555.0199", "7135550199", "+1 713 555 0199",
          "713 555 0199", "1-713-555-0199"]
EMAILS = ["pantry.lead@example.org", "ana+orders@food-bank.example.com"]
# Things that look numeric but are not contact details: must survive.
KEEP = ["SO900143", "2026-12-07", "08:30", "10 boxes produce", "Leche 6 galones",
        "Produce for 120 families", "P-044", "milk x6 gal + produce x4 boxes", "D2001 x2"]
RAW_PHONE = re.compile(r"\d{3}\D{0,2}\d{3}\D\d{4}|\d{10}")


def eval_redacts_phone_formats(ctx):
    bad = []
    for p in PHONES:
        clean, hit = ctx.t.redact_contacts(f"Call Maria at {p} before delivery")
        if not hit or "555" in clean or "[phone removed]" not in clean:
            bad.append((p, clean))
    assert not bad, bad


def eval_redacts_emails(ctx):
    bad = []
    for e in EMAILS:
        clean, hit = ctx.t.redact_contacts(f"Need eggs, email {e} if paid")
        if not hit or "@" in clean or "[email removed]" not in clean:
            bad.append((e, clean))
    assert not bad, bad


def eval_leaves_order_text_alone(ctx):
    bad = [(k, ctx.t.redact_contacts(k)) for k in KEEP if ctx.t.redact_contacts(k) != (k, False)]
    assert not bad, bad


def eval_export_holds_no_raw_contacts(ctx):
    """read_export cleans the comment box and flags the orders it changed."""
    raw = {r["order_no"]: r["comment_box"] for r in csv.DictReader(open(ctx.fixture / "p3_orders.csv"))}
    ex = ctx.t.read_export(ctx.fixture)
    by = {o["order_no"]: o for o in ex.orders}
    assert "555-0199" in raw["SO100015"] and "@" in raw["SO100016"], "fixture lost its contact comments"
    for no in ("SO100015", "SO100016"):
        assert not RAW_PHONE.search(by[no]["comment_box"]) and "@" not in by[no]["comment_box"], by[no]
        assert by[no].get("contact_redacted") in ("yes", True), f"{no} not flagged"
    assert by["SO100001"]["comment_box"] == raw["SO100001"], "clean comments must be untouched"
    assert by["SO100001"].get("contact_redacted") in ("", None, False), "flag set on a clean comment"


def eval_redacted_comments_still_triage(ctx):
    """The call-ahead note still routes to Tier 4; the eggs request still lands in Tier 2."""
    reqs = ctx.t.triage(ctx.t.read_export(ctx.fixture))
    tiers = {(r["order_no"], r["tier"]) for r in reqs}
    assert ("SO100015", 4) in tiers and ("SO100016", 2) in tiers, sorted(tiers)


def eval_no_comment_contact_in_any_output(ctx):
    """Phones and emails written in comments never reach any tool output."""
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    eggs = next(r for r in s.requests if r["order_no"] == "SO100016")
    cid = ctx.t.propose_change(s.wf, "SO100016", "add", "D2020", 1, "comment", eggs["comment"],
                               request_id=eggs["request_id"])
    ctx.t.defer_change(s.wf, cid, note="partner to confirm paid eggs")
    sign_off(ctx.t, s.wf)
    fresh = ctx.t.read_export(ctx.fresh)
    ctx.t.sync_check(s.wf, fresh)
    outputs = dict(triage=s.requests, change_log=ctx.t.change_log(s.wf),
                   receipts=ctx.t.write_receipts(s.wf), todo=ctx.t.write_todo(s.wf),
                   pick_lists=ctx.t.pick_lists(s.wf), sync=ctx.t.build_sync_file(s.wf, fresh))
    leaks = []
    for name, out in outputs.items():
        blob = json.dumps(out, default=str)
        for needle in ("555-0199", "555 0199", "pantry.lead@", "example.org"):
            if needle in blob:
                leaks.append((name, needle))
    assert not leaks, leaks
