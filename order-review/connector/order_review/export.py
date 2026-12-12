"""Read the Primarius export (orders, order lines, available-food list).

In production the three CSVs sit in a SharePoint folder; locally they are a
directory. Contact details never get past this module: any column that looks
like a contact field is dropped, and phone numbers or emails inside a comment
are redacted before anything else sees them.
"""
import csv
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .errors import OrderReviewError
from .triage import keep_line

FILES = {
    "orders": "p3_orders.csv",
    "order_lines": "p3_order_lines.csv",
    "food": "p3_available_food_list.csv",
}

CONTACT_COL = re.compile(r"(contact|phone|e-?mail|address|fax|cell|mobile|first_?name|last_?name|"
                         r"person|^name$|_name$)", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")
REDACTED = "[contact removed]"

OPEN_STATUSES = {"Entered", "Reviewed", "Confirmed"}  # not yet picked or released


def redact(text):
    return PHONE.sub(REDACTED, EMAIL.sub(REDACTED, text or ""))


def _read(path):
    if not path.exists():
        raise OrderReviewError(f"Export file missing: {path.name}")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        clean = {k: v for k, v in r.items() if k and not CONTACT_COL.search(k)}
        out.append(clean)
    return out


@dataclass
class Export:
    orders: list
    order_lines: list
    food: dict
    source: str = ""
    lines_by_order: dict = field(default_factory=dict)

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
    for o in orders:
        o["comment_box"] = redact(o.get("comment_box", ""))
    lines = _read(d / FILES["order_lines"])
    food = {r["item_code"]: r for r in _read(d / FILES["food"])}
    return Export(orders=orders, order_lines=lines, food=food, source=str(d))
