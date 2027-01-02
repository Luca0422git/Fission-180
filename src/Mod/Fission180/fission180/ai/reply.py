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
# no-tr: begin (an AI reads what follows, always in English)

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
    if size >= 1:
        return round(value, 2 if size >= 100000 else 4)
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


TABLE = 12  # rows of one kind from which their keys are said once


def table(rows, by, least=TABLE, digits=()):
    """A long list of alike rows as {kind: [[keys], [values], ...]}: the keys were two thirds of
    50 faces or 90 lines of a drawing (blind round 2). A short list stays rows. by: the key
    that says the kind ("type"); digits: {key: places} for numbers nobody puts in a call."""
    if len(rows) < least or _EVERYTHING["on"]:
        return rows
    digits, kinds = dict(digits), {}
    for row in rows:
        kinds.setdefault(str(row.get(by)), []).append(row)
    out = {}
    for kind, found in kinds.items():
        keys = []
        for row in found:
            keys += [k for k in row if k != by and k not in keys]
        lines = [keys]
        for row in found:
            line = [_shorter(row.get(k), digits.get(k)) for k in keys]
            while line and line[-1] is None:
                line.pop()
            lines.append(line)
        out[kind] = lines
    return out


def rows_of(value, by):
    """table()'s rows again, for a program that reads an answer."""
    if not isinstance(value, dict):
        return value
    return [
        dict({by: kind}, **{k: v for k, v in zip(lines[0], line) if v is not None})
        for kind, lines in value.items()
        for line in lines[1:]
    ]


def _shorter(value, places):
    if places is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_shorter(v, places) for v in value]
    return round(value, places) if isinstance(value, float) else value


def by_step(rows, least=TABLE):
    """list_parameters' rows as {step: "Distance (d1) 35.4 = box_height; Taper (d2) 0 deg"} when
    they are many: the words step, label, value and expression stood in each of 70 rows."""
    if len(rows) < least or _EVERYTHING["on"]:
        return rows
    out = {}
    for row in rows:
        text = row["label"] + (" (%s)" % row["name"] if row.get("name") else "")
        text += " %s" % json.dumps(tidy(row["value"]), ensure_ascii=False)
        if row.get("unit"):
            text += " %s" % row["unit"]
        if row.get("side"):
            text += " on the %s side" % row["side"]
        if row.get("expression"):
            text += " = %s" % row["expression"]
        out.setdefault(row["step"], []).append(text)
    return {step: "; ".join(texts) for step, texts in out.items()}


def parameters_table(rows, least=TABLE):
    """Many parameters as {name: value}, with "58 = plate_t + 50" for one with a formula and
    "101.6 [4 in]" in a design in inches."""
    if len(rows) < least or _EVERYTHING["on"]:
        return rows
    out = {}
    for row in rows:
        text = json.dumps(tidy(row["value"]), ensure_ascii=False)
        text += "" if row.get("unit") in (None, "mm") else " %s" % (row["unit"] or "(no unit)")
        text += " [%s]" % row["shown"] if row.get("shown") else ""  # (as the person reads it)
        text += " = %s" % row["expression"] if row.get("expression") else ""
        text += " (%s)" % row["comment"] if row.get("comment") else ""
        plain = text == json.dumps(tidy(row["value"]), ensure_ascii=False)
        out[row["name"]] = tidy(row["value"]) if plain else text
    return out


def values_line(values):
    """A step's values in one text: "Distance 35.4 = box_height; Radius 4". What is 0 is left
    out."""
    out = []
    for key, value in values.items():
        formula = None
        if isinstance(value, dict):
            value, formula = value.get("value"), value.get("expression")
        if not value and not formula:
            continue
        number = json.dumps(tidy(value), ensure_ascii=False)
        out.append("%s %s%s" % (key, number, " = %s" % formula if formula else ""))
    return "; ".join(out)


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


# -- a design in inches: every number of an answer stays in mm, the one unit an AI can count
# on; what a person will be told is said in their unit too -------------------------------------
def _person(doc):
    """(the design's length unit, mm per unit); ("mm", 1.0) when unknown."""
    try:
        from .. import design_units, parameters_core

        unit = design_units.length_unit(doc)
        return unit, float(parameters_core.per_unit(unit))
    except Exception:
        return "mm", 1.0


def person_unit(doc):
    """{"person_unit": "in (mm / 25.4)"} for an answer full of mm; {} in a mm design."""
    unit, per = _person(doc)
    return {} if unit == "mm" else {"person_unit": "%s (mm / %g)" % (unit, per)}


def person_reads(doc, value, unit):
    """ " (1.5 in)" after a number in mm, mm2 or mm3; "" in a mm design and for an angle."""
    power = {"mm": 1, "mm2": 2, "mm3": 3}.get(unit)
    shown, per = _person(doc)
    if power is None or shown == "mm":
        return ""
    return " (%.5g %s%s)" % (value / per**power, shown, "" if power == 1 else power)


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
