# SPDX-License-Identifier: LGPL-2.1-or-later
"""The parts' references: the next free one, and numbering everything (Fusion's Renumber, KiCad's Annotate).

A reference is a prefix and a number: "R12". "R?" is a part without a number yet. Names are the same in upper and lower
case. A sheet that is used twice gives its parts a reference for each use (SheetSymbol.instances)."""

import re
from dataclasses import dataclass

from . import model as m
from . import netlist

_PARTS = re.compile(r"^(.*?)(\d*)$", re.S)


def split(reference):
    """("R", 12) of "R12"; ("R", None) of "R?" and "R"."""
    text = reference.rstrip("?")
    prefix, number = _PARTS.match(text).groups()
    return prefix, int(number) if number and text == reference else None


def prefix_of(symbol):
    """The letters a library symbol's parts are numbered with; "U" for a symbol that has none."""
    return split(m.field_value(symbol, "Reference"))[0] or "U"


def is_numbered(reference):
    return split(reference)[1] is not None


def taken(design):
    """All references of the design in capitals, as {(prefix, number)} (a sheet used twice counts for each use)."""
    out = set()
    for use in netlist.uses(design.schematic):
        for symbol in use.sheet.symbols:
            prefix, number = split(netlist.reference_of(symbol, use.path))
            if number is not None:
                out.add((prefix.upper(), number))
    return out


def next_reference(design, prefix, used=None, start=1):
    """The lowest free one: "R3". `used`: taken(design) where many are made in a row; the new one is put into it."""
    if used is None:
        used = taken(design)
    number = max(1, start)
    while (prefix.upper(), number) in used:
        number += 1
    used.add((prefix.upper(), number))
    return "%s%s" % (prefix, "%02d" % number if prefix.startswith("#") else number)


def set_reference(schematic, symbol, path, reference, unit=None):
    """Writes the reference of a symbol at one use of its sheet (and in its field, which shows the last one)."""
    symbol.instances[path] = [reference, netlist.unit_of(symbol, path) if unit is None else unit]
    m.set_field(symbol, "Reference", reference)


@dataclass
class Renamed:
    uid: str  # the SheetSymbol's
    path: str  # the sheet's use
    old: str
    new: str


def annotate(design, again=False, order="x", first=1, by_sheet=0, only=None, sheets=None):
    """Numbers the parts; returns [Renamed]. `again`: also those that have a number (else only "R?" ones and doubles).
    `order`: "x": column by column from the left, "y": row by row from the top. `by_sheet`: 100 or 1000: sheet 2's parts
    start at 201 (KiCad's "sheet number x 100"). `only`: {uids}; `sheets`: [sheet paths].

    The units of one part (U1A, U1B) stay together where they had one number. Units without a number are put together, each
    unit once, when symbol, value and footprint are the same."""
    todo, kept = [], set()
    seen_units = {}
    for index, use in enumerate(netlist.uses(design.schematic)):
        chosen = sheets is None or use.path in sheets
        for symbol in use.sheet.symbols:
            reference, unit = netlist.reference_of(symbol, use.path), netlist.unit_of(symbol, use.path)
            prefix, number = split(reference)
            drawn = netlist.drawing(design.schematic, symbol)
            units = drawn.units if drawn else 1
            mine = chosen and (only is None or symbol.uid in only)
            key = (prefix.upper(), number)
            same = (symbol.symbol, m.field_value(symbol, "Value"))
            double = number is not None and (
                (key, unit) in seen_units or (units == 1 and key in kept) or seen_units.get(key, same) != same
            )
            if mine and (again or number is None or double):
                todo.append((index, use, symbol, reference, prefix, number, unit, units))
            else:
                kept.add(key)
                seen_units[(key, unit)] = True
                seen_units.setdefault(key, same)

    def rank(one):
        symbol = one[2]
        place = (symbol.x, symbol.y) if order == "x" else (symbol.y, symbol.x)
        return (one[0],) + place + (one[6],)

    out, used, groups, open_parts = [], set(kept), {}, {}
    used.discard((None, None))
    for index, use, symbol, reference, prefix, number, unit, units in sorted(todo, key=rank):
        start = max(first, by_sheet * (index + 1) + 1 if by_sheet else first)
        new = None
        if units > 1:
            same = (prefix, symbol.symbol, m.field_value(symbol, "Value"), m.field_value(symbol, "Footprint"))
            old = (use.path, reference, same) if number is not None else None
            if old in groups and unit not in groups[old][1] and old is not None:
                new = groups[old][0]
                groups[old][1].add(unit)
            elif old is None:
                for one in open_parts.setdefault(same, []):
                    if unit not in one[1]:
                        new = one[0]
                        one[1].add(unit)
                        break
        if new is None:
            new = next_reference(design, prefix or "U", used, start)
            if units > 1:
                if number is not None:
                    groups[old] = (new, {unit})
                else:
                    open_parts[same].append((new, {unit}))
        if new != reference:
            out.append(Renamed(symbol.uid, use.path, reference, new))
            set_reference(design.schematic, symbol, use.path, new, unit)
    return out
