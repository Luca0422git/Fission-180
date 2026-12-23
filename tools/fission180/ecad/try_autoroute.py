#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The autorouter on real boards: takes away all their tracks and vias and routes them anew.

    python3 tools/fission180/ecad/try_autoroute.py 60 .fission180-cache/ecad/corpus/demo-ecc83 ...   (seconds each, boards or folders)

Prints how many connections it made beside what people drew, and every rule broken that was not broken before (none is right)."""

import pathlib
import sys
import time
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "src/Mod/Fission180"))
from fission180.ecad import autoroute, connect, drc, model, pour  # noqa: E402
from fission180.ecad.kicad import pcb, pro  # noqa: E402


def errors(design):
    return Counter(one.rule for one in drc.check(design) if one.severity == "error" and one.rule != "unconnected_items")


def main():
    bad = 0
    for text in sys.argv[2:]:
        path = pathlib.Path(text)
        path = path if path.is_file() else sorted(path.rglob("*.kicad_pcb"))[0]
        design = model.new_design(path.stem)
        design.board = pcb.read(path.read_text())
        settings = path.with_suffix(".kicad_pro")
        if settings.exists():
            try:
                design.rules = pro.read(settings.read_text())
            except (ValueError, AttributeError) as problem:
                print("  (without its project file: %s)" % problem)
        board = design.board
        had = len(board.tracks), len(board.vias)
        board.tracks.clear()
        board.vias.clear()
        pour.fill(design)
        before, wanted = errors(design), connect.Connections(board).open_count
        begun = time.time()
        done = autoroute.route(design, seconds=float(sys.argv[1]))
        left = connect.Connections(board).open_count
        broken = errors(design) - before
        bad += bool(broken)
        print("%s: %d layers, %d connections (people drew %d tracks and %d vias). Joined %d with %d tracks and %d vias in %.0f s%s. Rules broken: %s" % (
            path.stem, len(board.copper), wanted, *had, wanted - left, len(board.tracks), len(board.vias), time.time() - begun,
            ", %d nets thinner than their class" % len(done.narrower) if done.narrower else "", dict(broken) or "none"), flush=True)  # fmt: skip
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
