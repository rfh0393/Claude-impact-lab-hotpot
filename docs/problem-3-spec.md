# Problem 3 spec: AI-assisted order review

Dec 12, 2026 · Sarang Patel

## Summary

Add an AI-assisted review step between order submission and printing the warehouse packing list, so freehand partner requests become approved order lines instead of getting lost. This is a workflow proposal, not a finalized implementation.

**Problem.** Partners order by selecting listed items, and use a freehand comment for anything they cannot find, such as "I want chicken." Those comments often have no quantity and no exact inventory match. Today they sit outside the structured order, so they either need manual interpretation by staff or never reach the packing list that warehouse volunteers work from.

**Proposal in one line.** Claude reads each comment against the available-food inventory and proposes structured order lines; program staff approve, reject or clarify each one; the approved lines are included in the regenerated packing list.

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

The step succeeds if freehand requests reliably reach the warehouse as clear order lines, with a person making every final call.

**Goals**

- Turn each freehand comment into one or more proposed order lines, matched to available inventory.
- Flag requests that are vague or unavailable, instead of guessing an item or quantity.
- Keep program staff as the decision maker for every added line.
- Produce a printable packing list that includes approved additions.
- Add as few steps as possible to the staff workflow.

**Non-goals**

- Claude does not approve, submit or change orders on its own.
- No change to how partners place orders or to the order form.
- No replacement of the existing ordering system (Primarius) in this phase.
- No automated communication with partners; clarifications go through staff.

## Terms and roles

| Term or role | Meaning in this spec |
| --- | --- |
| Order | A partner's overall request for one pickup or delivery. |
| Order line | One item within an order, with an item name and quantity. |
| Freehand comment | Free text a partner adds for items they could not find in the list. |
| Proposed line | An order line Claude suggests from a comment. Not on the packing list until approved. |
| Request | A comment asking to add an item that is not on the order. |
| Swap | A comment asking to replace an item on the order with a different one. |
| Open question | A comment asking something or too unclear to act on; it needs a staff answer before any line exists. |
| Partner | The agency submitting the order. |
| Program staff (facilitator) | Exports orders, runs the review, and approves, rejects or clarifies proposed lines. |
| Warehouse volunteers | Pick and pack from the printed packing list. |
| Claude | Interprets comments and drafts proposed lines and the regenerated list. Makes no final decisions. |

## Proposed workflow

![Proposed workflow: 6 steps, 1 clarification loop](img/problem-3-workflow.png)

Claude drafts and regenerates; staff decide. Unclear requests loop through the partner before the line can be approved.

1. **Partner submits an order.** They select listed items and add a freehand comment for anything they cannot find.
2. **Program staff export the order data** and give it to Claude with the available-food inventory.
3. **Claude proposes structured additions,** matching each comment to inventory and flagging what needs clarification.
4. **Program staff make the call** on each proposed line: approve, reject or clarify.
5. **Claude regenerates the orders** with approved lines included, and the packing list is printed for warehouse volunteers.

## Claude review step

Claude turns each freehand comment into proposed order lines checked against inventory, and asks for clarification rather than assuming.

**Inputs**

- Exported order data: each order, its listed order lines, its freehand comments, and each order's approximate pounds (used to break ties by impact). No partner contact details; Claude does not need them. SharePoint was mentioned as a possible drop location.
- The current available-food inventory list.

**Outputs, per order**

- The original order lines, unchanged.
- A proposed line for each request found in a comment, with: the original comment text, the matched inventory item, a suggested quantity (or blank), and a short reason.
- A flag on any request that needs clarification, with the question staff should resolve. For each question (Tier 4), a suggestion to call the partner so staff follow up quickly; Claude names the partner agency but shows no contact details, and staff look those up in their usual system.

**Behavior rules**

- Never invent an item that is not on the inventory list.
- Never fill in a quantity the partner did not state; leave it for staff.
- Never edit or drop the partner's original order lines. A swap is only a proposal; the original line stays until staff approve the swap.
- Keep the original comment next to every proposed line, so staff can check the reading.
- Never show partner contact details such as names, phone numbers or emails, to keep personal information out of the review.

## How each request is sorted

Every request is split and normalized (R1, R2), then goes through the same seven checks in order, and the first one it fails sets its tier. On the sample data, 87 of 269 requests (32%) clear every check.

![Request sorting: 7 checks, 4 tiers](img/problem-3-request-sorting.png)

Check 5 is a conversion, not a gate: milk comes 4 gallons to a case, so 6 gallons becomes 2 cases (8 gallons). Nothing changes an order without staff approval, and each proposed line keeps the partner's original comment beside it so staff can check the reading.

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

The seven checks run on eleven rules: R1 to R10 come from the comment triage rules, and R11 adds the impact tie-break. Claude does the reading (R1, R2, R5) so new phrasings work; the gates (R4, R6, R7, R8, R11) stay fixed checks against the exports.

| # | Rule | What it does | Where in the flow |
| --- | --- | --- | --- |
| R1 | Split | One comment can hold several requests: "milk 6 gal, produce 4 boxes" becomes two. 32 comments carry two requests. | Before check 1 |
| R2 | Normalize | Map Spanish and shorthand to one vocabulary: leche to milk, galones to gal, bxs to boxes. 23 milk requests are in Spanish. | Before check 1 |
| R3 | Route non-order text first | Delivery instructions go to the delivery sheet; questions go to the facilitator. No order line. | Check 1 |
| R4 | Check before changing | A swap, cancel or "no frozen" request becomes a proposal only if the line it refers to is on the order; otherwise it is flagged as a no-op. | Check 2 |
| R5 | Match to one listed item | Match only to the Available Food List. One match: propose it. Several: rank candidates by impact (R11) for staff. None: not available. | Check 3 |
| R6 | Never guess a quantity | Use the number the partner wrote. None, or a need like "120 families": leave cases blank for staff. | Check 4 |
| R7 | Convert to cases, round up | Milk is 4 x 1 gal a case, so 6 gal becomes 2 cases (8 gal). Show the conversion on the line. | Check 5 |
| R8 | Inventory gates | The line must fit cases available and the agency limit, and be free to the partner; otherwise Tier 2 with the reason. | Check 6 |
| R9 | Staff approve everything | Claude proposes; staff approve, edit, reject or clarify. | Every tier |
| R10 | Keep the comment on every line | The original comment rides with each proposed line for a fast check and an audit trail. | Every tier |
| R11 | Break ties by impact | When requests compete for scarce stock, or one request matches similar items, favor the one that feeds more people, using pounds as the proxy. | Checks 3 and 7 |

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

## Staff review and approval

The facilitator decides on every proposed line before anything reaches the packing list, working through requests first, then swaps, then open questions.

| Action | Result |
| --- | --- |
| Approve | The line is added to the order as proposed. |
| Edit and approve | Staff change the item or quantity, then add it. |
| Reject | No line is added; the comment stays on record. |
| Clarify | Staff follow up with the partner; the line is held until resolved. |

The tiers set the order of the review queue. Tier 1 can be approved in bulk on one screen, Tier 2 needs one field filled, Tier 3 needs a check of the existing line, and Tier 4 is routed instead of added to the order.

## Decisions for food bank staff

Five answers from staff in the room are needed before the rules are final.

- [ ] **Milk rounding.** Is rounding 6 gallons up to 2 cases (8 gallons) right? That is what staff do now.
- [ ] **Families to boxes.** How many produce boxes should "120 families" mean? A fixed number would move 13 requests into Tier 1.
- [ ] **Paid items.** Can eggs, which cost the partner $7.25 a case, be added from a comment without asking the partner?
- [ ] **Which pasta.** When a partner swaps out rice, does the free assorted pasta or the paid spaghetti replace it?
- [ ] **Who runs it.** Who runs this review, given it has to finish before the warehouse processes orders 48 hours out?

Also still open:

- [ ] **Printing source.** Print from the existing Primarius workflow, or from the new regenerated output?
- [ ] **Data handoff.** Is SharePoint the place for the exported orders and inventory list?
- [ ] **Partner contacts.** Claude suggests a call for each open question but shows no contact details. Where do staff look up the partner's contact? What happens if there is no answer before packing?
- [ ] **Open question lead time.** Open questions are reviewed last, but they are the only type that needs a reply from the partner. Should staff send those follow-ups as soon as Claude flags them, so the answer arrives before packing?
- [ ] **Pounds as the impact proxy.** The export carries approximate pounds per order. Is the whole order the right measure, or only pounds in the same food group? One partner (P-068) asks for turkeys on three open orders: rank per order or per partner?
- [ ] **Small partners.** Should every competing partner get at least one case before the largest orders are filled in full?
- [ ] **Turkeys and freezers.** Should a turkey request check whether the partner wrote "no freezer space" on the same order?
- [ ] **Cancel with no line.** When a partner cancels a line that is not on the order, do they need to hear back?

## Next steps for a pilot

The checks have run on two weeks of past orders; the next step is getting staff answers, then one live cycle.

1. Done: sorted all 269 comment requests from Nov 30 to Dec 10 into tiers.
2. Get the five staff decisions above and update the checks to match. Rerun check 7 at processing time, not only at submission: 62 listed lines were cut for "not enough on hand at processing" in this sample.
3. Compare the proposed lines with what staff actually packed, with the facilitator.
4. Pilot on one live order cycle, finishing before the 48-hour warehouse cutoff, with staff approval on every line.
