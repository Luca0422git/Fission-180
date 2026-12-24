# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a board house would make without a word, and what then cannot work: copper beside the board or in a cut-out, copper
without a size, pads under the solder mask. (The rule check, drc.py, has KiCad's rules; it has none for these.)

    problems(design, polygons) -> [sentence]      polygons: items.outline(board)[0]
    other_packages(nets) -> [sentence]            nets: netlist.build(schematic)"""

from . import items, parts, place, poly


def _names(many, most=4):
    many = list(dict.fromkeys(many))
    return ", ".join(many[:most]) + (" and %d more" % (len(many) - most) if len(many) > most else "")


def _corners(footprint, pad):
    """The middle of the pad's copper and points a little inside its corners, on the board."""
    matrix = place.pad_matrix(footprint, pad)
    w, h = pad.width * 0.45, pad.height * 0.45
    if pad.shape in ("circle", "oval"):
        w, h = w * 0.7, h * 0.7
    if pad.shape == "custom":
        spots = [tuple(p) for one in pad.primitives for p in one.points] + [(0, 0)]
    else:
        spots = [(pad.offset_x + dx, pad.offset_y + dy) for dx, dy in ((0, 0), (-w, -h), (w, -h), (w, h), (-w, h))]
    return [place.apply(matrix, *spot) for spot in spots]


def problems(design, polygons):
    board = design.board
    out = []

    def off(spots):
        return not any(poly.contains(polygons, *spot) for spot in spots)

    if polygons:
        beside = [one.reference or one.name for one in board.footprints
                  if any(pad.number and pad.net and off(_corners(one, pad)) for pad in one.pads)]
        if beside:
            out.append("%s: pads lie beside the board or in a cut-out of it, where nothing is made." % _names(beside))
        lost = sum(off([(one.x1, one.y1), (one.x2, one.y2), one.mid or ((one.x1 + one.x2) // 2, (one.y1 + one.y2) // 2)]) for one in board.tracks)
        lost += sum(off([(one.x, one.y)]) for one in board.vias)
        if lost:
            out.append("%d track%s beside the board or in a cut-out of it." % (lost, " or via lies" if lost == 1 else "s and vias lie"))
    thin = sum(one.width <= 0 for one in board.tracks)
    if thin:
        out.append("%d track%s no width: there is no copper in the files." % (thin, " has" if thin == 1 else "s have"))
    empty, covered = [], []
    for one in board.footprints:
        open_ = {pad.number for pad in one.pads if _opening(board, one, pad)}
        for pad in one.pads:
            if not pad.number or not pad.net:
                continue
            name = "pad %s of %s" % (pad.number, one.reference or one.name)
            if pad.shape != "custom" and (pad.width <= 0 or pad.height <= 0):
                empty.append(name)
            elif pad.kind == "smd" and pad.number not in open_ and any(layer.endswith(".Paste") for layer in pad.layers):
                covered.append(name)
    if empty:
        out.append("No copper, because its size is 0: %s." % _names(empty))
    if covered:
        out.append("Under the solder mask, so nothing can be soldered to it: %s." % _names(covered))
    return out


_FAMILY = ("Transistors", "Regulators", "Sensors")


def other_packages(nets):
    """[sentence]: a transistor or regulator of our library in a package it does not come in there. Makers give the same part
    another order of pins in another package (2N3904: E B C in TO-92, B E C as MMBT3904 in SOT-23), and a number says nothing about it."""
    known = {}
    for one in parts.library().parts:
        if one.category in _FAMILY and one.footprint:
            known.setdefault(one.symbol, set()).add(_family(one.footprint))
    return ["%s (%s) is in the package %s; the order of its pins was compared for %s only. Look into the data sheet of the part you will buy: the same pin "
            "numbers may be other pins." % (reference, one.value or "no value", _family(one.footprint), " and ".join(sorted(known[one.symbol])))
            for reference, one in nets.parts.items() if one.on_board and one.footprint and _family(one.footprint) not in known.get(one.symbol, {_family(one.footprint)})]


def _family(footprint):
    return footprint.rpartition(":")[2].partition("_")[0]


def _opening(board, footprint, pad):
    """Is there a hole in the solder mask over the pad?"""
    if not any(layer.endswith(".Mask") for layer in pad.layers):
        return False
    return pad.shape == "custom" or min(pad.width, pad.height) + 2 * items.margin_of(board, footprint, pad, "mask") > 0
