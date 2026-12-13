# Comment box triage: business rules flow

Dec 12, 2026 · Draft for Problem 3 (partner ordering)

## Summary

Most comment box requests can be sorted by a few fixed rules before anyone reads them, so staff spend their time on the ones that need judgment.

- **237 of 325 orders** (73%) have a comment. Splitting compound comments ("8 gal milk, 10 boxes produce") gives **269 separate requests**.
- **87 requests (32%) translate straight into order lines**: a named item, a stated quantity, in stock, no cost to the partner. These can be bulk approved.
- **96 (36%) are one field away**: the item is clear but the quantity is missing or is a need ("produce for 120 families").
- **48 (18%) change lines already on the order**: swaps, cancels, "same as last week", "no freezer space". Most of these turn out to have nothing to change.
- **38 (14%) are not order lines at all**: delivery instructions and questions. They need routing, not keying.

**Why it matters.** On orders the warehouse already processed, 112 comment requests named an item. Only 35 became correct order lines (all milk). 27 produce requests became a placeholder line of quantity 1, 1 lb, even when the partner wrote "10 boxes". The other 50 (eggs, bread, turkeys, diapers, protein) never reached the packing list.

Source: `p3_orders.csv`, `p3_order_lines.csv` and `p3_available_food_list.csv` from the Impact Lab data, Nov 30 to Dec 10. Full row-by-row output: [`sample-output/comment_triage.csv`](../sample-output/comment_triage.csv).

## The flow

Every request passes the same gates in the same order. The first gate it fails sets its tier.

```mermaid
flowchart TD
    A["Order comment box"] --> B["R1-R2: Split into requests,<br/>normalize Spanish and shorthand"]
    B --> C{"R3: Delivery instruction<br/>or a question?"}
    C -- yes --> T4["Tier 4: Route<br/>delivery sheet note or facilitator reply"]
    C -- no --> D{"R4: Changes a line already<br/>on the order?"}
    D -- yes --> E{"Target line exists<br/>on this order?"}
    E -- yes --> T3["Tier 3: Propose the change<br/>staff approves each one"]
    E -- no --> T3n["Tier 3: Flag no-op<br/>staff closes or asks partner"]
    D -- no --> F{"R5: Matches exactly one item<br/>on the Available Food List?"}
    F -- "none" --> NA["Not available: no line,<br/>staff tells partner"]
    F -- "several" --> T2a["Tier 2: staff picks the item"]
    F -- one --> G{"R6: Quantity stated<br/>in countable units?"}
    G -- "no, or a need<br/>like 120 families" --> T2b["Tier 2: staff sets cases"]
    G -- yes --> H["R7: Convert to cases,<br/>keep exact gallons"]
    H --> I{"R8: In stock, under agency limit,<br/>no cost to partner?"}
    I -- no --> T2c["Tier 2: staff resolves the gate"]
    I -- yes --> T1["Tier 1: Direct to order line<br/>bulk approve"]
    T1 --> Z["Approved lines added,<br/>packing list regenerated"]
    T2a --> Z
    T2b --> Z
    T2c --> Z
    T3 --> Z
```

## Business rules

| # | Rule | What it does | Why |
| --- | --- | --- | --- |
| R1 | Split | One comment can hold several requests. Split on item mentions, so "milk 6 gal, produce 4 boxes" becomes two requests. | 32 comments carry two requests. |
| R2 | Normalize | Map Spanish and shorthand to one vocabulary: leche to milk, galones to gal, seis to 6, familias to families, bxs to boxes. | 23 milk requests are in Spanish. |
| R3 | Route non-order text first | Delivery instructions ("call first", "before 11") go to the delivery sheet. Questions ("how big is the MIXED GOODS pallet?") go to the facilitator. No order line. | Keeps them off the order review queue and puts them where drivers and staff act on them. |
| R4 | Check before changing | A swap, cancel or "no frozen" request only becomes a proposal if the line it refers to is on the order. Otherwise flag it as a no-op. | 15 of 16 "cancel oats" orders have no oats line; 9 of 18 rice swaps have no rice line. |
| R5 | Match to one listed item | Match only to the Available Food List. One match: propose it. Several: list candidates for staff. None: flag as not available. Never invent an item. | Partners write "protein" or "meat", which fits 3 to 4 listed items. |
| R6 | Never guess a quantity | Use the number the partner wrote. If there is none, or it is a need ("120 families"), leave cases blank for staff. | Matches the spec rule; "120 families" needs a food bank sizing rule. |
| R7 | Convert units to cases, no rounding | Milk is 4 x 1 gal per case, so 8 gal is 2 cases and 6 gal is 1.5 cases (1 full case plus 2 single gallons). Show both on the line. | Staff used to enter every 6 gal request as 2 cases (8 gal). Decided Dec 12: pickers pull single gallons from a case, so the partner gets what they asked for and the extra milk goes to other partners. 35 of the 55 milk requests are 6 gal. |
| R8 | Inventory gates | The line must fit cases available and the agency limit, and be no cost to the partner. A line that fails any gate drops to Tier 2 with the reason. | Eggs cost $7.25 a case; pasta has a 6 case limit; turkeys are frozen. |
| R9 | Staff approve everything | Claude proposes; staff approve, edit, reject or clarify. Nothing changes an order on its own. | Food bank rule: a person approves anything that goes out. |
| R10 | Keep the comment on every line | Each proposed line carries the original comment, with phone numbers and emails already voided, so staff can check the reading at a glance. | Fast review and an audit trail, without contact details. |
| R11 | Break ties by impact | When requests compete for scarce stock, fill them by pounds ordered on the partner's order, largest first; a request left short goes to Tier 2. When one request matches similar items, list candidates by pounds per case. Equal pounds: earlier order first. | Impact is people fed; `approx_lbs_ordered` on the order is the proxy until the exports record people served. Only open orders (Entered, Reviewed, Confirmed) compete; `cases_available` is already net of open orders. |

## Categories found in the data

Counts are requests across the 237 commented orders.

| Tier | Category | Count | Examples | Proposed line | Staff decides |
| --- | --- | --- | --- | --- | --- |
| **1. Direct to order line** | Item + quantity, in stock | 55 | "Need 8 gallons of milk", "Leche 6 galones" | D2001 MILK 1 GAL ASST x2 | Bulk approve |
| | | 32 | "10 boxes produce", "4 bxs produce" | M3000 MIXED PRODUCE BOX x4 or x10 | Bulk approve |
| **2. One staff input** | Item clear, quantity missing | 21 | "Any turkeys left for holiday distribution?" | F5020 TURKEY WHOLE FRZ, cases blank | Cases; check partner freezer |
| | | 17 | "Need eggs", "eggs???" | D2020 EGGS 15 DZ, cases blank | Cases; partner pays $7.25 a case |
| | | 17 | "Do you have any diapers?" | N9005 DIAPERS ASST, cases blank | Cases |
| | | 15 | "Please add bread if you have it" | B3001 BREAD ASST, cases blank | Cases |
| | Quantity is a need, not a count | 13 | "Produce for 120 families" | M3000, cases blank | Boxes, from a families-to-boxes rule |
| | Item vague, quantity missing | 13 | "More protein, ran out early last week" | F5001 suggested; F5010, F5012 as options | Item and cases |
| **3. Change existing lines** | Swap one item for another | 18 | "Can we swap the rice for pasta?" | 9: remove rice line, add G7011 PASTA ASST (capped at limit 6). 9: no rice line | Approve swap, or ask partner |
| | Cancel an existing line | 16 | "Cancel the oats line please" | 1: remove oats line. 15: no oats line | Approve, or close as no-op |
| | Repeat a previous order | 10 | "Same as last week" | 9: copy lines from the partner's previous order. 1: no earlier order in the export | Confirm copy; recheck stock |
| | Storage limit conflicts with order | 4 | "No freezer space this week" | Hold the frozen lines on the order | Remove, reduce or keep each |
| **4. Not an order line** | Question about a listed item | 16 | "How big is the MIXED GOODS pallet?" | None | Facilitator replies |
| | Delivery instruction: call ahead | 9 | "Call me before delivery" | None; note on delivery sheet | Transportation |
| | Delivery instruction: time window | 9 | "Volunteers leave at noon, before 11" | None; note on delivery sheet | Transportation confirms the real window |
| | Storage limit, no conflict | 4 | "Freezer is full this week" | None; no frozen lines on order | Nothing |

Every one of the 237 comments fell into a category; none were left unrecognized.

## How to prioritize the review queue

Work top to bottom. Each tier needs more judgment than the one above it.

1. **Tier 1, bulk approve (55 orders).** One screen, one click. This alone puts 87 lines on the packing list that today are either keyed by hand or lost as placeholders.
2. **Tier 2, fill one field (96 orders).** Show the matched item with cases blank and the reason (cost, limit, frozen). Staff type a number or pick from candidates.
3. **Tier 3, verify then change (48 orders).** Show the existing line next to the proposed change. Close the no-ops (25 of 48) in one step.
4. **Tier 4, route (38 orders).** Not on the order review screen at all. Copy delivery notes to the delivery sheet; send questions to the facilitator's reply list.

The same order also works as a build plan: Tier 1 is the smallest piece that delivers value on Monday.

## Open decisions for the food bank

These need an answer from staff in the room before the rules are final.

- [x] **Milk rounding.** Decided: no rounding. Pickers pull single gallons from a case, so 6 gal is 1.5 cases (R7).
- [ ] **Families to boxes.** How many MIXED PRODUCE BOX cases should "produce for 120 families" mean? A fixed ratio would move 13 requests from Tier 2 to Tier 1.
- [ ] **Paid items.** Can eggs ($7.25 a case) be added from a comment, or does the partner have to confirm the cost first?
- [ ] **Which pasta.** Swap rice for PASTA ASST (no cost, limit 6) or PASTA SPAGHETTI (paid)? And what if the rice line was over 6 cases?
- [ ] **Turkeys and freezers.** Should a turkey request check whether the partner has said "no freezer space" on the same order?
- [ ] **Cancel with no line.** When a partner asks to cancel a line that is not on the order, do they need to hear back?
- [ ] **Impact proxy.** Should impact use the whole order's pounds or only the same food group? Rank per order or per partner (P-068 asks for turkeys on three open orders)? Should every competing partner get at least one case first?
- [ ] **Timing.** Triage has to finish before the warehouse processes orders, 48 hours out. Who runs it, and when?

## Run it

The rules are in [`tools/triage_comments.py`](../tools/triage_comments.py), plain Python with no dependencies. Point it at the Impact Lab `data/` folder:

```bash
python3 tools/triage_comments.py path/to/impact-labs-december-2026/data sample-output/comment_triage.csv
```

Each output row is one request: order, partner, requested date, status, original comment, category, tier, proposed item and cases, proposed action, what staff decide, the order's approximate pounds, and its impact rank among open requests for the same item (R11). Rows are sorted by tier, then requested date.

The script uses keyword rules tuned to this two-week sample. In a live run, Claude would do the reading (R1, R2, R5) so new phrasings work, and the gates (R4, R6, R7, R8) would stay as fixed code checks against the exports.
