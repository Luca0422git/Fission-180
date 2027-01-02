# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replace on the board: a part gets another footprint with the same pins and stays where it is, with its name, value and nets;
its symbol in the schematic is told, so that the next update leaves it alone.

    choices(design, uids) -> [Footprint]        those of the design's own library and Fission 180's that fit all the parts
    replace(design, uids, footprint) -> [uid]"""

from types import SimpleNamespace

from . import board_ops, parts, sync
from ..i18n import tr

_KEPT = ("sheet_name", "sheet_file", "in_bom", "in_positions", "board_only")


def pins(footprint):
    """The numbers that a signal can come to."""
    return {pad.number for pad in footprint.pads if pad.number}


def _parts(design, uids):
    found = [one for kind, one in board_ops.named(design, uids) if kind == "footprint"]
    if not found:
        raise board_ops.BoardError(tr("Choose a part first."))
    return found


def fits(footprint, part):
    """The same pins; what is only a tab to hold on to ("MP", "SH") may be more or fewer when no signal is on it."""
    has, had = pins(footprint), pins(part)
    needed = {pad.number for pad in part.pads if pad.net}
    return needed <= has and {n for n in has ^ had if n[:1].isdigit()} == set()


def choices(design, uids):
    those, out, seen = _parts(design, uids), [], set()
    for shelf in (design.library, parts.library()):
        for one in shelf.footprints:
            if one.id not in seen and all(fits(one, part) for part in those):
                seen.add(one.id)
                out.append(one)
    like = {part.name.split("_")[0] for part in those}
    return sorted(out, key=lambda one: one.name.split("_")[0] not in like)  # (other sizes of the same kind first)


def replace(design, uids, footprint):
    """Traces stay as they are: airwires show where one does not reach its pad any more."""
    those = _parts(design, uids)
    board_ops._unlocked([("footprint", one) for one in those], "replaced")
    for one in those:
        if not fits(footprint, one):
            raise board_ops.BoardError(tr("{part} has the pins {pins}; {footprint} has {others}.",
                part=one.reference or one.name, pins=_listed(pins(one)), footprint=footprint.name, others=_listed(pins(footprint))))
    board = design.board
    for old in those:
        new = sync._swapped(footprint, SimpleNamespace(footprint=footprint.id), old, board.copper)
        for name in _KEPT:
            if hasattr(old, name):
                setattr(new, name, getattr(old, name))
        by_place = {}
        for pad in old.pads:
            by_place.setdefault(pad.number, []).append(pad)
        for pad in new.pads:  # of several with this number: the nearest one's signal
            many = by_place.get(pad.number, [])
            if pad.number and many:
                like = min(many, key=lambda one: (one.x - pad.x) ** 2 + (one.y - pad.y) ** 2)
                pad.net, pad.pin_kind, pad.pin_name = like.net, like.pin_kind, like.pin_name
        board.footprints[next(n for n, one in enumerate(board.footprints) if one is old)] = new
    if any(sheet.symbols for sheet in design.schematic.sheets.values()):
        names = {one.uid for one in those}
        for change in sync.schematic_from_board(design).of("footprint"):
            if change.uid in names:
                change.do()
    board_ops.stale(design)
    return [one.uid for one in those]


def _listed(numbers):
    many = sorted(numbers, key=lambda n: (not n.isdigit(), int(n) if n.isdigit() else 0, n))
    if len(many) > 8:
        return tr("{names} and {count} more", names=", ".join(many[:8]), count=len(many) - 8)
    return ", ".join(many) if many else tr("none", about="no pins")


