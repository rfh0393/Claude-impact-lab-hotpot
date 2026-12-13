# Problem 3 spec: AI-assisted order review

Dec 12, 2026 · Sarang Patel

## Summary

A Claude plugin, run by the facilitator in Claude, turns partner order comments into order changes in a SharePoint copy of the orders. That copy syncs back to Primarius and prints as a warehouse pick list. This is a workflow proposal, not a finalized implementation.

**Problem.** Partners order in Primarius by selecting listed items, and type anything they cannot find into a comment box, such as "I want chicken." Comments often have no quantity and no exact match, so most never become order lines: only 35 of 112 item requests did.

**Proposal.** The orders and the available-food list are exported from Primarius to SharePoint. A Claude plugin connected to SharePoint sorts every comment request into four tiers, applies the clear ones (Tier 1) to a working copy of the orders, and makes the other changes when the facilitator asks. Once the facilitator approves, the working copy syncs back to Primarius, and each order prints as a pick list laid out for building pallets.

**No dashboard.** The whole solution is a [Claude plugin](https://code.claude.com/docs/en/plugins/overview): skills that hold the triage playbook, plus a SharePoint connector. The facilitator reviews and approves everything in a conversation with Claude, and the session ends with a receipt for each approved order and a to-do list for anything that still needs follow-up. See [Working in the Claude conversation](#working-in-the-claude-conversation).

## How comments are handled today

Only 35 of 112 item requests in comments became correct order lines, and all 35 were milk. These are orders the warehouse already processed.

| Outcome today | Requests | What happened |
| --- | --- | --- |
| Correct order line | 35 | All milk. |
| Placeholder line | 27 | Produce entered as 1 box, 1 lb, even when the partner wrote "10 boxes". |
| Never reached the packing list | 50 | Eggs, bread, turkeys, diapers and protein. |
| **Total** | **112** |  |

Change requests often point at nothing: 15 of the 16 "cancel the oats" comments are on orders with no oats line.

Source: [p3\_orders.csv](https://github.com/Houston-Claude-Community/impact-labs-december-2026/blob/main/data/p3_orders.csv), p3\_order\_lines.csv and p3\_available\_food\_list.csv in the [Impact Lab data](https://github.com/Houston-Claude-Community/impact-labs-december-2026/tree/main/data), orders placed Nov 30 to Dec 10, status as of Dec 11. 237 of 325 orders have a comment, which split into 269 separate requests.

## Goals and non-goals

The step succeeds if comment requests reach the warehouse as correct order lines before processing, 48 hours out, with the facilitator signing off on every change.

**Goals**

- Turn each comment request into a proposed order line, matched to the available-food list.
- Apply clear requests (Tier 1) without manual keying.
- Let the facilitator make every other change, including call-in changes and cancels, by prompting Claude.
- Sync the approved orders back to Primarius, so it stays the system of record.
- Print a pick list per order that volunteers can pick from and build pallets with, in one pass.
- Add no steps for partners and as few as possible for staff.

**Non-goals**

- Claude never writes to Primarius directly; it edits only the SharePoint working file.
- No change to how partners place orders or to the order form.
- No replacement of Primarius.
- No automated messages to partners; follow-ups go through staff.
- No partner contact details in the review.

## Terms and roles

| Term or role | Meaning in this spec |
| --- | --- |
| Primarius | The ordering system partners use. The system of record for orders. |
| Order | A partner's request for one pickup or delivery. |
| Order line | One item on an order, with a quantity in cases. |
| Comment request | One ask found in an order's comment box. A comment can hold several. |
| Request, swap, open question | A comment that adds an item, replaces an item on the order, or needs a staff answer first. |
| SharePoint export | The orders, order lines and available-food list copied out of Primarius, by the facilitator or a scheduled bot. |
| Working file | Claude's editable copy of the orders in SharePoint. All changes land here first. |
| Change log | One row per change Claude makes to the working file: what, why, from which comment or prompt. |
| Sync back | Loading the approved working file into Primarius. |
| Pick list | The printed sheet volunteers pick from, one per order. |
| Claude plugin | The installable package for this workflow: the order review skills plus the SharePoint connector. |
| Skill | The plugin's playbook, `review-orders`: the instructions and rules Claude loads when the facilitator runs it by name or asks to review orders. |
| Facilitator (program staff) | Runs the plugin, prompts changes, takes call-ins, and approves the working file before sync. |
| Warehouse volunteers | Pick from the pick list and build the pallets. |

## System and data flow

![System and data flow: 5 lanes, 9 steps](img/problem-3-workflow.png)

Orders move from Primarius to SharePoint, where Claude and the facilitator change them, and back to Primarius only after the facilitator approves. The pick list prints from the approved orders.

1. **Partners order in Primarius.** They select listed items and use the comment box for anything else.
2. **Orders are exported to SharePoint.** The facilitator, or a scheduled bot, exports the orders, order lines and the available-food list. Phone numbers and emails are voided as the files land, before Claude reads them.
3. **Claude triages the comments.** It splits each comment into requests and sorts them through the seven checks into four tiers.
4. **Claude applies Tier 1 to the working file.** Clear requests become order lines, each logged with the comment it came from.
5. **The facilitator prompts the rest.** Tier 2 quantities, Tier 3 swaps and cancels, and changes partners call in. Claude makes each edit and logs it.
6. **The facilitator approves, and the file syncs back.** The approved working file is loaded into Primarius.
7. **Pick lists print.** One per order, grouped by pallet, for volunteers to pick and build pallets.

## The Claude plugin

The solution ships as one [Claude plugin](https://code.claude.com/docs/en/plugins/overview), `order-review`. A plugin is a folder of components that Claude installs and loads as a unit. This one holds a single skill (the playbook) and a SharePoint connector (the data). The facilitator runs one thing, and the skill carries the session from triage to sync. The plugin reads the export, writes only to SharePoint, and never touches Primarius.

**Components**

| Component | What it does |
| --- | --- |
| `review-orders` skill | The whole playbook, run as `/order-review:review-orders` or by asking "review today's orders". It works in three phases, each starting when the one before finishes. |
| SharePoint connector | A remote MCP server, listed in the plugin's `.mcp.json` by its `https://` URL, that reads the export folder and writes the working file, change log, receipts, to-do list and pick lists. The skill uses it; the facilitator never calls it directly. |

| Phase | What the skill does | Ends when |
| --- | --- | --- |
| 1. Triage | Reads the export, sorts every comment through the seven checks, applies Tier 1 to the working file, then walks the facilitator through Tiers 1 to 4 in the conversation. | Every request is approved, rejected or deferred. |
| 2. Close out | Writes the receipts, the to-do list and the change log summary, and marks the working file approved. | The facilitator confirms the receipts. |
| 3. Sync check | Compares the working file with a fresh Primarius export and holds back orders that changed since (R12). Prints pick lists for the rest. | Every order is synced or listed as held. |

The facilitator can stop after any phase and pick up later; the working file and change log in SharePoint hold the state.

The business rules (R1 to R12), the item and unit tables, and the receipt and to-do list formats live as reference files inside the `review-orders` skill. When the food bank answers an open decision, such as paid eggs or families to boxes, the change is a one-line edit to a reference file and a new plugin version.

**Layout**

```text
order-review/
├── .claude-plugin/
│   └── plugin.json          name, version, description
├── .mcp.json                SharePoint connector (remote https URL)
└── skills/
    └── review-orders/
        ├── SKILL.md         playbook: phases, checks, tiers, behavior rules
        └── references/
            ├── rules.md     R1 to R12
            ├── items.md     comment words to item codes, case sizes
            └── formats.md   receipt, to-do list, change log, pick list
```

### Voiding contact details

Phone numbers and emails are removed before a model ever touches the data, by a plain function at the SharePoint level, not by the skill or the prompt. The export step runs it on the three files as they land in SharePoint, and the connector runs the same function again whenever it reads them, so a missed step still leaves Claude with clean rows.

- **Contact columns are dropped:** any column for a phone, email, contact name or address.
- **Contacts inside text are voided:** a phone number in any common layout (713-555-0199, (713) 555-0199, 713.555.0199, 7135550199, +1 713 555 0199, with or without an extension) becomes `[phone removed]`, and an email becomes `[email removed]`. Order numbers, dates, times and quantities are left alone.
- **Changed rows are flagged:** `contact_redacted` is yes on a row whose text had a contact voided, so staff can see that something was voided without seeing what. The step also writes a report with counts only.
- **R10 keeps the cleaned comment.** Staff who need the number look it up in Primarius, outside the review.

In the prototype this is `order_review/redact.py` (`python3 -m order_review.redact <raw> <clean>`). On the two-week sample it voids nothing: no comment carries a phone number or email.

**With Claude's Microsoft 365 connector.** That connector returns a file's text straight to the model and searches every site the signed-in user can open, so it cannot redact and cannot be pointed at one folder. Redaction then has to happen before the file is anywhere a facilitator can open: the raw export lands in a restricted SharePoint location only the export job can read, the export step writes the clean files plus a `manifest.json` (redacted, with a hash per file) to the Order Review site, Claude reads the manifest before the CSVs, and the connector refuses any file that does not match it. The SharePoint permissions are the safeguard, so the setup ends with a test that a facilitator's Claude cannot find a planted raw file. See [`order-review/SETUP-M365.md`](../order-review/SETUP-M365.md).

**Why this shape**

- **Runs where the facilitator already works.** Skills and connectors load in Claude chat, Cowork and Claude Code alike, so the facilitator can use the Claude app they have. Nothing to host.
- **Remote connector, not a local server.** A local MCP server would not run in Claude chat; a connector referenced by URL works everywhere.
- **No hooks or bundled executables.** Hooks are skipped in chat, and a plugin with a `bin/` folder cannot be installed on claude.ai, so the plugin is one skill and a connector only.
- **One install for the team.** The food bank adds the plugin once, from claude.ai Customize > Plugins (upload the folder or a `.zip`) or from a marketplace repo the organization controls, and every facilitator gets the same rules and version.

**Reads from SharePoint**

- Orders: one row per order, with status, requested date, the comment box and approximate pounds.
- Order lines: the items and cases on each order, with storage (dry, refrigerated or frozen).
- Available-food list: cases left after open orders, pounds per case, agency limits and cost to the partner.
- No partner contact details; Claude does not need them. See [Voiding contact details](#voiding-contact-details).

**Writes to SharePoint**

- **Working file:** the orders with Tier 1 lines applied and every prompted change made. Original lines are kept; added lines are marked as from a comment or a call.
- **Receipts:** one per approved order, listing what was added or changed and why.
- **To-do list:** everything that could not be settled in the session, such as Tier 4 delivery notes, open questions and requests waiting on a partner, each with a suggestion to call the partner agency.
- **Change log:** one row per change, with the order, the line before and after, the rule or prompt behind it, and the time.
- **Pick lists:** one per approved order, laid out as in the pick list section below.

The review queue itself is not a file: Claude presents each tier in the conversation, as described in [Working in the Claude conversation](#working-in-the-claude-conversation).

**Behavior rules**

- Never write to Primarius; changes reach it only through the approved sync.
- Never invent an item that is not on the available-food list.
- Never fill in a quantity the partner did not state; leave it for staff.
- Never drop a partner's original line. A swap or cancel stays a proposal until the facilitator approves it.
- Keep the original comment, or the facilitator's prompt, beside every change.
- Never show partner contact details such as names, phone numbers or emails. They are voided at the SharePoint level before Claude reads anything.

## How each request is sorted

Every request is split and normalized (R1, R2), then goes through the same seven checks in order, and the first one it fails sets its tier. On the sample data, 87 of 269 requests (32%) clear every check.

![Request sorting: 7 checks, 4 tiers](img/problem-3-request-sorting.png)

Check 5 is a conversion, not a gate: milk comes 4 gallons to a case, so 6 gallons becomes 2 cases (8 gallons). Tier 1 lines go straight into the working file; nothing reaches Primarius or the pick list until the facilitator approves the file.

The tiers follow the review order of requests, then swaps, then open questions. Tiers 1 and 2 are requests, Tier 3 holds swaps and other changes to existing lines, and Tier 4 holds questions and delivery notes. Requests come first because they add lines without changing what the partner already chose.

| Tier | Category | Requests | Example comment |
| --- | --- | --- | --- |
| 1 | Milk, quantity stated | 55 | "Leche 6 galones" |
| 1 | Produce boxes, count stated | 32 | "10 boxes produce" |
| 2 | Turkeys, no quantity | 21 | "Any turkeys left for holiday distribution?" |
| 2 | Eggs, no quantity | 17 | "Need eggs" |
| 2 | Diapers, no quantity | 17 | "Do you have any diapers?" |
| 2 | Bread, no quantity | 15 | "Please add bread if you have it" |
| 2 | Produce sized by families | 13 | "Produce for 120 families" |
| 2 | Vague item (protein) | 13 | "more protein please, ran out early last week" |
| 3 | Swap one item for another | 18 | "Can we swap the rice for pasta?" (9 have no rice line) |
| 3 | Cancel a line | 16 | "Cancel the oats line please" (15 have no oats line) |
| 3 | Repeat a previous order | 10 | "Same as last week" |
| 3 | Storage conflicts with order | 4 | "No freezer space this week" |
| 4 | Question about an item | 16 | "How big is the MIXED GOODS pallet?" |
| 4 | Delivery: call ahead | 9 | "Call me before delivery" |
| 4 | Delivery: time window | 9 | "Volunteers leave at noon, before 11" |
| 4 | Storage note, no conflict | 4 | "Freezer is full this week" |

Row-by-row output, with each request's pounds and impact rank: [`output/comment_triage.csv`](../output/comment_triage.csv).

## Business rules

The seven checks run on twelve rules: R1 to R10 come from the comment triage rules, R11 adds the impact tie-break, and R12 covers sync. Claude does the reading (R1, R2, R5) so new phrasings work; the gates (R4, R6, R7, R8, R11) stay fixed checks against the export.

| # | Rule | What it does | Where in the flow |
| --- | --- | --- | --- |
| R1 | Split | One comment can hold several requests: "milk 6 gal, produce 4 boxes" becomes two. 32 comments carry two requests. | Before check 1 |
| R2 | Normalize | Map Spanish and shorthand to one vocabulary: leche to milk, galones to gal, bxs to boxes. 23 milk requests are in Spanish. | Before check 1 |
| R3 | Route non-order text first | Delivery instructions go to the delivery sheet; questions go to the facilitator. No order line. | Check 1 |
| R4 | Check before changing | A swap, cancel or "no frozen" request becomes a proposal only if the line it refers to is on the order; otherwise it is flagged as a no-op. | Check 2 |
| R5 | Match to one listed item | Match only to the available-food list. One match: propose it. Several: rank candidates by impact (R11) for staff. None: not available. | Check 3 |
| R6 | Never guess a quantity | Use the number the partner wrote. None, or a need like "120 families": leave cases blank for staff. | Check 4 |
| R7 | Convert to cases, no rounding | Milk is 4 x 1 gal a case, and pickers pull single gallons, so 6 gal is 1.5 cases (1 case plus 2 gallons). Show the gallons on the line and the pick list. | Check 5 |
| R8 | Inventory gates | The line must fit cases available and the agency limit, and be free to the partner; otherwise Tier 2 with the reason. | Check 6 |
| R9 | Facilitator signs off | Claude applies Tier 1 and makes prompted changes in the working file; the facilitator approves the whole file before sync. | Before sync |
| R10 | Keep the source on every change | The original comment (after contact details are voided), or the facilitator's prompt, rides with each change in the change log. | Every change |
| R11 | Break ties by impact | When requests compete for scarce stock, or one request matches similar items, favor the one that feeds more people, using pounds as the proxy. | Checks 3 and 7 |
| R12 | Write back only by sync | Claude never writes to Primarius. The approved working file is loaded in one sync, and orders changed in Primarius since the export are flagged, not overwritten. | Sync back |

Full rule text and counts: [`comment-triage-rules.md`](comment-triage-rules.md).

## Breaking ties by impact

When two requests are otherwise equal, fill the one that feeds more people first. The exports don't record people fed, so pounds ordered stands in for it.

**Proxy.** Impact = the order's approximate pounds (\`approx\_lbs\_ordered\` in the orders export, 149 to 11,554 lb, median 1,090). A partner that orders more pounds is serving more people.

| Tie | When it happens | Rule (R11) |
| --- | --- | --- |
| Competing requests for scarce stock | More cases are requested than are available, for example 21 turkey requests | Check 7: rank the competing requests by pounds ordered, largest first, and fill each in full until stock runs out. A request left short goes to Tier 2 with what is left. |
| Similar items for one request | One comment matches several listed items, for example "protein" fits three frozen proteins | Check 3: list the candidates that pass R8 by pounds per case, largest first, so staff see the most food per case at the top. Staff still pick. |

**On today's stock, every stated quantity fits.** `cases_available` is cases left after open orders, and comment requests on open orders ask for less than that:

| Item | Requests on open orders | Cases asked | Cases left |
| --- | --- | --- | --- |
| Milk 1 gal | 45 | 90 | 204 |
| Mixed produce box | 39 | 210 (12 more sized by families) | 295 |
| Turkey, frozen | 20 | not stated | 122 |
| Bread | 14 | not stated | 266 |
| Eggs 15 dz | 15 | not stated | 83 |
| Diapers | 14 | not stated | 79 |
| Protein, frozen | 11 | not stated | 177 |

Ties come from the quantities staff set in Tier 2. At 8 turkey cases each, 122 cases fill the 15 largest orders in full, the 16th (536 lb) gets 2, and the 4 smallest get none; at 6 each, all 20 fit. The ranking is already computed for all 158 requests on open orders, so staff see it while they set quantities.

Turkey requests ranked by impact (top and bottom of 20):

| Rank | Order | Pounds on order | Comment |
| --- | --- | --- | --- |
| 1 | SO900399 | 4,058 lb | "Turkeys? Holiday distribution coming" |
| 2 | SO900286 | 3,371 lb | "Any turkeys left for our holiday distribution" |
| 3 | SO900732 | 3,099 lb | "Any turkeys left for holiday distribution?" |
| 19 | SO900773 | 286 lb | "Any turkeys left for holiday distribution?" |
| 20 | SO900640 | 240 lb | "Turkeys left?" |

**Guardrails**

- The pounds behind each ranking show beside the proposed line, so staff see why one partner came first.
- Staff can reorder or split the stock; R9 still applies.
- Equal pounds: the earlier-placed order goes first.
- Ranking only compares requests for the same item or item group; it never changes what a partner asked for.

## Facilitator prompts and sync back

The facilitator works the review queue in tier order by prompting Claude in plain language, then approves the working file for sync. Tier 1 can be checked in one pass; Tier 2 needs one field; Tier 3 needs the existing line checked; Tier 4 is routed, not added to the order.

| What comes up | Example prompt | What Claude does |
| --- | --- | --- |
| Check Tier 1 | "Show me the Tier 1 lines you added today." | Lists each added line beside its comment, for a quick scan. |
| Tier 2: set a quantity | "Give SO900399 6 cases of turkey." | Adds the line, rechecks stock and impact rank, and logs it. |
| Tier 3: approve a swap | "Approve the rice-to-pasta swap on SO900402." | Removes the 5 cases of rice, adds 5 cases of assorted pasta, and logs both. |
| Tier 3: close no-ops | "Close the cancel-oats requests that have no oats line." | Marks them closed; no line changes. |
| Call-in change | "P-044 called about SO900148: add 2 cases of eggs." | Makes the change, marks it as from a call, and logs it. |
| Reject | "Don't add bread to SO900156." | Leaves the order as is; the comment stays in the log. |
| Ready to sync | "Summarize every change by order, then mark the file approved." | Summarizes the change log, marks the working file approved for sync, and produces the receipts and the to-do list. |

**Sync back.** The approved working file is loaded into Primarius in one sync (R12). Before it loads, Claude compares each order with a fresh Primarius export: an order changed in Primarius since the first export, for example by a partner edit, is held back and listed for the facilitator, not overwritten.

**Timing.** Every change has to be synced before the warehouse processes orders, 48 hours before the requested date. Pick lists print only from synced orders.

## Working in the Claude conversation

The solution is a Claude plugin, not an app. There is no separate dashboard to build, host or learn: the facilitator opens Claude, runs `/order-review:review-orders`, and the whole review happens in the conversation.

**All the reasoning happens in Claude.** The `review-orders` skill reads the SharePoint export and audits the orders against the available-food list. It triages every comment, matches items, converts units, checks stock, limits and cost, and ranks competing requests by impact. It then walks the facilitator through the results one tier at a time, easiest first.

| Tier | What Claude shows | What the facilitator does |
| --- | --- | --- |
| 1 | The lines it added, each beside its comment, in one list | Acknowledges them in one reply, or pulls out any line that looks wrong |
| 2 | Each request with the matched item and the one missing field (quantity, or which item) | Answers with the missing value, or rejects the request |
| 3 | Each existing line next to the proposed change, with the no-ops grouped together | Approves or rejects each change, and closes the no-ops in one reply |
| 4 | Delivery notes and questions, grouped by who acts on them | Acknowledges them; they move to the to-do list |

Tier 1 is an acknowledgement, not a review: the checks have already passed, so the facilitator only confirms. Judgment is spent on Tiers 2 and 3.

**What the session produces.** Once every request is approved, rejected or deferred, the skill moves to close-out and produces two outputs.

- **Receipts, one per approved order.** Each receipt lists the order's lines, marks the ones added or changed with the comment or prompt behind them, and gives total cases and pounds. The receipts are the record of what the facilitator approved, and they match what syncs back to Primarius.
- **To-do list, when anything is left open.** One item per request that could not be turned into an order line in the session: a partner who has to confirm a paid item or a quantity, a question only the partner can answer, a delivery note for transportation, or an order held back at sync. Each item names the order, what is needed and who acts. No contact details.

Rejected requests are not added to any order. They stay in the change log, and if the partner needs to hear back, they also go on the to-do list.

**Example receipt: SO900143** (P-035, delivery Dec 7, 08:30)

| Item | Description | Cases | Line lb | Source |
| --- | --- | --- | --- | --- |
| D2001 | MILK 1 GAL ASST | 2 | 70 | Added from comment "Need 8 gallons of milk": 8 gal |
| M3000 | MIXED PRODUCE BOX | 10 | 300 | Added from comment "10 boxes produce" |
| | 9 listed lines, unchanged | | 1,872 | Partner's order |

Order total: 11 lines, 2,242 lb. Nothing left open for this order, so it adds nothing to the to-do list.

## Pick list for the warehouse

Each synced order prints as one pick list, grouped by pallet and sorted heaviest case first, so volunteers pick each pallet in one pass with heavy cases on the bottom. This layout is a proposal to confirm with the warehouse.

**Layout**

- **Header:** order number, partner ID, requested date, pickup or delivery, and the time the partner chose. No contact details.
- **One block per pallet:** dry first, then refrigerated, then frozen, so cold food leaves the cooler last.
- **Within a block:** heaviest case first, with a tick box, item code, description, cases, pounds per case and line pounds.
- **New lines marked:** lines added from a comment or a call say so, so volunteers know they are new.
- **Totals:** pounds per pallet and per order, to check against the scale.
- **Print order:** by requested date and time, the order trucks and pickups leave in.

**Example: SO900143** (P-035, delivery Dec 7, 08:30). Comment: "Need 8 gallons of milk, 10 boxes produce." Today this order went out with milk added by hand and produce as a 1 box, 1 lb placeholder.

Dry pallet: 4 lines, 536 lb

| Done | Item | Description | Cases | lb per case | Line lb | Note |
| --- | --- | --- | --- | --- | --- | --- |
| ☐ | P1108 | ONIONS YELLOW 50# | 1 | 50 | 50 |  |
| ☐ | V8005 | JUICE ASST | 8 | 34 | 272 |  |
| ☐ | G7040 | CANNED VEG ASST | 8 | 24 | 192 |  |
| ☐ | G7041 | TEFAP GREEN BEANS CAN | 1 | 22 | 22 |  |

Refrigerated pallet: 7 lines, 1,706 lb

| Done | Item | Description | Cases | lb per case | Line lb | Note |
| --- | --- | --- | --- | --- | --- | --- |
| ☐ | M5500 | PRODUCE MIXED PALLET | 1 | 900 | 900 | Full pallet; load as is |
| ☐ | P1160 | CABBAGE | 2 | 50 | 100 |  |
| ☐ | P1120 | APPLES ASST | 5 | 40 | 200 |  |
| ☐ | D2001 | MILK 1 GAL ASST | 2 | 35 | 70 | From comment: 8 gal |
| ☐ | M3000 | MIXED PRODUCE BOX | 10 | 30 | 300 | From comment: 10 boxes |
| ☐ | B3010 | TORTILLAS ASST | 2 | 18 | 36 |  |
| ☐ | P1171 | BERRIES ASST CLAMSHELL | 10 | 10 | 100 |  |

Order total: 2,242 lb, of which 370 lb come from the comment. The listed lines alone match the order's 1,872 lb in the export.

## Open decisions

Printing is settled: pick lists print from synced orders. The rest needs answers before a pilot.

**For food bank staff**

- [ ] **Tier 1 without asking.** Is it fine for Claude to apply Tier 1 lines to the working file, with the facilitator checking them before sync?
- [x] **Milk rounding.** Decided: no rounding. 6 gallons is 1.5 cases; pickers pull single gallons from a case.
- [ ] **Families to boxes.** How many produce boxes should "120 families" mean? A fixed number would move 13 requests into Tier 1.
- [ ] **Paid items.** Can eggs, which cost the partner $7.25 a case, be added from a comment without asking the partner?
- [ ] **Which pasta.** When a partner swaps out rice, does the free assorted pasta or the paid spaghetti replace it?
- [ ] **Impact measure.** Whole order pounds or pounds in the same food group? Rank per order or per partner (P-068 asks for turkeys on three open orders)? Should every competing partner get at least one case first?
- [ ] **Turkeys and freezers.** Should a turkey request check whether the partner wrote "no freezer space" on the same order?
- [ ] **Cancel with no line.** When a partner cancels a line that is not on the order, do they need to hear back?

**For the build**

- [ ] **Who runs it, and when.** Which facilitator runs the plugin each day, and when, so everything syncs 48 hours before the requested date?
- [ ] **SharePoint connector.** Proposed: Claude's Microsoft 365 connector, read only, for reading the clean exports, with the plugin's own connector writing the working file and outputs to a synced Working folder ([`order-review/SETUP-M365.md`](../order-review/SETUP-M365.md)). To confirm with MCFB: their Claude plan and Entra admin, the Order Review site and a restricted location for raw exports that facilitators cannot open, and who owns the export and redaction job.
- [ ] **Where facilitators run it.** Claude chat, Cowork or Claude Code? All three load the plugin; the choice decides who installs it and how.
- [ ] **Export.** Facilitator or scheduled bot? How often, and in what file format and SharePoint folder?
- [ ] **Sync back.** Does Primarius take an import file, does a bot enter the changes, or does someone key them? Who presses go?
- [ ] **Edits after export.** When a partner changes an order in Primarius after the export, does the working file reload that order, or does the facilitator merge it by hand?
- [ ] **Pick list locations.** Can the warehouse supply bin or aisle locations, so each block sorts by walking path as well as weight?
- [ ] **Partner contacts.** Claude suggests a call for each open question but shows no contact details. Where do staff look up the partner's contact, and what happens if there is no answer before processing?
- [ ] **Open question lead time.** Questions are reviewed last but are the only type that needs a partner reply. Should those calls go out as soon as Claude flags them?

## Next steps for a pilot

The triage rules have run on two weeks of real orders; next is packaging the plugin, wiring it to SharePoint and running one live cycle end to end.

1. Done: sorted all 269 comment requests from Nov 30 to Dec 10 into tiers, with impact ranks.
2. Get the staff decisions above and update the rules to match.
3. Set up the export to a SharePoint folder, package the `order-review` plugin with the SharePoint connector, and install it for the facilitators.
4. Dry run: Claude builds the working file, change log, receipts, to-do list and pick lists for one day's orders; nothing syncs. Compare with what the warehouse actually packed.
5. Pilot one live cycle: facilitator prompts and approves, the file syncs to Primarius before the 48-hour cutoff, and volunteers pick from the new pick lists.
6. Rerun check 7 at sync time, not only at export: 62 listed lines were cut for "not enough on hand at processing" in this sample.
