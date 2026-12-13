"""Build four example pick-list layouts from the Problem 3 exports.

Each layout shows a real sample order, so they can be compared on paper:
  A. Receipt strip      - narrow, one column, like a till receipt
  B. Clipboard sheet    - landscape, one column per temperature zone
  C. Pallet builder     - a drawing of each pallet, layer by layer
  D. Zone cards         - large print, one card per zone, with pallet labels

Shared rules, so every layout reads the same way:
  * Walk order: Dry, then Cooler, then Freezer last; forklift pallets apart.
  * Stack order inside a zone: base (dense, square, heavy), middle, top
    (crushable); heavier cases first within a layer.
  * Cases to pick = cases released at processing, not cases ordered.
  * Lines added from the partner's comment are starred.

Usage:
    python prototypes/pick-list-layouts/build_pick_lists.py <data_dir> <triage_csv> <out_html>
"""
import csv
import html
import sys
from collections import defaultdict
from pathlib import Path

EXAMPLES = [  # (layout, order) - real orders on the Dec 7-11 delivery sheets
    ("A", "SO900393"),
    ("B", "SO900300"),
    ("C", "SO900410"),
    ("D", "SO900360"),
]
ZONES = [("Dry", "DRY", "#b07a2a"), ("Refrigerated", "COOLER", "#2f6fd6"), ("Frozen", "FREEZER", "#5b3fb5")]
FORKLIFT = {"N9001", "U9900", "M5500"}  # whole-pallet items
NONFOOD = "Non-food / mixed goods"
BASE = {  # dense, square or heavy: bottom of the pallet
    "G7040", "G7041", "G7045", "G7050", "G7006", "G7055", "G7001", "G7002", "G7005",
    "G7035", "G7080", "G7090", "V8001", "V8005", "P1104", "P1108", "P1160",
    "D2001", "D2002", "F5001", "F5010", "F5012", "F5020", "F5030",
}
TOP = {  # light or crushable: top of the pallet
    "B3001", "B3005", "B3010", "P1152", "P1171", "P1140", "D2020", "D2014",
    "L4001", "L4005", "G7030", "F5040", "Z6005",
}
LAYER_NAME = {0: "BASE", 1: "MIDDLE", 2: "TOP", 3: "NON-FOOD"}
e = html.escape


def layer(item):
    if item["category"] == NONFOOD:
        return 3
    return 0 if item["code"] in BASE else 2 if item["code"] in TOP else 1


def load(data_dir, triage_csv):
    d = Path(data_dir)
    food = {r["item_code"]: r for r in csv.DictReader(open(d / "p3_available_food_list.csv"))}
    orders = {r["order_no"]: r for r in csv.DictReader(open(d / "p3_orders.csv"))}
    sheets = {r["order_no"]: r for r in csv.DictReader(open(d / "p3_delivery_sheets.csv"))}
    lines = defaultdict(list)
    for r in csv.DictReader(open(d / "p3_order_lines.csv")):
        if not r["line_result"].startswith(("added by warehouse", "placeholder")):
            lines[r["order_no"]].append(r)
    triage = defaultdict(list)
    for r in csv.DictReader(open(triage_csv)):
        triage[r["order_no"]].append(r)
    return food, orders, sheets, lines, triage


def build_order(no, food, orders, sheets, lines, triage):
    """One order as plain data: header, items per zone in stack order, removed lines."""
    o, s = orders[no], sheets.get(no, {})
    items, removed = [], []

    def item(code, cases, ordered=None, star=False, staff=False):
        f = food.get(code, {})
        return dict(code=code, desc=f.get("description", code), packing=f.get("packing", ""),
                    storage=f.get("storage", "Dry"), category=f.get("category", ""),
                    lb=int(f.get("weight_per_case_lb") or 0), cases=cases, ordered=ordered,
                    star=star, staff=staff)

    for l in lines[no]:
        if l["line_result"] == "removed":
            removed.append(item(l["item_code"], 0, l["cases_ordered"]) | {"why": l["removal_reason"]})
            continue
        rel = l["cases_released"] or l["cases_ordered"]
        items.append(item(l["item_code"], int(rel),
                          ordered=l["cases_ordered"] if rel != l["cases_ordered"] else None))
    for r in triage[no]:  # additions from the comment that a person approves
        if r["tier"][0] in "12" and r["item_code"] and r["proposed_action"].startswith(("Add", "Suggest")):
            qty = float(r["proposed_cases"]) if r["proposed_cases"] else None  # milk can be 1.5 cases (R7)
            qty = int(qty) if qty is not None and qty.is_integer() else qty
            items.append(item(r["item_code"], qty, star=True, staff=qty is None))

    zones = {}
    for storage, label, color in ZONES:
        z = [i for i in items if i["storage"] == storage and i["code"] not in FORKLIFT]
        z.sort(key=lambda i: (layer(i), -i["lb"]))
        if z:
            sheet = s.get({"Dry": "pallets_dry", "Refrigerated": "pallets_refrigerated",
                           "Frozen": "pallets_frozen"}[storage], "")
            # The sheet sometimes says 0 pallets for a zone that has lines: build 1 and flag it.
            zones[label] = dict(items=z, color=color, pallets=sheet if sheet not in ("", "0") else "1",
                                check=sheet == "0")
    n = 1
    for z in zones.values():  # one running pick number across the walk
        for i in z["items"]:
            i["n"] = n
            n += 1
    forklift = [i for i in items if i["code"] in FORKLIFT]
    known = [i for i in items if i["cases"]]
    return dict(
        no=no, partner=o["partner_id"], date=o["requested_date"], mode=o["delivery_or_pickup"],
        driver=s.get("driver", ""), window=s.get("window_given", ""), chose=o["time_partner_chose"],
        note=s.get("handwritten_note", ""), comment=o["comment_box"], zones=zones, forklift=forklift,
        removed=removed, cases=sum(i["cases"] for i in known), lbs=sum(i["cases"] * i["lb"] for i in known),
        stars=[i for i in items if i["star"]], lines=len(items),
    )


def qty(i):
    return '<span class="blank" title="staff sets cases"></span>' if i["staff"] else str(i["cases"])


def star_note(i):
    if i["staff"]:
        return "from comment · staff sets cases"
    if i.get("set_by_staff"):
        return "from comment · cases set by staff"
    if i["star"]:
        return "from comment"
    if i["ordered"]:
        return f"ordered {i['ordered']}, cut at processing"
    return ""


# ---------------------------------------------------------------- layout A
def layout_a(d):
    rows = []
    for label, z in d["zones"].items():
        check = f'<div class="a-check">⚠ Delivery sheet shows 0 {label.lower()} pallets: tell the loader</div>' if z["check"] else ""
        rows.append(f'<div class="a-zone">── {label} ── {z["pallets"]} pallet(s) · stack bottom → top ──</div>{check}')
        last = None
        for i in z["items"]:
            if layer(i) != last:
                last = layer(i)
                rows.append(f'<div class="a-layer">{LAYER_NAME[last]}</div>')
            rows.append(f'''<div class="a-row"><span class="cb"></span><span class="a-n">{i["n"]:>2}</span>
              <span class="a-desc">{"★ " if i["star"] else ""}{e(i["desc"])}<small>{e(i["code"])} · {e(i["packing"])} · {i["lb"]} lb/cs{" · " + e(star_note(i)) if star_note(i) else ""}</small></span>
              <span class="a-q">{qty(i)}</span><span class="a-got">___</span></div>''')
    fork = "".join(f'<div class="a-row"><span class="cb"></span><span class="a-n">F</span><span class="a-desc">{e(i["desc"])}<small>{e(i["code"])} · forklift</small></span><span class="a-q">{qty(i)}</span><span class="a-got">___</span></div>' for i in d["forklift"])
    gone = "".join(f'<div class="a-gone">✕ {e(i["desc"])} ({i["ordered"]}) · {e(i["why"])}</div>' for i in d["removed"])
    return f'''
    <div class="a-paper">
      <div class="a-center"><b>PICK LIST</b><br>{d["no"]}</div>
      <div class="a-hr"></div>
      <div class="a-kv"><span>Partner</span><b>{d["partner"]}</b></div>
      <div class="a-kv"><span>{d["mode"]}</span><b>{d["date"]}</b></div>
      <div class="a-kv"><span>Window · {d["driver"]}</span><b>{d["window"] or "—"}</b></div>
      <div class="a-kv"><span>Total</span><b>{d["cases"]} cs · ~{d["lbs"]:,} lb</b></div>
      {f'<div class="a-star">★ Added from comment: “{e(d["comment"])}”</div>' if d["stars"] else ""}
      <div class="a-hr"></div>
      <div class="a-cols"><span></span><span>#</span><span>ITEM</span><span>CS</span><span>GOT</span></div>
      {"".join(rows)}
      {f'<div class="a-zone">── FORKLIFT ──</div>{fork}' if fork else ""}
      {f'<div class="a-zone">── NOT PICKING ──</div>{gone}' if gone else ""}
      <div class="a-hr"></div>
      <div class="a-sign">Shorts: ____________________<br><br>Picked ______ Checked ______</div>
    </div>'''


# ---------------------------------------------------------------- layout B
def layout_b(d):
    cols = []
    for label, z in d["zones"].items():
        cells = "".join(f'''<tr class="{"star" if i["star"] else ""}"><td><span class="cb big"></span></td>
            <td><b>{e(i["desc"])}</b>{" ★" if i["star"] else ""}<div class="sub">{e(i["code"])} · {e(i["packing"])}{" · " + e(star_note(i)) if star_note(i) else ""}</div></td>
            <td class="num">{qty(i)}</td><td class="lay l{layer(i)}">{LAYER_NAME[layer(i)][0]}</td><td class="got"></td></tr>''' for i in z["items"])
        cols.append(f'''<div class="b-col" style="--c:{z["color"]}">
          <div class="b-head"><span class="b-step">{len(cols) + 1}</span>{label}<span class="b-pal">{z["pallets"]} pallet{" ⚠" if z["check"] else ""}</span></div>
          <table><tr><th></th><th>Item</th><th>Cases</th><th title="Stack layer">Lyr</th><th>Got</th></tr>{cells}</table>
          <div class="b-tot">{sum(i["cases"] or 0 for i in z["items"])} cases · ~{sum((i["cases"] or 0) * i["lb"] for i in z["items"]):,} lb</div></div>''')
    gone = ", ".join(f'{e(i["desc"])} ({e(i["why"]).lower()})' for i in d["removed"])
    return f'''
    <div class="b-paper">
      <div class="b-top">
        <div><div class="b-label">Order</div><div class="b-big">{d["no"]}</div></div>
        <div><div class="b-label">Partner</div><div class="b-big">{d["partner"]}</div></div>
        <div><div class="b-label">{d["mode"]}</div><div class="b-big">{d["date"]}</div></div>
        <div><div class="b-label">Driver window</div><div class="b-big">{d["window"] or "—"}</div><div class="sub">{d["driver"]} · partner chose {d["chose"]}</div></div>
        <div><div class="b-label">Total</div><div class="b-big">{d["cases"]} cs</div><div class="sub">~{d["lbs"]:,} lb</div></div>
      </div>
      {f'<div class="b-star">★ From partner comment, approved by staff: “{e(d["comment"])}”</div>' if d["stars"] else ""}
      <div class="b-walk">Walk left → right. Stack each pallet <b>B</b>ase → <b>M</b>iddle → <b>T</b>op. Freezer last.</div>
      <div class="b-cols">{"".join(cols)}</div>
      {f'<div class="b-gone"><b>Not picking:</b> {gone}</div>' if gone else ""}
      <div class="b-foot"><span>Shorts / notes: ______________________________________________</span><span>Picked by ________ Checked by ________ Time ______</span></div>
    </div>'''


# ---------------------------------------------------------------- layout C
def layout_c(d):
    pallets, lists = [], []
    for label, z in d["zones"].items():
        layers = defaultdict(list)
        for i in z["items"]:
            layers[layer(i)].append(i)
        stack = ""
        for L in sorted(layers, reverse=True):  # draw top layer first
            blocks = "".join(f'<div class="c-blk{" star" if i["star"] else ""}" style="flex:{max(i["cases"] or 2, 1) * max(i["lb"], 8)}"><b>{i["n"]}</b>{e(i["desc"][:14])}</div>' for i in layers[L])
            stack += f'<div class="c-layer"><span class="c-ln">{LAYER_NAME[L]}</span><div class="c-blocks">{blocks}</div></div>'
        pallets.append(f'''<div class="c-pallet" style="--c:{z["color"]}"><div class="c-ph">{label} <small>{z["pallets"] or "?"} pallet</small></div>
            {stack}<div class="c-wood"></div><div class="c-wood2"><span></span><span></span><span></span></div></div>''')
        lists.append(f'<tr class="c-zh" style="--c:{z["color"]}"><td colspan="5">{label}</td></tr>' + "".join(
            f'<tr><td><span class="cb"></span></td><td class="c-num">{i["n"]}</td><td>{e(i["desc"])}{" ★" if i["star"] else ""}<div class="sub">{e(i["packing"])} · {i["lb"]} lb/cs{" · " + e(star_note(i)) if star_note(i) else ""}</div></td><td class="num">{qty(i)}</td><td class="got"></td></tr>'
            for i in z["items"]))
    return f'''
    <div class="c-paper">
      <div class="c-head"><div><b>{d["no"]}</b> · {d["partner"]} · {d["mode"]} {d["date"]}</div><div>Window <b>{d["window"] or "—"}</b> · {d["driver"]} · {d["cases"]} cs · ~{d["lbs"]:,} lb</div></div>
      {f'<div class="b-star">★ From comment: “{e(d["comment"])}”</div>' if d["stars"] else ""}
      <div class="c-body">
        <div class="c-pallets"><div class="c-hint">Build each pallet like this. Numbers match the list; block width ≈ weight.</div>{"".join(pallets)}</div>
        <table class="c-list"><tr><th></th><th>#</th><th>Pick in this order</th><th>Cases</th><th>Got</th></tr>{"".join(lists)}</table>
      </div>
      <div class="b-foot"><span>Shorts: __________________________________</span><span>Picked ______ Checked ______</span></div>
    </div>'''


# ---------------------------------------------------------------- layout D
def layout_d(d):
    cards = []
    zones = list(d["zones"].items())
    for k, (label, z) in enumerate(zones, 1):
        rows = "".join(f'''<div class="d-row{" star" if i["star"] else ""}"><span class="cb huge"></span>
            <div class="d-q">{qty(i)}</div><div class="d-item">{e(i["desc"])}<div class="sub">{e(i["code"])} · {e(i["packing"])} · {LAYER_NAME[layer(i)].lower()}{" · ★ " + e(star_note(i)) if star_note(i) else ""}</div></div></div>''' for i in z["items"])
        n = int(z["pallets"] or 1) or 1
        labels = "".join(f'''<div class="d-tag" style="--c:{z["color"]}"><div class="d-tag-z">{label}</div><div class="d-tag-o">{d["no"]}</div>
            <div>{d["partner"]} · {d["date"]} · {d["window"] or d["mode"]}</div><div class="d-tag-p">PALLET {p} OF {n}</div></div>''' for p in range(1, n + 1))
        cards.append(f'''<div class="d-card" style="--c:{z["color"]}">
          <div class="d-head"><span>STOP {k} OF {len(zones)}</span><b>{label}</b><span>{len(z["items"])} items · {z["pallets"]} pallet{" (sheet says 0: check)" if z["check"] else ""}</span></div>
          {rows}
          <div class="d-short">Short or damaged? Write it here: ______________________</div>
          <div class="d-cut">✂ - - - - - - - pallet labels: tape one to each pallet - - - - - - -</div>
          <div class="d-tags">{labels}</div></div>''')
    return f'''
    <div class="d-paper">
      <div class="d-top"><div class="d-big">{d["no"]}</div><div>{d["partner"]} · {d["mode"]} <b>{d["date"]}</b> · driver window <b>{d["window"] or "—"}</b></div></div>
      {f'<div class="b-star">★ Partner asked in the comment: “{e(d["comment"])}”. Staff will write the cases before picking.</div>' if any(i["staff"] for i in d["stars"]) else (f'<div class="b-star">★ From comment: “{e(d["comment"])}”</div>' if d["stars"] else "")}
      <div class="d-cards">{"".join(cards)}</div>
    </div>'''


CSS = """
*{box-sizing:border-box} body{margin:0;background:#e9e7e2;font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:#1d1d1d}
.intro{max-width:1100px;margin:24px auto;padding:0 20px} .intro h1{margin:0 0 6px;font-size:22px}
.intro table{border-collapse:collapse;margin-top:10px;background:#fff} .intro td,.intro th{border:1px solid #d6d3cc;padding:6px 10px;text-align:left;vertical-align:top}
.ex{max-width:1100px;margin:30px auto;padding:0 20px} .ex>h2{font-size:17px;margin:0 0 2px} .ex>p{margin:0 0 12px;color:#5f5d57}
.sub{font-size:11px;color:#6b6962;font-weight:normal} .num{text-align:center;font-weight:700;font-size:16px}
.cb{display:inline-block;width:14px;height:14px;border:1.5px solid #222;border-radius:2px;vertical-align:middle;flex:none}
.cb.big{width:20px;height:20px} .cb.huge{width:30px;height:30px;border-width:2.5px;border-radius:4px}
.blank{display:inline-block;width:1.6em;height:1.1em;border:2px dashed #b08a2a;border-radius:4px;vertical-align:middle}
.got{border-bottom:1px solid #999;min-width:40px}
.b-star{background:#fff6d8;border:1px dashed #c9a23c;padding:6px 10px;margin:8px 0;border-radius:4px;font-size:13px}
/* A: receipt */
.a-paper{width:340px;background:#fff;margin:0 auto;padding:18px 16px 24px;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;box-shadow:0 2px 6px rgba(0,0,0,.15);
  -webkit-mask:radial-gradient(circle 6px at 50% 100%,transparent 98%,#000) 0 0/14px 100%}
.a-center{text-align:center;font-size:15px;line-height:1.3} .a-hr{border-top:1px dashed #333;margin:8px 0}
.a-kv{display:flex;justify-content:space-between} .a-kv span{color:#555}
.a-star{margin-top:6px;font-size:11px;background:#f3f0e6;padding:4px}
.a-cols,.a-row{display:grid;grid-template-columns:18px 20px 1fr 30px 34px;gap:4px;align-items:start}
.a-cols{font-size:10px;color:#555} .a-row{padding:3px 0;border-bottom:1px dotted #ccc} .a-row small{display:block;font-size:9.5px;color:#666}
.a-q{text-align:right;font-weight:700;font-size:13px} .a-got{text-align:right;color:#999}
.a-zone{text-align:center;font-weight:700;margin:12px 0 4px} .a-layer{font-size:9.5px;letter-spacing:1px;color:#777;margin-top:4px}
.a-check{text-align:center;font-size:10.5px;background:#fbe9e7;padding:2px}
.a-gone{text-decoration:line-through;color:#777;font-size:11px} .a-sign{font-size:11px}
/* B: clipboard */
.b-paper{background:#fff;padding:22px 26px;box-shadow:0 2px 6px rgba(0,0,0,.15)}
.b-top{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;border-bottom:3px solid #1d1d1d;padding-bottom:10px}
.b-label{font-size:10px;text-transform:uppercase;letter-spacing:1px;color:#6b6962} .b-big{font-size:21px;font-weight:800}
.b-walk{margin:8px 0;font-size:13px} .b-cols{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.b-col{border:2px solid var(--c);border-radius:8px;overflow:hidden} .b-col table{width:100%;border-collapse:collapse}
.b-head{background:var(--c);color:#fff;padding:8px 10px;font-weight:800;font-size:16px;display:flex;align-items:center;gap:8px}
.b-step{background:#fff;color:var(--c);border-radius:50%;width:24px;height:24px;display:inline-flex;align-items:center;justify-content:center;font-size:14px}
.b-pal{margin-left:auto;font-weight:500;font-size:12px}
.b-col th{font-size:10px;color:#6b6962;text-align:left;padding:4px 6px} .b-col td{padding:6px;border-top:1px solid #eee;vertical-align:middle}
.b-col tr.star td{background:#fff6d8} .lay{font-weight:800;text-align:center;font-size:12px;border-radius:3px}
.lay.l0{color:#7a4b00} .lay.l1{color:#555} .lay.l2{color:#2e7d4f} .lay.l3{color:#b3392f}
.b-tot{padding:6px 10px;font-size:12px;color:#6b6962;border-top:1px solid #ddd}
.b-gone{margin-top:10px;font-size:12px;color:#6b6962} .b-foot{display:flex;justify-content:space-between;margin-top:16px;font-size:13px;gap:20px;flex-wrap:wrap}
/* C: pallet builder */
.c-paper{background:#fff;padding:20px 24px;box-shadow:0 2px 6px rgba(0,0,0,.15)}
.c-head{display:flex;justify-content:space-between;font-size:15px;border-bottom:2px solid #1d1d1d;padding-bottom:6px;flex-wrap:wrap;gap:8px}
.c-body{display:grid;grid-template-columns:1.15fr 1fr;gap:24px;margin-top:10px}
.c-hint{font-size:12px;color:#6b6962;margin-bottom:8px} .c-pallets{display:flex;flex-direction:column;gap:14px}
.c-pallet{border-left:5px solid var(--c);padding-left:10px} .c-ph{font-weight:800;color:var(--c);margin-bottom:4px}
.c-layer{display:flex;align-items:stretch;gap:6px;margin-bottom:2px} .c-ln{width:62px;font-size:9.5px;letter-spacing:1px;color:#777;align-self:center}
.c-blocks{flex:1;display:flex;gap:2px} .c-blk{min-width:44px;background:color-mix(in srgb,var(--c) 14%,#fff);border:1.5px solid var(--c);border-radius:3px;padding:3px 4px;font-size:10px;line-height:1.15;overflow:hidden;height:40px}
.c-blk b{display:block;font-size:12px} .c-blk.star{background:#fff1c2;border-style:dashed}
.c-wood{height:7px;background:#b58b57;margin-left:68px;border-radius:1px} .c-wood2{margin-left:68px;display:flex;justify-content:space-between}
.c-wood2 span{width:18px;height:7px;background:#9a7444}
.c-list{border-collapse:collapse;width:100%;align-self:start} .c-list th{font-size:10px;text-align:left;color:#6b6962;padding:3px 5px}
.c-list td{padding:5px;border-top:1px solid #eee;vertical-align:middle} .c-num{font-weight:800;font-size:15px}
.c-zh td{background:var(--c);color:#fff;font-weight:700;font-size:12px;padding:3px 6px}
/* D: zone cards */
.d-paper{background:#fff;padding:20px 24px;box-shadow:0 2px 6px rgba(0,0,0,.15)}
.d-top{display:flex;align-items:baseline;gap:16px;flex-wrap:wrap;font-size:16px} .d-big{font-size:30px;font-weight:900}
.d-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-top:10px}
.d-card{border:3px solid var(--c);border-radius:12px;padding:0 0 10px;overflow:hidden}
.d-head{background:var(--c);color:#fff;padding:10px 14px;display:flex;flex-direction:column}
.d-head b{font-size:28px;line-height:1.1} .d-head span{font-size:12px;opacity:.9}
.d-row{display:flex;gap:12px;align-items:center;padding:10px 14px;border-bottom:1px solid #eee}
.d-row.star{background:#fff6d8} .d-q{font-size:30px;font-weight:900;min-width:58px;text-align:center}
.d-item{font-size:17px;font-weight:700;line-height:1.2} .d-short{padding:10px 14px;font-size:13px}
.d-cut{font-size:11px;color:#888;text-align:center;margin:4px 0 8px} .d-tags{display:flex;flex-wrap:wrap;gap:8px;padding:0 14px}
.d-tag{border:2px solid var(--c);border-radius:6px;padding:6px 10px;font-size:11px;flex:1;min-width:130px}
.d-tag-z{color:var(--c);font-weight:900;font-size:14px} .d-tag-o{font-weight:900;font-size:18px} .d-tag-p{font-weight:800;margin-top:2px}
@media print{body{background:#fff}.intro{display:none}.ex{page-break-after:always;margin:0;max-width:none}.ex>p{display:none}
 .a-paper,.b-paper,.c-paper,.d-paper{box-shadow:none}}
"""

LAYOUTS = {
    "A": ("A · Receipt strip", "Narrow, one column, top to bottom in walking order. Prints on a receipt printer or a half sheet and fits in a pocket.", layout_a),
    "B": ("B · Clipboard sheet", "Landscape letter page. Each temperature zone is a colored column; walk left to right. Big header for the facts the loader checks.", layout_b),
    "C": ("C · Pallet builder", "Draws each pallet as it should be stacked, bottom to top. The numbered list on the right is the pick order, and the numbers match the drawing.", layout_c),
    "D": ("D · Zone cards + pallet labels", "Large print, one card per zone. Easy to read at arm's length or on a tablet, with a cut-off label for each pallet.", layout_d),
}


def main(data_dir, triage_csv, out_html):
    data = load(data_dir, triage_csv)
    parts = []
    for key, no in EXAMPLES:
        title, blurb, fn = LAYOUTS[key]
        parts.append(f'<section class="ex"><h2>{title} <span class="sub">· order {no}</span></h2><p>{blurb}</p>{fn(build_order(no, *data))}</section>')
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Pick list layouts · 4 examples</title><style>{CSS}</style></head><body>
<div class="intro"><h1>Pick list: four layout examples</h1>
<div>Every example is a real sample order and follows the same rules, so you can compare them side by side.</div>
<table><tr><th>Walk order</th><td>Dry → Cooler → Freezer (last, so frozen food is out the shortest time). Forklift pallets are listed separately.</td></tr>
<tr><th>Stack order</th><td><b>Base</b>: dense, square or heavy (cans, rice, milk, frozen meat) · <b>Middle</b>: boxes and mixed · <b>Top</b>: crushable (bread, salad, eggs, berries) · <b>Non-food</b>: its own layer, never mixed into food</td></tr>
<tr><th>Cases</th><td>Cases released at processing, not cases ordered. Cut lines say so, and removed lines are listed under "Not picking".</td></tr>
<tr><th>★</th><td>Added from the partner's comment after staff approval. "____" means staff set the cases in review.</td></tr>
<tr><th>Not in the data</th><td>Aisle or bin locations. With them, the walk order could follow the real route.</td></tr></table></div>
{''.join(parts)}</body></html>"""
    Path(out_html).write_text(page)
    print(f"{out_html}: layouts {', '.join(k + '=' + n for k, n in EXAMPLES)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
