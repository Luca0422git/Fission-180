# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's schematics (.kicad_sch of KiCad 6 to 10), a whole hierarchy at once.

    schematic = sch.read({"a.kicad_sch": text, "sub/b.kicad_sch": text}, "a.kicad_sch")
    texts = sch.write(schematic)       # {file name: text}

File names are written with "/", from the folder of the root's file. What a sheet of KiCad has and the model has no place
for stays in an `extra`. Written is KiCad 9's notation; a file that came from a newer KiCad keeps its version."""

import heapq
import posixpath
import re
import uuid

from .. import model
from ..netlist import on_line
from ..units import mm_text
from . import pieces, sexpr, sym
from .pieces import KiCadFileError, at, keep, kept, kept_one, on, q
from .sexpr import nm, word
from ...i18n import tfmt, tr, trn

MOST_SHEETS = 5000  # places in the hierarchy
_LABELS = {"label": "local", "global_label": "global", "hierarchical_label": "sheet", "netclass_flag": "class",
           "directive_label": "class"}  # fmt: skip
_LABEL_TAGS = {"local": "label", "global": "global_label", "sheet": "hierarchical_label", "class": "netclass_flag"}
_SHEET_FIELDS = {"Sheet name": "Sheetname", "Sheet file": "Sheetfile"}  # KiCad 6's names of them


# ------------------------------------------------------------------------------------------------------- reading
def read(texts, root, project="", notes=None):
    """The Schematic in these files. `texts`: {file name: text} (anything with .get); `notes`: a list that gets
    sentences for the person (a sheet's file that is missing). Raises KiCadFileError."""
    notes = [] if notes is None else notes
    root = clean(root)
    text = texts.get(root)
    if text is None:
        raise KiCadFileError(tr("the schematic {file} is not there", file=root))
    schematic = model.Schematic(root=root, project=project)
    old = {}  # what KiCad 6 filed in the root: references and pages
    renamed = set()
    waiting = [(root, text)]
    while waiting:
        name, text = waiting.pop()
        sheet = schematic.sheets[name] = _read_file(text, name, schematic, old if name == root else None, renamed)
        for box in sheet.sheets:
            if box.file and box.file not in schematic.sheets and box.file not in [one[0] for one in waiting]:
                text = texts.get(box.file)
                if text is None:
                    notes.append(tr('The file {file} of the sheet "{sheet}" is missing: the sheet is empty.', file=box.file, sheet=box.name))
                else:
                    waiting.append((box.file, text))
    for value, name in sorted(renamed):
        notes.append(tr('Power symbols "{old}" are named {name} now, after the net they are on (since KiCad 8 the name decides).', old=value, name=name))
    where = paths(schematic)
    _own_instances(schematic, where)
    _from_kicad_6(schematic, old, where)
    return schematic


def clean(name):
    """A file name as a key: "/" only, no "./"."""
    return posixpath.normpath(str(name).replace("\\", "/")) if name else ""


_HERE = re.compile(r"\$[{(]KIPRJMOD[})][/\\]+")  # the project's folder


def file_key(owner, name):
    """The key of the sheet file `name` as it stands in the file `owner` (KiCad: from that file's folder)."""
    here = _HERE.match(str(name or ""))
    if here:
        return clean(name[here.end() :])
    return clean(posixpath.join(posixpath.dirname(owner), str(name).replace("\\", "/"))) if name else ""


def paths(schematic):
    """[(path, file name, sheet name)] of every sheet of the hierarchy, the root first, in the order of the boxes; a sheet
    used twice is in it twice. The path is that of SheetSymbol.instances. Raises KiCadFileError for a sheet inside itself."""
    found = []

    def go(path, file, names, above):
        if file in above:
            raise KiCadFileError(tr("the sheet {file} is inside itself ({sheets})", file=file, sheets=" > ".join(above + (file,))))
        found.append((path, file, "/".join(names) + "/"))
        if len(found) > MOST_SHEETS:
            raise KiCadFileError(tr("the sheets are used inside each other more than {count} times", count="%d" % MOST_SHEETS))
        sheet = schematic.sheets.get(file)
        for box in sheet.sheets if sheet else ():
            if box.file in schematic.sheets:
                go("%s/%s" % (path, box.uid), box.file, names + (box.name,), above + (file,))

    go("/" + schematic.top.uid, schematic.root, ("",), ())
    return found


def _read_file(text, name, schematic, old, renamed):
    try:
        return _read_tree(sexpr.parse(text), name, schematic, old, renamed)
    except sexpr.SexprError as problem:
        raise KiCadFileError(tfmt("{file}: {problem}", file=name, problem=str(problem))) from problem


def _read_tree(tree, name, schematic, old, renamed):
    if sexpr.name(tree) != "kicad_sch":
        raise KiCadFileError(tr("this is no schematic of KiCad 6 or newer: it starts with ({word}", word=sexpr.name(tree)))
    sheet = model.Sheet(uid="")
    keys = {}  # a symbol's name in this file -> its key in schematic.symbols
    unused = set()
    for node in sexpr.children(tree, "lib_symbols"):
        for one in sexpr.children(node):
            with pieces.reading(one):
                if one[0] != "symbol":
                    keep(sheet.extra, ["lib_symbols", one])
                    continue
                keys[word(one)] = (sym.read_symbol(one), one)
                unused.add(word(one))
    for node in tree[1:]:
        with pieces.reading(node):
            _read_item(node, sheet, name, old)
    if sheet.version < sym.EMPTY:
        for drawn, _node in keys.values():
            sym.no_tilde(drawn)
    for one in sheet.symbols:
        used = one.drawn_as or one.symbol
        if used in keys:
            unused.discard(used)
            if isinstance(keys[used], tuple):
                keys[used] = _file_symbol(schematic, used, keys[used][0])
            one.drawn_as = "" if keys[used] == one.symbol else keys[used]
            if sheet.version < _BY_VALUE:
                _name_by_pin(one, schematic.symbols[keys[used]], renamed)
    for used in sorted(unused):  # (KiCad throws these away when it saves; we do not)
        keep(sheet.extra, ["lib_symbols", keys[used][1]])
    sheet.graphics, sheet.labels = _in_order(sheet.graphics), _in_order(sheet.labels)
    sheet.uid = sheet.uid or model.new_uid()
    return sheet


_BY_VALUE = 20230221  # from this version on a power symbol joins the net its value names, before it was its hidden pin's


def _name_by_pin(one, drawn, renamed):
    """A power symbol of an older file gets its pin's name as its value, so that it stays on its net. (kicad-cli's own
    upgrade leaves the value, and the parts there lose their connection.)"""
    if not drawn.power:
        return
    pin = next((pin for pin in drawn.pins if pin.hidden and pin.kind == "power_in" and pin.name and pin.unit in (0, one.unit)), None)
    value = model.find_field(one, "Value")
    if pin is not None and value is not None and value.value != pin.name:
        renamed.add((value.value, pin.name))
        value.value = pin.name


def _file_symbol(schematic, name, symbol):
    """Files the symbol under its name, or a name of its own when another sheet has a different one of that name."""
    key, count = name, 1
    while key in schematic.symbols and schematic.symbols[key] != symbol:
        count += 1
        key = "%s@%d" % (name, count)
    schematic.symbols.setdefault(key, symbol)
    return key


def _read_item(node, sheet, file, old):
    tag = sexpr.name(node)
    reader = _READERS.get(tag)
    if reader:
        reader(node, sheet, file)
    elif tag in _LABELS:
        sheet.labels.append(_read_label(node))
    elif tag in pieces.SHAPES:
        sheet.graphics.append(pieces.read_graphic(node))
    elif old is not None and tag in ("symbol_instances", "sheet_instances"):
        old[tag] = node
    elif tag in ("generator", "generator_version", "lib_symbols"):
        pass
    elif tag == "embedded_fonts" and not on(node):
        pass
    elif tag:
        keep(sheet.extra, node)
    elif node != "kicad_sch":
        raise ValueError(tr("a word outside of all brackets"))


def _simple(node, one, known=()):
    """What the small things share: (at x y), (uuid ...), (stroke ...); the rest to `known` {name: function} or extra."""
    known = dict(known)
    for part in node[1:]:
        tag = sexpr.name(part)
        if tag in known:
            known[tag](part)
        elif tag == "at":
            one.x, one.y = sexpr.point(part)
        elif tag == "uuid":
            one.uid = word(part)
        elif tag == "stroke":
            pieces.read_stroke(part, one)
        else:
            keep(one.extra, part)
    one.uid = one.uid or model.new_uid()
    return one


def _wire(node, sheet, file):
    points = [sexpr.point(p) for p in sexpr.children(sexpr.child(node, "pts"), "xy")]
    first = _simple(node, model.Wire(uid="", bus=node[0] == "bus"), {"pts": lambda part: None})
    if len(points) < 2:
        raise ValueError(tr("a wire has two ends"))
    for start, end in zip(points, points[1:], strict=False):
        one = first if start is points[0] else first.copy(fresh=True)
        one.points = [start, end]
        sheet.wires.append(one)


def _entry(node, sheet, file):
    one = model.BusEntry(uid="")

    def size(part):
        one.dx, one.dy = sexpr.point(part)

    sheet.entries.append(_simple(node, one, {"size": size}))


def _junction(node, sheet, file):
    one = model.Junction(uid="")

    def diameter(part):
        one.diameter = nm(part[1])

    def color(part):
        one.color = pieces.read_color(part)

    sheet.junctions.append(_simple(node, one, {"diameter": diameter, "color": color}))


def _no_connect(node, sheet, file):
    sheet.no_connects.append(_simple(node, model.NoConnect(uid="")))


def _read_label(node):
    one = model.Label(kind=_LABELS[node[0]], text=word(node), uid="")
    if one.kind == "class":
        one.length = 2_540_000
    for part in node[2:]:
        tag = sexpr.name(part)
        if tag == "at":
            one.x, one.y, one.angle = pieces.place(part)
        elif tag == "shape":
            one.shape = word(part)
        elif tag == "length":
            one.length = nm(part[1])
        elif tag == "effects":
            one.style, _hidden = pieces.read_style(part)
        elif tag == "property":
            one.fields.append(pieces.read_field(part))
        elif tag == "uuid":
            one.uid = word(part)
        else:
            keep(one.extra, part)
    one.uid = one.uid or model.new_uid()
    return one


def _symbol(node, sheet, file):
    one = model.SheetSymbol(uid="")
    for part in node[1:]:
        tag = sexpr.name(part)
        if tag == "lib_id":
            one.symbol = word(part)
        elif tag == "lib_name":
            one.drawn_as = word(part)
        elif tag == "at":
            one.x, one.y, one.angle = pieces.place(part)
        elif tag == "mirror":
            one.mirror = "".join(part[1:])
        elif tag == "unit":
            one.unit = int(word(part))
        elif tag in ("convert", "body_style"):
            one.body = int(word(part))
        elif tag in _FLAGS:
            setattr(one, _FLAGS[tag], on(part))
        elif tag in _NOT_FLAGS:
            setattr(one, _NOT_FLAGS[tag], not on(part))
        elif tag == "uuid":
            one.uid = word(part)
        elif tag == "property":
            one.fields.append(pieces.read_field(part))
        elif tag == "pin":
            _placed_pin(part, one)
        elif tag == "instances":
            keep(one.extra, part)  # sorted out in _own_instances, when the hierarchy is known
        else:
            keep(one.extra, part)
    if one.mirror == "xy":  # both: half a turn
        one.mirror, one.angle = "", (one.angle + 180) % 360
    one.uid = one.uid or model.new_uid()
    sheet.symbols.append(one)


_FLAGS = {"in_bom": "in_bom", "on_board": "on_board", "in_pos_files": "in_positions"}
_NOT_FLAGS = {"exclude_from_sim": "in_simulation", "dnp": "fitted"}


def _placed_pin(node, one):
    pin = word(node)
    for part in node[2:]:
        tag = sexpr.name(part)
        if tag == "uuid" and pin not in one.pin_uids:
            one.pin_uids[pin] = word(part)
        elif tag == "alternate":
            one.alternates[pin] = word(part)
        else:
            keep(one.extra, ["pin", q(pin), part])


def _box(node, sheet, file):
    one = model.SheetBox(uid="")
    for part in node[1:]:
        tag = sexpr.name(part)
        if tag == "at":
            one.x, one.y = sexpr.point(part)
        elif tag == "size":
            one.width, one.height = sexpr.point(part)
        elif tag == "stroke":
            line = model.Graphic()
            pieces.read_stroke(part, line)
            one.line_width, one.color = line.width, line.color
            one.extra += line.extra + ([] if line.line in ("", "solid") else ["(stroke (type %s))" % line.line])  # no-tr
        elif tag == "fill":
            area = model.Graphic()
            pieces.read_fill(part, area)
            one.fill_color, one.extra = area.fill_color, one.extra + area.extra
        elif tag in _FLAGS and tag != "in_pos_files":
            setattr(one, _FLAGS[tag], on(part))
        elif tag in _NOT_FLAGS:
            setattr(one, _NOT_FLAGS[tag], not on(part))
        elif tag == "uuid":
            one.uid = word(part)
        elif tag == "property":
            field = pieces.read_field(part)
            field.name = _SHEET_FIELDS.get(field.name, field.name)
            one.fields.append(field)
        elif tag == "pin":
            one.pins.append(_sheet_pin(part))
        else:
            keep(one.extra, part)  # "instances" too: see _own_instances
    one.name = model.field_value(one, "Sheetname")
    one.file = file_key(file, model.field_value(one, "Sheetfile"))
    one.uid = one.uid or model.new_uid()
    sheet.sheets.append(one)


def _sheet_pin(node):
    pin = model.SheetPin(text=word(node), shape=word(node, 2), uid="")
    for part in node[3:]:
        tag = sexpr.name(part)
        if tag == "at":
            pin.x, pin.y, pin.angle = pieces.place(part)
        elif tag == "effects":
            pin.style, _hidden = pieces.read_style(part)
        elif tag == "uuid":
            pin.uid = word(part)
        else:
            keep(pin.extra, part)
    pin.uid = pin.uid or model.new_uid()
    return pin


def _title(node, sheet, file):
    sheet.title = pieces.read_title(node)


def _paper(node, sheet, file):
    sheet.paper = pieces.read_paper(node)


def _version(node, sheet, file):
    sheet.version = int(word(node))


def _uuid(node, sheet, file):
    sheet.uid = word(node)


def _alias(node, sheet, file):
    members = sexpr.child(node, "members")
    sheet.bus_aliases[word(node)] = [str(one) for one in members[1:]] if members else []


_READERS = {
    "wire": _wire, "bus": _wire, "bus_entry": _entry, "junction": _junction, "no_connect": _no_connect, "symbol": _symbol,
    "sheet": _box, "title_block": _title, "paper": _paper, "uuid": _uuid, "bus_alias": _alias, "version": _version,
}  # fmt: skip


# --------------------------------------------------------------------------------- references and pages by instance
def _own_instances(schematic, where):
    """Moves the references (and page numbers) of this hierarchy's own sheets out of the "instances" nodes. Those that
    stand for another project that uses the same file stay in `extra`."""
    own = {path for path, _file, _names in where}
    todo = [one for sheet in schematic.sheets.values() for one in sheet.symbols + sheet.sheets]
    read = [(one, node) for one in todo for node in kept_one(one.extra, "instances")]
    if not schematic.project:
        names = {}
        for _one, node in read:
            for project in sexpr.children(node, "project"):
                if any(word(path) in own for path in sexpr.children(project, "path")):
                    names[word(project)] = names.get(word(project), 0) + 1
        stem = posixpath.splitext(posixpath.basename(schematic.root))[0]
        schematic.project = stem if stem in names or not any(names) else max((n for n in names if n), key=names.get)
    for one, node in read:
        with pieces.reading(node):
            one.extra = [text for text in one.extra if not text.startswith("(instances")]
            keep(one.extra, *_take_instances(schematic.project, one, node, own))
    for node in kept_one(schematic.top.extra, "sheet_instances"):
        _root_page(schematic, node)


def _take_instances(ours, one, node, own):
    """Fills one.instances / one.pages; gives back what is left as [] or [(instances ...)]."""
    goal = one.pages if isinstance(one, model.SheetBox) else one.instances
    left = ["instances"]
    projects = sorted(sexpr.children(node, "project"), key=lambda project: project[1] != ours)
    for project in projects:
        rest = ["project", q(project[1])]
        for path in project[2:]:
            key = word(path) if sexpr.name(path) == "path" else ""
            if not key or key in goal or not (key in own or project[1] == ours):
                rest.append(path)
                continue
            if goal is one.instances if isinstance(one, model.SheetSymbol) else False:
                goal[key] = [str(sexpr.value(path, "reference", "")), int(sexpr.value(path, "unit", one.unit))]
                more = [part for part in path[2:] if sexpr.name(part) not in ("reference", "unit")]
            else:
                goal[key] = str(sexpr.value(path, "page", ""))
                more = [part for part in path[2:] if sexpr.name(part) != "page"]
            if more:
                rest.append(["path", q(key)] + more)
        if len(rest) > 2:
            left.append(rest)
    left += [part for part in node[1:] if sexpr.name(part) != "project"]
    return [left] if len(left) > 1 else []


def _root_page(schematic, node):
    for path in sexpr.children(node, "path"):
        if path[1] == "/":
            schematic.page = str(sexpr.value(path, "page", "1"))


def _from_kicad_6(schematic, old, where):
    """KiCad 6 filed all references and pages in the root's file, under paths without the root's own uid."""
    start = "/" + schematic.top.uid
    boxes = {}
    for path, file, _names in where:
        for box in schematic.sheets[file].sheets:
            boxes[path + "/" + box.uid] = (path, box)
    for path in sexpr.children(old.get("sheet_instances", [""]), "path"):
        key = word(path)
        page = str(sexpr.value(path, "page", ""))
        key = key.rstrip("/") if key.startswith(start) else start + key.rstrip("/")
        if key == start:
            schematic.page = page
        elif key in boxes:
            above, box = boxes[key]
            box.pages.setdefault(above, page)
    references = {}
    for path in sexpr.children(old.get("symbol_instances", [""]), "path"):
        key = word(path)
        references[key if key.startswith(start) else start + key] = path
    if not references:
        return
    for path, file, _names in where:
        for one in schematic.sheets[file].symbols:
            node = references.get("%s/%s" % (path, one.uid))
            if node is not None and path not in one.instances:
                one.instances[path] = [str(sexpr.value(node, "reference", "")), int(sexpr.value(node, "unit", "1"))]


# ------------------------------------------------------------------------------------------------------- writing
def write(schematic, version=0, notes=None):
    """{file name: text} of all sheets, in KiCad 9's notation; a sheet that was read in a newer one keeps it, and one that
    needs KiCad 10 gets that. `version`: pieces.KICAD_9 for KiCad 9's whatever is lost; `notes`: a list that gets
    sentences for the person."""
    notes = [] if notes is None else notes
    out = {}
    for name, sheet in schematic.sheets.items():

        def build(how, name=name, sheet=sheet):
            return _sheet_node(schematic, name, sheet, how)

        out[name] = pieces.written(build, version or sheet.version, name, notes)
    locked = sum(one.locked for sheet in schematic.sheets.values() for one in sheet.symbols)
    if locked:
        notes.append(trn("{n} part is locked in the schematic: KiCad has no such lock, there it can be moved.",
                         "{n} parts are locked in the schematic: KiCad has no such lock, there they can be moved.", locked))
    return out


def _sheet_node(schematic, name, sheet, how):
    tree = ["kicad_sch", ["version", str(how.version)], ["generator", q("fission180")]]
    tree += [["generator_version", q("10.0" if how.ten else "9.0")], ["uuid", q(sheet.uid)], pieces.paper(sheet.paper)]
    title = pieces.title_block(sheet.title)
    if title:
        tree.append(title)
    drawn, symbols = _lib_symbols(schematic, sheet, how)
    tree.append(symbols)
    tree += [["bus_alias", q(key), ["members"] + [q(one) for one in members]] for key, members in sheet.bus_aliases.items()]
    # the order of the kinds is KiCad's own: then a file changes little, and KiCad's ERC says the same of it (it drops
    # the second of two findings whose places are each other's mirror image: which one that is depends on the order)
    tree += [pieces.graphic(one, how) for one in _in_order(sheet.graphics, 0)]
    for one in sheet.junctions:
        node = ["junction", at(one.x, one.y), ["diameter", mm_text(one.diameter)], pieces.color(one.color)]
        tree.append(node + [_uid(one)] + kept(one.extra))
    tree += [["no_connect", at(one.x, one.y), _uid(one)] + kept(one.extra) for one in sheet.no_connects]
    for one in sheet.entries:
        node = ["bus_entry", at(one.x, one.y), ["size", mm_text(one.dx), mm_text(one.dy)], pieces.stroke(one), _uid(one)]
        tree.append(node + kept(one.extra, without=("stroke",)))
    wires = []
    for one in _broken(sheet):
        ends = ["pts"] + [["xy", mm_text(x), mm_text(y)] for x, y in one.points]
        node = ["bus" if one.bus else "wire", ends, pieces.stroke(one), _uid(one)]
        wires.append((one.uid, node + kept(one.extra, without=("stroke",))))
    lines = [(one.uid, pieces.graphic(one, how)) for one in _in_order(sheet.graphics, 1)]
    # (KiCad has them in one row, by their ids; merged, so that each list keeps its own order)
    tree += [node for _uid_of, node in heapq.merge(wires, lines, key=lambda one: one[0])]
    tree += [pieces.graphic(one, how) for one in _in_order(sheet.graphics, 2)]
    tree += [_label_node(one, how) for one in _in_order(sheet.labels, 0)]
    tree += [pieces.graphic(one, how) for one in _in_order(sheet.graphics, 3)]
    tree += [_label_node(one, how) for one in _in_order(sheet.labels, 1)]
    tree += [_symbol_node(schematic, one, drawn, how) for one in sheet.symbols]
    tree += [_box_node(schematic, name, one, how) for one in sheet.sheets]
    if name == schematic.root:
        tree.append(["sheet_instances", ["path", q("/"), ["page", q(schematic.page)]]])
    tree += kept_one(sheet.extra, "embedded_fonts") or [["embedded_fonts", "no"]]
    return tree + kept(sheet.extra, without=("lib_symbols", "embedded_fonts"))


def _broken(sheet):
    """The wires, each ending where a junction is: KiCad 6 and newer has them so, and counts what hangs on a wire that goes
    on through a junction as not connected."""
    level, upright = {}, {}
    for one in sheet.junctions:
        level.setdefault(one.y, []).append(one.x)
        upright.setdefault(one.x, []).append(one.y)
    for one in sheet.wires:
        (x1, y1), (x2, y2) = one.points
        if y1 == y2:
            inside = [(x, y1) for x in level.get(y1, ()) if min(x1, x2) < x < max(x1, x2)]
        elif x1 == x2:
            inside = [(x1, y) for y in upright.get(x1, ()) if min(y1, y2) < y < max(y1, y2)]
        else:
            inside = [(j.x, j.y) for j in sheet.junctions if (j.x, j.y) not in ((x1, y1), (x2, y2)) and on_line(j.x, j.y, x1, y1, x2, y2)]
        if not inside:
            yield one
            continue
        places = sorted(set(inside), key=lambda place: abs(place[0] - x1) + abs(place[1] - y1))
        for count, (start, end) in enumerate(zip([(x1, y1)] + places, places + [(x2, y2)], strict=True)):
            piece = one.copy()
            piece.points = [start, end]
            if count:  # (the same name at every saving)
                piece.uid = str(uuid.uuid5(uuid.NAMESPACE_OID, "%s %d" % (one.uid, count)))
            yield piece


_ORDER = {}  # kind of drawing or label: (group, place in it)
for _group, _names in enumerate(("rect circle arc curve text textbox", "line polyline poly", "image other", "rule_area")):  # no-tr
    _ORDER.update((_name, (_group, _place)) for _place, _name in enumerate(_names.split()))
for _place, _name in enumerate(("local", "global", "sheet")):
    _ORDER[_name] = (0, _place)
_ORDER["class"] = (1, 0)
_ORDER["poly"] = _ORDER["line"] = _ORDER["polyline"]  # (all are KiCad's polyline)


def _in_order(items, group=None):
    """Drawings or labels in the order they are written in (one group of them, or all)."""
    found = sorted(items, key=lambda one: _ORDER.get(one.kind, (0, 0)))
    return found if group is None else [one for one in found if _ORDER.get(one.kind, (0, 0))[0] == group]


def _uid(one):
    return ["uuid", q(one.uid)]


def _lib_symbols(schematic, sheet, how):
    """({key in schematic.symbols: name in this file}, the lib_symbols node)."""
    drawn, taken = {}, {}
    left = [part for node in kept_one(sheet.extra, "lib_symbols") for part in node[1:]]
    for key in dict.fromkeys(one.drawn_as or one.symbol for one in sheet.symbols):
        symbol = schematic.symbols.get(key)
        if symbol is None:
            continue
        name, count = symbol.id or key, 1
        while name in taken:
            count += 1
            name = "%s_%d" % (symbol.name, count)
        taken[name] = _flat(schematic, symbol)
        drawn[key] = name
    names = set(taken)
    nodes = [(name, _named_symbol(symbol, name, how)) for name, symbol in taken.items()]
    nodes += [(word(part), part) for part in left if sexpr.name(part) == "symbol" and part[1] not in names]
    others = [part for part in left if sexpr.name(part) != "symbol"]
    return drawn, ["lib_symbols"] + [node for _name, node in sorted(nodes, key=lambda pair: pair[0])] + others


def _named_symbol(symbol, name, how):
    return sym.symbol_node(symbol, name, how)


def _flat(schematic, symbol):
    """A schematic holds no symbol that `extends` another: it is drawn out here."""
    if not symbol.extends:
        return symbol
    same = [one for one in schematic.symbols.values() if one.library == symbol.library]
    return sym.resolved(same, symbol)


def _label_node(one, how):
    out = [_LABEL_TAGS[one.kind], q(one.text)]
    if one.kind == "class":
        out.append(["length", mm_text(one.length)])
    if one.kind != "local":
        out.append(["shape", one.shape])
    out += [at(one.x, one.y, one.angle)] + kept(one.extra) + [pieces.effects(one.style), _uid(one)]
    return out + [pieces.field(field, how) for field in one.fields]


def _symbol_node(schematic, one, drawn, how):
    out = ["symbol"]
    name = drawn.get(one.drawn_as or one.symbol, one.drawn_as or one.symbol)
    if name != one.symbol:
        out.append(["lib_name", q(name)])
    out += [["lib_id", q(one.symbol)], at(one.x, one.y, one.angle)]
    if one.mirror:
        out.append(["mirror", one.mirror])
    out.append(["unit", str(one.unit)])
    if how.ten:
        out.append(["body_style", str(one.body)])
    elif one.body != 1:
        out.append(["convert", str(one.body)])
    out.append(pieces.yes_no("exclude_from_sim", not one.in_simulation))
    out.append(pieces.yes_no("in_bom", one.in_bom))
    out.append(pieces.yes_no("on_board", one.on_board))
    if how.ten:
        out.append(pieces.yes_no("in_pos_files", one.in_positions))
    elif not one.in_positions:
        how.needs_10(tr("parts that are left out of the place files"))
    out.append(pieces.yes_no("dnp", not one.fitted))
    out += kept(one.extra, without=("instances", "pin"))
    out.append(_uid(one))
    out += [pieces.field(field, how) for field in one.fields]
    more, twice = {}, []
    for node in kept_one(one.extra, "pin"):  # (a part with two pins of one number has them twice here)
        if sexpr.name(node[2]) == "uuid":
            twice.append(node)
        else:
            more.setdefault(word(node), []).extend(node[2:])
    for pin in dict.fromkeys(list(one.pin_uids) + list(one.alternates) + list(more)):
        node = ["pin", q(pin)]
        if pin in one.pin_uids:
            node.append(["uuid", q(one.pin_uids[pin])])
        if pin in one.alternates:
            node.append(["alternate", q(one.alternates[pin])])
        out.append(node + more.get(pin, []))
    out += twice
    values = {path: [["reference", q(ref)], ["unit", str(unit)]] for path, (ref, unit) in one.instances.items()}
    return out + _instances_node(schematic.project, values, one.extra)


def _instances_node(project, values, extra):
    """[(instances ...)]: ours, with what else was said about the same places, then the other projects'."""
    ours = {path: list(parts) for path, parts in values.items()}
    others = []
    for node in kept_one(extra, "instances"):
        for part in node[1:]:
            if sexpr.name(part) != "project":
                others.append(part)
                continue
            rest = part[:2]
            for path in part[2:]:
                key = word(path) if sexpr.name(path) == "path" else ""
                known = {sexpr.name(one) for one in values.get(key, ())}
                if key in ours and not any(sexpr.name(one) in known for one in path[2:]):
                    ours[key] += path[2:]
                else:
                    rest = rest + [path]
            if len(rest) > 2:
                others.append(rest)
    out = ["instances"]
    if ours:
        out.append(["project", q(project)] + [["path", q(path)] + parts for path, parts in ours.items()])
    return [out + others] if len(out + others) > 1 else []


def _box_node(schematic, owner, one, how):
    out = ["sheet", at(one.x, one.y), ["size", mm_text(one.width), mm_text(one.height)]]
    out.append(pieces.yes_no("exclude_from_sim", not one.in_simulation))
    out.append(pieces.yes_no("in_bom", one.in_bom))
    out.append(pieces.yes_no("on_board", one.on_board))
    out.append(pieces.yes_no("dnp", not one.fitted))
    out += kept(one.extra, without=("instances", "stroke", "fill"))
    kind = next((str(node[1][1]) for node in kept_one(one.extra, "stroke") if sexpr.name(node[1]) == "type"), "solid")
    line = ["stroke", ["width", mm_text(one.line_width)], ["type", kind]]
    out.append(line + ([pieces.color(one.color)] if one.color else []))
    out += [["fill", pieces.color(one.fill_color)], _uid(one)]
    out += [pieces.field(field, how) for field in _box_fields(owner, one)]
    for pin in one.pins:
        node = ["pin", q(pin.text), pin.shape, at(pin.x, pin.y, pin.angle), _uid(pin), pieces.effects(pin.style)]
        out.append(node + kept(pin.extra))
    return out + _instances_node(schematic.project, {p: [["page", q(page)]] for p, page in one.pages.items()}, one.extra)


def _box_fields(owner, one):
    """The box's fields with the two that KiCad wants first, saying what `name` and `file` say."""
    fields = list(one.fields)
    above = model.TextStyle(justify="left", vertical="bottom")
    below = model.TextStyle(justify="left", vertical="top")
    file = model.find_field(one, "Sheetfile")
    raw = file.value if file else ""
    if file_key(owner, raw) != one.file:
        raw = posixpath.relpath(one.file, posixpath.dirname(owner) or ".") if one.file else ""
    made = []
    for name, value, y, style in (
        ("Sheetname", one.name, one.y - 711_600, above),
        ("Sheetfile", raw, one.y + one.height + 584_600, below),
    ):
        field = model.find_field(one, name)
        if field is None:
            field = model.Field(name=name, x=one.x, y=y, style=style)
        else:
            fields.remove(field)
            field = field.copy()
        field.value = value
        made.append(field)
    return made + fields
