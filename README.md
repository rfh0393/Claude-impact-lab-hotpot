# Order Review: partner comments to order lines

**Team:** Hotpot
**Problem:** Partner ordering (Problem 3: AI-assisted order review)
**Built at:** Houston Claude Code Impact Lab, December 12, 2026

> **Latest demo video (88 seconds):** [watch on Google Drive](https://drive.google.com/file/d/1HF1L1txfBN2OlcF3wD43yQiYpF63C0y7/view?usp=sharing), or [download the mp4 from this repo](docs/demo-v3.mp4).
> This is the finalized version and supersedes the video linked in our original hackathon submission.

[![Demo video: Claude sorts 269 partner requests into four tiers](docs/img/demo-video-poster.png)](https://drive.google.com/file/d/1HF1L1txfBN2OlcF3wD43yQiYpF63C0y7/view?usp=sharing)

## In one line

A Claude plugin that lets the food bank's order facilitator turn partner order comments into correct order lines in one conversation, with the facilitator approving every change before anything goes back to Primarius.

## Who it's for

The **order facilitator** at the food bank: the staff member who reviews partner orders before the warehouse processes them, 48 hours before pickup or delivery.

Partners order in Primarius by picking listed items. Anything they can't find goes into a free-text comment box: "Need 8 gallons of milk", "leche 6 galones", "10 boxes produce", "cancel the oats", "any turkeys left?". Today the facilitator has to read every comment and key lines by hand, and most requests get lost. In the two-week sample, **only 35 of 112 item requests in comments became correct order lines, and all 35 were milk.** Produce went in as a 1-box placeholder even when the partner wrote "10 boxes", and eggs, bread, turkeys, diapers and protein never reached the packing list. 15 of 16 "cancel the oats" comments pointed at orders with no oats line.

With this plugin, the facilitator opens Claude, runs one command, and works through the requests easiest first. The clear ones are already done, and each of the rest needs one decision. Partners get what they actually asked for.

## What it does

Claude reads the day's order export, splits every comment into separate requests and sorts them into four tiers:

| Tier | Meaning | In the sample (269 requests from 237 comments) |
| --- | --- | --- |
| 1 | Clear item and quantity, in stock, within limits, free: added directly | 87 |
| 2 | Clear item, one missing input (quantity, which item, paid item) | 96 |
| 3 | Change to existing lines (cancel, swap), checked against the order | 48 |
| 4 | Not an order line (delivery notes, questions): routed to a person | 38 |

The facilitator reviews in the conversation: one batch acknowledgement for Tier 1, a value for each Tier 2 request ("give SO900399 6 cases of turkey"), approve or reject for Tier 3. The session ends with a **receipt per approved order**, a **to-do list** for anything that needs a call or a follow-up, a sync file for Primarius, and a **pick slip** per synced order that a first-shift volunteer can follow: two columns, plain item names, milk in gallons (6 gal is 1 full case + 2 single gallons, never rounded up), each pallet stacked base, middle, top, and a star on every line added or changed after the partner ordered.

## How to try it

You need Python 3 (standard library only) and [Claude Code](https://code.claude.com).

1. Clone this repo and get the Impact Lab sample data:
   ```bash
   git clone https://github.com/rfh0393/Claude-impact-lab-hotpot && cd Claude-impact-lab-hotpot
   git clone https://github.com/Houston-Claude-Community/impact-labs-december-2026
   ```
2. Set up a local folder that stands in for the SharePoint site:
   ```bash
   mkdir -p site && cp -r impact-labs-december-2026/data site/export
   ```
3. Start the connector (the stand-in for the SharePoint connector):
   ```bash
   cd order-review/connector && python3 -m order_review.mcp_server --root ../../site --http 8765
   ```
4. In another terminal, from the repo root, load the plugin and start a review:
   ```bash
   claude --plugin-dir order-review
   ```
   Then type `/order-review:review-orders` (or "review today's orders").

To check the rules without Claude:

```bash
python3 -m unittest discover -s order-review/connector/tests   # 52 unit tests (3 need ORDER_REVIEW_DATA)
python3 evals/run.py                                           # 45 evals
python3 tools/triage_comments.py impact-labs-december-2026/data sample-output/comment_triage.csv
python3 ui-contract/pick_slip.py > sample-output/pick_slips.html  # pick slips for the fixture orders
```

More detail: [`order-review/README.md`](order-review/README.md) (plugin and tools), [`evals/README.md`](evals/README.md) (evals), [`ui-contract/README.md`](ui-contract/README.md) (printed receipt, pick list and to-do data), [`docs/workflow-spec.md`](docs/workflow-spec.md) (the full workflow proposal).

## What's real and what's faked

**Works today:**

- The triage of all 269 comment requests in the sample into tiers, with item matching, Spanish and shorthand ("leche", "galones", "bxs"), unit conversion (gallons to milk cases, kept exact: 6 gallons is 1.5 cases) and stock, agency limit and cost checks. Output: [`sample-output/comment_triage.csv`](sample-output/comment_triage.csv).
- Impact ranking when several open orders compete for the same scarce item.
- The `review-orders` and `stack-pallets` skills and an MCP connector with the full tool set: read export, apply Tier 1, propose, approve, reject, defer, sign-off, sync check, receipts, to-do list, change log and pick lists.
- A data contract for the printed receipt, pick list and to-do list (JSON Schemas plus a checker for any template), and the volunteer pick slip built on it: [`sample-output/pick_slips.html`](sample-output/pick_slips.html).
- The approval rules are enforced in code, not only in the prompt. The connector refuses invented items, guessed quantities, changes without a source, changes to lines that aren't on the order, and sync, receipts or pick lists without a current sign-off.
- Partner phone numbers and emails are removed before Claude sees any data.
- 52 unit tests and 45 evals pass, including the full sample.

**Faked or stubbed for the demo:**

- **SharePoint is a local folder.** The connector reads and writes a folder on disk instead of a real SharePoint site. A pilot would run it behind the food bank's SharePoint or use a Microsoft 365 connector.
- **Primarius is not connected.** The "export" is the sample CSVs. Sync back produces an import file. Nothing is loaded into Primarius, and Claude never writes to it by design.
- **The R12 "changed since export" check** runs against a second, hand-edited copy of the export, not a live Primarius pull.
- **Item matching is keyword rules tuned to the two-week sample.** New phrasings fall to Claude to read in the conversation, which is less tested.
- **Business decisions are our guesses** until staff confirm them: whether eggs eggs ($7.25 a case) can be added without asking, how many produce boxes "120 families" means. See "Open decisions" in the spec.

**Data:** The Impact Lab sample data (orders Nov 30 to Dec 10, 2026), from [`impact-labs-december-2026/data`](https://github.com/Houston-Claude-Community/impact-labs-december-2026/tree/main/data); it is not copied into this repo. Small made-up fixtures for the tests and evals live in `evals/fixtures/` and `order-review/connector/tests/fixtures/`. All contact details in them are fake (555 numbers, example.com).

## How it works

The solution is a [Claude plugin](https://code.claude.com/docs/en/plugins/overview), not an app. There is no dashboard. The plugin has two skills, `review-orders` and `stack-pallets`, plus a connector:

- **The skill** is Claude's playbook. It covers three phases (triage, close out, sync check), the business rules, and how to show each tier. Claude reads the comments, explains each request, asks the facilitator for the one missing value, and turns plain-language instructions ("approve the rice-to-pasta swap on SO900402") into changes.
- **The `stack-pallets` skill** lays out each synced order as a pick list: walk Dry, then Cooler, then Freezer, stack each pallet base, middle, top, and keep whole-pallet items on the forklift. The layer for every item is one table the warehouse can correct.
- **The connector** holds the data and the guardrails. It runs the first-pass keyword triage, keeps a working copy of the orders, and refuses any change that breaks a rule. Even if Claude misreads something, it cannot add an item that isn't on the available-food list, guess a quantity, or sync without the facilitator's sign-off.
- **Every change carries its source**: the partner's comment, the facilitator's prompt, or a call-in. The receipts show exactly why each line is there.

## Repo layout

| Path | What's there |
| --- | --- |
| [`order-review/`](order-review/) | The plugin: skills, `.mcp.json`, the connector prototype and its tests, and the Microsoft 365 setup guide |
| [`ui-contract/`](ui-contract/) | Schemas, fixtures and checker for the printed receipt, pick list and to-do list, plus the pick slip renderer |
| [`evals/`](evals/) | Offline evals for triage, approval rules, invariants, redaction, the UI contract and session traces; optional live run |
| [`docs/`](docs/) | The workflow spec, the triage rules, the submission answers and the demo video script |
| [`tools/triage_comments.py`](tools/triage_comments.py) | Runs the triage on a data folder and writes the CSV |
| [`sample-output/`](sample-output/) | The triage CSV and the pick slips for the sample, committed so you can read them without running anything |
| [`prototypes/`](prototypes/) | Superseded early work (a browser review page, four pick list layouts), kept for reference |

## What the food bank would need to use this

- **A daily export from Primarius** of orders, order lines and the available-food list to a SharePoint folder, by the facilitator or a scheduled bot, before the 48-hour cutoff.
- **A SharePoint connector in Claude** that can read that folder and write a working folder, either their existing Microsoft 365 connector or this one hosted as a remote MCP server.
- **A way to load the sync file into Primarius:** an import, a bot, or someone keying the approved changes.
- **One facilitator** who runs the review each day in Claude (chat, Cowork or Claude Code).
- **Answers to the staff decisions** listed in the spec (paid items, families-to-boxes, which pasta replaces rice).

## What we'd build next

1. Connect to a real SharePoint site and run one day's orders as a dry run, comparing what Claude produces with what the warehouse actually packed.
2. Re-check stock at sync time, not only at export: 62 listed lines in the sample were cut for "not enough on hand at processing".

## Team

- [Karrie Cheng](https://www.linkedin.com/in/karrie-c-8a059b1a/)
- [Sarang Patel](https://www.linkedin.com/in/sarangpatel1/), workflow spec
- [Tanya Sokhina](https://www.linkedin.com/in/tanya-sokhina-86b702229/)
- [Ray Hernandez](https://www.linkedin.com/in/ray-hernandez-2013a092/)
