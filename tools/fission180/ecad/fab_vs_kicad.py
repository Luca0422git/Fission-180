#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Our drill, position and BOM files beside kicad-cli's, for real boards.

    python3 tools/fission180/ecad/fab_vs_kicad.py [--version 9|10] [--only drill,pos,bom] board.kicad_pcb ...

Drill: the same holes and slots with the same tool in the same file (plated, not plated, each pair of layers of blind and
buried vias), to a micrometre. Positions: the same parts with the same numbers. BOM: the same groups from the schematic
beside the board. Prints a line for each part of each board and up to six differences; ends with 1 when there is one.
(The Gerber layers: compare_gerbers.py.)"""

import argparse
import collections
import csv
import io
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "src/Mod/Fission180"), str(HERE)]

import kicad_run as kicad  # noqa: E402

from fission180.ecad import bom, drill, positions  # noqa: E402
from fission180.ecad.kicad import pcb, sch  # noqa: E402
from fission180.ecad.model import Design  # noqa: E402


def excellon(text):
    """Counter of (diameter, x, y) and (diameter, x, y, x2, y2) in whole micrometres."""
    scale = 25400.0 if re.search(r"^INCH", text, re.M) else 1000.0
    tools = {int(m[1]): float(m[2]) * scale for m in re.finditer(r"^T(\d+)C([\d.]+)", text, re.M)}
    found, now, at, down, body = collections.Counter(), None, None, None, text.split("\n%\n", 1)[-1]
    for line in body.split("\n"):
        tool = re.fullmatch(r"T(\d+)", line.strip())
        if tool:
            now = tools.get(int(tool[1]))
            continue
        spots = [
            (round(float(x) * scale), round(float(y) * scale)) for x, y in re.findall(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
        ]
        if "G85" in line:
            a, b = sorted(spots)
            found[(round(now),) + a + b] += 1
        elif line.startswith("G00"):
            at = spots[0]
        elif line.startswith("M15"):
            down = at
        elif line.startswith("G01") and down:
            a, b = sorted([down, spots[0]])
            found[(round(now),) + a + b] += 1
            down = at = spots[0]
        elif line.startswith("X"):
            found[(round(now),) + spots[0]] += 1
    return found


def _near(ours, theirs, reach=1):
    """What is left on each side when equal things, and those a micrometre apart, are taken away."""
    first, second = list((ours - theirs).elements()), list((theirs - ours).elements())
    for one in list(first):
        for other in second:
            if len(one) == len(other) and all(abs(a - b) <= reach for a, b in zip(one, other)):
                first.remove(one)
                second.remove(other)
                break
    return first, second


def _pair_name(name, text):
    """KiCad calls the file of a blind or buried pair "-front-in1", we call it "-L1-L2": the pair in the file decides."""
    pair = re.search(r"TF\.FileFunction,Plated,(\d+),(\d+),(?:Blind|Buried)", text)
    return "-L%s-L%s.drl" % pair.groups() if pair else name


def compare_drill(design, path, version):
    mine = {name.replace(design.name, "", 1): text for name, text in drill.files(design).items() if name.endswith(".drl")}
    with tempfile.TemporaryDirectory() as folder:
        made = kicad.drill(path, folder, version)
        theirs = {one.name.replace(path.stem, "", 1): one.read_text() for one in made}
        theirs = {_pair_name(name, text): text for name, text in theirs.items()}
    out, count = [], 0
    for name in sorted(set(mine) | set(theirs)):
        a, b = excellon(mine.get(name, "")), excellon(theirs.get(name, ""))
        count += sum(b.values())
        only, missing = _near(a, b)
        if name not in mine or name not in theirs:
            if a or b:
                out.append("%s: only %s has this file" % (name, "KiCad" if name in theirs else "ours"))
        if only or missing:
            out.append("%s: only ours %s, only KiCad %s" % (name, only[:4], missing[:4]))
    return "%d holes in %d files" % (count, len(theirs)), out


def compare_positions(design, path, version):
    mine = list(csv.DictReader(io.StringIO(positions.text(design, positions.Options(safe=False)))))
    theirs = kicad.pos(path, version)

    def key(row):
        return (row["Ref"], row["Val"], row["Package"], row["Side"]) + tuple(
            round(float(row[name]), 4) + 0.0 for name in ("PosX", "PosY", "Rot")
        )

    a, b = collections.Counter(map(key, mine)), collections.Counter(map(key, theirs))
    out = ["only ours %s" % (one,) for one in (a - b)] + ["only KiCad %s" % (one,) for one in (b - a)]
    return "%d parts" % len(theirs), out


def compare_bom(path, version):
    folder = path.parent
    root = path.with_suffix(".kicad_sch")
    if not root.exists():
        return "no schematic beside it", None  # (nothing was compared)

    class Files:
        def get(self, name):
            one = folder / name
            return one.read_text("utf-8") if one.exists() else None

    design = Design(name=path.stem)
    design.schematic = sch.read(Files(), root.name, path.stem)
    options = bom.Options(preset="kicad", safe=False)
    mine = list(csv.DictReader(io.StringIO(bom.text(design, options))))
    fields = ["Reference", "Value", "Footprint", "${QUANTITY}", "${DNP}"]
    # (fitted and unfitted parts on lines of their own, as we do it: a list to buy from needs that)
    theirs = kicad.bom(root, version, fields=fields, group=("Value", "Footprint", "${DNP}"))

    def names(text):
        return tuple(sorted(text.split(",")))

    a = collections.Counter((names(r["Refs"]), r["Value"], r["Footprint"], r["Qty"], bool(r["DNP"])) for r in mine)
    b = collections.Counter(
        (names(r["Reference"]), r["Value"], r["Footprint"], r["${QUANTITY}"], bool(r["${DNP}"])) for r in theirs
    )
    out = ["only ours %s" % (one,) for one in (a - b)] + ["only KiCad %s" % (one,) for one in (b - a)]
    return "%d lines" % len(theirs), out


def main(argv):
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("boards", nargs="+", type=Path)
    ask.add_argument("--version", type=int, default=kicad.DEFAULT)
    ask.add_argument("--only", default="drill,pos,bom")
    given = ask.parse_args(argv)
    tally = collections.Counter()
    for path in given.boards:
        path = path.resolve()
        design = Design(name=path.stem)
        design.board = pcb.read(path.read_text("utf-8"))
        for what in given.only.split(","):
            try:
                if what == "bom":
                    size, found = compare_bom(path, given.version)
                else:
                    size, found = {"drill": compare_drill, "pos": compare_positions}[what](design, path, given.version)
            except kicad.KiCadError as error:
                size, found = "KiCad: %s" % str(error).strip()[-200:], None
            said = "NOT COMPARED" if found is None else "%d differences" % len(found) if found else "same"
            tally[said if found is None or not found else "different"] += 1
            print("%-28s %-6s %-26s %s" % (path.stem[:28], what, size, said))
            for one in (found or [])[:6]:
                print("      " + one[:300])
        sys.stdout.flush()
    print(", ".join("%s: %d" % one for one in sorted(tally.items())))
    return 1 if tally["different"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
