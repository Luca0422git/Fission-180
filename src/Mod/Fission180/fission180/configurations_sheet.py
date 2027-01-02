# SPDX-License-Identifier: LGPL-2.1-or-later
"""The configuration table to and from a spreadsheet (track D2, docs/fission180/dev/briefs/track-d2.md).
No Qt. The files themselves: sheet_files.py.

A line per configuration, a column per aspect, theme tables spelled out. A size is a number in the
unit its heading names ("length (mm)"); a formula, or a size typed in another unit, is a text. The
last column, ID, is how a line whose name was changed is known again.

Reading works out a plan first (`plan`): what changes, what is new, and what cannot be read, each with
its line and column. Nothing in the design is touched before `apply`, which is one undo step.
"""

import os
import re

from . import appearance, configurations as conf, configurations_more as more, log, material, parameters
from . import configurations_core as core
from . import parameters_core, parameters_text, sheet_files, typed_number
from .i18n import tfmt, tjoin, tr, trn

NAME, ID = "Configuration", "ID"
SIZES = ("parameter", "model") + more.SIZES
KEEP = object()  # an empty cell: it says nothing
_YES = {"true", "yes", "1", "on", "x"}
_NO = {"false", "no", "0", "off"}
Error = core.ConfigurationError


# -- the columns -------------------------------------------------------------------------------
class _Column:
    """A column of the table with what it takes to write and read its cells."""

    def __init__(self, doc, column):
        self.doc, self.column, self.id, self.kind = doc, column, column["id"], column["kind"]
        self.label = conf.column_label(doc, column)
        self.is_text = conf._is_text(doc, column)
        self.size = self.kind in SIZES and not self.is_text
        self.unit = conf.unit_of(doc, column) if self.size else ""
        self.heading = tfmt("{name} ({unit})", name=self.label, unit=self.unit) if self.unit else self.label
        self._words = {}  # {value: what the sheet says}
        self._labels = None

    # -- out ---------------------------------------------------------------------------------
    def out(self, value):
        """The value as a cell of the sheet: a number or a text."""
        if self.size:
            number = self._number(value)
            return conf.value_words(self.doc, self.column, value) if number is None else number
        if self.is_text:
            return self._bare_text(value)
        if value not in self._words:
            self._words[value] = self._picked_words(value)
        return self._words[value]

    def _number(self, value):
        """The number of a plain size in the heading's unit, None for a formula or another unit."""
        found = re.fullmatch(r"\s*([-+\u2212]?[\d.,]+(?:[eE][-+]?\d+)?)\s*(\S*)\s*", str(value))
        if found is None or found.group(2) not in ("", self.unit):
            return None
        try:
            return typed_number.plain(found.group(1))
        except ValueError:
            return None

    def _bare_text(self, value):
        """'Rev A' without its quotes, when it is read as the same again."""
        from . import text_core

        try:
            bare = text_core.evaluate(value, self._no_names)
            if bare == bare.strip() and parameters_text.read(self.doc, bare, self.column["name"])[0] == value:
                return bare
        except Exception:
            pass
        return str(value)

    @staticmethod
    def _no_names(name):
        raise KeyError(name)

    def _picked_words(self, value):
        words = conf.value_words(self.doc, self.column, value)
        if self.kind in ("material", "appearance", "insert"):
            try:
                if len([1 for _v, w in self.choices() if w == words]) > 1:
                    return str(value)  # (two of that name: its key tells which)
            except ValueError:
                pass  # (an inserted part's design is not found)
        return words

    def choices(self):
        """[(value, words)] of a cell that is picked from a list."""
        if self._labels is None:
            if self.kind == "material":
                found = [(m["key"], m["label"]) for m in material.available()]
            elif self.kind == "appearance":
                looks = [look for look, _users in appearance.looks_in_design(self.doc)]
                looks += appearance.my_looks() + appearance.library()
                found = [("", tr("From its material"))] + [
                    (k["key"], k["label"]) for k in looks if k["key"] != appearance.DEFAULT_KEY
                ]
            elif self.kind == "insert":
                found = conf.inserted_rows(self.doc.getObject(self.column["object"]))
            elif self.kind in more.KINDS:
                found = more.choices(self.doc, self.column) or []
            elif self.kind in ("sheet_rule", "plastic_rule"):
                found = [(n, n) for n in conf.rule_names(self.doc, self.kind)]
                if self.kind == "plastic_rule":
                    found.insert(0, ("", tr("None", about="no column, rule, symmetry, tolerance or material condition")))
            else:
                found = []
            self._labels = list(dict.fromkeys(found))
        return self._labels

    # -- in ----------------------------------------------------------------------------------
    def read(self, cell, unit, comma, now):
        """The value a cell of the sheet stands for, `now` itself when it is the same; KEEP for an
        empty one. `unit`: the one in the heading. Raises Error with the reason."""
        if cell.problem:
            raise Error(cell.problem)
        if cell.text == "":
            return "" if self.kind == "property" else KEEP
        if now is not None and self._same_as_written(cell, unit, now):
            return now
        if self.kind in core.SWITCHES:
            return self._switch(cell.text)
        if self.size:
            return self._size(cell, unit, comma, now)
        if self.is_text or self.kind == "text":
            return self._text(cell.text)
        if self.choices() and self.kind not in more.KINDS:
            return self._pick(cell.text)
        return conf.checked_value(self.doc, self.column, cell.text)

    def _same_as_written(self, cell, unit, now):
        words = self.out(now)
        if isinstance(words, str):
            return cell.text == words.strip() and (not self.size or unit == self.unit)
        if unit != self.unit:
            return False
        if cell.number is not None:
            return abs(cell.number - words) <= 1e-9 * max(1.0, abs(words))
        return cell.text == sheet_files.number_words(words)

    def _switch(self, text):
        word = text.casefold()
        on, off = (w.casefold() for w in core.SWITCHES[self.kind])
        if word == on or word in _YES:
            return True
        if word == off or word in _NO:
            return False
        on, off = core.SWITCHES[self.kind]
        raise Error(tr("'{typed}' is neither {on} nor {off}", typed=text, on=on, off=off))

    def _text(self, text):
        """(The sheet leaves the quotes of a plain text away: "it's B" is one, no open quote.)"""
        from . import text_core

        try:
            return conf.checked_value(self.doc, self.column, text)
        except Error:
            if text.startswith("'"):
                raise
            return conf.checked_value(self.doc, self.column, text_core.literal(text))

    def _pick(self, text):
        for test in (
            lambda v, w: w == text,
            lambda v, w: w.casefold() == text.casefold(),
            lambda v, w: v == text,
        ):
            hits = [v for v, w in self.choices() if test(v, w)]
            if len(hits) == 1:
                return conf.checked_value(self.doc, self.column, hits[0])
            if hits:
                raise Error(
                    tr(
                        "there are {count} called '{name}': pick it in the Configuration Table",
                        count=len(hits),
                        name=text,
                    )
                )
        raise Error(
            tr("there is no '{name}' in the design it comes from", name=text)
            if self.kind == "insert"
            else tr("there is no '{name}' in this design or the libraries", name=text)
        )

    def _size(self, cell, unit, comma, now):
        number = cell.number
        if number is None:
            text = typed_number.western(cell.text)
            if comma:
                text = _with_decimal_comma(text)
            try:
                number = typed_number.plain(text)
            except ValueError as exc:
                if re.fullmatch(r"[-+\u2212]?[\d.,\s\u00a0\u202f]+", text):
                    raise Error(str(exc))
        if number is not None:
            text = conf.number_text(number * parameters_core.per_unit(unit), unit)
        elif unit != self.unit and text.casefold() != more.OFF.casefold():
            self._refuse_two_units(text, unit)
        value = conf.checked_value(self.doc, self.column, text)
        return now if now is not None and conf.same_size(self.doc, self.column, now, value) else value

    def _refuse_two_units(self, text, unit):
        """"width + 5" under a heading with another unit than the design's: 5 what?"""
        kind = parameters_core.PARAMETER_UNITS.get(self.unit)
        both = [parameters.read(self.doc, text, kind, unit=u).value for u in (unit, self.unit)]
        if abs(both[0] - both[1]) > 1e-9 * max(1.0, abs(both[0])):
            raise Error(
                tr(
                    "write the unit after each number: the heading says {unit}, the table {table_unit}",
                    unit=unit,
                    table_unit=self.unit,
                )
            )


def _with_decimal_comma(text):
    """A number of a file whose numbers have a decimal comma: "1,125" is 1.125 there."""
    if re.fullmatch(r"[-+\u2212]?\d+,\d+", text):
        return text.replace(",", ".")
    if re.fullmatch(r"[-+\u2212]?[1-9]\d{0,2}\.\d{3}", text):
        raise Error(
            tr(
                "'{typed}' can mean {one} or {other}: type it without a point",
                typed=text,
                one=text.replace(".", ""),
                other=text.replace(".", ","),
            )
        )
    return text


def _columns(doc, table):
    """The columns in the order of the table, the headings all different."""
    order = []
    for column in table["columns"]:
        if column["kind"] == core.THEME:
            order += core.theme(table, column["theme"])["columns"]
        else:
            order.append(column)
    found = [_Column(doc, column) for column in order]
    taken = {NAME.casefold(), ID.casefold()}
    seen = [_folded(c.label) for c in found]
    for column in found:
        if seen.count(_folded(column.label)) > 1 or _folded(column.label) in taken:
            column.label += " [%s]" % column.id
            column.heading = "%s (%s)" % (column.label, column.unit) if column.unit else column.label
    return found


# -- out ---------------------------------------------------------------------------------------
def lines_of(doc, table=None):
    """(the grid, {column index: [words to pick from]}, [indexes of the columns of words])."""
    table = table or conf.need(doc)
    columns = _columns(doc, table)
    lines = [[NAME] + [c.heading for c in columns] + [ID]]
    for item in table["rows"]:
        values = core.resolve(table, item["id"])
        lines.append([item["name"]] + [c.out(values[c.id]) for c in columns] + [item["id"]])
    choices = {}
    for at, column in enumerate(columns, 1):
        if column.kind in core.SWITCHES:
            choices[at] = list(core.SWITCHES[column.kind])
        elif column.kind in ("insert", "sheet_rule", "plastic_rule"):
            try:
                choices[at] = [words for _value, words in column.choices()]
            except ValueError:  # (its design is not found: nothing to pick from)
                pass
    texts = [0] + [i for i, c in enumerate(columns, 1) if not c.size and c.kind not in core.SWITCHES]
    return lines, choices, texts


def export_table(doc, path):
    """The table into `path` (.xlsx, or .csv; .xlsx is added when it says neither). Returns
    {"path", "configurations", "columns"}."""
    if not path.strip():
        raise Error(tr("Choose a file."))
    if not path.lower().endswith((".xlsx", ".csv")):
        path += ".xlsx"
    lines, choices, texts = lines_of(doc)
    try:
        sheet_files.write_file(path, lines, "Configurations", choices, texts)
    except sheet_files.SheetError as exc:
        raise Error(str(exc))
    log("configurations: the table is in %s" % path)
    return {"path": path, "configurations": len(lines) - 1, "columns": len(lines[0]) - 2}


# -- in ----------------------------------------------------------------------------------------
def _folded(text):
    return re.sub(r"\s+", " ", text).strip().casefold()


def _heading_line(lines):
    """The index of the line with the headings (lines above it are a person's own notes)."""
    for i, line in enumerate(lines[:50]):
        if any(_folded(cell.text) == NAME.casefold() for cell in line):
            return i
    return None


def read_file(path):
    """The sheet of a file, for `plan`. Raises Error."""
    try:
        sheet = sheet_files.read_file(path, lambda lines: _heading_line(lines) is not None)
    except sheet_files.SheetError as exc:
        raise Error(str(exc))
    if not any(cell.text for line in sheet.lines for cell in line):
        raise Error(tr("The file is empty."))
    if _heading_line(sheet.lines) is None:
        raise Error(
            tr(
                "The file has no column with the heading '{name}', so it cannot be told which line is which. "
                "Export the table first and change that file.",
                name=NAME,
            )
        )
    return sheet


def _units_for(column):
    """The units a heading may name for this column's sizes."""
    kind = parameters_core.PARAMETER_UNITS.get(column.unit)
    return {
        "length": parameters_core.LENGTH_UNITS,
        "angle": parameters_core.ANGLE_UNITS,
    }.get(kind, ())


def _match(columns, text):
    """(column, unit) a heading stands for, or why it stands for none."""
    wanted = _folded(text)
    for column in columns:
        if wanted in (_folded(column.heading), _folded(column.label)):
            return (column, column.unit), ""
    found = re.fullmatch(r"(.*\S)\s*[(\[]([^()\[\]]*)[)\]]", text.strip()) or re.fullmatch(
        r"(.*\S)\s+in\s+(\S+)", text.strip()
    )
    if found is not None:
        for column in columns:
            if column.size and _folded(found.group(1)) == _folded(column.label):
                unit = found.group(2).strip()
                if unit in _units_for(column):
                    return (column, unit), ""
                if not column.unit:
                    return None, tr("'{unit}' is no unit for it (the table has none)", unit=unit)
                return None, tr(
                    "'{unit}' is no unit for it (the table has {table_unit})", unit=unit, table_unit=column.unit
                )
    return None, (
        tr(
            "the table has no such column: its cells are not read. Add it with Configure... first, or write "
            "the heading as the table has it"
        )
    )


class Plan:
    """What reading a sheet into the table would do.

    changes   [{"id", "configuration", "column", "column_id", "old", "new", "value"}]
    new       [{"line", "name", "values": {column id: value}, "words": {column: words}}]
    renamed   [{"id", "old", "new"}]
    missing   [{"id", "name", "original"}]: configurations the sheet has no line for
    unread    [{"line", "configuration", "column", "text", "why"}]
    """

    def __init__(self):
        self.changes, self.new, self.renamed, self.missing, self.unread = [], [], [], [], []
        self.note = ""  # which sheet of the file it is, when there was a choice

    def anything(self, delete_missing=False):
        gone = delete_missing and any(not m["original"] for m in self.missing)
        return bool(self.changes or self.new or self.renamed or gone)


def _which_rows(table, lines, start, name_at, id_at, plan):
    """[(line index, name, row or None)]: which configuration each line is. By its name, else by its
    ID when the configuration of that ID has no line under its own name (it was renamed)."""
    by_name = {r["name"].casefold(): r for r in table["rows"]}
    by_id = {r["id"]: r for r in table["rows"]}
    cell = lambda line, at: line[at] if at is not None and at < len(line) else sheet_files.EMPTY
    named, taken = [], {}
    for i in range(start, len(lines)):
        line = lines[i]
        if not any(c.text or c.problem for c in line):
            continue
        name = cell(line, name_at)
        why = name.problem
        if not why and not name.text:
            why = tr("the line has no name for its configuration")
        if not why and name.text.casefold() in taken:
            why = tr("the name is in the file twice (line {line} has it too)", line=taken[name.text.casefold()] + 1)
        if why:
            plan.unread.append(
                {"line": i + 1, "configuration": name.text, "column": tr("Configuration"), "text": name.text, "why": why}
            )
            continue
        taken[name.text.casefold()] = i
        named.append((i, name.text, cell(line, id_at).text))
    found, used = [], set()
    for i, name, row_id in named:
        item = by_name.get(name.casefold())
        if item is None and row_id in by_id and row_id not in used:
            if by_id[row_id]["name"].casefold() not in taken:
                item = by_id[row_id]
                used.add(row_id)
        if item is not None and item["name"] != name:
            plan.renamed.append({"id": item["id"], "old": item["name"], "new": name})
        found.append((i, name, item))
    return found


def plan(doc, sheet):
    """The Plan for a sheet (read_file). Changes nothing."""
    table = conf.need(doc)
    columns = _columns(doc, table)
    made = Plan()
    made.note = sheet.note
    top = _heading_line(sheet.lines)
    name_at = id_at = None
    places, seen = [], {}
    for at, cell in enumerate(sheet.lines[top]):
        text = cell.text
        if _folded(text) == NAME.casefold() and name_at is None:
            name_at = at
            continue
        if _folded(text) == ID.casefold():
            id_at = at
            continue
        if not text:
            if any(len(line) > at and line[at].text for line in sheet.lines[top + 1 :]):
                made.unread.append(_unread(top, "", tr("column {letters}", letters=sheet_files.column_letters(at)), "",
                                           tr("the column has no heading: its cells are not read")))  # fmt: skip
            continue
        match, why = _match(columns, text)
        if match is not None and match[0].id in seen:
            match, why = None, tr("the column is in the file twice: only the first one is read")
        if match is None:
            made.unread.append(_unread(top, "", text, text, why))
            continue
        seen[match[0].id] = at
        places.append((at,) + match)
    lines = _which_rows(table, sheet.lines, top + 1, name_at, id_at, made)
    base = core.resolve(table, table["active"])
    for i, name, item in lines:
        _plan_line(made, table, sheet, i, name, item, places, base)
    have = {item["id"] for _i, _name, item in lines if item is not None}
    made.missing = [
        {"id": r["id"], "name": r["name"], "original": core.is_first(table, r["id"])}
        for r in table["rows"]
        if r["id"] not in have
    ]
    return made


def _unread(line, configuration, column, text, why):
    return {"line": line + 1, "configuration": configuration, "column": column, "text": text, "why": why}


def _plan_line(made, table, sheet, i, name, item, places, base):
    now = core.resolve(table, item["id"]) if item is not None else base
    line, values, words, bad = sheet.lines[i], {}, {}, False
    for at, column, unit in places:
        cell = line[at] if at < len(line) else sheet_files.EMPTY
        old = now[column.id]
        try:
            value = column.read(cell, unit, sheet.comma, old)
        except ValueError as exc:
            made.unread.append(_unread(i, name, column.label, cell.text, str(exc)))
            bad = True
            continue
        if item is None:
            values[column.id] = old if value is KEEP else value
            words[column.label] = conf.value_words(column.doc, column.column, values[column.id])
        elif value is not KEEP and value != old:
            made.changes.append(
                {
                    "id": item["id"],
                    "configuration": name,
                    "column": column.label,
                    "column_id": column.id,
                    "old": conf.value_words(column.doc, column.column, old),
                    "new": conf.value_words(column.doc, column.column, value),
                    "value": value,
                }
            )
    if item is None and bad:
        made.unread.append(
            _unread(
                i,
                name,
                tr("Configuration"),
                name,
                tr("it is not added: a new configuration needs every cell of its line readable"),
            )
        )
    elif item is None:
        made.new.append({"line": i + 1, "name": name, "values": values, "words": words})


def apply(doc, made, delete_missing=False):
    """The design's table takes what `made` (a Plan) says, one undo step. Raises Error, with nothing
    changed, when the configuration the design shows cannot be built with it."""
    if not made.anything(delete_missing):
        raise Error(tr("There is nothing to change: the table has what the file says."))
    gone = [m["id"] for m in made.missing if not m["original"]] if delete_missing else []

    def write(table):
        first = table["rows"][0]["id"]
        base = dict(core.active(table)["cells"])
        if table["active"] in gone:
            table["active"] = first
        core.delete_rows(table, gone)
        for change in made.renamed:  # (two names may change places: all let go first)
            core.row(table, change["id"])["name"] = "\0%s" % change["id"]
        for change in made.renamed:
            core.rename_row(table, change["id"], change["new"])
        wanted = {}
        for change in made.changes:
            wanted.setdefault(change["id"], {})[change["column_id"]] = change["value"]
        for new in made.new:
            wanted[core.append_row(table, new["name"], base)] = new["values"]
        core.give_many(table, wanted)

    try:
        conf.rewrite(doc, "Import Configuration Table", write, gone)  # no-tr
    except ValueError as exc:
        raise Error(
            tr(
                "Nothing was imported: {error} It is the configuration the design shows now. Put it right in the "
                "file, or make another configuration the active one first.",
                error=_sentence(str(exc)),
            )
        )
    log(
        "configurations: read from a file: %d cells changed, %d configurations new, %d renamed, %d deleted"
        % (len(made.changes), len(made.new), len(made.renamed), len(gone))
    )


def _sentence(text):
    return text if text.endswith((".", "!", "?")) else text + "."


def words(made, delete_missing=False):
    """What a Plan does, in one sentence."""
    gone = len([m for m in made.missing if not m["original"]]) if delete_missing else 0
    rows = len({c["id"] for c in made.changes})
    parts = []
    if made.changes:
        parts.append(
            trn(
                "{n} value changes in {configurations}",
                "{n} values change in {configurations}",
                len(made.changes),
                configurations=trn("{n} configuration", "{n} configurations", rows),
            )
        )
    if made.new:
        parts.append(trn("{n} new configuration", "{n} new configurations", len(made.new)))
    if made.renamed:
        parts.append(trn("{n} is renamed", "{n} are renamed", len(made.renamed)))
    if gone:
        parts.append(trn("{n} is deleted", "{n} are deleted", gone))
    said = tjoin("; ", parts) + "." if parts else tr("Nothing changes: the table has what the file says.")
    if made.unread:
        said += " " + trn("{n} place cannot be read.", "{n} places cannot be read.", len(made.unread))
    return tjoin(" ", [made.note, said]) if made.note else said


def default_path(doc):
    """Where the file window starts: beside the design, named after it."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", "%s configurations.xlsx" % (doc.Label or "Design"))
    folder = os.path.dirname(doc.FileName) if doc.FileName else ""
    return os.path.join(folder or os.path.expanduser("~"), name)
