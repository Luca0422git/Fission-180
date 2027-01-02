# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's symbol libraries (.kicad_sym), and the copies of symbols inside a schematic (its lib_symbols).

    library = sym.read(text)      # Library.symbols; the library's name is the file's, the caller sets it
    text = sym.write(library)     # KiCad 9's notation, or 10's when the library came from there
    symbol = sym.resolved(library.symbols, symbol)   # one that `extends` another, with that one's drawing in it"""

from .. import model
from ..units import mm_text
from . import pieces, sexpr
from .pieces import keep, kept, kept_one, on, q
from .sexpr import nm, word
from ...i18n import tr

EMPTY = 20250318  # in files older than this "~" is the name of a pin that has none, since then it is a name
OFFSET = 508_000  # KiCad's own distance of a pin's name
MOST = 1000  # units of one symbol: a number above that is a broken file


def read(text, name=""):
    """The Library in the text of a .kicad_sym file. Raises KiCadFileError."""
    tree = sexpr.parse(text)
    if sexpr.name(tree) != "kicad_symbol_lib":
        raise pieces.KiCadFileError(tr("this is no symbol library of KiCad 6 or newer: it starts with ({word}", word=sexpr.name(tree)))
    library = model.Library(name=name)
    for node in tree[1:]:
        with pieces.reading(node):
            tag = sexpr.name(node)
            if tag == "version":
                library.version = int(word(node))
            elif tag == "symbol":
                library.symbols.append(read_symbol(node, name))
            elif tag in ("generator", "generator_version"):
                pass  # who wrote it: the writer says its own name
            else:
                keep(library.extra, node)
    if library.version < EMPTY:
        for one in library.symbols:
            no_tilde(one)
    return library


def write(library, version=0, notes=None):
    """The text of a .kicad_sym file, in KiCad 9's notation, or a newer one when the library was read in that or needs
    it. `version`: pieces.KICAD_9 for KiCad 9's whatever is lost; `notes`: a list that gets sentences for the person."""
    notes = [] if notes is None else notes

    def build(how):
        number = how.version if how.ten else pieces.KICAD_9_LIBRARY
        tree = ["kicad_symbol_lib", ["version", str(number)], ["generator", q("fission180")]]
        tree.append(["generator_version", q("10.0" if how.ten else "9.0")])
        return tree + [symbol_node(one, one.name, how) for one in library.symbols] + kept(library.extra)

    return pieces.written(build, version or library.version, library.name or tr("The library"), notes)


# ------------------------------------------------------------------------------------------------------- reading
def read_symbol(node, library=None):
    """(symbol "R" ...) of a library, or without `library` (symbol "Device:R" ...) of a schematic -> Symbol."""
    full = word(node)
    if library is None:
        library, full = full.split(":", 1) if ":" in full else ("", full)
    one = model.Symbol(name=full, library=library)
    units, bodies = [1], [1]
    for part in sexpr.children(node):
        tag = part[0]
        if tag == "symbol":
            with pieces.reading(part, tr('the symbol "{symbol}"', symbol=full)):
                unit, body = _read_unit(part, one)
                units.append(unit)
                bodies.append(body)
        elif tag == "property":
            with pieces.reading(part, tr('the symbol "{symbol}"', symbol=full)):
                one.fields.append(_old_name(pieces.read_field(part)))
        elif tag == "extends":
            one.extends = word(part)
        elif tag == "power":
            one.power = word(part) if len(part) > 1 else "global"
        elif tag == "pin_names":
            one.pin_names_hidden = sexpr.flag(part, "hide")
            one.pin_name_offset = nm(sexpr.value(part, "offset", "0.508"))
            _others(one, part, ("offset", "hide"))
        elif tag == "pin_numbers":
            one.pin_numbers_hidden = sexpr.flag(part, "hide")
            _others(one, part, ("hide",))
        elif tag == "in_bom":
            one.in_bom = on(part)
        elif tag == "on_board":
            one.on_board = on(part)
        elif tag == "exclude_from_sim":
            one.in_simulation = not on(part)
        elif tag == "body_styles":
            words = part[1:]
            bodies.append(2 if words == ["demorgan"] else len(words))
            if words != ["demorgan"]:
                keep(one.extra, part)
        elif (tag, part[1:]) in _DEFAULTS:
            pass
        else:
            keep(one.extra, part)
    for items in (one.pins, one.graphics):  # (as we write them, whatever the file's order)
        items.sort(key=lambda item: (item.unit, item.body))
    one.units, one.bodies = max(units), max(bodies)
    if one.units > MOST or one.bodies > MOST:
        raise pieces.KiCadFileError(tr('the symbol "{symbol}" says it has {units} units', symbol=full, units=max(one.units, one.bodies)))
    one.units_locked = model.find_field(one, "ki_locked") is not None
    return one


# what a new symbol has anyway: written again by symbol_node()
_DEFAULTS = (("embedded_fonts", ["no"]), ("in_pos_files", ["yes"]), ("duplicate_pin_numbers_are_jumpers", ["no"]))


def _others(one, node, known):
    rest = [part for part in sexpr.children(node) if part[0] not in known]
    if rest:
        keep(one.extra, [node[0]] + rest)


def _old_name(field):
    if field.name == "ki_description":  # (KiCad 6 and 7)
        field.name = "Description"
    return field


def _read_unit(node, one):
    words = word(node).rsplit("_", 2)
    unit, body = int(words[1]), int(words[2])
    if unit < 0 or body < 0 or len(words) != 3:
        raise ValueError(tr('"{name}" does not end in a unit and a body style', name=node[1]))
    count, others = 0, []
    for part in sexpr.children(node):
        tag = part[0]
        if tag == "pin":
            one.pins.append(read_pin(part, unit, body))
        elif tag == "unit_name":
            one.unit_names[str(unit)] = word(part)
        elif tag in pieces.SHAPES and tag not in ("image", "rule_area", "table"):
            one.graphics.append(pieces.read_graphic(part, unit, body, symbol=True))
        else:
            keep(others, part)
            continue
        count += tag != "unit_name"
    if others or not count:
        one.unit_extra["%d_%d" % (unit, body)] = others
    return unit, body


def no_tilde(symbol):
    """The pins of a symbol from an older file (see EMPTY): "~" is no name."""
    for pin in symbol.pins:
        pin.name = "" if pin.name == "~" else pin.name
    return symbol


def read_pin(node, unit=0, body=0):
    pin = model.Pin(kind=word(node), shape=word(node, 2), unit=unit, body=body, length=0)
    for part in node[3:]:
        tag = sexpr.name(part)
        if tag == "at":
            pin.x, pin.y, pin.angle = pieces.place(part)
        elif tag == "length":
            pin.length = nm(part[1])
        elif tag in ("name", "number"):
            setattr(pin, tag, word(part))
            size = _plain_size(part)
            if size is None:
                keep(pin.extra, [tag] + part[2:])
                size = nm(sexpr.child(sexpr.child(sexpr.child(part, "effects"), "font"), "size")[1])
            setattr(pin, tag + "_size", size)
        elif tag == "hide":
            pin.hidden = on(part)
        elif part == "hide":
            pin.hidden = True
        elif tag == "alternate":
            pin.alternates.append([word(part, i) for i in (1, 2, 3)])
        else:
            keep(pin.extra, part)
    return pin


def _plain_size(node):
    """The height of (name "X" (effects (font (size h h)))), None when more is said than that."""
    rest = node[2:]
    if not rest:
        return 1_270_000
    if len(rest) == 1 and len(rest[0]) == 2 and rest[0][0] == "effects":
        font = rest[0][1]
        if len(font) == 2 and font[0] == "font" and font[1][0] == "size" and len(font[1]) == 3 and font[1][1] == font[1][2]:
            return nm(font[1][1])
    return None


# ------------------------------------------------------------------------------------------------------- writing
def symbol_node(one, name, how):
    """The node of a Symbol under this name ("Device:R" in a schematic)."""
    out = ["symbol", q(name)]
    if one.extends:
        out.append(["extends", q(one.extends)])
    if one.power:
        out.append(["power", one.power] if how.ten else ["power"])
        if one.power == "local":
            how.needs_10(tr("power symbols that count for one sheet only"))
    if how.ten:
        out += kept_one(one.extra, "body_styles") or ([["body_styles", "demorgan"]] if one.bodies > 1 else [])
    names = [["offset", mm_text(one.pin_name_offset)]] if one.pin_name_offset != OFFSET else []
    for tag, hidden, inside in (("pin_numbers", one.pin_numbers_hidden, []), ("pin_names", one.pin_names_hidden, names)):
        inside = inside + ([["hide", "yes"]] if hidden else [])
        for more in kept_one(one.extra, tag):
            inside += more[1:]
        if inside:
            out.append([tag] + inside)
    if not one.extends or not (one.in_simulation and one.in_bom and one.on_board):
        out.append(pieces.yes_no("exclude_from_sim", not one.in_simulation))
        out.append(pieces.yes_no("in_bom", one.in_bom))
        out.append(pieces.yes_no("on_board", one.on_board))
    if how.ten and not one.extends:
        for tag, words in _DEFAULTS[1:]:
            out += kept_one(one.extra, tag) or [[tag] + words]
    out += [pieces.field(field, how) for field in _fields(one)]
    if not one.extends or one.pins or one.graphics:
        base = name.split(":", 1)[-1]
        out += [_unit_node(one, base, unit, body, how) for unit, body in _unit_keys(one)]
    out += kept_one(one.extra, "embedded_fonts") or [["embedded_fonts", "no"]]
    done = ["body_styles", "pin_numbers", "pin_names", "embedded_fonts"] if how.ten else ["pin_numbers", "pin_names", "embedded_fonts"]
    done += [tag for tag, _words in _DEFAULTS[1:]] if how.ten else []
    return out + kept(one.extra, without=done)


def _fields(one):
    locked = model.find_field(one, "ki_locked")
    if one.units_locked and locked is None:
        return one.fields + [model.Field(name="ki_locked", hidden=True)]
    return one.fields if one.units_locked else [field for field in one.fields if field is not locked]


def _unit_keys(one):
    keys = {(item.unit, item.body) for item in one.pins + one.graphics}
    keys |= {tuple(int(n) for n in key.split("_")) for key in one.unit_extra}
    for unit in list(range(2, one.units + 1)) + [int(key) for key in one.unit_names]:
        if not any(unit == key[0] for key in keys):
            keys.add((unit, 1))
    if one.bodies > 1 and not any(key[1] == one.bodies for key in keys):
        keys.add((1, one.bodies))
    return sorted(keys)


def _unit_node(one, base, unit, body, how):
    out = ["symbol", q("%s_%d_%d" % (base, unit, body))]
    title = one.unit_names.get(str(unit))
    if title:
        out.append(["unit_name", q(title)])
    out += [pieces.graphic(g, how, symbol=True) for g in one.graphics if (g.unit, g.body) == (unit, body)]
    out += [pin_node(pin, how) for pin in one.pins if (pin.unit, pin.body) == (unit, body)]
    return out + kept(one.unit_extra.get("%d_%d" % (unit, body), ()))


def pin_node(pin, how):
    out = ["pin", pin.kind, pin.shape, pieces.at(pin.x, pin.y, pin.angle), ["length", mm_text(pin.length)]]
    if pin.hidden:
        out.append(["hide", "yes"])
    for tag in ("name", "number"):
        size = mm_text(getattr(pin, tag + "_size"))
        looks = [more for node in kept_one(pin.extra, tag) for more in node[1:]]
        text = getattr(pin, tag) or ("~" if tag == "name" and not how.ten else "")
        out.append([tag, q(text)] + (looks or [["effects", ["font", ["size", size, size]]]]))
    out += [["alternate", q(name), kind, shape] for name, kind, shape in pin.alternates]
    return out + kept(pin.extra, without=("name", "number"))


# --------------------------------------------------------------------------------------------- one drawn as another
def resolved(symbols, one):
    """`one` itself, or for a symbol that `extends` another a copy with that one's pins and drawings: its own fields
    win over the parent's. `symbols`: the library's."""
    chain = [one]
    while chain[-1].extends:
        parent = next((two for two in symbols if two.name == chain[-1].extends and two is not chain[-1]), None)
        if parent is None:
            raise pieces.KiCadFileError(
                tr('the symbol "{symbol}" is drawn as "{extends}", which is not in the library', symbol=chain[-1].name, extends=chain[-1].extends)
            )
        if parent in chain or len(chain) > 50:
            raise pieces.KiCadFileError(tr('the symbol "{symbol}" is drawn as itself', symbol=one.name))
        chain.append(parent)
    if len(chain) == 1:
        return one
    made = chain[-1].copy()
    for child in reversed(chain[:-1]):
        for field in child.fields:
            old = model.find_field(made, field.name)
            if old is None:
                made.fields.append(field.copy())
            else:
                made.fields[made.fields.index(old)] = field.copy()
        made.power = child.power or made.power
        made.in_bom, made.on_board, made.in_simulation = child.in_bom, child.on_board, child.in_simulation
        made.extra = made.extra + [text for text in child.extra if text not in made.extra]
    made.name, made.library, made.extends = one.name, one.library, ""
    return made
