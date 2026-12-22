"""Matches a client's column name or label to a template field.

Order: exact name or alias, then an unambiguous abbreviation (br_name -> branch_name),
then an unambiguous small typo (brnach_name). If two fields fit, nothing is guessed.
"""
import difflib
import re


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")


def _abbreviates(short: str, full: str) -> bool:
    a, b = short.split("_"), full.split("_")
    if len(a) != len(b) or (len(a) == 1 and len(short) < 3):
        return False
    for x, y in zip(a, b):
        rest = iter(y)
        if x != y and (len(x) < 2 or x[0] != y[0] or not all(c in rest for c in x)):
            return False
    return True


def match_one(header: str, amap: dict[str, str]) -> str | None:
    """amap: normalised name or alias -> field name."""
    key = norm(header)
    if key in amap:
        return amap[key]
    for test in (lambda k: _abbreviates(key, k),
                 lambda k: len(key) > 5 and difflib.SequenceMatcher(None, key, k).ratio() >= 0.9):
        found = {field for k, field in amap.items() if test(k)}
        if found:
            return found.pop() if len(found) == 1 else None
    return None


def match_headers(headers: list[str], amap: dict[str, str]) -> dict[str, str]:
    """header -> field. Exact matches claim their field first; each field is used once."""
    out = {h: amap[norm(h)] for h in headers if norm(h) in amap}
    for h in headers:
        if h not in out:
            field = match_one(h, amap)
            if field and field not in out.values():
                out[h] = field
    return out
