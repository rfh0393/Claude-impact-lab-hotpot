# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A hackathon (Impact Lab, Dec 2026) submission for **Problem 3: AI-assisted order review** at a food bank. Partners order in Primarius and type anything they can't find into a free-text comment box; most of those requests never become order lines. This repo proposes a Claude plugin (`order-review`: skills plus a SharePoint connector, per https://code.claude.com/docs/en/plugins/overview) that triages comments into tiers and edits a SharePoint working copy of the orders. There is no dashboard: the facilitator reviews in the Claude conversation, and the session ends with receipts for approved orders and a to-do list for follow-ups. The facilitator approves before anything syncs back to Primarius.

It is a spec plus a working prototype of the plugin:

- `docs/workflow-spec.md`: the main workflow proposal (roles, plugin components and layout, SharePoint data flow, behavior rules, tie-breaking, pick list, open decisions). Diagrams in `docs/img/`.
- `docs/comment-triage-rules.md`: business rules R1-R11, tier definitions, category counts from the sample data.
- `docs/submission.md`, `docs/demo-video-script.md`: hackathon form answers and the demo video script.
- `order-review/`: the Claude plugin. Two skills (`review-orders`, the review playbook; `stack-pallets`, pick list walk and stacking order, with the layer table in `references/layers.md`), `.mcp.json`, and `connector/`, a stdlib Python prototype of the SharePoint connector that enforces the approval rules. See `order-review/README.md`. `order-review/SETUP-M365.md` is the program-staff setup with Claude's Microsoft 365 connector; that connector hands file text to the model, so redaction must run in the export step and `read_export(files, manifest)` checks the redaction manifest.
- `ui-contract/`: the data contract for the printed receipt, pick list and to-do list (JSON Schemas, fixtures generated from the real tools, `contract.py`, which checks a rendered printout, `reference_render.py`, a minimal passing render, and `pick_slip.py`, the volunteer pick slip). Regenerate the fixtures with `python3 ui-contract/generate_fixtures.py path/to/data` after changing `outputs.py`.
- `evals/`: the eval harness (see below).
- `tools/triage_comments.py`: thin wrapper that runs the triage from the plugin's connector package.
- `sample-output/`: committed outputs on the sample data: `comment_triage.csv` (the triage) and `pick_slips.html` (the pick slip for the fixtures).
- `prototypes/`: superseded early work kept for reference (a browser review page and four pick list layouts). Not part of the plugin; see `prototypes/README.md`.

## Running the triage script

Plain Python 3, standard library only, no linter configured.

```bash
python3 tools/triage_comments.py path/to/impact-labs-december-2026/data sample-output/comment_triage.csv
```

The input data is not in this repo. It comes from `Houston-Claude-Community/impact-labs-december-2026` on GitHub (`data/p3_orders.csv`, `data/p3_order_lines.csv`, `data/p3_available_food_list.csv`; `ui-contract/generate_fixtures.py` and the pick list also read `data/p3_delivery_sheets.csv`). After changing rules, rerun and diff `sample-output/comment_triage.csv` to see the effect.

## Running the connector tests

```bash
python3 -m unittest discover -s order-review/connector/tests
ORDER_REVIEW_DATA=path/to/impact-labs-december-2026/data python3 -m unittest discover -s order-review/connector/tests
```

52 tests; 3 of them need `ORDER_REVIEW_DATA` (the full sample) and are skipped without it.

The evals in `evals/` import `order_review.tools` from `order-review/connector`; keep its function names and return shapes stable, or update the evals with them.

## How the approval rules are enforced

`order_review/workingfile.py` holds the working file. Change statuses: `auto` (Tier 1, applied, needs the batch `acknowledge_auto`), `acknowledged`, `proposed` (not applied), `approved`, `rejected`, `deferred`. `approve_working_file` needs the token from `request_signoff` for the current state; any edit changes the state token and so clears approval. Sync, receipts and pick lists require a current approval; pick lists also require `sync_check`. Don't add a code path that writes to Primarius or applies a non-Tier-1 change without `approve_change`.

## Evals

`evals/` holds a lightweight eval harness (stdlib only): `python3 evals/run.py`. It runs triage, approval-rule, invariant, redaction, UI-contract and session-trace evals (45 on main, all passing) against the plugin tools in `order-review/connector/order_review` if present, else against `evals/stub_tools.py`. `evals/live.py` optionally runs the skill against Claude with a scripted facilitator and grades the trace. See `evals/README.md`. Run the evals after changing the triage script, the tools or the approval flow.

## How the triage works

The logic lives in `order-review/connector/order_review/triage.py`.

`main()` loads the three CSVs, runs `detect()` on each order's comment, then `apply_impact()`, then sorts rows by tier, requested date, order number.

- **Tiers** (`TIERS`): 1 direct to order line, 2 needs one staff input, 3 change to existing lines, 4 not an order line (route). Defined in the docs; the code and docs must agree.
- **`norm()`** maps Spanish and shorthand (leche, galones, bxs, ...) to one vocabulary (rule R2) before any matching.
- **`detect()`** checks in a fixed order: Tier 4 routing (delivery instructions, questions), Tier 3 changes (only proposed if the targeted line actually exists on the order, otherwise flagged as a no-op, R4), Tier 1 item + quantity, Tier 2 item without quantity. Anything unmatched is "Unrecognized".
- **`stock_checks()`** is the R8 gate: cases available, agency limit, and no cost to partner. Failing any gate demotes a request from Tier 1 to Tier 2 with the reason in `staff_decides`.
- **Unit conversion (R7)**: milk (D2001) is 4 x 1 gal per case, and pickers pull single gallons, so the stated gallons are kept exactly (6 gal is 1.5 cases, never rounded up). `order_review/units.py` holds the items that split; every other item is whole cases.
- **`load()`** drops order lines whose `line_result` starts with "added by warehouse" or "placeholder", because the script rebuilds what staff keyed from comments.
- **`apply_impact()`** (R11): Tier 1/2 requests on open orders (Entered, Reviewed, Confirmed) competing for the same item are ranked by the order's `approx_lbs_ordered` (desc), then `placed_at`. Stated quantities are filled from `cases_available` in that order; a Tier 1 request left short drops to Tier 2.

Item codes are hardcoded (`ITEM_WORDS`, `RICE`, `PASTA_DEFAULT`, `OATS`, `M3000` produce box, `F5001/F5010/F5012` protein) and tuned to the two-week sample.

## Printed outputs

`order_review/outputs.py` builds receipts, the to-do list, the change log and pick lists, and writes `receipts.json`, `pick_lists.json` and `todo.json` in the shape of `ui-contract/schema/`. Pick lines carry `units`/`unit` for milk so it prints in gallons ("6 gal = 1 full case + 2 single gallons"). Pick list zones and layers (base, middle, top, non-food, forklift) come from `order-review/skills/stack-pallets/references/layers.md`. `ui-contract/pick_slip.py` renders the volunteer pick slip: two columns, plain item names, the catalog code in small grey text, and a star with "Added" or "Changed from N" on lines changed after the partner ordered. Render it with `python3 ui-contract/pick_slip.py > sample-output/pick_slips.html`. If you change the data shape, update the schemas, regenerate the fixtures and rerun the evals.

## Invariants from the spec

Keep these when changing the script or the docs; they are the core design constraints:

- Nothing changes an order automatically; every row is a proposal for staff (R9). Claude never writes to Primarius, only the SharePoint working file.
- Never invent an item not on the available-food list (R5), and never guess a quantity the partner didn't state (R6).
- Keep the original comment on every proposed line (R10).
- Never surface partner contact details.

The numbers quoted in the docs (237 commented orders, 269 requests, 87 Tier 1, etc.) come from the script's output. If you change detection logic, update the counts in both docs to match the new CSV.

## Writing style

Docs avoid em dashes; use colons, commas or parentheses instead.
