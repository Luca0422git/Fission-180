# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations made in one go (track D2): a range of one column (length 50 to 200 in steps of 25), a
list of values, and every combination of several columns, named after a pattern
("Arm {length} {material}"). No Qt. `plan` works out every new row and changes nothing; `make` adds
them, one undo step."""

import itertools
import math
import re

from . import configurations as conf, log, parameters
from . import configurations_core as core
from . import parameters_core, sheet_files, typed_number
from .configurations_sheet import SIZES, _Column
from .i18n import english, shown, tfmt, tjoin, tr, trn

MOST = 500  # new configurations at a time
Error = core.ConfigurationError


def fields(doc, table=None):
    """The table's columns as this window and an AI name them: [_Column with .word, the short
    name that stands for it in a pattern]."""
    table = table or conf.need(doc)
    found = [_Column(doc, column) for _theme, column in core.places(table)]
    plain = [_short(column) for column in found]
    for column, word in zip(found, plain):
        column.word = english(word if plain.count(word) == 1 else column.label)  # (typed in a name, compared)
    return found


def _short(column):
    if column.kind == "parameter":
        return column.column["name"]
    if column.kind == "model":  # ("d1" of "d1 (Extrude 1 Distance)")
        return column.label.split(" (", 1)[0]
    if column.kind == "suppress":
        return column.label.rsplit(": ", 1)[0]
    return {
        "material": "material",
        "appearance": "appearance",
        "visible": "visibility",
        "insert": "configuration",
        "sheet_rule": "rule",
        "plastic_rule": "rule",
    }.get(column.kind, column.label)


# -- the values --------------------------------------------------------------------------------
def _read(column, text, what):
    text = typed_number.western(text).strip()
    if not text:
        raise Error(
            {
                "The first value": tr("Type the first value."),
                "The last value": tr("Type the last value."),
                "The step": tr("Type the step."),
            }[what]
        )
    kind = parameters_core.PARAMETER_UNITS.get(column.unit, "number")
    try:
        got = parameters.read(column.doc, text, kind, unit=column.unit or None)
    except ValueError as exc:
        raise Error(tfmt("{what}: {error}", what=what, error=str(exc)))
    if got.value is None or not math.isfinite(got.value):
        raise Error(tr("{what}: '{typed}' has no value.", what=what, typed=text))
    return float(got.value)


def _unit_typed(column, text):
    """The unit the values are written in: the one typed after the start, else the column's."""
    found = re.search(r"[\d.,\s]([A-Za-z\u00b5]+)\s*$", typed_number.western(text))
    units = {"length": parameters_core.LENGTH_UNITS, "angle": parameters_core.ANGLE_UNITS}
    kind = parameters_core.PARAMETER_UNITS.get(column.unit)
    return found.group(1) if found and found.group(1) in units.get(kind, ()) else column.unit


def ranged(column, start, stop, step):
    """(values, note) from `start` to `stop` in steps of `step`, both ends in when they are reached;
    downwards when stop is smaller. note: what a person may not expect."""
    if not column.size:
        raise Error(tr("{column} is no size: pick its values from the list.", column=column.label))
    first, last = _read(column, start, tr("The first value")), _read(column, stop, tr("The last value"))
    width = abs(_read(column, step, tr("The step")))
    if width == 0:
        raise Error(tr("The step cannot be 0."))
    steps = math.floor(abs(last - first) / width + 1e-9)
    if steps + 1 > MOST:
        raise Error(trn(
            "That is {n} value: at most {most} configurations at a time.",
            "That is {n} values: at most {most} configurations at a time.",
            steps + 1, most=MOST,
        ))
    unit = _unit_typed(column, start)
    way = -width if last < first else width
    numbers = [first + i * way for i in range(steps + 1)]
    words = lambda number: conf.number_text(number, unit)
    values = [conf.checked_value(column.doc, column.column, words(n)) for n in numbers]
    note = ""
    if abs(numbers[-1] - last) > 1e-9 * max(1.0, abs(last)):
        note = tr(
            "{column} ends at {end}: the steps do not meet {last}.",
            column=column.label,
            end=words(numbers[-1]),
            last=words(last),
        )
    return values, note


def split_list(text):
    """The values of a typed list: between semicolons, or commas with a space after them ("2,5" is one
    number)."""
    return [part.strip() for part in re.split(r"[;\n]|,(?=\s)", typed_number.western(text)) if part.strip()]


def listed(column, texts):
    """The values of a list, each checked as a cell of the table is; one that comes twice counts once."""
    found, seen = [], set()
    for text in texts:
        if isinstance(text, bool):
            value = conf.checked_value(column.doc, column.column, text)
        else:
            try:
                value = column.read(sheet_files.Cell(str(text).strip()), column.unit, False, None)
            except ValueError as exc:
                raise Error(tfmt("{column}, '{typed}': {error}", column=column.label, typed=text, error=str(exc)))
        key = _key(column, value)
        if key not in seen:
            seen.add(key)
            found.append(value)
    if not found:
        raise Error(tr("Give {column} at least one value.", column=column.label))
    return found


def _key(column, value):
    """What makes two values of a column the same ("1 in" and "25.4 mm")."""
    if column.kind not in SIZES or column.is_text:
        return value
    try:
        kind = parameters_core.PARAMETER_UNITS.get(column.unit, "number")
        got = parameters.read(column.doc, str(value), kind, unit=column.unit or None)
        return round(got.value, 9) if got.plain else got.freecad
    except Exception:
        return str(value)


# -- the names ---------------------------------------------------------------------------------
_PLACE = re.compile(r"\{([^{}]*)\}")


def _named_columns(columns, pattern):
    """{what stands in the braces: its column, or None for {n}}."""
    found = {}
    for text in _PLACE.findall(pattern):
        word = " ".join(text.split()).casefold()
        if word == "n":
            found[text] = None
            continue
        for test in (
            lambda c: c.word.casefold() == word,
            lambda c: c.label.casefold() == word or shown(c.label).casefold() == word,
            lambda c: c.id == text.strip(),
        ):
            hits = [c for c in columns if test(c)]
            if len(hits) == 1:
                found[text] = hits[0]
                break
        else:
            raise Error(
                tr(
                    "There is no column {asked}. A name can have {columns} and {number}, the number.",
                    asked="{%s}" % text,
                    columns=", ".join("{%s}" % c.word for c in columns),
                    number="{n}",
                )
            )
    if re.search(r"[{}]", _PLACE.sub("", pattern)):
        raise Error(tr("A { or } of the name has no partner."))
    return found


def default_pattern(columns):
    return " ".join("{%s}" % c.word for c in columns)


def _name_words(doc, table, row_id, column):
    """A value in a name: "50" for 50 mm (the unit of the column goes without saying)."""
    words = conf.cell_words(doc, table, row_id, column.column)
    if column.size and column.unit and words.endswith(" " + column.unit):
        words = words[: -len(column.unit) - 1]  # stays-english (for a name)
    return words


# -- the rows ----------------------------------------------------------------------------------
class Plan:
    """rows     [{"name", "values": {column id: value}, "words": [what the varied columns have]}]
    already  [names of configurations that have these values already]
    columns  the varied columns;  notes  [str]"""

    def __init__(self, columns):
        self.columns, self.rows, self.already, self.notes = columns, [], [], []

    def words(self):
        n = len(self.rows)
        parts = [trn("{n} new configuration", "{n} new configurations", n)]
        if self.already:
            k = len(self.already)
            shown = ", ".join(self.already[:3]) + (", ..." if k > 3 else "")
            parts.append(
                trn(
                    "{n} is there already with the same values and is not made again: {configurations}",
                    "{n} are there already with the same values and are not made again: {configurations}",
                    k,
                    configurations=shown,
                )
            )
        return tjoin(". ", parts + [n.rstrip(".") for n in self.notes]) + "."


def plan(doc, series, pattern="", notes=()):
    """The Plan of every combination of `series` [(column of fields(), [values])], the last one
    changing fastest; everything else as the active configuration has it. Changes nothing."""
    if not series:
        raise Error(tr("Pick a column."))
    columns = [column for column, _values in series]
    if len({c.id for c in columns}) < len(columns):
        ids = [c.id for c in columns]
        raise Error(tr("{column} is picked twice.", column=next(c.label for c in columns if ids.count(c.id) > 1)))
    count = math.prod(len(values) for _column, values in series)
    if count > MOST:
        raise Error(trn(
            "That is {n} configuration: at most {most} at a time.",
            "That is {n} configurations: at most {most} at a time.",
            count, most=MOST,
        ))
    if count == 0:
        raise Error(tr("Give every column at least one value."))
    made = Plan(columns)
    made.notes = [n for n in notes if n]
    table = conf.need(doc)
    every = fields(doc, table)
    pattern = " ".join(pattern.split()) or default_pattern(columns)
    places = _named_columns(every, pattern)
    judged = [c for c in every if c.kind != "property"]  # (a part number makes no other part)
    keys = {}

    def key(values):
        found = []
        for column in judged:
            place = (column.id, values[column.id])
            if place not in keys:
                keys[place] = _key(column, values[column.id])
            found.append(keys[place])
        return tuple(found)

    have = {}
    for item in table["rows"]:
        have.setdefault(key(core.resolve(table, item["id"])), item["name"])
    base = core.resolve(table, table["active"])
    cells = dict(core.active(table)["cells"])
    for number, combination in enumerate(itertools.product(*(values for _c, values in series)), 1):
        values = {c.id: v for c, v in zip(columns, combination)}
        same = have.get(key(dict(base, **values)))
        if same is not None:
            made.already.append(same)
            continue
        row_id = core.append_row(table, "\0%d" % number, cells)  # (the table here is a copy)
        core.give(table, row_id, values)
        name = _PLACE.sub(
            lambda m: str(number) if places[m.group(1)] is None
            else _name_words(doc, table, row_id, places[m.group(1)]),
            pattern,
        )  # fmt: skip
        name = core.free_name(table["rows"], " ".join(name.split()) or "Configuration")
        core.rename_row(table, row_id, name)
        made.rows.append(
            {
                "name": name,
                "values": values,
                "words": [conf.value_words(doc, c.column, values[c.id]) for c in columns],
            }
        )
    return made


def make(doc, made):
    """The rows of a Plan at the bottom of the table, one undo step; the design stays as it is.
    Returns their names."""
    if not made.rows:
        raise Error(tr("There is nothing to add: {reason}", reason=made.words()))

    def write(table):
        cells = dict(core.active(table)["cells"])
        wanted = {core.append_row(table, row["name"], cells): row["values"] for row in made.rows}
        for row_id, values in wanted.items():
            core.give(table, row_id, values)

    conf.rewrite(doc, "Add Configuration Series", write)  # no-tr
    log("configurations: a series of %d added" % len(made.rows))
    return [row["name"] for row in made.rows]
