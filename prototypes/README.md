# Prototypes (superseded)

Early work from the hackathon, kept for reference. None of it is part of the
`order-review` plugin, and the evals do not cover it. The current design has
no dashboard (the facilitator reviews in the Claude conversation), and the
printed pick list is `ui-contract/pick_slip.py`.

| Folder | What it was | Replaced by |
| --- | --- | --- |
| `review-page/` | `review.html`, a browser page where staff dropped the CSVs and approved each line; `build_review_page.py` bundles the data into it; `review_demo.html` is that bundle for the sample | The `review-orders` skill: the review happens in the conversation |
| `pick-list-layouts/` | `build_pick_lists.py` draws four candidate pick list layouts for four sample orders (`pick_list_examples.html`); `build_receipt.py` prints layout A for one order (`receipt_SO900399.html`) | Layout A was chosen: the `stack-pallets` skill and `ui-contract/pick_slip.py` |

They read the triage CSV directly instead of going through the connector, so
they show proposed lines, not approved ones. To rebuild them (the data folder
needs `p3_delivery_sheets.csv` too):

```bash
python3 prototypes/review-page/build_review_page.py path/to/data sample-output/comment_triage.csv prototypes/review-page/review_demo.html
python3 prototypes/pick-list-layouts/build_pick_lists.py path/to/data sample-output/comment_triage.csv prototypes/pick-list-layouts/pick_list_examples.html
python3 prototypes/pick-list-layouts/build_receipt.py path/to/data sample-output/comment_triage.csv SO900399 prototypes/pick-list-layouts/receipt_SO900399.html --set F5020=8
```
