# Business rules R1 to R12

Source of truth for the wording: `docs/comment-triage-rules.md` and
`docs/problem-3-spec.md` in the repo. The connector enforces the rules marked
**(code)**; the rest are yours to follow when reading comments.

| # | Rule | What to do |
| --- | --- | --- |
| R1 | Split | One comment can hold several requests: "milk 6 gal, produce 4 boxes" is two. |
| R2 | Normalize | leche = milk, galones = gal, seis = 6, familias = families, bxs = boxes, wk = week, b4 = before. |
| R3 | Route non-order text first | Delivery instructions go to Transportation; questions go to the facilitator. No order line. |
| R4 | Check before changing **(code)** | A swap, cancel or "no frozen" only becomes a proposal if the line is on the order. Otherwise it is a no-op: close it. |
| R5 | Match to one listed item **(code)** | Only items on the available-food list. Several candidates: list them by pounds per case, largest first; the facilitator picks. None: not available. |
| R6 | Never guess a quantity **(code)** | Use the partner's number. None, or a need like "120 families": the facilitator sets it. |
| R7 | Convert to cases, no rounding | Milk D2001 is 4 x 1 gal a case and pickers pull single gallons: 6 gal is 1.5 cases. Show the gallons. Every other item is whole cases. |
| R8 | Inventory gates **(code)** | Cases available, agency limit, no cost to the partner. A paid or over-limit line needs the facilitator's `override_reason`. |
| R9 | Facilitator signs off **(code)** | Auto lines need a batch acknowledgement, proposals need approval, and the whole file needs sign-off before sync. |
| R10 | Keep the source **(code)** | Every change carries the comment, prompt or call it came from. |
| R11 | Break ties by impact | Competing requests for the same item on open orders rank by the order's pounds, largest first; equal pounds, earlier order first. Shown as `impact_rank`. |
| R12 | Write back only by sync **(code)** | Only an approved file syncs; orders changed in Primarius since the export are held, not overwritten. |

## Change statuses

| Status | Meaning | Applied to the working file? |
| --- | --- | --- |
| auto | Tier 1 line Claude applied | Yes, pending the batch acknowledgement |
| acknowledged | Auto line the facilitator acknowledged | Yes |
| proposed | Waiting for the facilitator | No |
| approved | Facilitator approved | Yes |
| rejected | Facilitator rejected, or pulled an auto line | No |
| deferred | Moved to the to-do list | No |

## Request statuses

open, applied (auto line pending), proposed, approved, rejected, deferred,
closed (no-op), routed (Tier 4). Requests still open at sign-off are deferred
to the to-do list automatically and listed in the sign-off summary.
