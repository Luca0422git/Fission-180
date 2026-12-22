# SPDX-License-Identifier: LGPL-2.1-or-later
"""How the tools' answers are written, so they cost the AI few tokens (its context pays for
every character, again in every later message).

  * compact(): JSON without spaces, a row of a long list per line.
  * tidy(): 60 instead of 60.0; volumes, areas and masses to 7 digits or so. Coordinates,
    radii and directions keep every digit: an AI puts them in a selector, which compares them
    to a millionth of a millimetre.
  * page(): the first rows of a long list; more() says how many there are and how to get them.
  * usual(): a row without what is as nearly always (a solid that is shown, closed...).

Pure Python: no FreeCAD, no Qt.
"""

import contextlib
import json

WIDTH = 200  # a list or object up to this long stays on one line
ROW = 700  # and a row of a list up to this long
BODIES = 30  # rows of a list of bodies, steps, sketches, curves, parameters without asking
STEPS = 60
CURVES = 80
PARAMETERS = 80
VALUES = 8  # a step's values in a list of steps (get_step has them all)
NAMES = 150  # the bodies after those, by id and name only
MEASURED = ("_mm3", "_mm2", "_g", "_kg", "_pct")


def measure(value):
    """A measured volume, area or mass, to the digits that say something."""
    size = abs(value)
    if size >= 1000:
        return round(value, 2 if size >= 100000 else 3)
    if size >= 1:
        return round(value, 4)
    return float("%.5g" % value)


def tidy(value, key=""):
    """The data with whole numbers written whole (60, not 60.0) and measures rounded."""
    if isinstance(value, float):
        if str(key).endswith(MEASURED):
            value = measure(value)
        return int(value) if value.is_integer() and abs(value) < 1e15 else value
    if isinstance(value, dict):
        return {k: tidy(v, k) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [tidy(v, key) for v in value]
    return value


def compact(value, width=WIDTH):
    """JSON without spaces. What is longer than `width` has a line for each item of its
    lists and each key of its outer objects: a model reads rows well, and long lines badly."""
    flat = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    if not isinstance(value, (dict, list, tuple)) or len(flat) <= width or not value:
        return flat
    if isinstance(value, dict):
        items = [
            "%s:%s" % (json.dumps(str(k), ensure_ascii=False), compact(v, width))
            for k, v in value.items()
        ]
        return "{" + ",\n".join(items) + "}"
    if all(not isinstance(v, (dict, list, tuple)) for v in value):
        return flat  # (a long list of plain values: no line for each)
    return "[\n" + ",\n".join(compact(v, max(width, ROW)) for v in value) + "]"


def usual(row, **values):
    """The row without the keys that have the given, usual value."""
    return {k: v for k, v in row.items() if k not in values or v != values[k] or v is None}


_EVERYTHING = {"on": False}


@contextlib.contextmanager
def everything():
    """Nothing is left out of the lists: for answers a program reads (fission180-cli info)."""
    was, _EVERYTHING["on"] = _EVERYTHING["on"], True
    try:
        yield
    finally:
        _EVERYTHING["on"] = was


def page(rows, limit, start=0):
    """(the rows to show, how many are not shown)."""
    if _EVERYTHING["on"]:
        return rows, 0
    start = max(0, int(start or 0))
    shown = rows[start : start + max(1, int(limit))]
    return shown, len(rows) - len(shown)


def more(left, how):
    """ "250 more: <how>"."""
    return "%d more: %s" % (left, how)


def few(values, limit=VALUES):
    """(the first values of a step, how many were left out)."""
    if len(values) <= limit + 2 or _EVERYTHING["on"]:
        return values, 0
    return dict(list(values.items())[:limit]), len(values) - limit


def names(rows, limit=NAMES):
    """The rows after the shown ones as one line of "id (name)"."""
    text = ", ".join(
        r["id"] if r.get("label") in (None, r["id"]) else "%s (%s)" % (r["id"], r["label"])
        for r in rows[:limit]
    )
    return text + (" and %d more" % (len(rows) - limit) if len(rows) > limit else "")


# -- what a change answers about the bodies ---------------------------------------------------
LISTED = 4  # so many bodies are always listed
CHANGED = 12  # and so many of those that changed


class Told:
    """What this session was last told about each design's bodies. A design with many bodies
    answers only those that a call changed: the whole list after every step grew with each
    body (928 characters at 12 bodies, after each of 24 calls)."""

    def __init__(self):
        self.before = {}
        self.now = {}

    def next_call(self):
        """A new call begins: what the last one told is known."""
        self.before.update(self.now)
        self.now = {}

    def forget(self, key):
        self.before.pop(key, None)
        self.now.pop(key, None)

    def words(self, key, rows, everything=False):
        """The sentence for a design's bodies. rows: [(id, text)]."""
        known = {} if everything else self.before.get(key, {})
        self.now[key] = dict(rows)
        if not rows:
            return "No solid body yet."
        if len(rows) <= LISTED:
            return "Bodies now: %s." % "; ".join(text for _id, text in rows)
        new = [text for ident, text in rows if known.get(ident) != text]
        same = len(rows) - len(new)
        if not new:
            return "Bodies now: %d, all as before." % len(rows)
        parts = new[:CHANGED]
        if len(new) > CHANGED:
            parts.append("%d more (inspect_design)" % (len(new) - CHANGED))
        text = "Bodies now: %s." % "; ".join(parts)
        return text + (" The other %d are as before." % same if same else "")
