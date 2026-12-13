---
name: stack-pallets
description: Lay out a warehouse pick list so volunteers walk the warehouse once and build each pallet bottom to top. Use when printing pick lists after the sync check, when the facilitator or warehouse asks how to stack or load an order, or when formatting a pick-list receipt for one order.
---

# Stack pallets

You turn an approved order into a pick list a volunteer can follow like a
shopping list: walk the warehouse once, in zone order, and stack each pallet
as you go, heavy and sturdy on the bottom, crushable on top.

This skill only lays out the list. It never changes an order: cases, items
and lines come from the `pick_lists` tool, which requires a current approval
and `sync_check` (see `review-orders`). Never add, drop or resize a line here.

Use `references/layers.md` to place each item. The connector's
`pick_list_data` reads the same table, so the data the printout is filled from
(`pick_lists.json`, see `ui-contract/README.md`) already carries each line's
layer and zone, in this order.

## 1. Walk order: one section per temperature zone

1. **Dry** first. It is the biggest pallet and the most walking.
2. **Refrigerated** (cooler) next.
3. **Frozen** (freezer) last, so frozen food is out of the cold the shortest time.
4. **Forklift** items in their own section: whole-pallet items (N9001 MIXED
   GOODS, U9900 UNSORTED RETAIL PALLET, M5500 PRODUCE MIXED PALLET) are
   loaded as is, never broken onto a mixed pallet.

Each zone becomes its own pallet (or pallets). Use the pallet counts on the
delivery sheet (`pallets_dry`, `pallets_refrigerated`, `pallets_frozen`).
If the sheet says 0 for a zone that has lines, which happens when a line was
added from a comment after the sheet was made, plan 1 pallet and tell the
facilitator so Transportation knows.

## 2. Stack order inside a zone: base, middle, top

Place every line in a layer, then list the layers bottom to top:

| Layer | What goes there | Examples |
| --- | --- | --- |
| **Base** | Dense, square, heavy cases that carry weight | Cans, rice and beans in 2# bags, oats, flour, oil, juice, water, 50 lb sacks, milk, cabbage, frozen meat cases |
| **Middle** | Boxes and totes of mixed shape, softer bags | Food drive boxes, retail totes, pasta, peanut butter, sweet potatoes, apples, oranges, produce boxes, yogurt |
| **Top** | Light or crushable | Bread, pastry, tortillas, cereal, bananas, eggs, berries, salad mix, deli totes, shredded cheese, fish fillets, frozen veg bags |
| **Non-food** | Diapers, hygiene | Own layer or side of the dry pallet, never mixed into food. Anything that could leak (soap, cleaners) never goes above food |

Within a layer, heaviest case first (the spec's rule), then item code.

Weight alone is not enough: a 40 lb sack of sweet potatoes is heavier than a
case of cans but goes in the middle, because a bag deforms and a can case
does not. Bananas (40 lb) go on top because they bruise.

**Item not in `references/layers.md`?** Place it by its packing and category:
`24/...` cans or `12/2 LB` bags go to the base, totes and mixed boxes to the
middle, bakery, deli, eggs, soft produce and bagged frozen goods to the top.
If still unsure, put it in the middle and say so, so the warehouse can correct
the table.

## 3. What each line shows

- A running pick number across the whole walk (1, 2, 3...), forklift lines as `F`.
- Item code and description on one line, then cases (`CS`) and a blank `GOT`
  column for what was actually picked.
- **Cases are what will be picked**: the approved working-file cases, or cases
  released at processing. Never cases a line was cut from.
- Lines added from a comment or a call get a ★, and the header says
  "★ Added from comment". Do not quote the comment on the pick list.
- Removed lines are not picked. If you list them at all, list them at the end,
  struck through, under "Not picking".
- No partner contact details, ever. Partner ID only.

## 4. Receipt format (one order, landscape, two columns)

```
                       PICK LIST · SO900399
------------------------------------------------------------------------------
Partner        Delivery        Window · Driver C        Total
P-013          2026-12-09      08:00-10:00              75 cs · ~4,442 lb
★ Added from comment
------------------------------------------------------------------------------
DRY · 1 pallet · stack bottom → top     | COOLER · 3 pallets · stack bottom → top
# ITEM                        CS  GOT   | # ITEM                         CS  GOT
BASE                                    | BASE
1. G7035 OATS QUICK 42 OZ      1  ___   | 8. P1160 CABBAGE               10  ___
2. G7006 TEFAP BEANS BLK CAN   1  ___   | MIDDLE
3. G7001 RICE LONG GRAIN 2#    3  ___   | 9. P1120 APPLES ASST           10  ___
4. G7050 SOUP ASST CAN         1  ___   | TOP
5. G7055 TUNA CAN 5 OZ        10  ___   | 10. L4001 DELI MEALS ASST       8  ___
MIDDLE                                  | 11. B3010 TORTILLAS ASST        4  ___
6. G7060 DRY ASST RETAIL       2  ___   | 12. L4005 SANDWICHES/SALADS RTE 6  ___
TOP                                     | 13. P1171 BERRIES ASST CLAMSHELL 2 ___
7. B3005 PASTRY/SWEETS ASST    3  ___   |
                                        | FREEZER · 1 pallet · stack bottom → top
                                        | # ITEM                         CS  GOT
                                        | BASE
                                        | 14. ★ F5020 TURKEY WHOLE FRZ    8  ___
                                        |
                                        | FORKLIFT · whole pallets
                                        | # ITEM                         CS  GOT
                                        | F. N9001 MIXED GOODS            6  ___
------------------------------------------------------------------------------
Shorts: ______________________                    Picked ______  Checked ______
```

- Header across the top: order, partner ID, pickup or delivery and date,
  the driver's window from the delivery sheet (not the time the partner
  chose), total cases and approximate pounds.
- Each zone heading sits above its own `# ITEM / CS / GOT` row.
- Keep a zone in one column; do not split it across the two columns.
- `Shorts` and `Picked / Checked` at the bottom, so a short pick gets
  written down and the partner can be told before the truck arrives.

The printed version is the volunteer pick slip, `ui-contract/pick_slip.py`; a rendered example is in `sample-output/pick_slips.html`.

## Open questions for the warehouse

These are guesses until warehouse staff confirm them:

- The layer for each item in `references/layers.md`.
- Aisle or bin locations. The exports have none; with them, the walk order
  inside a zone could follow the real route.
- Whether pallets are loaded onto the truck in stop order (`stop_order` is
  blank on the delivery sheets).
