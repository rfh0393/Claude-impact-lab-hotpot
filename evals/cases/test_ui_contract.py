"""The printed receipt / pick list / to-do UI and the data contract in ui-contract/.

The UI team renders ui-contract/fixtures/*.json with their template. These evals
check that the fixtures match the schemas, that the plugin tools still emit that
shape, and that contract.py catches the mistakes a template can make. To check
your own render, save it and run:

    UI_RENDER_DIR=path/to/renders python3 evals/run.py -k ui_contract

where the folder holds receipts.*, pick_lists.* and/or todo.* (HTML, text or
markdown), each rendered from the matching fixture.
"""
import json
import os
import sys
from pathlib import Path

UI = Path(__file__).resolve().parent.parent.parent / "ui-contract"
sys.path.insert(0, str(UI))
import contract  # noqa: E402
import reference_render  # noqa: E402

KINDS = ("receipts", "pick_lists", "todo")


def _fail(probs):
    assert not probs, "; ".join(probs[:5])


def eval_ui_contract_fixtures_match_schema(ctx):
    for kind in KINDS:
        _fail(contract.check_data(kind, contract.fixture(kind)))


def eval_ui_contract_fixtures_cover_each_case(ctx):
    """A UI built on the fixtures has seen every state it must print."""
    r = contract.fixture("receipts")["receipts"]
    assert any(d["order_no"] == "SO900143" for d in r), "the spec's SO900143 receipt"
    assert {d["sync_status"] for d in r} >= {"synced", "held"}
    lines = [l for d in r for l in d["changed_lines"]]
    assert {l["change"] for l in lines} == {"added", "changed", "removed"}
    assert {"auto", "comment", "call"} <= {l["marker"] for l in lines}
    assert any("[phone removed]" in l["source_text"] for l in lines), "a redacted call note"
    held = {d["order_no"] for d in r if d["sync_status"] != "synced"}
    assert not held & {d["order_no"] for d in contract.fixture("pick_lists")["pick_lists"]}
    todo = contract.fixture("todo")["items"]
    assert {i["who_acts"] for i in todo} == {"Facilitator", "Transportation"}
    assert held <= {i["order_no"] for i in todo if i["category"] == "Held at sync"}


def eval_ui_contract_tools_emit_the_schema(ctx):
    """The real tools' structured output on the eval export still matches the schemas."""
    t = ctx.t.mod
    if not hasattr(t, "receipt_data"):
        return  # the stub has no structured outputs; the real tools do
    s = ctx.new_session()
    ctx.t.acknowledge_auto(s.wf)
    so = ctx.t.request_signoff(s.wf)
    ctx.t.approve_working_file(s.wf, so["token"], "Facilitator")
    rec = list(t.receipt_data(s.wf).values())
    assert rec, "no receipts"
    _fail(contract.check_data("receipts", {"schema_version": "1", "kind": "receipts", "receipts": rec}))
    assert {d["sync_status"] for d in rec} == {"not_checked"}
    ctx.t.sync_check(s.wf, ctx.t.read_export(ctx.fresh))
    rec = list(t.receipt_data(s.wf).values())
    _fail(contract.check_data("receipts", {"schema_version": "1", "kind": "receipts", "receipts": rec}))
    picks = list(t.pick_list_data(s.wf).values())
    _fail(contract.check_data("pick_lists", {"schema_version": "1", "kind": "pick_lists",
                                             "pick_lists": picks}))
    held = {d["order_no"] for d in rec if d["sync_status"] == "held"}
    assert held and not held & {d["order_no"] for d in picks}, "held orders get no pick list"
    _fail(contract.check_data("todo", {"schema_version": "1", "kind": "todo",
                                       "items": ctx.t.write_todo(s.wf)}))


def eval_ui_contract_fixtures_are_current(ctx):
    """With ORDER_REVIEW_DATA set, regenerating the fixtures changes nothing."""
    data = os.environ.get("ORDER_REVIEW_DATA")
    if not data:
        return
    import generate_fixtures
    files, md = generate_fixtures.build(Path(data))
    for name, d in files.items():
        assert json.loads((UI / "fixtures" / name).read_text(encoding="utf-8")) == d, \
            f"fixtures/{name} is stale: run ui-contract/generate_fixtures.py"
    for name, text in md.items():
        assert (UI / "fixtures" / name).read_text(encoding="utf-8") == text, f"fixtures/{name} is stale"


def eval_ui_contract_reference_render_passes(ctx):
    for kind in KINDS:
        _fail(contract.check_render(kind, reference_render.render(kind, contract.fixture(kind))))


def _broken(kind, old, new, count=1):
    html = reference_render.render(kind, contract.fixture(kind))
    assert old in html, old
    return contract.check_render(kind, html.replace(old, new, count))


def eval_ui_contract_catches_template_mistakes(ctx):
    cases = [
        ("receipts", "JUICE ASST", "", "missing"),                              # dropped field
        ("receipts", "Auto", "", "auto mark"),                                    # no auto mark
        ("receipts", "Held at sync: not synced", "Synced to Primarius", "held"),  # held shown as synced
        ("receipts", "Dana", "{{ approved_by }}", "unfilled"),                    # placeholder left
        ("receipts", "[phone removed]", "713-555-0142", "phone"),                 # contact leaked
        ("pick_lists", "Window 08:00-10:00", "Window", "driver window", -1),  # every window dropped
        ("pick_lists", "<th colspan='6'>Top</th>", "", "layer"),
        ("pick_lists", "\u2605 ", "", "added or changed mark", -1),  # every star dropped
        ("pick_lists", "</body>", "<section>Pick list: SO900269</section></body>", "must not get"),
        ("todo", "Transportation", "undefined", "unfilled"),
        ("todo", "</table>", "<tr><td>contact_email: x@example.org</td></tr></table>", "email"),
    ]
    for kind, old, new, expect, *count in cases:
        probs = _broken(kind, old, new, *count)
        assert any(expect in p for p in probs), f"{kind}: {old!r} -> {new!r} not caught: {probs[:3]}"


def eval_ui_contract_team_render(ctx):
    """Checks the UI team's own renders when UI_RENDER_DIR points at them."""
    d = os.environ.get("UI_RENDER_DIR")
    if not d:
        return
    found = 0
    for kind in KINDS:
        for f in sorted(Path(d).glob(f"{kind}.*")):
            found += 1
            probs = contract.check_render(kind, f.read_text(encoding="utf-8"))
            assert not probs, f"{f.name}: " + "; ".join(probs[:5])
    assert found, f"no receipts.*, pick_lists.* or todo.* in {d}"
