# Problem 3 spec: AI-assisted order review

Dec 12, 2026 · Sarang Patel

## Summary

Add an AI-assisted review step between order submission and printing the warehouse packing list, so freehand partner requests become approved order lines instead of getting lost. This is a workflow proposal, not a finalized implementation.

**Problem.** Partners order by selecting listed items, and use a freehand comment for anything they cannot find, such as "I want chicken." Those comments often have no quantity and no exact inventory match. Today they sit outside the structured order, so they either need manual interpretation by staff or never reach the packing list that warehouse volunteers work from.

**Proposal in one line.** Claude reads each comment against the available-food inventory and proposes structured order lines; program staff approve, reject or clarify each one; the approved lines are included in the regenerated packing list.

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

- Exported order data: each order, its listed order lines, and its freehand comments. No partner contact details; Claude does not need them. SharePoint was mentioned as a possible drop location.
- The current available-food inventory list.

**Outputs, per order**

- The original order lines, unchanged.
- A proposed line for each request found in a comment, with: the original comment text, the matched inventory item, a suggested quantity (or blank), and a short reason.
- A flag on any request that needs clarification, with the question staff should resolve.
- For each open question, a suggestion to call the partner, so staff follow up quickly. Claude names the partner agency but shows no contact details; staff look those up in their usual system.

**Comment types and priority**

Claude sorts what it finds in each comment into three types and returns them in this order. Staff review them in the same order.

| Priority | Type | Example | What Claude does |
| --- | --- | --- | --- |
| 1 | Request | "I want chicken" | Proposes a new line, using the categories below. |
| 2 | Swap | "Instead of the green beans, can we get corn?" | Proposes replacing the named original line with a new item, showing both side by side. |
| 3 | Open question | "Do you have anything gluten-free?" | Flags it with the question staff should answer and suggests calling the partner; adds no line until it is resolved. |

Why this order: requests are the most common type and add to the order without changing it, so clearing them first moves the most lines onto the packing list. Swaps come next because they change a line the partner already chose, so staff need to confirm the right line is replaced. Open questions come last because nothing can be added until staff get an answer.

**Proposed categories for requests** (a working idea; the discussion did not settle an approval rule)

| Category | Example | What Claude does |
| --- | --- | --- |
| Clear match | "2 cases of canned green beans" with that item in stock | Proposes the line with item and quantity. |
| Ambiguous item | "I want chicken" with frozen and canned chicken in stock | Lists candidate items; asks staff to choose. |
| Missing quantity | "Some rice" | Proposes the item; leaves quantity for staff. |
| Not available | A request with no inventory match | Flags it; adds no line. |
| Not a request | "Thanks, see you Tuesday" | Ignores it; no line. |

**Behavior rules**

- Never invent an item that is not on the inventory list.
- Never fill in a quantity the partner did not state; leave it for staff.
- Never edit or drop the partner's original order lines. A swap is only a proposal; the original line stays until staff approve the swap.
- Keep the original comment next to every proposed line, so staff can check the reading.
- Never show partner contact details such as names, phone numbers or emails, to keep personal information out of the review.

## Staff review and approval

The facilitator decides on every proposed line before anything reaches the packing list, working through requests first, then swaps, then open questions.

| Action | Result |
| --- | --- |
| Approve | The line is added to the order as proposed. |
| Edit and approve | Staff change the item or quantity, then add it. |
| Reject | No line is added; the comment stays on record. |
| Clarify | Staff follow up with the partner; the line is held until resolved. |

One idea raised but not decided: treat clear matches differently from uncertain ones, for example by letting staff approve all clear matches at once and review uncertain ones individually. The approval rule is an open question below.

## Open questions

Three decisions block a pilot: where printing happens, what the approval rule is, and how to keep staff effort flat.

- [ ] **Printing source.** Print from the existing Primarius workflow (approved lines entered back into Primarius) or from the new regenerated output?
- [ ] **Approval rule.** Do clear matches need one-by-one approval, or can staff approve them in bulk while reviewing uncertain ones individually?
- [ ] **Staff effort.** How do we avoid adding steps? Options to explore: automate the export, or fold review into a step staff already do.
- [ ] **Data handoff.** Is SharePoint the place for the exported orders and inventory list? Who owns keeping the inventory current?
- [ ] **Clarification loop.** Claude suggests a call for each open question but shows no contact details. Where do staff look up the partner's contact, and what happens if there is no answer before packing?
- [ ] **Open question lead time.** Open questions are reviewed last, but they are the only type that needs a reply from the partner. Should staff send those follow-ups as soon as Claude flags them, so the answer arrives before packing?
- [ ] **Timing.** How long before packing does the review need to finish?

## Next steps for a pilot

Start with a manual run on real past orders before changing any staff process.

1. Collect a sample of past orders with freehand comments, plus the inventory list from the same week.
2. Run the review step by hand with Claude and compare its proposals to what staff actually packed.
3. Review the results with the facilitator: which categories were right, which needed correction.
4. Decide the printing source and approval rule from what the trial shows.
5. Pilot on one live order cycle with staff approval on every line.
