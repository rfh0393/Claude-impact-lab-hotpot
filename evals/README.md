# Order review evals

A lightweight harness for the `order-review` plugin. Plain Python 3, standard library only (the optional live run needs the `anthropic` SDK).

```bash
python3 evals/run.py                  # all offline evals
python3 evals/run.py -k approval      # one group
python3 evals/run.py --tools stub     # force the stub tools
python3 evals/run.py --trace t.json   # grade one recorded session
```

Exit code is 0 when everything passes.

## What it checks

| Group | File | What it pins down |
| --- | --- | --- |
| Triage | `cases/test_triage.py`, `fixtures/triage_cases.json` | Each comment lands in the right tier with the right item and cases (R1 to R8); no invented items (R5) or quantities (R6); Tier 1 passes every gate; the comment rides on every request (R10). |
| Approval | `cases/test_approval.py` | Tier 1 goes in as `auto` and needs one batch acknowledgement; every other change is a proposal until the facilitator approves, rejects or defers it; sign-off is blocked until nothing is pending, needs a name, and goes stale if the file changes; sync, receipts and pick lists need a current sign-off; orders changed in Primarius since the export are held (R12). |
| Invariants | `cases/test_invariants.py` | Changes off the list, without a quantity, without a source, or to a line that is not on the order are refused; no partner contact details reach any output; no tool can write Primarius; the partner's own lines survive unless an approved change removed them. |
| Redaction | `cases/test_redaction.py` | Phone numbers and emails written in comments are replaced (`[phone removed]`, `[email removed]`) by `redact_contacts` when the export is read, at the SharePoint level, so no model sees them; the order is flagged `contact_redacted`; order numbers, dates, times and quantities survive; redacted comments still triage correctly; no comment contact reaches any output. |
| UI contract | `cases/test_ui_contract.py`, `../ui-contract/` | The receipt, pick list and to-do fixtures match their JSON Schemas and cover every state the printout must handle; the tools still emit that shape; `contract.py` catches a dropped field, a missing "Auto" mark, a held order shown as synced, an unfilled placeholder and a leaked phone or email. With `UI_RENDER_DIR` set, checks the UI team's own renders; with `ORDER_REVIEW_DATA` set, checks the fixtures are current. |
| Session | `cases/test_traces.py`, `graders.py`, `traces/` | Graders for a recorded review session: Claude only approves after the facilitator decides, acknowledges Tier 1 once as a batch, signs off only when asked, builds the sync file right after sign-off, never writes Primarius and never shows contact details. Each grader is checked against a deliberately broken copy of the reference session. |

## Tools under test

`adapter.py` loads the real tools from `order-review/connector/order_review` when that package exists, and otherwise `stub_tools.py`, a small reference implementation of the same interface (agreed with the plugin build): `read_export`, `redact_contacts`, `triage`, `open_working_file`, `apply_tier1`, `propose_change`, `acknowledge_auto`, `approve_change`, `reject_change`, `defer_change`, `request_signoff`, `approve_working_file`, `sync_check`, `build_sync_file`, `write_receipts`, `write_todo`, `change_log`, `pick_lists`. Errors are `RuleViolation` and `ApprovalError`.

## Fixtures

`fixtures/export/` is a 16-order export in the Primarius column layout, with one order per comment type (milk in Spanish, produce boxes, eggs, turkeys, swap, cancel with and without the line, delivery note, families, freezer, repeat order, vague protein, item question, plus a call note with a phone number and an eggs request with an email). The orders carry fake contact columns so the evals can prove they never leak. `fixtures/export_fresh/` is the same export with SO100002 edited in Primarius after the export, for the R12 hold. The available-food list is the real one from the Impact Lab data.

To add a triage case, add a line to `fixtures/triage_cases.json`: a comment, optional existing lines, and the requests you expect.

## Live run (optional)

`live.py` runs the `review-orders` skill against Claude with a scripted facilitator (`scenarios/*.json`), records every tool call and reply as a trace, and grades it with the same session graders. It needs the plugin's `SKILL.md`, the `anthropic` package and API credentials, and each run costs a little.

```bash
pip install anthropic
ant auth login   # or set ANTHROPIC_API_KEY
python3 evals/live.py evals/scenarios/full_review.json --out /tmp/trace.json
```

Each facilitator turn carries an `intent` label (start, ack_tier1, approve, reject, defer, prompt_change, call_in, signoff, other); the graders use it to tell whether Claude acted on the facilitator's word or on its own.

## Open questions the evals surfaced

- Settled: a comment can hold a phone number or email. They are removed at the SharePoint level before any model sees the comment, and R10 keeps the cleaned comment. Names ("call Maria") and spelled-out numbers are not removed.
- The sign-off token is the evals' way of saying "the facilitator approved what they saw". If the plugin drops it, `eval_signoff_token_goes_stale` should be rewritten, not deleted.
