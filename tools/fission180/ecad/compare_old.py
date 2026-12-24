#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Schematics of KiCad 5 and older: our nets against the pads of the same project's own board.

    python3 tools/fission180/ecad/compare_old.py FILE.pro... [FILE.pro=FILE.kicad_pcb]

kicad-cli does not open such a schematic, so the board is the witness: its maker took the nets from this schematic with KiCad
itself. "=FILE.kicad_pcb" names another copy of the board, for one of KiCad 4 that a newer KiCad has saved."""

import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src/Mod/Fission180"))
from fission180.ecad import netlist
from fission180.ecad.kicad import pcb, project, sch


def compare(path, board=""):
    """{"notes", "sheets", "parts", "pads", "nets", "same", "linked", "differ": [(the board's net, {our nets: pads})]}"""
    design, report = project.open_project(path)
    if board:
        design.board = pcb.load(Path(board).read_text(encoding="utf-8")).board
    ours = netlist.build(design.schematic).pads
    theirs = {(one.reference, pad.number): pad.net for one in design.board.footprints for pad in one.pads if pad.number and pad.net}
    both = [pin for pin in theirs if pin in ours]
    by_net, by_ours = {}, {}
    for pin in both:
        by_net.setdefault(theirs[pin], collections.Counter())[ours[pin]] += 1
        by_ours.setdefault(ours[pin], set()).add(theirs[pin])
    differ = [(net, dict(found)) for net, found in sorted(by_net.items()) if len(found) > 1 or len(by_ours[next(iter(found))]) > 1]
    places = {
        "/".join([""] + where.split("/")[2:] + [symbol.uid])
        for where, file, _names in sch.paths(design.schematic)
        for symbol in design.schematic.sheets[file].symbols
    }
    parts = {pin[0] for pin in both}
    linked = {one.reference for one in design.board.footprints if one.path in places}
    return {
        "notes": report.notes, "sheets": len(design.schematic.sheets), "parts": len(parts), "pads": len(both), "nets": len(by_net),
        "same": len(by_net) - len(differ), "linked": len(parts & linked), "differ": differ,
    }  # fmt: skip


def main(arguments):
    bad = 0
    for one in arguments:
        path, _sign, board = one.partition("=")
        found = compare(path, board)
        print("%(sheets)d sheets, %(parts)d parts (%(linked)d linked), %(pads)d pads, nets %(same)d of %(nets)d the same" % found, path)
        for net, ours in found["differ"]:
            print("    %s is here %s" % (net, ours))
        bad += len(found["differ"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
