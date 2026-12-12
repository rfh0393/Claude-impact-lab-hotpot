#!/usr/bin/env python3
"""Run the order-review evals. Standard library only.

    python3 evals/run.py                  # all evals, real tools if present else stub
    python3 evals/run.py --tools stub     # force the stub
    python3 evals/run.py -k approval      # only evals whose name contains "approval"
    python3 evals/run.py --trace t.json   # grade one recorded session trace

An eval is any function named eval_* in evals/cases/*.py. It takes one
argument, a context with .t (the tools), .fixture, .fresh and .new_session(),
and fails by raising AssertionError (or any exception). Exit code is the
number of failures, capped at 1.
"""
import argparse
import importlib.util
import json
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapter  # noqa: E402
import graders  # noqa: E402

FIXTURE = HERE / "fixtures" / "export"
FRESH = HERE / "fixtures" / "export_fresh"


def make_ctx(t):
    def new_session(tier1=True):
        """Export read, triaged, working file opened, Tier 1 applied."""
        ex = t.read_export(FIXTURE)
        reqs = t.triage(ex)
        wf = t.open_working_file(ex)
        auto = t.apply_tier1(wf, reqs) if tier1 else []
        return SimpleNamespace(export=ex, requests=reqs, wf=wf, auto=auto)

    def by_order(reqs, order_no, tier=None):
        return [r for r in reqs if r["order_no"] == order_no and (tier is None or r["tier"] == tier)]

    return SimpleNamespace(t=t, fixture=FIXTURE, fresh=FRESH, new_session=new_session,
                           by_order=by_order)


def discover(pattern):
    for path in sorted((HERE / "cases").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"cases.{path.stem}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for name in sorted(n for n in dir(mod) if n.startswith("eval_")):
            full = f"{path.stem}::{name}"
            if not pattern or pattern in full:
                yield full, getattr(mod, name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tools", choices=["stub", "real"])
    ap.add_argument("-k", dest="pattern", default="")
    ap.add_argument("-v", action="store_true", help="show tracebacks")
    ap.add_argument("--trace", help="grade a recorded session trace (JSON) and exit")
    a = ap.parse_args()

    if a.trace:
        trace = json.loads(Path(a.trace).read_text())
        failed = 0
        for name, ok, why in graders.grade(trace):
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {why}"))
        sys.exit(1 if failed else 0)

    t = adapter.load(a.tools)
    print(f"tools: {t.name}" + (f"  (missing: {', '.join(t.missing)})" if t.missing else ""))
    ctx = make_ctx(t)
    results = []
    for name, fn in discover(a.pattern):
        try:
            fn(ctx)
            results.append((name, True, ""))
        except Exception as e:  # noqa: BLE001
            msg = f"{type(e).__name__}: {e}".strip()
            results.append((name, False, msg))
            if a.v:
                traceback.print_exc()
    width = max((len(n) for n, _, _ in results), default=10)
    for name, ok, msg in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {msg[:160] if not ok else ''}".rstrip())
    failed = sum(not ok for _, ok, _ in results)
    print(f"\n{len(results) - failed}/{len(results)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
