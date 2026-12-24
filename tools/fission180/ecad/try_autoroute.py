#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The autorouter on real boards: takes away all their tracks and vias and routes them anew.

    python3 tools/fission180/ecad/try_autoroute.py 60 .fission180-cache/ecad/corpus/demo-ecc83 ...   (seconds each, boards or folders)

"--kicad" first: KiCad's own DRC judges the board before and after too (kicad_run.py). "--fanout": before that, every surface pad
of the part with the most pads gets a via (tidy.fanout), and is judged with the rest.

Prints how many connections it made beside what people drew, and every rule broken that was not broken before (none is right)."""

import pathlib
import sys
import tempfile
import time
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "src/Mod/Fission180"))
from fission180.ecad import autoroute, connect, drc, pour, tidy  # noqa: E402
from fission180.ecad.kicad import project  # noqa: E402


def errors(design):
    return Counter(one.rule for one in drc.check(design) if one.severity == "error" and one.rule != "unconnected_items")


def judged_by_kicad(design):
    """Counter of (rule, severity) and the findings, of the board saved as a KiCad project."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import kicad_run

    with tempfile.TemporaryDirectory() as folder:
        project.save_project(design, folder)
        found = kicad_run.drc(next(pathlib.Path(folder).glob("*.kicad_pcb")))["findings"]
    return Counter(one["type"] for one in found), found


def main():
    bad, args = 0, sys.argv[1:]
    options = {one for one in args if one.startswith("--")}
    args = [one for one in args if one not in options]
    for text in args[1:]:
        path = pathlib.Path(text)
        path = path if path.is_file() else sorted(path.rglob("*.kicad_pcb"))[0]
        design, _report = project.open_project(path)
        board = design.board
        had = len(board.tracks), len(board.vias)
        board.tracks.clear()
        board.vias.clear()
        pour.fill(design)
        before, wanted = errors(design), connect.Connections(board).open_count
        if "--kicad" in options:
            by_kicad, _found = judged_by_kicad(design)
        if "--fanout" in options:
            part = max(board.footprints, key=lambda fp: len(tidy.pads_of(design, [fp.uid])))
            pads = tidy.pads_of(design, [part.uid])
            print("%s: %s: %s" % (path.stem, part.reference, tidy.fanout(design, pads).words() if pads else "no surface pads to fan out"))
        begun = time.time()
        done = autoroute.route(design, seconds=float(args[0]))
        left = connect.Connections(board).open_count
        broken = errors(design) - before
        bad += bool(broken)
        print("%s: %d layers, %d connections (people drew %d tracks and %d vias). Joined %d with %d tracks and %d vias in %.0f s%s. Rules broken: %s" % (
            path.stem, len(board.copper), wanted, *had, wanted - left, len(board.tracks), len(board.vias), time.time() - begun,
            ", %d nets thinner than their class" % len(done.narrower) if done.narrower else "", dict(broken) or "none"), flush=True)  # fmt: skip
        if "--kicad" in options:
            now, found = judged_by_kicad(design)
            more = now - by_kicad
            bad += bool(more)
            print("  KiCad's DRC: rules broken that were not before: %s" % (dict(more) or "none"), flush=True)
            for rule in more:
                for one in [one for one in found if one["type"] == rule][:3]:
                    print("    %s: %s" % (rule, "; ".join("%s at %.2f, %.2f" % (i["text"], i["x"], i["y"]) for i in one["items"])))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
