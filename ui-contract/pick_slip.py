#!/usr/bin/env python3
"""The volunteer pick slip: pick_lists.json as a printable, two-column page.

    python3 ui-contract/pick_slip.py [pick_lists.json] [--order SO900399] > pick_slips.html

Layout A (receipt style) redesigned for people on their first shift: plain
words instead of catalog shorthand, two columns so long orders fit on one
page, and only what the picker needs (cases, where it goes on the pallet,
what changed). The catalog code and box label stay in small grey text,
because that is what is printed on the shelf and the box.

Only fields from the data contract are printed (see ui-contract/README.md).
Defaults to the fixtures. Standard library only.
"""
import datetime
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Plain names for the Dec 11 available-food list
# (order-review/skills/stack-pallets/references/layers.md). New items fall
# back to plain_words() on the box label.
PLAIN = {
    "P1104": "Potatoes, 50 lb sack", "P1108": "Yellow onions, 50 lb sack",
    "G7080": "Flour, 5 lb bags", "V8005": "Juice, mixed", "G7035": "Quick oats",
    "G7090": "Cooking oil", "V8001": "Bottled water, 24-packs",
    "G7006": "Black beans, canned (USDA)", "G7001": "Long-grain rice, 2 lb bags",
    "G7002": "Rice, 2 lb bags (USDA)", "G7005": "Dry pinto beans, 2 lb bags",
    "G7040": "Canned vegetables, mixed", "G7045": "Canned fruit, mixed",
    "G7041": "Green beans, canned (USDA)", "G7050": "Canned soup, mixed",
    "G7055": "Canned tuna", "P1185": "Sweet potatoes",
    "G7060": "Mixed grocery tote", "G7061": "Food drive box, mixed",
    "G7010": "Spaghetti, 1 lb boxes", "G7011": "Pasta, mixed",
    "G7020": "Peanut butter", "G7070": "Mac and cheese",
    "P1140": "Bananas", "B3001": "Bread, mixed", "B3005": "Pastries and sweets",
    "G7030": "Cereal, mixed", "N9005": "Diapers, mixed sizes",
    "N9010": "Hygiene items, mixed", "U9900": "Unsorted store pallet",
    "N9001": "Mixed goods pallet", "P1160": "Cabbage", "D2002": "Milk, half gallons",
    "D2001": "Milk, gallons", "P1120": "Apples", "P1131": "Oranges",
    "M3000": "Mixed produce box", "D2010": "Yogurt, mixed",
    "D2031": "Cheese loaf, 2 lb (USDA)", "D2020": "Eggs", "L4001": "Deli meals, mixed",
    "B3010": "Tortillas", "L4005": "Ready-to-eat sandwiches and salads",
    "P1171": "Berries", "P1152": "Bagged salad", "D2014": "Shredded cheese",
    "M5500": "Mixed produce pallet", "F5020": "Whole turkeys, frozen",
    "F5001": "Frozen meat, mixed", "F5010": "Chicken leg quarters, frozen (USDA)",
    "F5012": "Ground beef, frozen (USDA)", "F5030": "Pork loin, frozen",
    "Z6001": "Frozen meals, mixed", "Z6005": "Frozen vegetables, mixed",
    "F5040": "Fish fillets, frozen",
}
WORDS = {"ASST": "mixed", "FRZ": "frozen", "BLK": "black", "GRND": "ground", "CHIX": "chicken",
         "QTR": "quarters", "RTE": "ready to eat", "TEFAP": "(USDA)", "CT": "count",
         "PK": "pack", "DZ": "dozen", "AP": "all-purpose"}

ZONE = {"Dry": "Dry", "Refrigerated": "Cooler", "Frozen": "Freezer", "Forklift": "Forklift"}
LAYER = {"base": ("Base layer", "bottom: heavy boxes and cans"),
         "middle": ("Middle layer", "boxes, totes and soft bags"),
         "top": ("Top layer", "light or crushable, goes last"),
         "non-food": ("Non-food", "keep apart from food")}


def plain_words(label):
    """Fallback for an item not in PLAIN: spell out the catalog shorthand."""
    out = []
    for w in label.replace("/", " and ").split():
        m = re.fullmatch(r"(\d+)#", w)
        out.append(f"{m.group(1)} lb" if m else WORDS.get(w, w.lower()))
    s = " ".join(out)
    return s[:1].upper() + s[1:]


def e(v):
    return html.escape(str(v))


def n(v):
    return f"{v:,g}" if isinstance(v, float) else f"{v:,}"


def plural(k, one, many=None):
    return f"{n(k)} {one if k == 1 else (many or one + 's')}"


def mark(l):
    """What a new volunteer needs to know about a line someone added or changed."""
    if l["change"] is None:
        return ""
    if l["change"] == "changed":
        text = l["note"] if l["note"].startswith("Changed from") else "Changed"
    else:
        text = "Added"
    return f"<div class='mark'>★ {e(text)}</div>"


def zone_head(p):
    name = ZONE[p["zone"]]
    k, src = p["pallet_count"], p["pallet_count_source"]
    if src == "whole_pallets":
        what = plural(k, 'whole pallet')
    elif src == "sheet_says_0":
        what = f"plan {plural(k, 'pallet')}"
    elif src == "estimate":
        what = f"about {plural(k, 'pallet')}"
    else:
        what = plural(k, "pallet")
    warn = ("<div class='warn'>The delivery sheet says 0 pallets here. Tell Transportation "
            "(the delivery team) before loading.</div>" if src == "sheet_says_0" else "")
    return (f"<div class='zone'><div class='zname'>{e(name.upper())}</div>"
            f"<div class='zmeta'>{e(what)} &middot; {n(p['lb'])} lb</div></div>{warn}")


def split_hint(l):
    """Milk is picked in single gallons (R7): say how to make up the count from full cases."""
    u, c = l.get("units"), l["cases"]
    if not u or not c:
        return ""
    per = round(u / c)
    full, loose = divmod(u, per)
    parts = ([plural(full, "full case")] if full else []) + \
            ([plural(loose, f"single {l['unit'].rstrip('s')}")] if loose else [])
    return f"<div class='hint'>= {e(' + '.join(parts))}</div>"


def row(l, unit):
    qty = (f"{n(l['units'])}<small>{e(l['unit'][:3])}</small>" if l.get("units")
           else n(l["cases"]))
    return (f"<div class='row{' star' if l['change'] else ''}'><span class='box'></span>"
            f"<span class='qty'>{qty}</span>"
            f"<span class='item'><b>{e(PLAIN.get(l['item_code']) or plain_words(l['description']))}</b>"
            f"<small>{e(l['item_code'])} &middot; {e(l['description'])}</small>{split_hint(l)}{mark(l)}</span>"
            f"<span class='got'></span></div>")


def total_text(d):
    """'48 cases', or '33 cases + 6 gallons' when milk is picked by the gallon."""
    lines = [l for p in d["pallets"] for l in p["lines"]]
    loose = {}
    for l in lines:
        if l.get("units"):
            loose[l["unit"]] = loose.get(l["unit"], 0) + l["units"]
    whole = sum(l["cases"] for l in lines if not l.get("units"))
    return " + ".join([plural(int(whole), "case")] + [f"{n(v)} {u}" for u, v in loose.items()])


def slip(d):
    date = datetime.date.fromisoformat(d["requested_date"])
    how = "Delivery" if d["delivery_or_pickup"] == "delivery" else "Pickup"
    if d["window"]:
        when = (f"<div><span>Driver window</span><b>{e(d['window'])}</b></div>"
                f"<div><span>Driver</span><b>{e(d['driver'])}</b></div>")
    else:
        when = (f"<div><span>Time</span><b>{e(d['time'])}</b></div>"
                f"<div><span>&nbsp;</span><i>partner's choice, no driver window yet</i></div>")
    build = sum(p["pallet_count"] for p in d["pallets"] if p["zone"] != "Forklift")
    lift = sum(p["pallet_count"] for p in d["pallets"] if p["zone"] == "Forklift")
    pallets = f"{n(build)} to build" + (f" + {n(lift)} by forklift" if lift else "")
    starred = any(l["change"] for p in d["pallets"] for l in p["lines"])

    body = []
    for p in d["pallets"]:
        unit = "Pallets" if p["zone"] == "Forklift" else "Cases"
        part = [zone_head(p), f"<div class='cols'><span></span><span>{unit}</span><span>Item</span><span>Got</span></div>"]
        layer = object()
        for l in p["lines"]:
            if l["layer"] != layer and l["layer"]:
                t, hint = LAYER[l["layer"]]
                part.append(f"<div class='layer'><span class='ztag'>{e(ZONE[p['zone']])}</span> {e(t)} <i>({e(hint)})</i></div>")
            layer = l["layer"]
            part.append(row(l, unit))
        # Keep the zone heading with its first item so it never sits alone at a column foot.
        first = next(i for i, x in enumerate(part) if x.startswith("<div class='row"))
        body.append("<div class='zblock'><div class='keep'>" + "".join(part[:first + 1]) + "</div>"
                    + "".join(part[first + 1:]) + "</div>")

    return f"""<section class='slip'>
  <header>
    <div class='title'><span>PICK LIST</span><b>{e(d['order_no'])}</b></div>
    <div class='facts'>
      <div><span>Partner</span><b>{e(d['partner_id'])}</b></div>
      <div><span>{how}</span><b>{date:%a} {e(d['requested_date'])}</b></div>
      {when}
      <div><span>Order total</span><b>{e(total_text(d))} &middot; {n(d['totals']['lb'])} lb</b></div>
      <div><span>Pallets</span><b>{e(pallets)}</b></div>
    </div>
  </header>
  <div class='how'>
    <p>Pick one area at a time. Build each pallet from the bottom up: <b>base</b> layer first, then <b>middle</b>, then <b>top</b>.
    Tick the box when the cases are on the pallet. If you got fewer, write how many under <b>Got</b>.</p>
    <p class='key'>Grey text = the code and label on the shelf and box.{' &nbsp;★ = added or changed after the partner ordered: double-check these.' if starred else ''}</p>
  </div>
  <div class='list'>{''.join(body)}</div>
  <footer>
    <div>Anything short or missing? ______________________________________________</div>
    <div>Picked by ________________ &nbsp; Checked by ________________</div>
  </footer>
</section>"""


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#e6e6e6;color:#000;font:11.5px/1.35 ui-monospace,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace}
.slip{width:8.5in;min-height:11in;margin:24px auto;background:#fff;padding:.45in .5in;box-shadow:0 1px 4px rgba(0,0,0,.25);display:flex;flex-direction:column}
header{border-bottom:2px solid #000;padding-bottom:8px}
.title{display:flex;justify-content:space-between;align-items:baseline;border-bottom:1px dashed #000;padding-bottom:6px;margin-bottom:8px}
.title span{font-size:13px;letter-spacing:3px;font-weight:700} .title b{font-size:26px;letter-spacing:1px}
.facts{display:grid;grid-template-columns:repeat(3,1fr);gap:6px 18px}
.facts span{display:block;font-size:9.5px;text-transform:uppercase;letter-spacing:1px;color:#555}
.facts b{font-size:15px} .facts i{font-size:10.5px;color:#555}
.how{padding:7px 0;border-bottom:1px dashed #000;font-size:10.5px}
.how p{margin:0 0 3px} .key{color:#555}
.list{columns:2;column-gap:28px;column-rule:1px dashed #999;padding-top:6px;flex:1}
.zblock{break-inside:auto} .keep{break-inside:avoid}
.zone{display:flex;justify-content:space-between;align-items:baseline;background:#000;color:#fff;padding:3px 6px;margin:8px 0 2px;break-after:avoid;break-inside:avoid}
.zname{font-weight:700;font-size:13px;letter-spacing:2px} .zmeta{font-size:10.5px;white-space:nowrap}
.ztag{border:1px solid #000;padding:0 3px;font-size:9px;letter-spacing:1px;text-transform:uppercase;margin-right:2px}
.warn{border:1.5px solid #000;padding:3px 6px;font-size:10px;font-weight:700;margin:3px 0;break-inside:avoid;break-after:avoid}
.cols{display:grid;grid-template-columns:18px 52px 1fr 38px;gap:6px;font-size:9px;text-transform:uppercase;letter-spacing:1px;color:#555;padding:2px 0;break-after:avoid}
.cols span:nth-child(2){text-align:right}
.layer{font-weight:700;font-size:10.5px;margin:6px 0 1px;border-bottom:1px solid #000;break-after:avoid}
.layer i{font-weight:400;color:#555}
.row{display:grid;grid-template-columns:18px 52px 1fr 38px;gap:6px;align-items:start;padding:4px 0;border-bottom:1px dotted #999;break-inside:avoid}
.box{width:14px;height:14px;border:1.5px solid #000;margin-top:2px}
.qty{text-align:right;font-weight:700;font-size:17px;line-height:1}
.qty small{display:block;font-size:9px;font-weight:400;letter-spacing:1px}
.hint{font-size:10.5px;margin-top:1px}
.item b{font-size:12.5px;font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.item small{display:block;font-size:9.5px;color:#666}
.mark{font-size:10px;font-weight:700;margin-top:1px}
.got{border-bottom:1px solid #000;height:16px}
footer{border-top:2px solid #000;margin-top:10px;padding-top:8px;font-size:11px;display:grid;gap:12px}
@page{size:letter;margin:0}
@media print{body{background:#fff}.slip{margin:0;box-shadow:none;break-after:page}}
"""


def render(data):
    slips = "".join(slip(d) for d in data["pick_lists"])
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Pick lists</title>"
            f"<style>{CSS}</style></head><body>{slips}</body></html>")


def main(argv):
    args = [a for a in argv[1:]]
    order = None
    if "--order" in args:
        i = args.index("--order")
        order = args[i + 1]
        del args[i:i + 2]
    path = Path(args[0]) if args else HERE / "fixtures" / "pick_lists.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != "1":
        sys.exit(f"unknown schema_version {data.get('schema_version')!r}: refusing to print")
    if order:
        data = dict(data, pick_lists=[d for d in data["pick_lists"] if d["order_no"] == order])
        if not data["pick_lists"]:
            sys.exit(f"no pick list for {order}")
    sys.stdout.write(render(data))


if __name__ == "__main__":
    main(sys.argv)
