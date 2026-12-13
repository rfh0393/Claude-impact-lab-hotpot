# Comment words to item codes

Only codes on the day's available-food list are valid; the connector rejects
anything else. Case sizes and weights come from the list itself.

| Comment says | Item | Case | Notes |
| --- | --- | --- | --- |
| milk, leche, gallons, galones | D2001 MILK 1 GAL ASST | 4 x 1 gal, 35 lb | Gallons to cases, exact: 6 gal is 1.5 cases, never round up (R7) |
| produce, boxes, bxs | M3000 MIXED PRODUCE BOX | 1 box ~30 lb | "For N families" has no count: facilitator sets boxes |
| eggs | D2020 EGGS 15 DZ | 24 lb | Partner pays $7.25 a case: needs override_reason |
| bread | B3001 BREAD ASST | 1 tote ~25 lb | |
| turkey, turkeys | F5020 TURKEY WHOLE FRZ | 4 ea ~48 lb | Frozen: check the order for "no freezer space" |
| diapers | N9005 DIAPERS ASST | 22 lb | |
| protein, meat | F5001 PROTEIN ASST FRZ (suggested) | ~40 lb | Alternatives F5010 (limit 4), F5012 (limit 6). Facilitator picks |
| rice (swap from) | G7001, G7002 | | |
| pasta (swap to) | G7011 PASTA ASST | 20 lb | Free, limit 6. G7010 spaghetti is paid |
| oats (cancel) | G7035 OATS QUICK 42 OZ | | |
| MIXED GOODS (question) | N9001 MIXED GOODS | 1 pallet ~400 lb | Answer from the item spec; no line |

Item codes are tuned to the Nov 30 to Dec 10 sample. When the list changes,
update this table and `order_review/triage.py` together.
