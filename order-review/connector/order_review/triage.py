"""Triage partner order comments into business-rule categories (R1 to R8, R11).

Reads the Problem 3 exports (orders, order lines, available food list) and
writes one row per detected request in each order's comment box: its
category, priority tier, proposed order line (if any) and what staff still
decide. Nothing here changes an order; every proposal goes to staff.

Usage:
    python -m order_review.triage <data_dir> <out_csv>

tools/triage_comments.py at the repo root is a thin wrapper around this module,
so the committed output/comment_triage.csv stays reproducible.
"""
import csv
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

from .redact import redact_rows

# ---- Normalization: Spanish and shorthand to one vocabulary -------------
SUBS = [
    (r"\bleche\b", "milk"), (r"\bgalones\b", "gal"), (r"\bgallons?\b", "gal"),
    (r"\bseis\b", "6"), (r"\bfamilias\b", "families"), (r"\bfam\b", "families"),
    (r"\bbxs\b", "boxes"), (r"\bwk\b", "week"), (r"\bb4\b", "before"),
]

def norm(text):
    t = text.lower()
    for pat, rep in SUBS:
        t = re.sub(pat, rep, t)
    return t

# ---- Item map: request word -> inventory item code ----------------------
ITEM_WORDS = {
    "eggs": ("D2020", r"\beggs?\b"),
    "bread": ("B3001", r"\bbread\b"),
    "turkey": ("F5020", r"\bturkeys?\b"),
    "diapers": ("N9005", r"\bdiapers?\b"),
    "protein": ("F5001", r"\b(protein|meat)\b"),
}
RICE = {"G7001", "G7002"}
PASTA_DEFAULT = "G7011"  # PASTA ASST, no cost to partner
OATS = {"G7035"}

TIERS = {
    1: "1 - Direct to order line",
    2: "2 - Line needs one staff input",
    3: "3 - Change to existing lines",
    4: "4 - Not an order line (route)",
}


def keep_line(r):
    """Lines staff already keyed from the comment are rebuilt by triage, so skip them."""
    return not r["line_result"].startswith(("added by warehouse", "placeholder"))


def load(data_dir):
    d = Path(data_dir)
    # Contact details are voided before anything reads a comment.
    orders = redact_rows(list(csv.DictReader(open(d / "p3_orders.csv", newline="", encoding="utf-8"))))[0]
    lines = defaultdict(list)
    for r in csv.DictReader(open(d / "p3_order_lines.csv", newline="", encoding="utf-8")):
        if not keep_line(r):
            continue
        lines[r["order_no"]].append(r)
    food = {r["item_code"]: r for r in csv.DictReader(open(d / "p3_available_food_list.csv", newline="", encoding="utf-8"))}
    return orders, lines, food


def stock_checks(code, qty, food):
    """Return (ok, notes) for an item and an optional case quantity."""
    item = food.get(code)
    if not item:
        return False, ["not on Available Food List"]
    notes = []
    ok = True
    avail = int(item["cases_available"] or 0)
    if avail == 0:
        ok = False
        notes.append("0 cases available")
    if qty is not None and qty > avail:
        ok = False
        notes.append(f"asks {qty}, only {avail} available")
    lim = item["limit_per_agency_cases"]
    if lim and qty is not None and qty > int(lim):
        ok = False
        notes.append(f"over agency limit of {lim}")
    if item["no_cost_to_partner"] != "yes":
        ok = False
        notes.append(f"partner cost ${item['price_per_case']}/case")
    return ok, notes


def detect(comment, order, lines, food, prior_orders):
    """Yield dicts, one per request found in a comment."""
    t = norm(comment)
    found = []

    def add(category, tier, code="", qty="", action="", staff=""):
        desc = food[code]["description"] if code in food else ""
        found.append(dict(category=category, tier=TIERS[tier], item_code=code,
                          item=desc, proposed_cases=qty, proposed_action=action,
                          staff_decides=staff))

    # Tier 4: delivery instructions
    if re.search(r"\bcall\b", t):
        add("Delivery instruction: call ahead", 4, action="Copy to delivery sheet note for driver",
            staff="Transportation confirms; no order line")
    if re.search(r"before 11|leave at (noon|12)|out at noon", t):
        add("Delivery instruction: time window", 4, action="Copy to delivery sheet; compare to driver window",
            staff="Transportation confirms window or tells partner the real window")
    # Tier 4: product questions
    if "mixed goods" in t:
        add("Question about a listed item", 4, code="N9001",
            action="Answer from item spec (1 pallet, ~400 lb); no line change",
            staff="Facilitator replies to partner")

    # Tier 3: changes to existing lines
    if "oats" in t and re.search(r"cancel|remove|take|off", t):
        hit = [l for l in lines if l["item_code"] in OATS]
        if hit:
            add("Cancel an existing line", 3, code=hit[0]["item_code"], qty="0",
                action=f"Remove line ({hit[0]['cases_ordered']} cases ordered)",
                staff="Approve removal")
        else:
            add("Cancel an existing line", 3, code="G7035",
                action="No oats line on this order: nothing to cancel",
                staff="Close with no change; tell partner if needed")
    if "rice" in t and "pasta" in t:
        hit = [l for l in lines if l["item_code"] in RICE]
        if hit:
            q = hit[0]["cases_ordered"]
            lim = food[PASTA_DEFAULT]["limit_per_agency_cases"]
            qn = min(int(q), int(lim)) if lim else int(q)
            add("Swap one item for another", 3, code=PASTA_DEFAULT, qty=str(qn),
                action=f"Remove {hit[0]['item_code']} x{q}; add {PASTA_DEFAULT} x{qn}",
                staff="Approve swap (capped at agency limit)" if qn < int(q) else "Approve swap")
        else:
            add("Swap one item for another", 3, code=PASTA_DEFAULT,
                action="No rice line on this order: nothing to swap",
                staff="Ask partner: add pasta instead?")
    if "freezer" in t:
        frz = [l for l in lines if l["storage"] == "Frozen"]
        if frz:
            codes = ", ".join(f"{l['item_code']} x{l['cases_ordered']}" for l in frz)
            add("Storage limit conflicts with order", 3,
                action=f"Hold frozen lines: {codes}",
                staff="Remove, reduce or keep each frozen line")
        else:
            add("Storage limit (no conflict)", 4,
                action="No frozen lines on order; note for future orders",
                staff="None")
    if re.search(r"same (order )?as last|repeat last", t):
        prev = prior_orders(order)
        if prev:
            add("Repeat a previous order", 3,
                action=f"Copy lines from {prev['order_no']} ({prev['placed_at'][:10]})",
                staff="Confirm copy and check stock on each line")
        else:
            add("Repeat a previous order", 3,
                action="No earlier order from this partner in the export",
                staff="Ask partner what to send")

    # Tier 1: item + explicit quantity
    m = None
    if "milk" in t:
        m = (re.search(r"(\d+)\s*\(?gal\b", t) or re.search(r"(\d+)\s*milk", t)
             or re.search(r"milk[^\d]{0,20}(\d+)", t))
    if m:
        gal = int(m.group(1))
        cases = math.ceil(gal / 4)  # D2001 packs 4 x 1 gal
        ok, notes = stock_checks("D2001", cases, food)
        extra = f" (rounded up from {gal} gal to {cases * 4} gal)" if gal % 4 else ""
        add("Item + quantity, in stock" if ok else "Item + quantity, stock or limit issue",
            1 if ok else 2, "D2001", str(cases),
            f"Add D2001 x{cases}{extra}",
            ("Bulk approve" + (" (rounded up to a full case)" if extra else "")) if ok
            else "; ".join(notes))
    m = (re.search(r"(\d+)\s*(?:produce\s*)?boxes?\b", t)
         or re.search(r"produce[^\d]{0,6}(\d+)\s*boxes?\b", t)
         or re.search(r"(\d+)\s*produce", t))
    if m and "families" not in t:
        n = int(m.group(1))
        ok, notes = stock_checks("M3000", n, food)
        add("Item + quantity, in stock" if ok else "Item + quantity, stock or limit issue",
            1 if ok else 2, "M3000", str(n), f"Add M3000 x{n} (real count, not a 1 lb placeholder)",
            "Bulk approve" if ok else "; ".join(notes))
    elif "produce" in t and "families" in t:
        fam = re.search(r"(\d+)\s*families|families[^\d]*(\d+)|(\d+)", t)
        n = next(g for g in fam.groups() if g)
        add("Item clear, quantity is a need (families)", 2, "M3000", "",
            f"Add M3000; size for {n} families",
            "Set boxes from a families-to-boxes rule")

    # Tier 2: item named, no quantity
    for word, (code, pat) in ITEM_WORDS.items():
        if re.search(pat, t):
            ok, notes = stock_checks(code, None, food)
            if word == "protein":
                add("Item vague, quantity missing", 2, code, "",
                    "Suggest F5001; alternatives F5010 (limit 4), F5012 (limit 6)",
                    "Pick item and cases")
            else:
                staff = "Set cases"
                if notes:
                    staff += "; " + "; ".join(notes)
                if word == "turkey":
                    staff += "; frozen, check partner freezer"
                add("Item clear, quantity missing", 2, code, "",
                    f"Add {code}, cases blank", staff)

    if not found and t.strip():
        add("Unrecognized", 4, action="No rule matched", staff="Read and decide")
    return found


OPEN = {"Entered", "Reviewed", "Confirmed"}  # not yet picked or released


def apply_impact(rows, orders, food):
    """R11 and check 7: break ties by impact (people fed, proxy: order pounds).

    Requests on open orders that would add the same item compete for its
    stock. Rank them by the order's approx_lbs_ordered, largest first (equal
    pounds: earlier order first). Requests with a stated quantity are filled
    in that order from cases_available ("cases left after open orders"); one
    left short drops to Tier 2 with what is left. Nothing is decided here:
    the rank and pounds ride on the row so staff can see why.
    """
    for r in rows:
        r["approx_lbs_ordered"] = orders[r["order_no"]]["approx_lbs_ordered"]
        r["impact_rank"] = ""
    groups = defaultdict(list)
    for r in rows:
        if r["item_code"] in food and r["tier"][0] in "12" and r["status"] in OPEN:
            groups[r["item_code"]].append(r)
    for code, group in groups.items():
        group.sort(key=lambda r: (-int(r["approx_lbs_ordered"] or 0),
                                  orders[r["order_no"]]["placed_at"]))
        left = int(food[code]["cases_available"] or 0)
        for i, r in enumerate(group, 1):
            r["impact_rank"] = f"{i} of {len(group)}"
            if not r["proposed_cases"]:
                continue
            want = int(r["proposed_cases"])
            give = min(want, max(left, 0))
            left -= give
            if give < want and r["tier"][0] == "1":
                r["tier"] = TIERS[2]
                r["category"] = "Item + quantity, short after higher-impact requests"
                r["proposed_cases"] = str(give)
                r["staff_decides"] = (f"Only {give} of {want} cases left after larger orders; "
                                      "approve the partial, or move stock")


def triage_rows(orders, lines, food):
    """Run detect() on every commented order, then R11. Returns CSV-shaped rows."""
    by_partner = defaultdict(list)
    for o in orders:
        by_partner[o["partner_id"]].append(o)

    def prior(order):
        prev = [o for o in by_partner[order["partner_id"]] if o["placed_at"] < order["placed_at"]]
        return max(prev, key=lambda o: o["placed_at"]) if prev else None

    rows = []
    for o in orders:
        c = o["comment_box"].strip()
        if not c:
            continue
        for f in detect(c, o, lines[o["order_no"]], food, prior):
            rows.append(dict(order_no=o["order_no"], partner_id=o["partner_id"],
                             requested_date=o["requested_date"], status=o["status"],
                             comment=c, **f))
    if rows:
        apply_impact(rows, {o["order_no"]: o for o in orders}, food)
    rows.sort(key=lambda r: (r["tier"], r["requested_date"], r["order_no"]))
    return rows


def main(data_dir, out_csv):
    orders, lines, food = load(data_dir)
    rows = triage_rows(orders, lines, food)
    with open(out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} requests from {sum(1 for o in orders if o['comment_box'].strip())} comments -> {out_csv}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
