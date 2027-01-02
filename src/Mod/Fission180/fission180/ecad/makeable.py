# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a board house would make without a word, and what then cannot work: copper beside the board or in a cut-out, copper
without a size, pads under the solder mask. (The rule check, drc.py, has KiCad's rules; it has none for these.)

    problems(design, polygons) -> [sentence]      polygons: items.outline(board)[0]
    other_packages(nets) -> [sentence]            nets: netlist.build(schematic)"""

from . import items, parts, place, poly
from .model import and_all, some
from ..i18n import tr, trn


def _names(many, most=4):
    return some(list(dict.fromkeys(many)), most)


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
            out.append(tr("{parts}: pads lie beside the board or in a cut-out of it, where nothing is made.", parts=_names(beside)))
        lost = sum(off([(one.x1, one.y1), (one.x2, one.y2), one.mid or ((one.x1 + one.x2) // 2, (one.y1 + one.y2) // 2)]) for one in board.tracks)
        lost += sum(off([(one.x, one.y)]) for one in board.vias)
        if lost:
            out.append(trn("{n} track or via lies beside the board or in a cut-out of it.", "{n} tracks and vias lie beside the board or in a cut-out of it.", lost))
    thin = sum(one.width <= 0 for one in board.tracks)
    if thin:
        out.append(trn("{n} track has no width: there is no copper in the files.", "{n} tracks have no width: there is no copper in the files.", thin))
    empty, covered = [], []
    for one in board.footprints:
        open_ = {pad.number for pad in one.pads if _opening(board, one, pad)}
        for pad in one.pads:
            if not pad.number or not pad.net:
                continue
            name = tr("pad {number} of {part}", number=pad.number, part=one.reference or one.name)
            if pad.shape != "custom" and (pad.width <= 0 or pad.height <= 0):
                empty.append(name)
            elif pad.kind == "smd" and pad.number not in open_ and any(layer.endswith(".Paste") for layer in pad.layers):
                covered.append(name)
    if empty:
        out.append(tr("No copper, because its size is 0: {pads}.", pads=_names(empty)))
    if covered:
        out.append(tr("Under the solder mask, so nothing can be soldered to it: {pads}.", pads=_names(covered)))
    return out


_FAMILY = ("Transistors", "Regulators", "Sensors")


def other_packages(nets):
    """[sentence]: a transistor or regulator of our library in a package it does not come in there. Makers give the same part
    another order of pins in another package (2N3904: E B C in TO-92, B E C as MMBT3904 in SOT-23), and a number says nothing about it."""
    known = {}
    for one in parts.library().parts:
        if one.category in _FAMILY and one.footprint:
            known.setdefault(one.symbol, set()).add(_family(one.footprint))
    return [tr("{reference} ({part_value}) is in the package {package}; the order of its pins was compared for {packages} only. Look into the data sheet of the part you will buy: the same pin numbers may be other pins.",
               reference=reference, part_value=one.value or tr("no value"), package=_family(one.footprint), packages=and_all(sorted(known[one.symbol])))
            for reference, one in nets.parts.items() if one.on_board and one.footprint and _family(one.footprint) not in known.get(one.symbol, {_family(one.footprint)})]


def _family(footprint):
    return footprint.rpartition(":")[2].partition("_")[0]


def _opening(board, footprint, pad):
    """Is there a hole in the solder mask over the pad?"""
    if not any(layer.endswith(".Mask") for layer in pad.layers):
        return False
    return pad.shape == "custom" or min(pad.width, pad.height) + 2 * items.margin_of(board, footprint, pad, "mask") > 0
