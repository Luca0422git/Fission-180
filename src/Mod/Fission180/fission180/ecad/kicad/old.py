# SPDX-License-Identifier: LGPL-2.1-or-later
"""The schematics and symbol libraries of KiCad 5 and older: "EESchema Schematic File Version 1" to 4 (.sch), "EESchema-LIBRARY"
(.lib, a project's own "-cache.lib") and its descriptions, "EESchema-DOCLIB" (.dcm). Only read: written is today's notation.

    schematic = old.read({"a.sch": text, ...}, "a.sch", drawings, notes)     # Drawings: where the symbols are looked for
    symbols = old.read_symbols(text, "Device", old.read_descriptions(dcm))

Made after KiCad's published description of the format ("Legacy file formats", dev-docs.kicad.org) and after files people have
published. Lengths there are thousandths of an inch; a library's y goes up, a sheet's down, as in our model. The number a
thing has ("5DD28AF8") becomes the same uuid later versions make of it, so the board still finds its parts."""

import base64
import binascii
import collections
import math
import posixpath
import re

from .. import model
from ..place import symbol_matrix
from . import sch, sym
from .mod import long_uid
from .pieces import KiCadFileError
from ...i18n import tr, trn

MIL = 25_400
_WORDS = re.compile(r'"((?:[^"\\]|\\.)*)"|(\S+)')
_NUMBER = re.compile(r"-?\d+(\.\d+)?\Z")
_FIELD_NAMES = ("Reference", "Value", "Footprint", "Datasheet")
_SHEET_FIELD = re.compile(
    r'F\s*(\d+)\s+"(.*)"\s+([HV])\s+(-?\d+)\s+(-?\d+)\s+(\d+)\s+(\d+)(?:\s+([LRCBT])(?:\s+(\w+))?)?(?:\s+"(.*)")?\s*\Z'
)
_LIBRARY_FIELD = re.compile(
    r'F\s*(\d+)\s+"(.*)"\s+(-?\d+)\s+(-?\d+)\s+(\d+)\s+([HV])\s+([VI])(?:\s+([LRCBT])(?:\s+(\w+))?)?(?:\s+"(.*)")?\s*\Z'
)
_ACROSS = {"L": "left", "R": "right"}
_UP = {"T": "top", "B": "bottom"}
_LABELS = {"Label": "local", "GLabel": "global", "HLabel": "sheet"}
_SHAPES = {"Input": "input", "Output": "output", "BiDi": "bidirectional", "3State": "tri_state", "UnSpc": "passive", "~": "passive"}
_PIN_SHAPES = {"I": "input", "O": "output", "B": "bidirectional", "T": "tri_state", "U": "passive"}
_LINES = {"solid": "solid", "dashed": "dash", "dotted": "dot", "dash_dot": "dash_dot", "dash_dot_dot": "dash_dot_dot"}


# ------------------------------------------------------------------------------------------------------- the lines
class Lines:
    """A file's lines, one after the other; what nobody understands is counted for the person."""

    def __init__(self, text, name, start):
        self.name = name
        self.rows = text.lstrip("\ufeff").splitlines()
        self.at = 0
        self.strange = collections.Counter()
        if not self.rows or not self.rows[0].startswith(start):
            raise KiCadFileError(tr("{file} does not start with {start}: it is no such file", file=name, start=start))

    def next(self):
        """The next line, None at the end."""
        self.at += 1
        return self.rows[self.at] if self.at < len(self.rows) else None

    def must(self):
        row = self.next()
        if row is None:
            raise ValueError(tr("the file ends in the middle of something"))
        return row

    def until(self, end):
        """The lines up to the one that is `end`."""
        out = []
        while True:
            row = self.must()
            if row.strip().lower() == end.lower():
                return out
            out.append(row)

    def odd(self, row):
        self.strange[(row.split() or [""])[0][:40]] += 1

    def problem(self, problem):
        return KiCadFileError(tr("{file}, near line {line}: {problem}", file=self.name, line="%d" % (self.at + 1), problem=str(problem)))

    def tell(self, notes):
        if self.strange:
            some = ", ".join('"%s" (%d)' % one for one in self.strange.most_common(8))
            notes.append(tr("Not understood in {file} and left out: lines that start with {beginnings}. The file itself is not changed.", file=self.name, beginnings=some))


def words(row):
    return [_plain(a) if a or not b else b for a, b in _WORDS.findall(row)]


def _plain(text):
    return re.sub(r'\\(["\\])', r"\1", text)


def mil(word):
    return round(float(word) * MIL)


def bars(text):
    """A bar over a name, "~RESET~/OE", in today's notation: "~{RESET}/OE". Two "~~" are the sign itself."""
    if "~" not in text or "~{" in text:
        return text
    out, on = "", False
    for part in re.split(r"(~~|~)", text):
        if part == "~":
            out += "}" if on else "~{"
            on = not on
        else:
            out += "~" if part == "~~" else part
    return (out + "}" if on else out).replace("~{}", "")


def board_bars(board, rules):
    """The names of the nets on a board of KiCad 5, with bars as the schematic has them now."""
    new = {name: bars(name) for name in board.nets if bars(name) != name}
    if not new:
        return
    board.nets = [new.get(name, name) for name in board.nets]
    pads = [pad for one in board.footprints for pad in one.pads]
    for one in pads + board.tracks + board.vias + board.zones + board.graphics:
        one.net = new.get(one.net, one.net)
    rules.assignments = {new.get(name, name): classes for name, classes in rules.assignments.items()}


def _style(size, across="", more="", thickness=0):
    """`more`: "CNN": the place across the line, italic, bold."""
    style = model.TextStyle(height=mil(size) or 1_270_000, justify=_ACROSS.get(across, ""), vertical=_UP.get(more[:1], ""))
    style.italic, style.bold = more[1:2] == "I", more[2:3] == "B"
    if float(thickness):
        style.thickness, style.bold = mil(thickness), True
    return style


# ----------------------------------------------------------------------------------------------------- the sheets
def read(texts, root, drawings=None, project="", notes=None):
    """The Schematic in these .sch files. `texts`: {file name: text} (anything with .get). The sheets get today's names
    ("a.kicad_sch"). `drawings`: a Drawings; without one the symbols have no pins."""
    notes = [] if notes is None else notes
    root = sch.clean(root)
    text = texts.get(root)
    if text is None:
        raise KiCadFileError(tr("the schematic {file} is not there", file=root))
    schematic = model.Schematic(root=new_name(root), project=project)
    places, wanted = {}, []  # places: {id(symbol): {path in the file: [reference, unit]}}
    waiting = [(root, text)]
    while waiting:
        file, text = waiting.pop()
        sheet = schematic.sheets[new_name(file)] = _read_sheet(text, file, places, wanted, notes)
        for box in sheet.sheets:
            there, box.file = box.file, new_name(box.file)
            if there and box.file not in schematic.sheets and there not in [one[0] for one in waiting]:
                text = texts.get(there)
                if text is None:
                    notes.append(tr('The file {file} of the sheet "{sheet}" is missing: the sheet is empty.', file=there, sheet=box.name))
                else:
                    waiting.append((there, text))
    _own_numbers(schematic, notes)
    _references(schematic, places)
    if drawings is not None:
        _draw(schematic, drawings, wanted, project or posixpath.splitext(posixpath.basename(root))[0], notes)
    return schematic


def new_name(file):
    return re.sub(r"\.sch\Z", "", file, flags=re.I) + ".kicad_sch" if file else ""


def _read_sheet(text, file, places, wanted, notes):
    lines = Lines(text, file, "EESchema Schematic File")  # no-tr
    sheet = model.Sheet()
    try:
        while True:
            row = lines.next()
            if row is None or row.startswith("$EndSCHEMATC"):
                break
            head = row.split(None, 1)[0] if row.strip() else ""
            if head == "$Comp":
                _comp(lines, sheet, places)
            elif head == "$Sheet":
                _box(lines, sheet, file)
            elif head == "$Descr":
                _page(lines, row, sheet)
            elif head == "$Bitmap":
                _bitmap(lines, sheet)
            elif head == "Text":
                _text(lines, row, sheet)
            elif head in ("Wire", "Entry"):
                _wire(lines, row, sheet)
            elif head == "Connection":
                sheet.junctions.append(model.Junction(**_spot(row)))
            elif head == "NoConn":
                sheet.no_connects.append(model.NoConnect(**_spot(row)))
            elif head.startswith("LIBS:"):
                wanted += [one.strip() for one in row[5:].split(",") if one.strip()]
            elif head and head != "EELAYER":
                lines.odd(row)
    except KiCadFileError:
        raise
    except (ValueError, IndexError, KeyError, OverflowError, StopIteration) as problem:
        raise lines.problem(problem) from problem
    lines.tell(notes)
    return sheet


def _spot(row):
    x, y = row.split()[-2:]
    return {"x": mil(x), "y": mil(y)}


def _page(lines, row, sheet):
    paper = words(row)
    size = [one for one in paper[2:4] if _NUMBER.match(one)]
    if paper[1] == "User" and len(size) == 2:
        sheet.paper = "User %g %g" % tuple(round(float(one) * 0.0254, 3) for one in size)  # no-tr: the file's own word
    else:
        sheet.paper = paper[1] + (" portrait" if "portrait" in paper else "")
    title, others = sheet.title, {"Title": "title", "Date": "date", "Rev": "revision", "Comp": "company"}
    for row in lines.until("$EndDescr"):
        said = words(row)
        if not said or said[0] in ("encoding", "Sheet"):
            continue
        if said[0] in others:
            setattr(title, others[said[0]], said[1] if len(said) > 1 else "")
        elif re.match(r"Comment\d+\Z", said[0]):
            if len(said) > 1 and said[1]:
                title.comments[said[0][7:]] = said[1]
        elif row.strip() != '""':
            lines.odd(row)


def _wire(lines, row, sheet):
    kind = row.split()
    x1, y1, x2, y2 = [mil(one) for one in lines.must().split()[:4]]
    if kind[0] == "Entry":
        sheet.entries.append(model.BusEntry(x=x1, y=y1, dx=x2 - x1, dy=y2 - y1))
    elif kind[1] == "Notes":
        line = model.Graphic(kind="polyline", points=[(x1, y1), (x2, y2)], line="dash", uid=model.new_uid())
        more = " ".join(kind[3:])
        style, width = re.search(r"style (\w+)", more), re.search(r"width (\d+)", more)
        color = re.search(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", more)
        line.line = _LINES.get(style.group(1), "dash") if style else "dash"
        line.width = mil(width.group(1)) if width else 0
        line.color = "#%02x%02x%02xff" % tuple(min(255, int(one)) for one in color.groups()) if color else ""
        sheet.graphics.append(line)
    elif kind[1] in ("Wire", "Bus") and kind[2] in ("Line", "Bus"):
        if kind[2] == "Bus":  # ("Wire Wire Bus", the first files' word for an entry)
            sheet.entries.append(model.BusEntry(x=x1, y=y1, dx=x2 - x1, dy=y2 - y1))
        elif (x1, y1) != (x2, y2):
            sheet.wires.append(model.Wire(points=[(x1, y1), (x2, y2)], bus=kind[1] == "Bus"))
    else:
        lines.odd(row)


def _text(lines, row, sheet):
    """Text Notes|Label|GLabel|HLabel x y direction size shape|~ [thickness]; the text is the next line."""
    said = row.split()
    kind, x, y, way, size = said[1], mil(said[2]), mil(said[3]), int(said[4]), said[5]
    text = lines.must()
    more = said[6:]
    shape = more[0] if more else "~"
    if kind in ("GLabel", "HLabel"):
        more = more[1:]
    thickness = more[-1] if len(more) > 1 and _NUMBER.match(more[-1]) else 0
    style = _style(size, "", "CIN" if "Italic" in more else "CNN", thickness)
    angle = {0: 0, 1: 90, 2: 180, 3: 270}[way]
    if kind in ("GLabel", "HLabel"):  # (these point the other way: 0 is a wire on the right, the name on the left)
        angle = {0: 180, 180: 0}.get(angle, angle)
    style.justify = "right" if angle in (180, 270) else "left"
    if kind == "Notes":
        style.vertical = "bottom"
        text = bars(text).replace("\\n", "\n")
        sheet.graphics.append(model.Graphic(kind="text", points=[(x, y)], text=text, angle=angle, style=style, uid=model.new_uid()))
    elif kind in _LABELS:
        style.vertical = "bottom" if kind == "Label" else ""
        one = model.Label(kind=_LABELS[kind], text=bars(text.strip()), x=x, y=y, angle=angle, style=style)
        one.shape = _SHAPES.get(shape, "passive") if kind != "Label" else "passive"
        sheet.labels.append(one)
    else:
        lines.odd(row)


def _box(lines, sheet, owner):
    box = model.SheetBox()
    for row in lines.until("$EndSheet"):
        said = words(row)
        if not said:
            continue
        number = re.match(r"F\s*(\d+)\Z", said[0])
        if said[0] == "S":
            box.x, box.y, box.width, box.height = [mil(one) for one in said[1:5]]
        elif said[0] == "U":
            box.uid = long_uid(said[1]) if said[1].strip("0") else box.uid
        elif number and int(number.group(1)) == 0:
            box.name = said[1]
        elif number and int(number.group(1)) == 1:
            box.file = sch.file_key(owner, said[1])
        elif number:
            x, y = mil(said[4]), mil(said[5])
            pin = model.SheetPin(text=bars(said[1]), shape=_PIN_SHAPES.get(said[2], "passive"), x=x, y=y, style=_style(said[6]))
            pin.angle = {"R": 0, "L": 180, "T": 90, "B": 270}[said[3]]
            pin.style.justify = "left" if said[3] in "LB" else "right"
            box.pins.append(pin)
        else:
            lines.odd(row)
    sheet.sheets.append(box)


def _bitmap(lines, sheet):
    one = model.Graphic(kind="image", points=[(0, 0)], uid=model.new_uid())
    data = []
    for row in lines.until("$EndBitmap"):
        said = row.split()
        if not said or said[0] in ("Data", "EndData"):
            continue
        if said[0] == "Pos":
            one.points = [(mil(said[1]), mil(said[2]))]
        elif said[0] == "Scale":
            one.scale = float(said[1].replace(",", ".")) or 1.0
        else:
            data += said
    try:
        one.text = base64.b64encode(binascii.unhexlify("".join(data))).decode("ascii")
    except binascii.Error as problem:
        raise ValueError(tr("a picture's data are damaged")) from problem
    if one.text:
        sheet.graphics.append(one)


def _comp(lines, sheet, places):
    """One placed symbol."""
    one = model.SheetSymbol()
    reference, where, matrix = "", {}, None
    for row in lines.until("$EndComp"):
        said = words(row)
        if not said:
            continue
        if said[0] == "L":
            one.symbol, reference = " ".join(said[1:-1]), said[-1]
        elif said[0] == "U":
            one.unit, one.body = int(said[1]), int(said[2])
            if len(said) > 3 and said[3].strip("0"):
                one.uid = long_uid(said[3])
        elif said[0] == "P":
            one.x, one.y = mil(said[1]), mil(said[2])
        elif said[0] == "AR":
            ar = dict(re.findall(r'(\w+)="([^"]*)"', row))
            where["/".join(long_uid(part) for part in ar["Path"].split("/"))] = [ar.get("Ref", ""), int(ar.get("Part") or 1)]
        elif re.match(r"F\d*\Z", said[0]):
            field = _placed_field(row)
            if field is None:
                lines.odd(row)
            else:
                one.fields.append(field)
        elif _NUMBER.match(said[0]):
            matrix = [int(float(part)) for part in said[:4]] if len(said) == 4 else matrix  # (the other row repeats the place)
        else:
            lines.odd(row)
    one.unit, one.body = max(1, one.unit), max(1, one.body)
    _turn(one, matrix or [1, 0, 0, -1])
    if model.find_field(one, "Reference") is None:
        one.fields.insert(0, model.Field(name="Reference", value=reference, x=one.x, y=one.y))
    if model.find_field(one, "Value") is None:
        one.fields.insert(1, model.Field(name="Value", value=one.symbol.split(":")[-1], x=one.x, y=one.y))
    reference = model.field_value(one, "Reference") or reference
    if reference.startswith("~"):
        reference = reference[1:]
    model.find_field(one, "Reference").value = reference
    places[id(one)] = where
    sheet.symbols.append(one)


def _placed_field(row):
    found = _SHEET_FIELD.match(row.strip())
    if not found:
        return None
    number, text, way, x, y, size, flags, across, more, name = found.groups()
    field = model.Field(value=_plain(text), x=mil(x), y=mil(y), angle=90 if way == "V" else 0, hidden=flags[-1] != "0")
    return _named_field(field, int(number), name, size, across, more)


def _named_field(field, number, name, size, across, more):
    field.name = _FIELD_NAMES[number] if number < 4 else _plain(name or "") or "Field%d" % number
    if field.value == "~":
        field.value = ""
    field.style = _style(size, across or "C", more or "CNN")
    return field


def _turn(one, matrix):
    for mirror in ("", "y", "x"):
        for angle in (0, 90, 180, 270):
            one.angle, one.mirror = angle, mirror
            if tuple(symbol_matrix(one)[:4]) == (matrix[0], matrix[2], matrix[1], matrix[3]):
                return
    raise ValueError(tr("a symbol is turned in a way that does not exist: {matrix}", matrix=matrix))


# ----------------------------------------------------------------------------------------- numbers and references
def _own_numbers(schematic, notes):
    """Things of one sheet that share a number (copied with a text editor) get numbers of their own."""
    twice = 0
    for sheet in schematic.sheets.values():
        seen = set()
        for one in sheet.symbols + sheet.sheets:
            if one.uid in seen:
                one.uid = model.new_uid()
                twice += 1
            seen.add(one.uid)
    if twice:
        notes.append(trn("{n} part shared its number with another one and has a new one now: the board finds it by its name.",
                         "{n} parts shared their number with another one and have a new one now: the board finds them by their name.", twice))


def _references(schematic, places):
    for path, file, _names in sch.paths(schematic):
        inside = path[len("/" + schematic.top.uid) :]
        for one in schematic.sheets[file].symbols:
            said = places[id(one)].get("%s/%s" % (inside, one.uid))
            one.instances[path] = said or [model.field_value(one, "Reference"), one.unit]
    schematic.page = "1"
    page = 1
    for path, file, _names in sch.paths(schematic):  # (a file has one number for all its places: they are counted anew)
        for box in schematic.sheets[file].sheets:
            page += 1
            box.pages[path] = str(page)


# ----------------------------------------------------------------------------------------------- where symbols are
class Drawings:
    """The symbols a project of KiCad 5 can use: first its own collection ("<name>-cache.lib", made when it was saved), then
    the libraries that lie in its folder. `read(name)` gives a file's text or None; `libraries`: {name in the project: file}."""

    def __init__(self, read, name, libraries=None):
        self.read = read
        self.cache = self._open("%s-cache.lib" % name)
        self.libraries = libraries or {}
        self.opened = {}

    def _open(self, file):
        text = self.read(file)
        if text is None:
            return []
        return read_symbols(text, "", read_descriptions(self.read(re.sub(r"\.lib\Z", "", file) + ".dcm") or ""), file)

    def find(self, library, name, wanted):
        """The Symbol, None when it is nowhere. `wanted`: names of libraries for symbols that do not say theirs."""
        name = name.lstrip("~") or name
        found = _of(self.cache, "%s_%s" % (library, name) if library else name) or library and _of(self.cache, name)
        if found:
            return found
        for one in [library] if library else wanted:
            file = self.libraries.get(one, "" if library else one + ".lib")
            if file and file not in self.opened:
                self.opened[file] = self._open(file)
            found = _of(self.opened.get(file, ()), name)
            if found:
                return found
        return None


def _of(symbols, name):
    plain = {name, name.replace("/", "_"), name.replace(":", "_"), escaped(name)}
    found = next((one for one in symbols if one.name in plain), None)
    return found and sym.resolved(symbols, found).copy()


def escaped(name):
    """A symbol's name as today's KiCad writes it."""
    return name.replace("/", "{slash}")


def _draw(schematic, drawings, wanted, project, notes):
    """Finds the symbols' drawings. One that does not say its library (KiCad 4) is filed under the project's name."""
    found, missing, renamed = {}, collections.Counter(), set()
    for sheet in schematic.sheets.values():
        for one in sheet.symbols:
            asked = one.symbol
            library, name = asked.split(":", 1) if ":" in asked else ("", asked)
            if asked not in found:
                drawn = found[asked] = drawings.find(library, name, wanted)
                if drawn is not None:
                    drawn.library, drawn.name = library or project, escaped(name.lstrip("~") or name)
                    model.set_field(drawn, "Value", drawn.name)
                    schematic.symbols[drawn.id] = drawn
            drawn = found[asked]
            one.symbol = drawn.id if drawn is not None else "%s:%s" % (library or project, escaped(name))
            if drawn is None:
                missing[asked] += 1
            else:
                sch._name_by_pin(one, drawn, renamed)
    for value, name in sorted(renamed):
        notes.append(tr('Power symbols "{old}" are named {name} now, after the net they are on (since KiCad 8 the name decides).', old=value, name=name))
    if missing:
        symbols = ", ".join("%s (%d)" % one for one in missing.most_common(8))
        if len(missing) > 8:
            symbols = tr("{names} and more", names=symbols)
        notes.append(
            tr("These symbols are in no library of the project, so their parts have no drawing and no pins here: {symbols}.", symbols=symbols)
        )


# -------------------------------------------------------------------------------------------------- the libraries
_KINDS = {"I": "input", "O": "output", "B": "bidirectional", "T": "tri_state", "P": "passive", "U": "unspecified",
          "W": "power_in", "w": "power_out", "C": "open_collector", "E": "open_emitter", "N": "no_connect"}  # fmt: skip
_FORMS = {"": "line", "I": "inverted", "C": "clock", "CI": "inverted_clock", "IC": "inverted_clock", "L": "input_low",
          "CL": "clock_low", "V": "output_low", "F": "edge_clock_high", "X": "non_logic"}  # fmt: skip
_WAYS = {"R": 0, "U": 90, "L": 180, "D": 270}
_FILLS = {"F": "solid", "f": "background", "N": ""}


def read_symbols(text, library="", descriptions=None, file="", notes=None):
    """[Symbol] of a .lib file; a second name of a symbol (ALIAS) is one that `extends` it. `descriptions`: read_descriptions()
    of the .dcm beside it."""
    lines = Lines(text, file or tr("the library"), "EESchema-LIBRARY")
    out, descriptions = [], descriptions or {}
    try:
        while True:
            row = lines.next()
            if row is None:
                break
            if row.startswith("DEF "):
                out += _read_def(lines, row, library, descriptions)
            elif row.strip() and not row.startswith(("#", "$")):
                lines.odd(row)
    except KiCadFileError:
        raise
    except (ValueError, IndexError, KeyError, OverflowError) as problem:
        raise lines.problem(problem) from problem
    lines.tell([] if notes is None else notes)
    return out


def _read_def(lines, row, library, descriptions):
    said = words(row)
    name = said[1]
    one = model.Symbol(name=escaped(name.lstrip("~") or name), library=library, units=max(1, int(said[7])))
    if one.units > sym.MOST:
        raise ValueError(tr('the symbol "{name}" says it has {units} units', name=name, units="%d" % (one.units,)))
    one.pin_name_offset = mil(said[4])
    one.pin_numbers_hidden, one.pin_names_hidden = said[5] == "N", said[6] == "N"
    one.units_locked = said[8] == "L"
    one.power = "global" if len(said) > 9 and said[9] == "P" else ""
    aliases, filters, drawing = [], [], False
    while True:
        row = lines.must()
        said = row.split()
        head = said[0] if said else ""
        if head == "ENDDEF":
            break
        if head == "DRAW":
            drawing = True
        elif head == "ENDDRAW":
            drawing = False
        elif head == "ALIAS":
            aliases += said[1:]
        elif head == "$FPLIST":
            filters += [part.strip() for part in lines.until("$ENDFPLIST")]
        elif drawing and head in _DRAWINGS:
            _DRAWINGS[head](one, row)
        elif re.match(r"F\d*\Z", head) and not drawing:
            field = _library_field(row)
            if field is None:
                lines.odd(row)
            else:
                one.fields.append(field)
        elif head and not head.startswith("#"):
            lines.odd(row)
    one.bodies = max([1] + [thing.body for thing in one.pins + one.graphics])
    for thing in (one.pins, one.graphics):
        thing.sort(key=lambda item: (item.unit, item.body))
    if filters:
        one.fields.append(model.Field(name="ki_fp_filters", value=" ".join(filters), hidden=True))
    model.set_field(one, "Value", one.name)
    made = [one]
    for alias in aliases:
        two = model.Symbol(name=escaped(alias), library=library, extends=one.name, units=one.units, power=one.power)
        two.fields = [field.copy() for field in one.fields if field.name in _FIELD_NAMES + ("ki_fp_filters",)]
        model.set_field(two, "Value", two.name)
        made.append(two)
    for two, old in zip(made, [name.lstrip("~")] + aliases, strict=True):
        _describe(two, descriptions.get(old))
    return made


def _describe(one, said):
    for name, text in (said or {}).items():
        if text and not model.field_value(one, name):
            model.set_field(one, name, text)
            model.find_field(one, name).hidden = True


def read_descriptions(text):
    """{symbol: {"Description", "ki_keywords", "Datasheet"}} of a .dcm file."""
    found, now = {}, {}
    names = {"D": "Description", "K": "ki_keywords", "F": "Datasheet"}
    for row in text.splitlines():
        head, _space, rest = row.partition(" ")
        if head == "$CMP":
            now = found.setdefault(rest.strip().lstrip("~"), {})
        elif head in names and rest.strip() not in ("", "~"):
            now[names[head]] = rest.strip()
    return found


def _library_field(row):
    found = _LIBRARY_FIELD.match(row.strip())
    if not found:
        return None
    number, text, x, y, size, way, seen, across, more, name = found.groups()
    field = model.Field(value=_plain(text), x=mil(x), y=mil(y), angle=90 if way == "V" else 0, hidden=seen == "I")
    return _named_field(field, int(number), name, size, across, more)


def _pin(one, row):
    said = words(row)
    form = said[12] if len(said) > 12 else ""
    pin = model.Pin(name="" if said[1] == "~" else bars(said[1]), number="" if said[2] == "~" else said[2])
    pin.x, pin.y, pin.length, pin.angle = mil(said[3]), mil(said[4]), mil(said[5]), _WAYS[said[6]]
    pin.number_size, pin.name_size = mil(said[7]), mil(said[8])
    pin.unit, pin.body, pin.kind = int(said[9]), int(said[10]), _KINDS[said[11]]
    pin.hidden = form.startswith("N")
    pin.shape = _FORMS.get(form[1:] if pin.hidden else form, "line")
    one.pins.append(pin)


def _graphic(kind, points, unit, body, width, fill="N"):
    return model.Graphic(kind=kind, points=points, unit=int(unit), body=int(body), width=max(0, mil(width)), fill=_FILLS.get(fill, ""))


def _polygon(one, row):
    said = row.split()
    count = int(said[1])
    numbers = [mil(part) for part in said[5 : 5 + 2 * count]]
    points = list(zip(numbers[::2], numbers[1::2], strict=True))
    if len(points) != count:
        raise ValueError(tr("a line has fewer points than it says"))
    one.graphics.append(_graphic("polyline", points, said[2], said[3], said[4], (said[5 + 2 * count :] or ["N"])[0]))


def _curve(one, row):
    before = len(one.graphics)
    _polygon(one, row)
    if len(one.graphics[before].points) == 4:
        one.graphics[before].kind = "curve"


def _rectangle(one, row):
    said = row.split()
    corners = [(mil(said[1]), mil(said[2])), (mil(said[3]), mil(said[4]))]
    one.graphics.append(_graphic("rect", corners, said[5], said[6], said[7], (said[8:] or ["N"])[0]))


def _circle(one, row):
    said = row.split()
    x, y, radius = mil(said[1]), mil(said[2]), mil(said[3])
    one.graphics.append(_graphic("circle", [(x, y), (x + radius, y)], said[4], said[5], said[6], (said[7:] or ["N"])[0]))


def _arc(one, row):
    """The two ends stand in the file; the arc between them is the shorter one."""
    said = row.split()
    x, y, radius, first, last = [float(part) for part in said[1:6]]
    sweep = ((last - first) / 10 + 180) % 360 - 180
    middle = math.radians(first / 10 + sweep / 2)
    points = [(mil(x + radius * math.cos(angle)), mil(y + radius * math.sin(angle))) for angle in (math.radians(first / 10), middle, math.radians(last / 10))]
    if len(said) > 13:
        points[0], points[2] = (mil(said[10]), mil(said[11])), (mil(said[12]), mil(said[13]))
    one.graphics.append(_graphic("arc", points, said[6], said[7], said[8], (said[9:] or ["N"])[0]))


def _word(one, row):
    """T direction x y size hidden unit body text [Italic|Normal bold across up]"""
    said = words(row)
    more = said[9:]
    style = _style(said[4], (more[2:3] or ["C"])[0], (more[3:4] or ["C"])[0])
    style.italic, style.bold = more[:1] == ["Italic"], more[1:2] == ["1"]
    text = said[8] if '"' in row else said[8].replace("~", " ")
    made = model.Graphic(kind="text", points=[(mil(said[2]), mil(said[3]))], text=text, style=style)
    made.angle, made.hidden, made.unit, made.body = int(said[1]) / 10, said[5] != "0", int(said[6]), int(said[7])
    one.graphics.append(made)


_DRAWINGS = {"X": _pin, "P": _polygon, "B": _curve, "S": _rectangle, "C": _circle, "A": _arc, "T": _word}
