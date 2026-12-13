"""Items volunteers may split: single units pulled from an opened case (R7).

Milk (D2001) packs 4 x 1 gal a case, and a picker can pull single gallons, so
a request for 6 gallons is 1.5 cases, not 2. Quantities for these items are
quarter cases (any whole number of gallons); every other item stays in whole
cases. Floats are exact here because the pack sizes are powers of two.
"""

# item_code: (units per case, unit name singular, plural)
SPLIT = {"D2001": (4, "gallon", "gallons")}


def parse_cases(v):
    """'2' -> 2, '1.5' -> 1.5, '' or None -> None."""
    if v in ("", None):
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return int(v) if float(v).is_integer() else v
    f = float(v)
    return int(f) if f.is_integer() else f


def fmt_cases(c):
    """1.5 -> '1.5', 2.0 -> '2'."""
    c = parse_cases(c)
    return "" if c is None else (str(c) if isinstance(c, int) else f"{c:g}")


def valid_cases(code, cases):
    """True if `cases` is a quantity this item can be picked in."""
    if isinstance(cases, bool) or not isinstance(cases, (int, float)) or cases <= 0:
        return False
    per = SPLIT.get(code, (1,))[0]
    return float(cases * per).is_integer()


def units(code, cases):
    """Single units for a split item (6 for 1.5 cases of D2001), else None."""
    if code not in SPLIT or cases is None:
        return None
    return int(round(cases * SPLIT[code][0]))


def unit_words(code, n):
    per, one, many = SPLIT[code]
    return f"{n} {one if n == 1 else many}"


def describe(code, cases):
    """'6 gallons (1.5 cases)' for split items, '3 cases' otherwise."""
    c = parse_cases(cases)
    case_txt = f"{fmt_cases(c)} case" + ("" if c == 1 else "s")
    if code in SPLIT:
        return f"{unit_words(code, units(code, c))} ({case_txt})"
    return case_txt


def line_lb(lb_per_case, cases):
    return int(round(lb_per_case * cases))
