# SPDX-License-Identifier: LGPL-2.1-or-later
"""User parameters written to a CSV file and read from one (Fusion: Change Parameters > Export
Parameters / Import Parameters). No Qt; parameters_ui.py has the buttons and the list.

The file: UTF-8, commas, a header and a line per parameter: Name, Unit, Expression, Value,
Comments, Favorite (Autodesk's columns; seen through web searches of its help and forum on
2026-12-22, the pages themselves could not be opened). Reading also takes what a table program
makes of it: semicolons or tabs, a byte mark, Windows letters, other column orders, columns left
out (only the name and the expression are needed), no header.

A name the design has already: Fusion makes a second parameter, "Width_1"; formulas among the
imported ones then mean the imported one. mode=CHANGE changes the design's own parameter instead.
"""

import csv
import io
import os
import re

from . import parameters_core as core, parameters_text, text_core
from .i18n import tr

COLUMNS = ("Name", "Unit", "Expression", "Value", "Comments", "Favorite")  # (the file's own words: English)
_FIELDS = {
    "name": "name",
    "parameter": "name",
    "unit": "unit",
    "units": "unit",
    "expression": "expression",
    "value": "value",
    "comment": "comment",
    "comments": "comment",
    "favorite": "favorite",
    "favourite": "favorite",
    "favorites": "favorite",
}
_NO_UNIT = ("no units", "no unit", "none", "unitless", "-")  # no-tr
_UNIT_WORDS = {
    "millimeter": "mm",
    "millimeters": "mm",
    "centimeter": "cm",
    "meter": "m",
    "inch": "in",
    '"': "in",
    "foot": "ft",
    "feet": "ft",
    "'": "ft",
    "degree": "deg",
    "degrees": "deg",
    "radian": "rad",
    "radians": "rad",
}
NEW, CHANGE = "new", "change"
MAX_BYTES = 5_000_000


# -- the text ---------------------------------------------------------------------------------
def text_of(rows):
    """The file's text for rows of parameters.user_rows."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in rows:
        number = row["display"].split(" ")[0] if row.get("display") else ""
        if row["unit"] == parameters_text.UNIT:
            number = row["display"]
        writer.writerow(
            [
                row["name"],
                row["unit"],
                row["shown"],
                number,
                row["comment"],
                "true" if row["favorite"] else "false",
            ]
        )
    return out.getvalue()


def _decoded(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _delimiter(text):
    line = next((x for x in text.splitlines() if x.strip()), "")
    counts = {d: line.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] else ","


def _unit(text):
    word = (text or "").strip()
    low = word.lower()
    if low in _NO_UNIT:
        return ""
    known = low in core.PARAMETER_UNITS or low == parameters_text.UNIT
    return _UNIT_WORDS.get(low, low if known else word)


def rows_of(text):
    """[{name, unit (None: the file does not say), expression, comment, favorite}] of a file's
    text. Raises ParameterError when it holds no parameters."""
    lines = [
        [cell.strip() for cell in line]
        for line in csv.reader(io.StringIO(text, newline=""), delimiter=_delimiter(text))
    ]
    lines = [line for line in lines if any(line)]
    if not lines:
        raise core.ParameterError(tr("The file is empty."))
    head = [_FIELDS.get(cell.lower()) for cell in lines[0]]
    if "name" in head and ("expression" in head or "value" in head):
        lines = lines[1:]
    else:
        head = [_FIELDS[c.lower()] for c in COLUMNS]
    rows = []
    for line in lines:
        cells = {f: c for f, c in zip(head, line) if f}
        expression = cells.get("expression") or cells.get("value") or ""
        if not cells.get("name") or not expression:
            continue
        # (1,000 without quotes is two cells of a file with commas: the parameter was 1)
        split = len(line) > len(head) and any(line[len(head) :])
        rows.append(
            {
                "split": split,
                "name": cells["name"],
                "unit": _unit(cells["unit"]) if "unit" in cells else None,
                "expression": expression,
                "comment": cells.get("comment", ""),
                "favorite": cells.get("favorite", "true").lower() not in ("false", "no", "0", ""),
            }
        )
    if not rows:
        raise core.ParameterError(
            tr("The file holds no parameters. Each line needs a Name and an Expression (the columns "
            "are {columns}).", columns=", ".join(COLUMNS))
        )
    return rows


# -- the file ---------------------------------------------------------------------------------
def read_file(path):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise core.ParameterError(tr("The file is too big to be a list of parameters."))
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise core.ParameterError(tr("The file could not be read: {error}", error=(exc.strerror or exc)))
    if b"\x00" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise core.ParameterError(tr("This is no CSV file: save the table as CSV first."))
    try:
        return rows_of(_decoded(data))
    except csv.Error as exc:
        raise core.ParameterError(tr("The file could not be read: {error}", error=str(exc)))


def export_file(doc, path):
    """The design's user parameters into `path` (".csv" added), whole or not at all. Returns
    (path, how many)."""
    from . import parameters

    rows = parameters.user_rows(doc)
    if not rows:
        raise core.ParameterError(tr("This design has no user parameters to export."))
    if not path.lower().endswith(".csv"):
        path += ".csv"
    part = path + ".part"
    try:
        with open(part, "wb") as handle:
            handle.write(text_of(rows).encode("utf-8-sig"))  # (Excel reads accents right)
        os.replace(part, path)
    except OSError as exc:
        try:
            os.remove(part)
        except OSError:
            pass
        raise core.ParameterError(tr("The file could not be written: {error}", error=(exc.strerror or exc)))
    return path, len(rows)


# -- into the design --------------------------------------------------------------------------
def free_name(name, taken):
    """`name`, or the first of name_1, name_2... that is not taken."""
    if name not in taken:
        return name
    number = 1
    while "%s_%d" % (name, number) in taken:
        number += 1
    return "%s_%d" % (name, number)


def _renamed(expression, names):
    """The formula with the parameters in `names` ({old: new}) named anew."""
    pattern = r"(?<![A-Za-z0-9_.])(%s)(?![A-Za-z0-9_.])(?!\s*\()"
    if not names:
        return expression
    words = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.sub(pattern % words, lambda m: names[m.group(1)], expression)


def _named_anew(row, names):
    if row["unit"] != parameters_text.UNIT:
        return _renamed(row["expression"], names)
    text = row["expression"]
    for old, new in names.items():  # (what is in quotes stays)
        text = text_core.rename(text, old, new)
    return text


def _guessed_unit(doc, expression):
    from . import parameters

    kind = parameters.read(doc, expression).kind
    return {"angle": "deg", "number": ""}.get(kind, parameters.design_unit(doc))


def _add(doc, name, row, expression):
    from . import parameters

    unit = row["unit"] if row["unit"] is not None else _guessed_unit(doc, expression)
    parameters.add_user(doc, name, unit, expression, row["comment"], row["favorite"])
    parameters._work_out(doc, name)


def _change(doc, row):
    """The design's own parameter takes the row's value; "" or why it did not."""
    from . import parameters

    name = row["name"]
    if name in parameters.derived_names(doc):
        raise core.ParameterError(tr("it comes from another design (Derive)"))
    unit = parameters.unit_of_parameter(doc, name)
    other = row["unit"] is not None and row["unit"] != unit
    if other:
        parameters.set_unit(doc, name, row["unit"])
    refused = "?"
    try:
        refused = parameters.change_checked(
            doc,
            parameters.container(doc),
            core.prop_name(name),
            lambda: parameters.set_user(doc, name, row["expression"]),
            "%s = %s" % (name, row["expression"]),
        )
    finally:
        if refused and other:
            parameters.set_unit(doc, name, unit)
    if not refused and row["comment"]:
        parameters.set_comment(doc, name, row["comment"])
    return refused


def import_rows(doc, rows, mode=NEW):
    """Rows of a file into the design. Returns (names made or changed, [(name, why not)]).
    A line may use a parameter that stands further down: what cannot be worked out yet is tried
    again as long as others come in. No undo step of its own."""
    from . import parameters

    taken = set(parameters.user_names(doc)) | set(parameters.own_names(doc))
    names, plan, refused = {}, [], []
    seen = set()
    for row in rows:
        name = row["name"]
        if name in seen:
            refused.append((name, tr("it is in the file twice")))
            continue
        seen.add(name)
        if row.get("split"):
            refused.append(
                (name, tr("its line has more cells than the headings: put a text with a comma in quotes"))
            )
            continue
        if mode == CHANGE and name in taken:
            plan.append((name, row, True))
            continue
        new = free_name(name, taken)
        taken.add(new)
        if new != name:
            names[name] = new
        plan.append((new, row, False))
    done = []
    while plan:
        left, why = [], []
        for name, row, exists in plan:
            try:
                if exists:
                    reason = _change(doc, row)
                else:
                    _add(doc, name, row, _named_anew(row, names))
                    reason = ""
            except Exception as exc:
                reason = str(exc) or exc.__class__.__name__
            if reason:
                left.append((name, row, exists))
                why.append((name, reason))
            else:
                done.append(name)
        if len(left) == len(plan):
            refused += why
            break
        plan = left
    return done, refused
