"""Void partner contact details before any model sees the data.

This is a SharePoint-level step, separate from the review. Run it as part of the
export (the facilitator or the scheduled export bot), or let read_export call it
on load; either way Claude only ever reads redacted rows.

- Contact columns (phone, email, contact name, address, ...) are dropped.
- Phone numbers and emails inside any remaining text field are replaced with
  [phone removed] and [email removed].
- A row whose text had a contact voided gets contact_redacted = "yes" (blank
  otherwise), so reviewers can see where something was voided without seeing what.

The cleaned comment is the one R10 keeps on every change.

Standalone use:

    python3 -m order_review.redact <raw_export_dir> <clean_export_dir>

writes the three CSVs, cleaned, plus redaction_report.json (counts only) and
manifest.json. The manifest says the folder was redacted and holds a SHA-256 of
each clean CSV. When Claude reads the export through the Microsoft 365
connector, it opens manifest.json first and only reads the CSVs if the manifest
says they were redacted; the connector then checks the text it was handed
against the hashes (see export.read_export_files).
"""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

PHONE_TOKEN = "[phone removed]"
EMAIL_TOKEN = "[email removed]"
FLAG = "contact_redacted"

CONTACT_COLUMN = re.compile(
    r"(contact|phone|e-?mail|address|fax|cell|mobile|first_?name|last_?name|person|^name$|_name$)",
    re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 10-digit North American numbers in any common layout, with an optional
# country code and extension, plus 7-digit local numbers written with a separator.
PHONE = re.compile(
    r"(?<![\w])(?:\+?1[\s.-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.-]?)\d{3}[\s.-]?\d{4}"
    r"(?:\s?(?:x|ext\.?)\s?\d{1,5})?(?![\w])"
    r"|(?<![\w-])\d{3}[.-]\d{4}(?:\s?(?:x|ext\.?)\s?\d{1,5})?(?![\w-])", re.I)

EXPORT_FILES = ("p3_orders.csv", "p3_order_lines.csv", "p3_available_food_list.csv")
OPTIONAL_FILES = ("p3_delivery_sheets.csv",)  # redacted and hashed when present
MANIFEST = "manifest.json"
REDACTION_VERSION = "1"


def text_hash(text):
    """SHA-256 of a CSV's text with line endings and trailing blank lines normalized,
    so a copy that went through SharePoint or a connector still matches."""
    norm = (text or "").replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def redact_text(text):
    """Return (clean_text, {"phone": n, "email": n})."""
    text = text or ""
    text, emails = EMAIL.subn(EMAIL_TOKEN, text)
    text, phones = PHONE.subn(PHONE_TOKEN, text)
    return text, {"phone": phones, "email": emails}


def is_contact_column(name):
    return bool(name) and name != FLAG and bool(CONTACT_COLUMN.search(name))


def redact_row(row):
    """Return (clean_row, counts). Drops contact columns, voids contacts in text."""
    counts = {"phone": 0, "email": 0, "columns": 0}
    out = {}
    for k, v in row.items():
        if not k:
            continue
        if is_contact_column(k):
            counts["columns"] += 1 if (v or "").strip() else 0
            continue
        if isinstance(v, str):
            v, c = redact_text(v)
            counts["phone"] += c["phone"]
            counts["email"] += c["email"]
        out[k] = v
    # Flag text that was changed. Dropping contact columns is routine (every row
    # of a Primarius export has them), so it does not set the flag.
    out[FLAG] = "yes" if counts["phone"] or counts["email"] or row.get(FLAG) == "yes" else ""
    return out, counts


def redact_rows(rows):
    """Clean a list of rows. Returns (rows, totals) with totals counted, never echoed."""
    totals = {"rows": len(rows), "rows_redacted": 0, "phone": 0, "email": 0, "columns": 0}
    clean = []
    for r in rows:
        r2, c = redact_row(r)
        clean.append(r2)
        for k in ("phone", "email", "columns"):
            totals[k] += c[k]
        totals["rows_redacted"] += r2[FLAG] == "yes"
    return clean, totals


def redact_export(src_dir, dst_dir):
    """Write a redacted copy of an export folder. Returns the report (counts only)."""
    src, dst = Path(src_dir), Path(dst_dir)
    dst.mkdir(parents=True, exist_ok=True)
    report = {}
    optional = tuple(n for n in OPTIONAL_FILES if (src / n).exists())
    for name in EXPORT_FILES + optional:
        with open(src / name, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        clean, totals = redact_rows(rows)
        with open(dst / name, "w", newline="", encoding="utf-8") as fh:
            if clean:
                w = csv.DictWriter(fh, fieldnames=list(clean[0]))
                w.writeheader()
                w.writerows(clean)
        report[name] = totals
    (dst / "redaction_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    manifest = dict(redacted=True, redaction_version=REDACTION_VERSION, files={
        name: dict(sha256=text_hash((dst / name).read_text(encoding="utf-8")),
                   rows=report[name]["rows"])
        for name in EXPORT_FILES + optional})
    (dst / MANIFEST).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(redact_export(sys.argv[1], sys.argv[2]), indent=1))
