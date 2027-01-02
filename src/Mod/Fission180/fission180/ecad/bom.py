# SPDX-License-Identifier: LGPL-2.1-or-later
"""The list of parts to buy (BOM), from the schematic, or from the board when there is no schematic.

    parts(design) -> [Item]                 one for each part (a symbol of several units is one part)
    rows(design, options) -> [Row]          equal parts together
    text(design, options) -> str            the CSV file (or a plain table for reading: options.format = "text")

Presets hold what a board house calls its columns. `sure` False: taken from what is commonly seen, not checked against that
house's own page; the summary says so."""

import csv
import io
import re
from dataclasses import dataclass, field

from . import textvars
from .model import field_value
from ..i18n import tr


@dataclass
class Item:
    reference: str
    fields: dict  # {name: value}, with "Reference", "Value", "Footprint", "Datasheet", "Description" and the person's own
    fitted: bool = True
    in_bom: bool = True
    on_board: bool = True

    def get(self, name, default=""):
        low = name.lower()
        for key, value in self.fields.items():
            if key.lower() == low:
                return value
        return default


@dataclass
class Row:
    number: int
    items: list

    @property
    def references(self):
        return [one.reference for one in self.items]

    @property
    def quantity(self):
        return len(self.items)

    @property
    def fitted(self):
        return self.items[0].fitted

    def get(self, name):
        """The fields' value; different ones among the parts are all told, "a; b"."""
        found = []
        for one in self.items:
            value = one.get(name)
            if value and value not in found:
                found.append(value)
        return "; ".join(found)


@dataclass
class Options:
    columns: list = None  # [(what, heading)]: a field's name, or one of the made ones below; None: the preset's
    group: tuple = ("Value", "Footprint")  # () = a line for each part
    preset: str = "standard"
    unfitted: str = "mark"  # "mark": lines of their own, "leave out"
    excluded: bool = False  # also parts that are not meant for the BOM
    ranges: bool = False  # R1-R4 instead of R1,R2,R3,R4
    separator: str = ","
    between: str = ","  # between two references
    format: str = "csv"  # or "text"
    quote_all: bool = False
    safe: bool = True  # a cell that a spreadsheet would run as a formula gets a ' before it
    mark: bool = False  # the sign at the beginning that makes Excel read the letters right (UTF-8 BOM)
    sort: str = "Reference"  # or a field's name


@dataclass
class Preset:
    title: str
    columns: list
    sure: bool = True
    options: dict = field(default_factory=dict)


# (names in people's files and headings in the board houses' lists)
# no-tr: begin
# where people keep a maker's and a shop's number
MPN = ("MPN", "Mfr. Part #", "Mfg Part #", "Manufacturer Part Number", "Manufacturer_Part_Number", "Part Number", "PartNumber")
MAKER = ("Manufacturer", "Mfr", "Manufacturer_Name", "MANUFACTURER")
LCSC = ("LCSC", "LCSC Part #", "LCSC Part", "LCSC Part Number", "JLCPCB Part #", "JLC", "LCSC#")

# made columns: Quantity, Number, DNP, Package (the footprint without its library), MPN, Manufacturer, LCSC
PRESETS = {
    "standard": Preset(
        tr("All facts"),
        [("Reference", "Reference"), ("Quantity", "Qty"), ("Value", "Value"), ("Footprint", "Footprint"),
         ("Description", "Description"), ("Manufacturer", "Manufacturer"), ("MPN", "MPN"), ("Datasheet", "Datasheet"),
         ("DNP", "DNP")],
    ),
    "kicad": Preset(
        tr("As KiCad writes it"),
        [("Reference", "Refs"), ("Value", "Value"), ("Footprint", "Footprint"), ("Quantity", "Qty"), ("DNP", "DNP")],
        options={"quote_all": True},
    ),
    "jlcpcb": Preset(
        "JLCPCB",
        [("Value", "Comment"), ("Reference", "Designator"), ("Package", "Footprint"), ("LCSC", "JLCPCB Part #")],
        options={"unfitted": "leave out"},
    ),
    "pcbway": Preset(
        "PCBWay",
        [("Number", "Item #"), ("Reference", "Designator"), ("Quantity", "Qty"), ("Manufacturer", "Manufacturer"),
         ("MPN", "Mfg Part #"), ("Value", "Description / Value"), ("Package", "Package/Footprint")],
        sure=False, options={"unfitted": "leave out"},
    ),
    "seeed": Preset(
        "Seeed Fusion",
        [("Reference", "Part/Designator"), ("MPN", "Manufacturer Part Number/Seeed SKU"), ("Quantity", "Quantity"),
         ("Value", "Value"), ("Package", "Footprint")],
        sure=False, options={"unfitted": "leave out"},
    ),
}  # fmt: skip
# no-tr: end


def natural(text):
    """A key that puts R2 before R10."""
    return [(0, int(piece), "") if piece.isdigit() else (1, 0, piece) for piece in re.split(r"(\d+)", text) if piece]


def marked_unfitted(owner):
    """Has the person written "not fitted" in a field DNP of their own, as many did before KiCad had a switch for it?"""
    return field_value(owner, "DNP").strip().lower() not in ("", "0", "no", "n", "false", "fitted")


def _walk(schematic):
    """(path, sheet, the boxes above it) of every page, a sheet used twice twice."""
    out = []

    def go(name, path, boxes, above):
        sheet = schematic.sheets.get(name)
        if sheet is None or name in above:
            return
        out.append((path, sheet, boxes))
        for box in sheet.sheets:
            go(box.file, path + "/" + box.uid, boxes + [box], above + (name,))

    if schematic.root in schematic.sheets:
        go(schematic.root, "/" + schematic.top.uid, [], ())
    return out


def parts(design):
    """[Item], sorted by reference: from the schematic, or from the board when no part is in the schematic."""
    found = {}
    schematic = design.schematic
    for path, sheet, boxes in _walk(schematic):
        for one in sheet.symbols:
            symbol = schematic.symbols.get(one.drawn_as or one.symbol) or schematic.symbols.get(one.symbol)
            own = one.instances.get(path)
            reference = own[0] if own else field_value(one, "Reference")
            if (symbol is not None and symbol.power) or reference.startswith("#"):
                continue
            made = Item(
                reference, {}, one.fitted and not marked_unfitted(one) and all(box.fitted for box in boxes),
                one.in_bom and all(box.in_bom for box in boxes), one.on_board and all(box.on_board for box in boxes),
            )  # fmt: skip
            for each in one.fields:
                made.fields[each.name] = textvars.expand(each.value, design, one, more={"REFERENCE": reference}).strip()
            made.fields["Reference"] = reference
            key = reference if reference and not reference.endswith("?") else one.uid + path
            before = found.get(key)
            if before is None:
                found[key] = made
            else:  # another unit of the same part: what the first one does not say
                for name, value in made.fields.items():
                    if not before.fields.get(name):
                        before.fields[name] = value
                before.fitted = before.fitted and made.fitted
    if not found:
        for one in design.board.footprints:
            fields = {each.name: textvars.expand(each.value, design, one).strip() for each in one.fields}
            fields["Footprint"] = one.id
            fields.setdefault("Reference", "")
            found[one.uid] = Item(one.reference, fields, one.fitted and not marked_unfitted(one), one.in_bom)
    return sorted(found.values(), key=lambda one: natural(one.reference))


def _first(item, names):
    for name in names:
        value = item.get(name)
        if value:
            return value
    return ""


def value_of(row, what, options=None):
    """What stands in a column of a row."""
    options = options or Options()
    low = what.lower().strip("${}")
    if low == "reference":
        return ranges(row.references, options.between) if options.ranges else options.between.join(row.references)
    if low in ("quantity", "qty"):
        return str(row.quantity)
    if low in ("number", "item_number"):
        return str(row.number)
    if low == "dnp":
        return "" if row.fitted else "DNP"
    if low == "package":
        return row.get("Footprint").rpartition(":")[2]
    for name, names in (("mpn", MPN), ("manufacturer", MAKER), ("lcsc", LCSC)):
        if low == name:
            found = []
            for one in row.items:
                value = _first(one, names)
                if value and value not in found:
                    found.append(value)
            return "; ".join(found)
    return row.get(what)


def ranges(references, between=","):
    """R1,R2,R3,R5 -> R1-R3,R5"""
    out, runs = [], []
    for name in references:
        match = re.match(r"(.*?)(\d+)\Z", name)
        letters, number = (match.group(1), match.group(2)) if match else (name, None)
        if (
            runs and number is not None and runs[-1][0] == letters and runs[-1][2] is not None
            and int(number) == int(runs[-1][2]) + 1
        ):  # fmt: skip
            runs[-1][2] = number
            runs[-1][3] = name
        else:
            runs.append([letters, name, number, name])
    for _letters, first, _number, last in runs:
        if first == last:
            out.append(first)
        elif int(re.search(r"\d+\Z", last).group()) == int(re.search(r"\d+\Z", first).group()) + 1:
            out += [first, last]
        else:
            out.append("%s-%s" % (first, last))
    return between.join(out)


def _settled(options):
    """The options with the preset's own ones put in, and the columns."""
    options = options or Options()
    preset = PRESETS[options.preset]
    made = Options(**vars(options))
    standard = Options()
    for name, value in preset.options.items():
        if getattr(made, name) == getattr(standard, name):  # (what the person has chosen wins)
            setattr(made, name, value)
    made.columns = made.columns or preset.columns
    return made


def _by_number(items, options):
    """The parts of a line; several lines where the list tells what to order and they are not the same thing to order (1 uF for
    6 V and for 50 V): "C1; C2" in a cell is a guess for the factory."""
    columns = {what.lower().strip("${}") for what, _heading in options.columns}
    asked = [names for column, names in (("lcsc", LCSC), ("mpn", MPN)) if column in columns]
    numbers = [tuple(_first(one, names) for names in asked) for one in items]
    if all(len({one[at] for one in numbers} - {""}) < 2 for at in range(len(asked))):
        return [items]
    out = {}
    for one, number in zip(items, numbers):
        out.setdefault(number, []).append(one)
    return list(out.values())


def rows(design, options=None):
    options = _settled(options)
    groups, order = {}, []
    for number, one in enumerate(parts(design)):
        if (not one.in_bom and not options.excluded) or (not one.fitted and options.unfitted == "leave out"):
            continue
        key = (one.fitted,) + tuple(one.get(name) for name in options.group) if options.group else number
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(one)
    made = [Row(0, many) for key in order for many in (_by_number(groups[key], options) if options.group else [groups[key]])]
    if options.sort.lower() != "reference":
        made.sort(key=lambda row: natural(row.get(options.sort)))
    for number, row in enumerate(made, 1):
        row.number = number
    return made


_NUMBER = re.compile(r"[+-][\d.,]+\s?[\w%°]*\Z")


def safe_cell(value):
    """A text that a spreadsheet program would take for a formula gets a ' in front; "-5", "+3V3" and "-12 V" stay."""
    if value[:1] in ("=", "@", "\t", "\r") or (value[:1] in ("+", "-") and len(value) > 1 and not _NUMBER.match(value)):
        return "'" + value
    return value


def csv_text(table, options):
    """The rows of texts as a CSV file: quoted where it must be, lines ended as spreadsheets like it."""
    out = io.StringIO()
    writer = csv.writer(
        out, delimiter=options.separator, quoting=csv.QUOTE_ALL if options.quote_all else csv.QUOTE_MINIMAL,
        lineterminator="\r\n",
    )  # fmt: skip
    for index, line in enumerate(table):
        cells = [str(cell).replace("\r\n", " ").replace("\n", " ").replace("\r", " ") for cell in line]
        writer.writerow([safe_cell(cell) for cell in cells] if options.safe and index else cells)
    return ("\ufeff" if options.mark else "") + out.getvalue()


def plain_table(table):
    """The same rows for reading: columns under each other."""
    table = [[str(cell).replace("\n", " ") for cell in line] for line in table]
    wide = [max(len(line[i]) for line in table) for i in range(len(table[0]))]
    lines = ["  ".join(cell.ljust(size) for cell, size in zip(line, wide)).rstrip() for line in table]
    lines.insert(1, "  ".join("-" * size for size in wide))
    return "\n".join(lines) + "\n"


def table(design, options=None):
    """[[cell]], the headings first."""
    options = _settled(options)
    out = [[heading for _what, heading in options.columns]]
    for row in rows(design, options):
        out.append([value_of(row, what, options) for what, _heading in options.columns])
    return out


def text(design, options=None):
    options = _settled(options)
    made = table(design, options)
    return plain_table(made) if options.format == "text" else csv_text(made, options)
