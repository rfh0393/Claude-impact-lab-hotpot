# Formats

The connector writes every file to the SharePoint working folder (`out/`).
Show the same layouts in the conversation. No partner contact details,
anywhere: partner ID only.

## Tier 1 acknowledgement table

| Order | Item | Cases | Conversion | Comment |
| --- | --- | --- | --- | --- |
| SO900143 | D2001 MILK 1 GAL ASST | 2 | 8 gal | "Need 8 gallons of milk, 10 boxes produce" |

End with: "Acknowledge all N auto lines, or name any to pull out."

## Sign-off summary

One block per changed order: order, partner ID, requested date, then each
change as `action item x cases (marker): "source text"`. Then the count of
requests moving to the to-do list, and the question "Approve the working file
for sync?"

## Receipt (one per approved order)

Also written as `receipts.json` for the printed receipt; the fields are in
`ui-contract/README.md`. Pick lists and the to-do list have JSON versions too.

**Receipt: SO900143 (P-035, delivery 2026-12-07, 08:30)**

| Item | Description | Cases | Line lb | Source |
| --- | --- | --- | --- | --- |
| D2001 | MILK 1 GAL ASST | 2 | 70 | From comment: "Need 8 gallons of milk, 10 boxes produce" |
| | 9 listed lines, unchanged | | 1,872 | Partner's order |

Order total: lines, pounds, and who approved.

## To-do list (todo.csv)

Columns: order_no, requested_date, request_id, request, category, needed,
who_acts (Facilitator or Transportation), suggestion. Held orders from the
sync check are added with category "Held at sync".

## Change log (change_log.csv)

One row per change: change_id, order_no, action, line_before, line_after,
status, marker (auto, comment, prompt, call), source, source_text, rule,
request_id, note, override_reason, time.

## Pick list (one per synced order)

Header: order, partner ID, pickup or delivery, requested date, and the driver's
window and driver from the delivery sheet (the partner's checkout time only
when there is no sheet). One block per zone: Dry, Cooler (refrigerated),
Freezer, then Forklift for whole-pallet items, each with its pallet count.
Within a zone, lines run base, middle, top (stacking order), heaviest case
first: tick box, layer, item, description, cases, lb per case, line lb, note.
Lines from a comment or call say so. Order total in cases and pounds. Printed
in requested date and time order. Fields: `ui-contract/README.md`.

## Primarius import file (primarius_import.csv)

One row per applied change on a synced order: order_no, action, item_code,
cases, marker, source, source_text, change_id. Staff load it into Primarius.
