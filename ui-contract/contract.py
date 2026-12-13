#!/usr/bin/env python3
"""Check printed receipts, pick lists and to-do lists against the order-review data contract.

    python3 ui-contract/contract.py fixtures                      # fixtures match the schemas
    python3 ui-contract/contract.py render receipts  out/receipts.html
    python3 ui-contract/contract.py render pick_lists out/pick_lists.html [--fixture my.json]
    python3 ui-contract/contract.py render todo      out/todo.html

A render is whatever the UI produces for printing (HTML, text or markdown). The
check fills nothing in itself: render the fixture with your template, save the
output, and point the check at it. It fails when a field from the fixture is
missing, a placeholder was left unfilled, a status is wrong or missing, or a
phone number or email shows up. See ui-contract/README.md. Standard library only.
"""
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "order-review" / "connector"))

from order_review.redact import EMAIL, PHONE  # noqa: E402

KINDS = {"receipts": "receipts", "pick_lists": "pick_lists", "todo": "items"}
# Template syntax left in the output (checked on the raw file) and values a
# template prints when a field is missing (checked on the visible text).
UNFILLED_SYNTAX = re.compile(r"\{\{.*?\}\}|\{%.*?%\}|\$\{[^}]*\}|<%.*?%>|\[\[[^\]]*\]\]")
UNFILLED_VALUE = re.compile(r"\b(?:PLACEHOLDER|[Pp]laceholder|TBD|[Ll]orem ipsum|undefined|NaN|null|None)\b|TODO:|"
                            r"\[object Object\]")
# Storage may print under the warehouse's own names.
STORAGE_NAMES = {s: {v for n in names for v in (n, n.upper(), n.lower())} for s, names in {
    "Dry": ("Dry",), "Refrigerated": ("Refrigerated", "Cooler"), "Frozen": ("Frozen", "Freezer"),
    "Forklift": ("Forklift", "Whole pallet")}.items()}
CONTACT_WORDS = re.compile(r"contact_(?:phone|email|name)|\bphone:|\be-?mail:", re.I)


# ---- a small JSON Schema subset validator ----------------------------------
_TYPES = {"string": str, "integer": int, "boolean": bool, "object": dict, "array": list,
          "null": type(None)}


def _is(value, t):
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES[t])


def validate(value, schema, path="$"):
    """Return a list of 'path: problem' strings (empty when valid).

    Supports type, const, enum, pattern, minLength, minimum, minItems, required,
    properties, additionalProperties: false and items: what the contract uses.
    """
    errs = []
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is(value, t) for t in types):
            return [f"{path}: expected {'/'.join(types)}, got {type(value).__name__}"]
    if "const" in schema and value != schema["const"]:
        errs.append(f"{path}: must be {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: {value!r} not one of {schema['enum']}")
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append(f"{path}: {value!r} does not match {schema['pattern']}")
        if len(value) < schema.get("minLength", 0):
            errs.append(f"{path}: empty")
    if _is(value, "integer") and "minimum" in schema and value < schema["minimum"]:
        errs.append(f"{path}: below {schema['minimum']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errs.append(f"{path}: needs at least {schema['minItems']} items")
        for i, v in enumerate(value):
            errs += validate(v, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in value:
                errs.append(f"{path}: missing {k}")
        for k, v in value.items():
            if k in props:
                errs += validate(v, props[k], f"{path}.{k}")
            elif schema.get("additionalProperties") is False:
                errs.append(f"{path}: unexpected field {k}")
    return errs


def schema(kind):
    return json.loads((HERE / "schema" / f"{kind}.schema.json").read_text(encoding="utf-8"))


def fixture(kind):
    return json.loads((HERE / "fixtures" / f"{kind}.json").read_text(encoding="utf-8"))


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def contact_problems(text):
    out = []
    if EMAIL.search(text):
        out.append("an email address")
    if PHONE.search(text):
        out.append("a phone number")
    if CONTACT_WORDS.search(text):
        out.append("a contact field label")
    return out


def check_data(kind, data):
    """Schema plus the rules a schema cannot say. Returns problems."""
    probs = validate(data, schema(kind))
    for s in strings(data):
        for p in contact_problems(s):
            probs.append(f"{p} in {s!r}")
    for d in data.get(KINDS[kind], []):
        if kind == "receipts":
            if (d["sync_status"] == "held") != bool(d["held_reason"]):
                probs.append(f"{d['order_no']}: held_reason must be set exactly when held")
            if sum(l["change"] != "removed" for l in d["changed_lines"]) + d["unchanged"]["lines"] \
                    != d["totals"]["lines"]:
                probs.append(f"{d['order_no']}: totals.lines does not add up")
        if kind == "pick_lists":
            if sum(p["lb"] for p in d["pallets"]) != d["totals"]["lb"]:
                probs.append(f"{d['order_no']}: pallet pounds do not add up")
    return probs


# ---- rendered output ---------------------------------------------------------
def to_text(raw):
    """Visible text of a render: tags, scripts and styles dropped, entities decoded."""
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<!--.*?-->", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


def _num(n):
    if isinstance(n, float):
        return {f"{n:g}", f"{n:,g}"}
    return {str(n), f"{n:,}"}


def _qty(l, key="cases"):
    """A line's quantity: its cases, or for a split item (milk) its single units."""
    alts = _num(l[key])
    if l.get("units") is not None and key == "cases":
        alts |= {f"{l['units']} {l['unit']}", f"{l['units']} {l['unit'][:3]}"}
    return alts


def expected(kind, d):
    """(label, alternatives) pairs: each label must appear in the render, in one of its forms."""
    need = []
    if kind in ("receipts", "pick_lists"):
        need += [("order number", {d["order_no"]}), ("partner ID", {d["partner_id"]}),
                 ("requested date", {d["requested_date"]}),
                 ("delivery or pickup", {d["delivery_or_pickup"], d["delivery_or_pickup"].title(),
                                         d["delivery_or_pickup"].upper()})]
    if kind == "receipts":
        need += [("time", {d["time"]}), ("approved by", {d["approval"]["approved_by"]})]
        for i, l in enumerate(d["changed_lines"]):
            need += [(f"line {i} item code", {l["item_code"]}),
                     (f"line {i} description", {l["description"]}),
                     (f"line {i} cases", _qty(l)),
                     (f"line {i} source text", {l["source_text"]})]
            if l["cases_before"] is not None:
                need.append((f"line {i} cases before", _num(l["cases_before"])))
        need += [("unchanged line count", _num(d["unchanged"]["lines"])),
                 ("order total lb", _num(d["totals"]["lb"])),
                 ("order total lines", _num(d["totals"]["lines"]))]
        if d["sync_status"] == "held":
            need += [("held status", {"held", "Held", "HELD"}), ("held reason", {d["held_reason"]})]
        elif d["sync_status"] == "synced":
            need.append(("synced status", {"synced", "Synced", "SYNCED"}))
        else:
            need.append(("not-synced status", {"not synced", "Not synced", "NOT SYNCED"}))
    if kind == "pick_lists":
        # The pick list goes out with the order: the driver's window, not the
        # partner's checkout time; no comment, sign-off or sync line needed.
        if d["window"]:
            need += [("driver window", {d["window"]}), ("driver", {d["driver"]})]
        else:
            need.append(("time", {d["time"]}))
        for p in d["pallets"]:
            need.append((f"{p['zone']} zone", STORAGE_NAMES[p["zone"]]))
            need.append((f"{p['zone']} pallet count", _num(p["pallet_count"])))
            for l in p["lines"]:
                need += [(f"{l['item_code']} item code", {l["item_code"]}),
                         (f"{l['item_code']} description", {l["description"]}),
                         (f"{l['item_code']} cases", _qty(l))]
        need.append(("order total lb", _num(d["totals"]["lb"])))
        lines = [l for p in d["pallets"] for l in p["lines"]]
        whole = sum(l["cases"] for l in lines if l.get("units") is None)
        # With milk picked by the gallon, "33 cases + 6 gallons" is the total too.
        need.append(("order total cases", _num(d["totals"]["cases"]) |
                     ({f"{whole:g} cases"} if any(l.get("units") is not None for l in lines) else set())))
    if kind == "todo":
        need += [("order number", {d["order_no"]}), ("requested date", {d["requested_date"]}),
                 ("needed", {d["needed"]}), ("who acts", {d["who_acts"]})]
        if d["request"]:
            need.append(("request", {d["request"]}))
    return need


def check_render(kind, rendered, data=None):
    """Problems with a render of `data` (default: the fixture). Empty list when it passes."""
    data = data or fixture(kind)
    text = to_text(rendered)
    probs = []
    for d in data[KINDS[kind]]:
        tag = d["order_no"] + (f" {d['request_id']}" if kind == "todo" and d.get("request_id") else "")
        for label, alts in expected(kind, d):
            if not any(a in text for a in alts):
                probs.append(f"{tag}: missing {label} ({sorted(alts)[0]!r})")
    # Every Tier 1 line on a receipt carries its own "auto" mark, and every line
    # a pick list adds or changes carries a mark (Auto, Added, Changed or a star).
    if kind == "receipts":
        want = sum(l["marker"] == "auto" for d in data["receipts"] for l in d["changed_lines"])
        shown = len(re.findall(r"\bauto\b", text, re.I))
        what = "auto mark"
    else:
        want = sum(l.get("change") is not None for d in data[KINDS[kind]]
                   for p in d.get("pallets", []) for l in p["lines"])
        shown = len(re.findall(r"\u2605|\bauto\b|\badded\b|\bchanged\b", text, re.I))
        what = "added or changed mark"
    if shown < want:
        probs.append(f"{what} shown {shown} times for {want} lines")
    # Each zone on a pick list labels its stacking layers (once per layer at least).
    for word in ("base", "middle", "top", "non-food"):
        want = sum(any(l.get("layer") == word for l in p["lines"])
                   for d in data[KINDS[kind]] for p in d.get("pallets", []))
        shown = len(re.findall(rf"\b{word}\b", text, re.I))
        if shown < want:
            probs.append(f"stacking layer {word!r} shown {shown} times for {want} zones")
    # Each receipt carries its own sync status, so count those too.
    docs = data[KINDS[kind]] if kind == "receipts" else []
    status = [d.get("sync_status") or d["sync"]["status"] for d in docs]
    for word, pattern in (("synced", r"(?<!not )\bsynced\b"), ("held", r"\bheld\b")):
        shown = len(re.findall(pattern, text, re.I))
        if shown < status.count(word):
            probs.append(f"{word} status shown {shown} times for {status.count(word)} {word} orders")
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", rendered)
    for m in [UNFILLED_SYNTAX.search(raw), UNFILLED_VALUE.search(text)]:
        if m:
            probs.append(f"unfilled placeholder {m.group(0)!r}")
    for p in contact_problems(text):
        probs.append(f"render shows {p}")
    if kind == "pick_lists":
        listed = {d["order_no"] for d in data["pick_lists"]}
        for d in fixture("receipts")["receipts"]:
            if d["sync_status"] != "synced" and d["order_no"] not in listed and d["order_no"] in text:
                probs.append(f"{d['order_no']} is {d['sync_status']}: it must not get a pick list")
    return probs


def main(argv):
    if len(argv) >= 2 and argv[1] == "fixtures":
        bad = 0
        for kind in KINDS:
            probs = check_data(kind, fixture(kind))
            bad += len(probs)
            print(f"{'PASS' if not probs else 'FAIL'}  fixtures/{kind}.json")
            for p in probs:
                print("   ", p)
        sys.exit(1 if bad else 0)
    if len(argv) >= 4 and argv[1] == "render" and argv[2] in KINDS:
        kind = argv[2]
        data = None
        if "--fixture" in argv:
            data = json.loads(Path(argv[argv.index("--fixture") + 1]).read_text(encoding="utf-8"))
            probs = check_data(kind, data)
            if probs:
                print("FAIL  the --fixture file does not match the contract:")
                for p in probs:
                    print("   ", p)
                sys.exit(1)
        probs = check_render(kind, Path(argv[3]).read_text(encoding="utf-8"), data)
        print(f"{'PASS' if not probs else 'FAIL'}  {argv[3]} ({kind})")
        for p in probs:
            print("   ", p)
        sys.exit(1 if probs else 0)
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
