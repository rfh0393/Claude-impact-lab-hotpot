"""Read the Primarius export (orders, order lines, available-food list).

In production the three CSVs sit in a SharePoint folder; locally they are a
directory. Contact details never get past this module: every row goes through
redact.redact_rows (contact columns dropped, phone numbers and emails in text
voided) before triage or any tool sees it. The export step can run the same
function first (python3 -m order_review.redact), so the SharePoint copy is
clean too; running it twice is harmless.

Two ways in:

- read_export(dir): the connector reads the folder itself (local folder, or a
  OneDrive-synced copy of the SharePoint library).
- read_export_files(files, manifest): Claude has already read the clean CSVs
  through the Microsoft 365 connector and passes their text. The Microsoft 365
  connector returns file content straight to the model, so it cannot redact
  first: the export folder Claude reads must already be redacted. This function
  refuses text unless the manifest says the folder was redacted and every
  file's hash matches (which also catches a truncated or retyped copy).
"""
import csv
import hashlib
import io
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .errors import OrderReviewError
from .redact import MANIFEST, redact_rows, text_hash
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


def _rows(text, totals):
    rows, t = redact_rows(list(csv.DictReader(io.StringIO(text, newline=""))))
    for k in ("phone", "email"):
        totals[k] += t[k]
    return rows


def _read(path, totals):
    if not path.exists():
        raise OrderReviewError(f"Export file missing: {path.name}")
    return _rows(path.read_text(encoding="utf-8"), totals)


@dataclass
class Export:
    orders: list
    order_lines: list
    food: dict
    source: str = ""
    lines_by_order: dict = field(default_factory=dict)
    # Contacts voided when the connector loaded the files. Zero for a folder the
    # export step already redacted; anything else means that step was skipped.
    voided_on_load: dict = field(default_factory=lambda: {"phone": 0, "email": 0})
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
    totals = {"phone": 0, "email": 0}
    orders = _read(d / FILES["orders"], totals)
    lines = _read(d / FILES["order_lines"], totals)
    food = {r["item_code"]: r for r in _read(d / FILES["food"], totals)}
    delivery = {}
    if (d / DELIVERY_SHEETS).exists():
        delivery = _delivery(_read(d / DELIVERY_SHEETS, totals))
    return Export(orders=orders, order_lines=lines, food=food, source=str(d),
                  delivery=delivery, voided_on_load=totals)


def _delivery(rows):
    return {r["order_no"]: {k: r.get(k, "") for k in DELIVERY_FIELDS}
            for r in rows if r.get("order_no")}


def check_manifest(manifest):
    """Parse and check manifest.json. Raises unless it says the folder was redacted."""
    if isinstance(manifest, str):
        try:
            manifest = json.loads(manifest)
        except ValueError:
            raise OrderReviewError(f"{MANIFEST} is not valid JSON.") from None
    if not isinstance(manifest, dict) or manifest.get("redacted") is not True:
        raise OrderReviewError(
            f"{MANIFEST} does not say this export was redacted. Do not read its CSVs: "
            "ask staff to rerun the export step (python3 -m order_review.redact).")
    files = manifest.get("files") or {}
    missing = [n for n in FILES.values() if not (files.get(n) or {}).get("sha256")]
    if missing:
        raise OrderReviewError(f"{MANIFEST} has no hash for {', '.join(missing)}.")
    return manifest


def read_export_files(files, manifest):
    """Build an Export from CSV text read through the Microsoft 365 connector.

    files maps orders / order_lines / food (or the CSV file names) to the file
    text, exactly as read. manifest is manifest.json from the same folder.
    """
    manifest = check_manifest(manifest)
    by_key = {}
    for key, name in FILES.items():
        text = files.get(key, files.get(name))
        if text is None:
            raise OrderReviewError(f"Export file missing: {name}")
        if text_hash(text) != manifest["files"][name]["sha256"]:
            raise OrderReviewError(
                f"{name} does not match {MANIFEST}. Read the whole file again and pass its "
                "text unchanged; a partial or edited copy is refused.")
        by_key[key] = text
    if files.get("delivery", files.get(DELIVERY_SHEETS)) is not None:
        text = files.get("delivery", files.get(DELIVERY_SHEETS))
        if text_hash(text) != ((manifest["files"].get(DELIVERY_SHEETS) or {}).get("sha256")):
            raise OrderReviewError(
                f"{DELIVERY_SHEETS} does not match {MANIFEST}. Read the whole file again and "
                "pass its text unchanged; a partial or edited copy is refused.")
        by_key["delivery"] = text
    totals = {"phone": 0, "email": 0}
    orders = _rows(by_key["orders"], totals)
    lines = _rows(by_key["order_lines"], totals)
    food = {r["item_code"]: r for r in _rows(by_key["food"], totals)}
    delivery = _delivery(_rows(by_key["delivery"], totals)) if "delivery" in by_key else {}
    return Export(orders=orders, order_lines=lines, food=food, source="microsoft-365",
                  delivery=delivery, voided_on_load=totals)
