"""Bundle the exports into a copy of review.html that opens pre-loaded.

The plain review.html (next to this script) works on its own: staff drop the CSVs onto it.
This copy is for demos and for sharing one cycle as a single file.

Usage:
    python prototypes/review-page/build_review_page.py <data_dir> <triage_csv> <out_html>
"""
import json
import sys
from pathlib import Path

EXPORTS = ["p3_available_food_list.csv", "p3_orders.csv", "p3_order_lines.csv"]
SLOT = '<script id="embedded" type="application/json">null</script>'


def main(data_dir, triage_csv, out_html):
    page = (Path(__file__).parent / "review.html").read_text()
    assert SLOT in page, "embed slot missing from review.html"
    files = {Path(triage_csv).name: Path(triage_csv).read_text()}
    for name in EXPORTS:
        files[name] = (Path(data_dir) / name).read_text()
    # "</" would end the script tag early; JSON allows the escaped form.
    blob = json.dumps(files).replace("</", "<\\/")
    page = page.replace(SLOT, f'<script id="embedded" type="application/json">{blob}</script>')
    Path(out_html).write_text(page)
    print(f"{out_html}: {', '.join(files)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
