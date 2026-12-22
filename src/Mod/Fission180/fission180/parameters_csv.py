# SPDX-License-Identifier: LGPL-2.1-or-later
"""User parameters as a CSV file, out and in (Change Parameters > Export, Import). No GUI code.

The columns are Fusion's: Name, Unit, Expression, Value, Comments, Favorite (Autodesk help, "Import and
export parameters"). Read back too: a file with ; or tabs between the columns (a spreadsheet in a
language with a decimal comma writes it so), columns in another order, and one without a header line as
Autodesk's Parameter I/O add-in writes it (name, unit, value, comment).

plan() says what each row would do before anything is changed (the dialog shows it, each with a
tick); apply() does the ticked ones together, or none when a step of the design would break. A name
the design has already takes the file's value, unit, comment and star. (Fusion makes a second one
with a number after its name, users report: "Updating parameters from external file"; Autodesk's
own add-in updates it, and that is what a file edited in a spreadsheet is for.)
"""

import csv
import io

from . import parameters, parameters_core as core, parameters_text, text_core

HEADER = ["Name", "Unit", "Expression", "Value", "Comments", "Favorite"]
_COLUMNS = {
    "name": "name", "parameter": "name", "unit": "unit", "units": "unit", "expression": "text",
    "equation": "text", "value": "value", "comment": "comment", "comments": "comment",
    "favorite": "favorite", "favourite": "favorite",
}  # fmt: skip
_NO_UNIT = {"", "no units", "no unit", "unitless", "none", "-"}
_WORDED = {"inch": "in", "inches": "in", '"': "in", "foot": "ft", "feet": "ft", "degrees": "deg"}
NEW, CHANGED, SAME, REFUSED = "new", "changed", "same", "refused"
MOST = 5 * 1024 * 1024  # bytes: a parameter table is not bigger


class CsvError(ValueError):
    """The file cannot be read as parameters; the message says why."""


# -- out ----------------------------------------------------------------------------------------
def _exact(value, unit):
    return "%.12g" % (float(value) / core.per_unit(unit))


def text_of(doc):
    """The design's own user parameters as the text of a CSV file."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(HEADER)
    for row in parameters.user_rows(doc):
        texts = row["unit"] == parameters_text.UNIT
        value = row["value"] if texts else _exact(row["value"], row["unit"])
        plain = ("%s %s" % (value, row["unit"])).strip()
        writer.writerow(
            [
                row["name"], row["unit"], row["expression"] or plain, value, row["comment"],
                "true" if row["favorite"] else "false",
            ]
        )  # fmt: skip
    return out.getvalue()


def save(doc, path):
    """Write them to `path`; how many. (With the mark a spreadsheet tells UTF-8 by: without it
    Excel shows Gr\u00f6\u00dfe as Gr\u00c3\u00b6\u00c3\u0178e.)"""
    text = text_of(doc)
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        handle.write(text)
    return len(parameters.user_rows(doc))


# -- in -----------------------------------------------------------------------------------------
def load(path):
    """rows() of a file."""
    import os

    try:
        if os.path.getsize(path) > MOST:
            raise CsvError("That file is too big to be a table of parameters.")
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise CsvError("The file cannot be opened: %s" % (exc.strerror or exc))
    if data[:2] == b"PK":
        raise CsvError("That is a spreadsheet file. Save it as CSV first, then import that.")
    for encoding in ("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1252"):
        try:
            return rows(data.decode(encoding))
        except UnicodeDecodeError:
            continue
    raise CsvError("That is no text file.")


def _split(text):
    """The file's cells. The columns are parted by what the first line has most of."""
    if not text.strip():
        raise CsvError("The file is empty.")
    first = text.lstrip("\r\n").split("\n", 1)[0]
    if first.lower().startswith("sep="):  # (Excel's own hint)
        return list(csv.reader(io.StringIO(text.split("\n", 1)[1]), delimiter=first.strip()[4:5]))
    outside = "".join(part for i, part in enumerate(first.split('"')) if i % 2 == 0)
    parting = max(",;\t", key=outside.count)
    if not outside.count(parting):
        raise CsvError(
            "No columns were found. The first line should be: %s." % ", ".join(HEADER)
        )
    return list(csv.reader(io.StringIO(text), delimiter=parting))


def rows(text):
    """[{"name", "unit", "text", "comment", "favorite", "line"}] of a CSV file's text; comment and
    favorite None when it has no such column. Raises CsvError."""
    try:
        table = _split(text)
    except csv.Error as exc:
        raise CsvError("The file cannot be read as a table: %s." % exc)
    lines = [(i, [c.strip() for c in cells]) for i, cells in enumerate(table, 1) if any(cells)]
    if not lines:
        raise CsvError("The file is empty.")
    names = [_COLUMNS.get(cell.lower()) for cell in lines[0][1]]
    if "name" in names:
        lines = lines[1:]
        if "text" not in names and "value" not in names:
            raise CsvError("The file has no Expression (or Value) column.")
    elif len(lines[0][1]) >= 3:
        names = ["name", "unit", "text", "comment"]
    else:
        raise CsvError("The file has no Name column. Its first line should be: %s." % ", ".join(HEADER))
    found = []
    for line, cells in lines:
        cell = {}
        for key, value in zip(names, cells):
            if key is not None:
                cell.setdefault(key, value)
        unit = cell.get("unit", "")
        unit = "" if unit.lower() in _NO_UNIT else _WORDED.get(unit.lower(), unit)
        starred = cell.get("favorite")
        found.append(
            {
                "line": line,
                "name": cell.get("name", ""),
                "unit": unit,
                "text": cell.get("text") or cell.get("value", ""),
                "comment": cell.get("comment"),
                "favorite": None
                if starred is None
                else starred.lower() in ("true", "yes", "1", "x", "wahr", "vero", "vrai"),
            }
        )
    if not found:
        raise CsvError("The file has no parameters, only the line with the column names.")
    return found


def plan(doc, table):
    """`table` (rows()) with what each row would do here: "state" (NEW, CHANGED, SAME, REFUSED),
    "why" (why not, in words) and "was" (what the design has now). Nothing is changed."""
    have = {row["name"]: row for row in parameters.user_rows(doc)}
    derived = set(parameters.derived_names(doc))
    coming, out, seen = {}, [], set()
    for row in table:
        if core.PARAMETER_UNITS.get(row["unit"]) and row["name"] not in have:
            coming[row["name"]] = core.PARAMETER_UNITS[row["unit"]]
    kinds = dict(parameters.kinds(doc), **coming)
    for row in table:
        item = dict(row, state=NEW, why="", was="")
        name = row["name"]
        now = have.get(name)
        try:
            if name in derived:
                raise core.ParameterError("comes from another design (Derive)")
            if name in seen:
                raise core.ParameterError("is in the file twice; the first one counts")
            if now is None:
                core.check_name(name)
                parameters._not_a_model_name(doc, name)
            if row["unit"] not in core.PARAMETER_UNITS and row["unit"] != parameters_text.UNIT:
                raise core.ParameterError(
                    "'%s' is not a unit a parameter can have (mm, cm, m, in, ft, deg, rad, text or none)"
                    % row["unit"]
                )
            if not row["text"]:
                raise core.ParameterError("has no expression")
            if row["unit"] == parameters_text.UNIT:
                _read_text(doc, row, kinds, table)
            else:
                _read(doc, row, kinds)
            if now is not None:
                item["was"] = now["shown"]
                item["state"] = SAME if _same(row, now) else CHANGED
            seen.add(name)
        except core.ParameterError as exc:
            item["state"], item["why"] = REFUSED, str(exc)
        out.append(item)
    return out


def _read(doc, row, kinds):
    """The row's expression understood, the file's own names known. (A name of a sketch dimension
    or a step's size is only known to the design.)"""
    kind = core.PARAMETER_UNITS[row["unit"]]
    try:
        core.read(row["text"], kinds, row["unit"] or parameters.design_unit(doc), kind)
    except core.UnknownName:
        parameters.read(doc, row["text"], kind, unit=row["unit"] or None)


def _read_text(doc, row, kinds, table):
    """The names a text uses are in the design or in the file."""
    known = set(kinds) | set(parameters_text.names(doc)) | {r["name"] for r in table}
    for name in sorted(text_core.names_in(row["text"]) - known):
        raise core.ParameterError("'%s' is not a parameter. Put text in single quotes." % name)


def _same(row, now):
    if row["unit"] != now["unit"]:
        return False
    if row["comment"] is not None and row["comment"] != now["comment"]:
        return False
    if row["favorite"] is not None and row["favorite"] != now["favorite"]:
        return False
    if now["unit"] == parameters_text.UNIT:
        return row["text"] in (now["expression"], now["value"])
    flat = lambda text: "".join((text or "").split()).lower()  # noqa: E731
    exact = "%s %s" % (_exact(now["value"], now["unit"]), now["unit"])
    if now["expression"]:
        return flat(row["text"]) == flat(now["expression"])
    return flat(row["text"]) in (flat(exact), flat(now["shown"]), flat(_exact(now["value"], now["unit"])))


def apply(doc, items):
    """Do the NEW and CHANGED rows of `items` (plan()), in the caller's undo step. A formula may
    name a parameter further down. Returns how many. Raises ParameterError, and leaves everything
    as it was, when one cannot be done or a step of the design would break."""
    todo = [item for item in items if item["state"] in (NEW, CHANGED)]
    signs, shots = parameters.signs_of(doc), parameters._sketch_shots(doc)
    broken = set(parameters.broken_steps(doc, signs))
    have = {row["name"]: row for row in parameters.user_rows(doc)}
    obj = parameters.container(doc)
    old = {name: parameters._snapshot(obj, core.prop_name(name)) for name in have}
    added = []
    try:
        waiting, problems = list(todo), {}
        while waiting:
            left = []
            for item in waiting:
                try:
                    _one(doc, item, have, added)
                except core.ParameterError as exc:
                    problems[item["name"]] = str(exc)
                    left.append(item)
            if len(left) == len(waiting):
                name = left[0]["name"]
                raise core.ParameterError("%s: %s" % (name, problems[name]))
            waiting = left
        doc.recompute()
        worse = [
            doc.getObject(step).Label
            for step in parameters.broken_steps(doc, signs)
            if step not in broken
        ]
        if worse:
            raise core.ParameterError(
                "Nothing was imported: with these values %s would break." % ", ".join(worse[:3])
            )
    except Exception:
        _back(doc, have, old, added)
        parameters._put_back_sketches(doc, shots)
        doc.recompute()
        raise
    return len(todo)


def _one(doc, item, have, added):
    name = item["name"]
    if name not in have and name not in added:
        parameters.add_user(
            doc, name, item["unit"], item["text"], item["comment"] or "", item["favorite"] is not False
        )
        added.append(name)
        return
    if parameters.unit_of_parameter(doc, name) != item["unit"]:
        parameters.set_unit(doc, name, item["unit"])
    parameters.set_user(doc, name, item["text"])
    if item["comment"] is not None:
        parameters.set_comment(doc, name, item["comment"])
    if item["favorite"] is not None:
        parameters.set_favorite(doc, name, item["favorite"])


def _back(doc, have, old, added):
    """Everything as it was before apply()."""
    obj = parameters.container(doc)
    for name, row in have.items():
        try:
            if parameters.unit_of_parameter(doc, name) != row["unit"]:
                parameters.set_unit(doc, name, row["unit"])
            parameters._put_back(obj, core.prop_name(name), old[name])
            parameters.set_comment(doc, name, row["comment"])
            parameters.set_favorite(doc, name, row["favorite"])
        except Exception:
            continue
    for name in reversed(added):
        try:
            parameters.remove_user(doc, name)
        except Exception:
            continue
    doc.recompute()
