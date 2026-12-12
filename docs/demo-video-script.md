# Demo video script (about 90 seconds)

Screen recording with voice over. Before recording, start the connector on the sample data and open Claude Code with the plugin loaded (see "How to try it" in the README). Do a practice run first so the triage output is already familiar.

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 to 0:10 | README title, or a title slide | "We're Team Hotpot, and we took Problem 3: AI-assisted order review." |
| 0:10 to 0:30 | A few raw comments from `p3_orders.csv`: "leche 6 galones", "10 boxes produce", "cancel the oats", "any turkeys left?" | "Partners order in Primarius, and anything they can't find goes into a comment box. The facilitator has to read every comment and key lines by hand. In two weeks of orders, only 35 of 112 item requests became order lines, and all of them were milk. Eggs, turkeys, bread and protein never reached the warehouse." |
| 0:30 to 0:45 | Type `/order-review:review-orders`. Claude reads the export and reports the tier counts. | "The facilitator opens Claude and runs one command. Claude splits 237 comments into 269 requests and sorts them: 87 it can add right now, 96 that need one answer, 48 changes to existing lines, and 38 notes to route." |
| 0:45 to 1:00 | The Tier 1 table. Reply "looks good". | "The clear ones are already on the order, each beside the partner's own words. Gallons are converted to cases and stock is checked. One reply acknowledges them all." |
| 1:00 to 1:10 | A Tier 2 turkey request. Type "Give SO900399 6 cases of turkey." | "For the rest, the facilitator just answers in plain English." |
| 1:10 to 1:20 | Approve the sign-off, then show one receipt and the to-do list. | "When they approve the file, they get a receipt for every order, a to-do list for calls, and a sync file for Primarius." |
| 1:20 to 1:35 | `order-review/README.md` rules table, or a refused change (for example, asking for an item not on the list) | "Claude does the reading and matching. Our connector enforces the rules in code: no invented items, no guessed quantities, no partner contact details, and nothing syncs without sign-off." |
| 1:35 to 1:45 | Back to a receipt | "Next, we'd connect it to the food bank's SharePoint and run one real day as a dry run. For the facilitator, an afternoon of keying becomes a 20-minute conversation, and pantries get the food they asked for." |

## Tips

- One path only: triage, acknowledge Tier 1, one Tier 2 answer, sign-off, receipt. Skip Tier 3 and 4 unless there's time.
- Zoom the terminal font so text is readable on a phone.
- Upload to YouTube (unlisted) or Loom and check the link opens in a private window.
- The "20-minute conversation" line is a claim: replace it with the real time from your practice run.
