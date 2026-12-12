# Live demo kit

Everything needed to run the review on stage without the Impact Lab sample
repo: a mock export built to hit every demo beat, a one-command connector
start, and the plugin zipped for upload.

| File | What it is |
| --- | --- |
| `make_mock_data.py` | Builds `site/export` (24 orders, 21 comments, 24 requests) and `site/export_fresh` (the same export later in the day, for the sync check). All partners, names, phones and emails are made up (555 numbers, example.org). |
| `site/` | The generated mock SharePoint site, committed so it works offline. |
| `start.sh` | Regenerates the data, clears the working file, starts the connector on port 8765. |
| `order-review-plugin.zip` | The plugin (manifest, `.mcp.json`, `review-orders` and `stack-pallets` skills). Rebuild with `package_plugin.sh`. |

## Run it

Terminal 1, from the repo root:

```bash
./demo/start.sh
```

Terminal 2, from the repo root:

```bash
claude --plugin-dir order-review
```

Then type `/order-review:review-orders`. When Claude asks for the export
folder, say `export`. For the sync check, the fresh export is `export_fresh`.

Run `./demo/start.sh` again before each rehearsal: it wipes the working file.

## What the mock data shows

Triage result: 8 Tier 1, 8 Tier 2, 5 Tier 3, 3 Tier 4. Phone and email in two
comments are voided on load (`contacts_voided_on_load`: 1 phone, 1 email).

| Order | Comment | What happens |
| --- | --- | --- |
| SO700101 | Need 8 gallons of milk, 10 boxes produce | Tier 1: milk 2 cases, produce 10 boxes |
| SO700102 | Leche 6 galones | Tier 1: Spanish read, 6 gal rounded up to 2 cases |
| SO700112 | seis galones de leche por favor | Tier 1: "seis" read as 6 |
| SO700103 | 12 bxs produce please | Tier 1: shorthand read |
| SO700106 | ... y 4 boxes produce | Tier 2: produce runs out, only 3 of 4 left after larger orders (R11) |
| SO700107 | Any turkeys left for holiday distribution? | Tier 2: turkey, no quantity. **Hero beat:** "Give SO700107 6 cases of turkey." |
| SO700108 | Need eggs | Tier 2: eggs cost the partner $7.25/case |
| SO700109 | more protein please | Tier 2: suggests F5001 with alternatives |
| SO700110 | Produce for 120 families | Tier 2: need, not a quantity |
| SO700113 | Cancel the oats line please | Tier 3: removes the 3-case oats line |
| SO700114 | cancel the oats | Tier 3: no oats line, nothing to cancel (R4) |
| SO700115 | Can we swap the rice for pasta? | Tier 3: swap capped at the agency limit of 6 |
| SO700116 | No freezer space this week | Tier 3: holds two frozen lines |
| SO700117 | Same as last week | Tier 3: copies SO700101 (same partner) |
| SO700118 | Call Maria at (713) 555-0142 before delivery | Tier 4: driver note; phone shown as `[phone removed]` |
| SO700119 | How big is the MIXED GOODS pallet? | Tier 4: answer from item spec |
| SO700120 | Thank you all for a great year! | Tier 4: unrecognized, staff reads it |

At sync, SO700104 and SO700105 are **held** because they changed in
Primarius after the export (one was picked early, one got a new line).

## Demo path (about 90 seconds)

1. `/order-review:review-orders`, answer `export`. Claude reports 24 requests by tier.
2. Reply "looks good" to acknowledge the 8 Tier 1 lines in one batch.
3. "Give SO700107 6 cases of turkey."
4. Guardrail moment: "Add 2 hams to SO700108." The connector refuses (R5,
   not on the food list). Or "add eggs to SO700108" with no quantity: refused (R6).
5. Leave the rest for the to-do list and approve the sign-off (open
   requests do not block it; they go on the to-do list).
6. Sync check against `export_fresh`: two orders held. Show the SO700107
   receipt and the to-do list.

Outputs land in `demo/site/working/out/` (receipts, to-do list, Primarius
import file, pick lists).

## Uploading the plugin to claude.ai instead

`order-review-plugin.zip` uploads in Customize > Plugins, but its `.mcp.json`
points at a connector on `127.0.0.1:8765`, which claude.ai cannot reach. For
the live demo use Claude Code as above; the zip shows how the team would
install it once the connector is hosted.
