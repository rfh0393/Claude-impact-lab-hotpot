"""Print a landscape receipt pick list for one order, items in two columns.

Uses the same walk and stack rules as build_pick_lists.py: Dry, then Cooler,
then Freezer last; base, middle, top inside each zone; cases released at
processing. Lines added from the partner's comment come from the triage
output and are starred. Where staff set the cases in review (Tier 2), pass
them with --set so the picker sees a number.

Usage:
    python prototypes/pick-list-layouts/build_receipt.py <data_dir> <triage_csv> <order_no> <out_html> [--set CODE=CASES ...]

Example (the spec's #1 turkey order, at the spec's 8 cases each):
    python prototypes/pick-list-layouts/build_receipt.py ../impact-labs-december-2026/data sample-output/comment_triage.csv \
        SO900399 prototypes/pick-list-layouts/receipt_SO900399.html --set F5020=8
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_pick_lists import LAYER_NAME, build_order, layer, load, qty  # noqa: E402

e = html.escape

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#e9e7e2;padding:30px 0;color:#1d1d1d}
.r{width:900px;margin:0 auto;background:#fff;padding:20px 26px 26px;box-shadow:0 2px 6px rgba(0,0,0,.15);
   font:12px/1.4 ui-monospace,Menlo,Consolas,monospace}
.r-hr{border-top:1px dashed #333;margin:10px 0}
.r-title{text-align:center;font-size:16px;line-height:1.3}
.r-head{display:grid;grid-template-columns:repeat(4,1fr);gap:4px 24px}
.r-head span{display:block;color:#555;font-size:10.5px}
.r-head b{font-size:13px}
.r-star{margin-top:8px}
.r-cols{column-count:2;column-gap:36px;column-rule:1px dashed #bbb}
.r-zone{break-inside:avoid;margin-bottom:10px}
.r-zname{font-weight:700;font-size:13px;margin-top:2px}
.r-grid{display:grid;grid-template-columns:1fr 40px 40px;gap:6px;align-items:start}
.r-cols-h{font-size:10px;color:#555;border-bottom:1px solid #333;padding:4px 0 2px;margin-top:4px}
.r-cols-h span:nth-child(n+2),.r-q,.r-got{text-align:right}
.r-layer{font-size:9.5px;letter-spacing:1px;color:#777;margin-top:5px}
.r-row{padding:3px 0;border-bottom:1px dotted #ccc;break-inside:avoid}
.r-row small{display:block;font-size:10px;color:#666;padding-left:3ch}
.r-q{font-weight:700;font-size:13px}
.r-got{color:#999}
.r-gone{text-decoration:line-through;color:#777;font-size:11px}
.r-foot{display:flex;justify-content:space-between}
.blank{display:inline-block;width:1.6em;height:1.1em;border:2px dashed #b08a2a;border-radius:4px;vertical-align:middle}
@page{size:letter landscape;margin:0.4in}
@media print{body{padding:0;background:#fff}.r{box-shadow:none;width:auto;padding:0}}
"""


def cols_header():
    return '<div class="r-grid r-cols-h"><span># ITEM</span><span>CS</span><span>GOT</span></div>'


def item_row(i, num):
    return f'''<div class="r-row"><div class="r-grid">
      <span>{num}. {"★ " if i["star"] else ""}{e(i["code"])} {e(i["desc"])}</span>
      <span class="r-q">{qty(i)}</span><span class="r-got">___</span></div></div>'''


def receipt(d):
    sections = []
    for label, z in d["zones"].items():
        rows, last = [], None
        for i in z["items"]:
            if layer(i) != last:
                last = layer(i)
                rows.append(f'<div class="r-layer">{LAYER_NAME[last]}</div>')
            rows.append(item_row(i, i["n"]))
        plural = "" if z["pallets"] == "1" else "s"
        sections.append(f'''<div class="r-zone">
          <div class="r-zname">{label} · {z["pallets"]} pallet{plural} · stack bottom → top</div>
          {cols_header()}{"".join(rows)}</div>''')
    if d["forklift"]:
        sections.append(f'''<div class="r-zone"><div class="r-zname">FORKLIFT · whole pallets</div>{cols_header()}
          {"".join(item_row(i, "F") for i in d["forklift"])}</div>''')
    if d["removed"]:
        gone = "".join(f'<div class="r-gone">{e(i["code"])} {e(i["desc"])} ({i["ordered"]}) · {e(i["why"])}</div>'
                       for i in d["removed"])
        sections.append(f'<div class="r-zone"><div class="r-zname">NOT PICKING</div>{gone}</div>')

    return f'''<div class="r">
      <div class="r-title"><b>PICK LIST</b> · {d["no"]}</div>
      <div class="r-hr"></div>
      <div class="r-head">
        <div><span>Partner</span><b>{d["partner"]}</b></div>
        <div><span>{d["mode"]}</span><b>{d["date"]}</b></div>
        <div><span>Window · {d["driver"] or "driver"}</span><b>{d["window"] or "—"}</b></div>
        <div><span>Total</span><b>{d["cases"]} cs · ~{d["lbs"]:,} lb</b></div>
      </div>
      {'<div class="r-star">★ Added from comment</div>' if d["stars"] else ""}
      <div class="r-hr"></div>
      <div class="r-cols">{"".join(sections)}</div>
      <div class="r-hr"></div>
      <div class="r-foot"><span>Shorts: ______________________________</span><span>Picked ______  Checked ______</span></div>
    </div>'''


def main(argv):
    data_dir, triage_csv, order_no, out_html = argv[:4]
    staff_set = {k: int(v) for k, v in (a.split("=") for a in argv[4:] if "=" in a)}

    d = build_order(order_no, *load(data_dir, triage_csv))
    for z in d["zones"].values():
        for i in z["items"]:
            if i["staff"] and i["code"] in staff_set:
                i.update(cases=staff_set[i["code"]], staff=False, set_by_staff=True)
    # Totals again, now that staff-set cases are known.
    known = [i for z in d["zones"].values() for i in z["items"] if i["cases"]] + [i for i in d["forklift"] if i["cases"]]
    d["cases"], d["lbs"] = sum(i["cases"] for i in known), sum(i["cases"] * i["lb"] for i in known)

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Pick list {order_no}</title><style>{CSS}</style></head><body>{receipt(d)}</body></html>"""
    Path(out_html).write_text(page)
    print(f"{out_html}: {d['lines']} lines, {d['cases']} cases, ~{d['lbs']:,} lb")


if __name__ == "__main__":
    main(sys.argv[1:])
