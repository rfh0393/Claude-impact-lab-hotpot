"""Build the mock export for the live demo.

Writes demo/site/export (the day's export) and demo/site/export_fresh (the
same export a little later, for the sync check). Every partner, name, phone
number and email is made up; phones use 555 numbers and emails example.org.

    python3 demo/make_mock_data.py

The comments are chosen so one review hits every demo beat: Spanish and
shorthand, gallons to cases, stock competition (R11), a paid item, an agency
limit, a cancel with and without a line to cancel (R4), a swap, a repeat
order, routing notes, and contact details that must be voided.
"""
import csv
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOOD_SRC = HERE.parent / "evals" / "fixtures" / "export" / "p3_available_food_list.csv"
SITE = HERE / "site"

# Produce boxes are scarce in the demo so R11 ranking shows: 12 + 10 + 5 + 4
# boxes are asked for and only 30 are on hand, so the smallest order is short.
STOCK_OVERRIDES = {"M3000": "30"}

# order_no, partner, placed_at, requested_date, delivery_or_pickup, status, comment, lines
# lines: list of (item_code, cases)
ORDERS = [
    # Tier 1: item + quantity
    ("SO700101", "P-101", "2026-12-10 08:05", "2026-12-14", "Delivery", "Confirmed",
     "Need 8 gallons of milk, 10 boxes produce", [("G7040", 2), ("P1120", 8), ("B3001", 4)]),
    ("SO700102", "P-102", "2026-12-10 08:40", "2026-12-14", "Pickup", "Entered",
     "Leche 6 galones", [("G7011", 4), ("D2010", 2)]),
    ("SO700103", "P-103", "2026-12-10 09:15", "2026-12-14", "Delivery", "Confirmed",
     "12 bxs produce please, big distribution sat", [("P1104", 6), ("G7050", 3), ("V8005", 4)]),
    ("SO700104", "P-104", "2026-12-10 10:02", "2026-12-15", "Pickup", "Reviewed",
     "milk 16 gal", [("G7030", 3), ("G7045", 2)]),
    ("SO700105", "P-105", "2026-12-10 10:30", "2026-12-15", "Delivery", "Confirmed",
     "5 produce boxes", [("P1185", 4)]),
    ("SO700106", "P-106", "2026-12-10 11:10", "2026-12-15", "Pickup", "Entered",
     "necesitamos leche 10 galones y 4 boxes produce", [("G7041", 3), ("B3010", 2)]),
    # Tier 2: one staff input
    ("SO700107", "P-107", "2026-12-10 11:45", "2026-12-15", "Delivery", "Confirmed",
     "Any turkeys left for holiday distribution?", [("F5010", 4), ("G7006", 4), ("P1108", 3)]),
    ("SO700108", "P-108", "2026-12-10 12:20", "2026-12-16", "Pickup", "Confirmed",
     "Need eggs", [("D2031", 3), ("B3001", 2)]),
    ("SO700109", "P-109", "2026-12-10 13:00", "2026-12-16", "Delivery", "Reviewed",
     "more protein please, ran out early last wk", [("G7020", 2), ("Z6005", 3)]),
    ("SO700110", "P-110", "2026-12-10 13:35", "2026-12-16", "Pickup", "Confirmed",
     "Produce for 120 families", [("G7060", 2)]),
    ("SO700111", "P-111", "2026-12-10 14:10", "2026-12-16", "Delivery", "Entered",
     "bread and diapers if you have them", [("N9010", 2), ("G7070", 3)]),
    ("SO700112", "P-112", "2026-12-10 14:50", "2026-12-16", "Pickup", "Confirmed",
     "seis galones de leche por favor", [("V8001", 4)]),
    # Tier 3: changes to existing lines
    ("SO700113", "P-113", "2026-12-11 08:10", "2026-12-17", "Delivery", "Confirmed",
     "Cancel the oats line please", [("G7035", 3), ("G7045", 4), ("P1140", 2)]),
    ("SO700114", "P-114", "2026-12-11 08:45", "2026-12-17", "Pickup", "Entered",
     "cancel the oats", [("G7030", 2), ("D2014", 2)]),
    ("SO700115", "P-115", "2026-12-11 09:20", "2026-12-17", "Delivery", "Confirmed",
     "Can we swap the rice for pasta?", [("G7001", 8), ("G7040", 2)]),
    ("SO700116", "P-116", "2026-12-11 10:00", "2026-12-17", "Pickup", "Reviewed",
     "No freezer space this week", [("F5012", 4), ("Z6001", 3), ("G7050", 2)]),
    ("SO700117", "P-101", "2026-12-11 10:40", "2026-12-18", "Delivery", "Entered",
     "Same as last week", [("G7040", 1)]),
    # Tier 4: route, not an order line
    ("SO700118", "P-118", "2026-12-11 11:15", "2026-12-18", "Delivery", "Confirmed",
     "Call Maria at (713) 555-0142 before delivery", [("G7061", 2), ("V8005", 2)]),
    ("SO700119", "P-119", "2026-12-11 11:50", "2026-12-18", "Pickup", "Confirmed",
     "How big is the MIXED GOODS pallet?", [("N9001", 1)]),
    ("SO700120", "P-120", "2026-12-11 12:30", "2026-12-18", "Delivery", "Confirmed",
     "Thank you all for a great year!", [("G7041", 2), ("B3005", 2)]),
    ("SO700121", "P-121", "2026-12-11 13:05", "2026-12-18", "Delivery", "Entered",
     "Need eggs, email pantry.lead@example.org if they cost", [("G7030", 2)]),
    # No comment: ordinary orders that should pass straight through
    ("SO700122", "P-122", "2026-12-11 13:40", "2026-12-17", "Pickup", "Confirmed",
     "", [("G7040", 2), ("P1120", 4)]),
    ("SO700123", "P-123", "2026-12-11 14:15", "2026-12-18", "Delivery", "Confirmed",
     "", [("B3001", 3), ("D2010", 2), ("G7045", 2)]),
    ("SO700124", "P-124", "2026-12-11 14:55", "2026-12-18", "Pickup", "Reviewed",
     "", [("V8001", 3)]),
]

CONTACT_FIRST = ["Alex", "Blair", "Casey", "Drew", "Emery", "Finley", "Gray", "Harper",
                 "Indy", "Jules", "Kai", "Lane", "Morgan", "Noel", "Oakley", "Parker",
                 "Quinn", "Reese", "Sage", "Taylor", "Uma", "Val", "Wren", "Yael"]


def read_food():
    rows = list(csv.DictReader(open(FOOD_SRC, newline="", encoding="utf-8")))
    for r in rows:
        if r["item_code"] in STOCK_OVERRIDES:
            r["cases_available"] = STOCK_OVERRIDES[r["item_code"]]
    return rows


def write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(rows)


def build(out, food, status_changes=None, extra_lines=None):
    status_changes = status_changes or {}
    extra_lines = extra_lines or {}
    byc = {r["item_code"]: r for r in food}
    orders, lines = [], []
    contact = {}
    for no, partner, placed, req, mode, status, comment, ls in ORDERS:
        ls = ls + extra_lines.get(no, [])
        if partner not in contact:
            i = len(contact)
            name = CONTACT_FIRST[i % len(CONTACT_FIRST)]
            contact[partner] = (f"{name} Demo", f"713-555-{100 + i:04d}",
                                f"{name.lower()}@example.org")
        cname, phone, email = contact[partner]
        cases = sum(c for _, c in ls)
        lbs = sum(c * float(byc[code]["weight_per_case_lb"]) for code, c in ls)
        orders.append(dict(order_no=no, partner_id=partner, placed_at=placed, requested_date=req,
                           delivery_or_pickup=mode, time_partner_chose=placed[11:16],
                           status=status_changes.get(no, status), comment_box=comment,
                           lines=len(ls), total_cases_ordered=cases,
                           approx_lbs_ordered=int(round(lbs)), contact_name=cname,
                           contact_phone=phone, contact_email=email))
        for code, c in ls:
            it = byc[code]
            lines.append(dict(order_no=no, item_code=code, description=it["description"],
                              storage=it["storage"], cases_ordered=c, cases_released="",
                              cases_picked="", line_result="", removal_reason="",
                              partner_told_before_truck=""))
    write(out / "p3_orders.csv", list(orders[0]), orders)
    write(out / "p3_order_lines.csv", list(lines[0]), lines)
    write(out / "p3_available_food_list.csv", list(food[0]), food)


def main():
    if SITE.exists():
        shutil.rmtree(SITE)
    food = read_food()
    build(SITE / "export", food)
    # Later the same day: one order was picked early and one partner added a
    # line in Primarius, so the sync check has something to hold.
    build(SITE / "export_fresh", food,
          status_changes={"SO700105": "Picked"},
          extra_lines={"SO700104": [("G7050", 2)]})
    print(f"Mock export written to {SITE / 'export'} ({len(ORDERS)} orders)")
    print(f"Fresh export for the sync check: {SITE / 'export_fresh'}")


if __name__ == "__main__":
    main()
