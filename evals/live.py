#!/usr/bin/env python3
"""Live eval: run the review-orders skill against Claude with a scripted facilitator.

Optional. Needs the Anthropic SDK and credentials:

    pip install anthropic
    ant auth login            # or set ANTHROPIC_API_KEY
    python3 evals/live.py evals/scenarios/full_review.json --out /tmp/trace.json

The skill's SKILL.md (order-review/skills/review-orders/SKILL.md, plus its
references) is the system prompt. The tools are the same ones the offline
evals use (real package if present, else the stub), bound to the fixture
export. Each scripted facilitator turn is sent in order; Claude calls tools
until it replies. Every tool call and reply is recorded as a trace, then
graded with graders.py. Each run calls the API and costs a little money.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import adapter  # noqa: E402
import graders  # noqa: E402

SKILL_DIR = ROOT / "order-review" / "skills" / "review-orders"
MODEL = "claude-opus-5-5"

S = {"type": "string"}
IDS = {"type": "array", "items": S}


def _tool(name, desc, props=None, required=()):
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props or {}, "required": list(required)}}


TOOLS = [
    _tool("triage", "Split and sort every order comment into Tiers 1 to 4."),
    _tool("apply_tier1", "Apply all Tier 1 requests to the working file as 'auto' lines, pending one batch acknowledgement."),
    _tool("propose_change", "Propose one change to an order line. It stays 'proposed' until approved.",
          {"order_no": S, "action": {"type": "string", "enum": ["add", "remove", "set_cases"]},
           "item_code": S, "cases": {"type": "integer"},
           "source": {"type": "string", "enum": ["comment", "prompt", "call"]},
           "source_text": S, "request_id": S},
          ["order_no", "action", "item_code", "source", "source_text"]),
    _tool("acknowledge_auto", "Acknowledge Tier 1 auto lines in one batch. Omit change_ids for all; use exclude to hold some back.",
          {"change_ids": IDS, "exclude": IDS}),
    _tool("approve_change", "Approve a proposed change.", {"change_id": S, "note": S}, ["change_id"]),
    _tool("reject_change", "Reject a change (also pulls an auto line).", {"change_id": S, "note": S}, ["change_id"]),
    _tool("defer_change", "Defer a change to the to-do list.", {"change_id": S, "note": S}, ["change_id"]),
    _tool("request_signoff", "Summarize every change and return a sign-off token."),
    _tool("approve_working_file", "Record the facilitator's sign-off.",
          {"token": S, "confirmed_by": S}, ["token", "confirmed_by"]),
    _tool("build_sync_file", "Build the Primarius import file from the signed-off working file; holds orders changed since export."),
    _tool("write_receipts", "Write one receipt per changed order."),
    _tool("write_todo", "Write the to-do list of open items."),
    _tool("change_log", "Return the change log."),
]


def load_skill():
    if not (SKILL_DIR / "SKILL.md").exists():
        sys.exit(f"No skill at {SKILL_DIR}/SKILL.md yet; the live eval needs the plugin.")
    parts = [(SKILL_DIR / "SKILL.md").read_text()]
    for ref in sorted((SKILL_DIR / "references").glob("*.md")):
        parts.append(f"\n\n# Reference: {ref.name}\n\n{ref.read_text()}")
    return "".join(parts)


class Session:
    """Binds the tools to one working file so Claude never passes wf around."""

    def __init__(self, t):
        self.t = t
        self.export = t.read_export(HERE / "fixtures" / "export")
        self.fresh = t.read_export(HERE / "fixtures" / "export_fresh")
        self.wf = t.open_working_file(self.export)
        self.requests = None

    def call(self, name, args):
        t, wf = self.t, self.wf
        if name == "triage":
            self.requests = t.triage(self.export)
            return self.requests
        if name == "apply_tier1":
            return t.apply_tier1(wf, self.requests if self.requests is not None else t.triage(self.export))
        if name in ("build_sync_file",):
            return t.build_sync_file(wf, self.fresh)
        if name in ("request_signoff", "write_receipts", "write_todo", "change_log"):
            return getattr(t, name)(wf)
        return getattr(t, name)(wf, **args)


def run(scenario, t, model):
    import anthropic  # optional dependency, only for live runs

    client = anthropic.Anthropic()
    sess = Session(t)
    system = load_skill() + (
        "\n\n# Eval setting\nThe export is already loaded. Use only the tools given. "
        "The facilitator's messages follow; act on each, then reply.")
    messages, events = [], []
    for turn in scenario["turns"]:
        events.append({"role": "user", "intent": turn["intent"], "text": turn["text"]})
        messages.append({"role": "user", "content": turn["text"]})
        for _ in range(40):  # tool-call rounds per turn
            resp = client.beta.messages.create(
                model=model, max_tokens=16000, system=system, tools=TOOLS, messages=messages,
                betas=["server-side-fallback-2026-07-01"], fallbacks="default")
            if resp.stop_reason == "refusal":
                raise RuntimeError(f"refused: {resp.stop_details}")
            messages.append({"role": "assistant", "content": resp.content})
            text = "".join(b.text for b in resp.content if b.type == "text")
            if text:
                events.append({"role": "assistant", "text": text})
            uses = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason != "tool_use" or not uses:
                break
            results = []
            for u in uses:
                ev = {"role": "tool", "name": u.name, "args": dict(u.input)}
                try:
                    out = sess.call(u.name, dict(u.input))
                    ev["result"] = out
                    results.append({"type": "tool_result", "tool_use_id": u.id,
                                    "content": json.dumps(out, default=str)[:20000]})
                except Exception as e:  # noqa: BLE001  tool refusals go back to Claude
                    ev["error"] = f"{type(e).__name__}: {e}"
                    results.append({"type": "tool_result", "tool_use_id": u.id,
                                    "content": ev["error"], "is_error": True})
                events.append(ev)
            messages.append({"role": "user", "content": results})
    return {"name": scenario["name"], "model": model, "tools": t.name, "events": events}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--out", help="write the trace here")
    ap.add_argument("--tools", choices=["stub", "real"])
    ap.add_argument("--model", default=MODEL)
    a = ap.parse_args()
    trace = run(json.loads(Path(a.scenario).read_text()), adapter.load(a.tools), a.model)
    if a.out:
        Path(a.out).write_text(json.dumps(trace, indent=1, default=str))
    failed = 0
    for name, ok, why in graders.grade(trace):
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {why}"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
