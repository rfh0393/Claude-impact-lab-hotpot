"""Read the Primarius export (orders, order lines, available-food list).

In production the three CSVs sit in a SharePoint folder; locally they are a
directory. Contact details never get past this module: every row goes through
redact.redact_rows (contact columns dropped, phone numbers and emails in text
voided) before triage or any tool sees it. The export step can run the same
function first (python3 -m order_review.redact), so the SharePoint copy is
clean too; running it twice is harmless.
"""
import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .errors import OrderReviewError
from .redact import redact_rows
from .triage import keep_line

FILES = {
    "orders": "p3_orders.csv",
    "order_lines": "p3_order_lines.csv",
    "food": "p3_available_food_list.csv",
}

# Optional: the printed delivery sheets as data. Only the fields a pick list needs
# are kept (driver letter, the window the driver works to, pallets per zone); the
# handwritten note is dropped because it can carry contact details.
DELIVERY_SHEETS = "p3_delivery_sheets.csv"
DELIVERY_FIELDS = ("driver", "window_given", "pallets_dry", "pallets_refrigerated", "pallets_frozen")

OPEN_STATUSES = {"Entered", "Reviewed", "Confirmed"}  # not yet picked or released


def _read(path):
    if not path.exists():
        raise OrderReviewError(f"Export file missing: {path.name}")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return redact_rows(rows)[0]


@dataclass
class Export:
    orders: list
    order_lines: list
    food: dict
    source: str = ""
    lines_by_order: dict = field(default_factory=dict)
    delivery: dict = field(default_factory=dict)  # order_no -> DELIVERY_FIELDS

    def __post_init__(self):
        if not self.lines_by_order:
            by = defaultdict(list)
            for r in self.order_lines:
                if keep_line(r):
                    by[r["order_no"]].append(r)
            self.lines_by_order = dict(by)

    def order(self, order_no):
        for o in self.orders:
            if o["order_no"] == order_no:
                return o
        return None

    def fingerprint(self, order_no):
        """Hash of what the partner and Primarius own for one order (R12)."""
        o = self.order(order_no)
        if o is None:
            return None
        payload = {
            "status": o.get("status"), "requested_date": o.get("requested_date"),
            "comment": o.get("comment_box"), "time": o.get("time_partner_chose"),
            "delivery": o.get("delivery_or_pickup"),
            "lines": sorted((l["item_code"], l["cases_ordered"])
                            for l in self.lines_by_order.get(order_no, [])),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def read_export(data_dir):
    d = Path(data_dir)
    orders = _read(d / FILES["orders"])
    lines = _read(d / FILES["order_lines"])
    food = {r["item_code"]: r for r in _read(d / FILES["food"])}
    delivery = {}
    if (d / DELIVERY_SHEETS).exists():
        for r in _read(d / DELIVERY_SHEETS):
            if r.get("order_no"):
                delivery[r["order_no"]] = {k: r.get(k, "") for k in DELIVERY_FIELDS}
    return Export(orders=orders, order_lines=lines, food=food, source=str(d), delivery=delivery)
