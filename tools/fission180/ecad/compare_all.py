#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's electronics against KiCad on every real design of the corpus: every difference, with its cause.

    python3 tools/fission180/ecad/compare_all.py                 a minute's worth of what is new or has changed
    python3 tools/fission180/ecad/compare_all.py --minutes 10    longer; run it again until it says that nothing is left
        name ...          only these designs (corpus.py list)
        --only drc,erc    only these steps (STEPS below)
        --again           also what has not changed
        --show 10         prints the findings of what it does, so many of each kind
        --sum             does nothing new: only writes the two files below from what is known

It writes compare_all.json (each design and step: how many things are the same, the kinds of differences, one example of
each) and the tables in docs/fission180/dev/tracks/electronics-vs-kicad.md. The comparisons themselves are those of
compare_netlist.py, compare_erc.py, compare_drc.py, compare_gerbers.py, fab_vs_kicad.py, board_through.py and
kicad_files.py. KiCad's side comes from baseline.py and the kept answers of kicad_run.py, so KiCad only runs for what it
has not been asked yet.

The cause of a kind of difference stands in compare_causes.json. A difference without one is "not looked into". What could
not be compared says why, and is never counted as the same.

All findings in full: .fission180-cache/ecad/compare/<design>-<step>.json. An answer is kept until our code that it depends
on (found by following the imports) or the design changes."""

import argparse
import ast
import collections
import concurrent.futures
import fcntl
import functools
import hashlib
import itertools
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MODULE = REPO / "src/Mod/Fission180"
sys.path[:0] = [str(HERE), str(MODULE)]

import corpus  # noqa: E402
import kicad_run  # noqa: E402

RESULT = HERE / "compare_all.json"
CAUSES = HERE / "compare_causes.json"
REPORT = REPO / "docs/fission180/dev/tracks/electronics-vs-kicad.md"
KEPT = kicad_run.CACHE / "ecad" / "compare"
LIMIT = 900  # seconds for one step of one design
PIECE = 90  # seconds after which the next one in the line of slot.sh gets its turn
VERSION = 10


class NotCompared(Exception):
    """This step has nothing to say about this design; the text says why."""


def finding(kind, text, place=None, **more):
    return dict({"kind": kind, "text": text[:600], "place": place}, **more)


# -------------------------------------------------------------------------------------------------- the steps
def _schematic(design):
    if design.schematic is None:
        raise NotCompared("the design has no schematic")
    if design.schematic.suffix == ".sch":  # kicad-cli does not read those of KiCad 5: it gets what we made of it
        return _converted(design)
    return design.schematic


def _converted(design):
    """KiCad 5's schematic as Fission 180 saves it, in a folder of its own."""
    import uuid

    from fission180.ecad.kicad import pro, project, sch

    # (the ids that KiCad 5 did not give are the same ones each time, so that KiCad's kept answers fit)
    count, random = itertools.count(0xF15510804000800000000000000000), uuid.uuid4
    uuid.uuid4 = lambda: uuid.UUID(int=next(count))
    try:
        made, _report = project.open_project(design.schematic)
        texts = sch.write(made.schematic)
    finally:
        uuid.uuid4 = random
    folder = KEPT / "kicad5-sch" / design.id
    for name, text in texts.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    root = folder / made.schematic.root
    root.with_suffix(".kicad_pro").write_text(pro.write(made.rules, root.stem), encoding="utf-8")
    return root


def _notes(design):
    return ["KiCad 5's schematic as Fission 180 saves it"] if design.schematic.suffix == ".sch" else []


def netlist(design):
    import compare_netlist

    found, nets, _took = compare_netlist.compare(_schematic(design))
    out = []
    for text in found:
        words = (
            (r"^XML", "a pin on another net (XML netlist)"),
            (r"^net .* is called", "a net with another name"),
            (r"^net .* missing", "a net with other pins"),
            (r"^net .* is not in KiCad", "a net that KiCad does not have"),
            (r"^pin", "what a pin does or is called"),
            (r"^part .* only in our", "a part that KiCad does not have"),
            (r"^part .* only in KiCad", "a part that we do not have"),
            (r"^part", "what a part says"),
        )
        out.append(finding(next(name for start, name in words if re.search(start, text)), text))
    bad = len({one["text"].split(":")[0] for one in out if one["text"].startswith("net ")})
    return {"what": "nets", "same": max(0, nets - bad), "found": out, "notes": _notes(design)}


def erc(design):
    import baseline
    import compare_erc

    path = _schematic(design)
    known = kicad_run.erc(path, VERSION) if path != design.schematic else baseline.load(design).erc
    if known is None:
        raise NotCompared("KiCad gave no ERC report")
    compare_erc.files.kept = lambda folder, path, kind, ask: known
    missing, extra, same, _took = compare_erc.compare(path)
    aside = collections.Counter()
    out = []
    for side, many in (("only KiCad", missing), ("only ours", extra)):
        for one in many:
            rule, level, sheet, things, text, place = one[:6]
            if side == "only KiCad" and rule in set(compare_erc.erc.NOT_CHECKED) | compare_erc.LIBRARIES:
                aside[rule] += 1
            elif side == "only ours" and rule in compare_erc.OURS | compare_erc.LIBRARIES:
                aside[rule + " (only we check it)"] += 1
            else:
                text = "%s (%s) on %s, %s" % (text, level, sheet, " ".join(things))
                if place and side == "only ours":
                    place = [v / 1e6 for v in place]
                out.append(finding("%s: %s" % (rule, side), text, place))
    # Findings are matched by the pins and ids they are about. compare_erc goes by the names alone for a few rules: there
    # the place has to be one of those that KiCad gives, too.
    by_name = set(compare_erc.NAMES) | {"endpoint_off_grid", "net_not_bus_member"}
    spots = collections.defaultdict(set)
    for one in known:
        spots[one["type"]] |= {(round(item["x"], 2), round(item["y"], 2)) for item in one["items"]}
    seen, moved = {(one[0], one[5]) for one in extra}, 0
    for one in compare_erc.ours(path)[0]:
        rule, level, sheet, _things, text, place = one[:6]
        if rule not in by_name or place is None or not spots[rule] or (rule, place) in seen:
            continue
        seen.add((rule, place))
        if rule == "endpoint_off_grid" and not text.startswith("Pin"):
            continue  # a wire has an id; KiCad gives its beginning, we the end that is off the grid
        x, y = (value / 1e6 for value in place)
        near = [(abs(x - a), abs(y - b)) for a, b in spots[rule]]
        if rule == "net_not_bus_member":  # (KiCad gives one end of the short slanting piece at the bus, we the other)
            near += [(abs(a - 2.54), abs(b - 2.54)) for a, b in near]
        if not any(a < 0.02 and b < 0.02 for a, b in near):
            moved += 1
            text = "%s (%s) on %s" % (text, level, sheet)
            out.append(finding("%s: KiCad names another place" % rule, text, [x, y]))
    return {"what": "findings", "same": max(0, same - moved), "found": out, "aside": aside, "notes": _notes(design)}


@functools.cache
def _design(path):
    """The board with its rules, as a Design: those of the project beside it, or (KiCad 5) those in the board's own file."""
    from fission180.ecad import model
    from fission180.ecad.kicad import pcb, pro

    made = model.new_design(path.stem)
    found = pcb.load(path.read_text(encoding="utf-8"))
    made.board = found.board
    project, custom = path.with_suffix(".kicad_pro"), path.with_suffix(".kicad_dru")
    if project.exists():
        made.rules = pro.read(project.read_text(encoding="utf-8"))
    elif found.rules:
        made.rules = found.rules
    if custom.exists():
        made.rules.custom = custom.read_text(encoding="utf-8")
    return made


def _any_board(design, notes):
    """The Design of a board; of one that is older than KiCad 5, KiCad 10's save of it."""
    from fission180.ecad.kicad.mod import BoardFileError

    try:
        return _design(design.board)
    except BoardFileError:
        notes.append("KiCad 4 or older, which we do not open: KiCad 10's save of the board, with a new design's rules")
        made = _design(design.new_board)
        made.name = design.board.stem
        return made


def drc(design):
    import baseline
    import compare_drc

    board, notes = design.board, []
    made = _any_board(design, notes)
    if design.board.with_suffix(".kicad_pro").exists():
        known = baseline.load(design).drc
        if known is None:
            raise NotCompared("KiCad gave no DRC report")
    else:
        # KiCad 5 gave its tracks no ids, so no finding could be told from the next: take KiCad 10's own save of the board
        # and the rules that stood in the old file.
        from fission180.ecad.kicad import pro

        folder = KEPT / "kicad5" / design.id
        folder.mkdir(parents=True, exist_ok=True)
        board = folder / design.board.name
        board.write_bytes(design.new_board.read_bytes())
        board.with_suffix(".kicad_pro").write_text(pro.write(made.rules, board.stem), encoding="utf-8")
        known, made = kicad_run.drc(board, libraries=False), _design(board)
        notes.append("KiCad 5's board as KiCad 10 saves it, with its old rules")
    known = known["findings"] + known["unconnected"]
    compare_drc.load, compare_drc.theirs = lambda _path: made, lambda *_args, **_more: known
    answer = compare_drc.compare(board, VERSION)
    out, same = [], 0
    for rule, one in answer["rules"].items():
        same += one["both"] + one.get("renamed", 0)
        if not one["cut"]:
            out += [
                finding(
                    rule + ": only ours",
                    "%s %s %s" % (f.text, f.layer, " ".join(f.items)),
                    f.place and [v / 1e6 for v in f.place],
                )
                for f in one["ours"]
            ]
        for f in one["theirs"]:
            things = " | ".join("%s %s" % (item["text"], item["uuid"]) for item in f["items"])
            place = [f["items"][0]["x"], f["items"][0]["y"]] if f["items"] else None
            side = ": only KiCad"
            asked = re.search(r"([\d.]+) mm; actual (-?[\d.]+) mm", f["text"])
            if asked and 0 <= float(asked[1]) - float(asked[2]) < 0.0005:
                side += ", by less than 0.0005 mm"
            out.append(finding(rule + side, "%s | %s" % (f["text"], things), place))
    nets = answer["nets"].get("unconnected_items")
    if nets:
        same += nets["theirs"]
        for net, (a, b) in nets["nets"].items():
            same -= max(0, b - a)
            text = "%s: %d ways missing here, KiCad says %d" % (net or "(no net)", a, b)
            out.append(finding("unconnected_items: another number", text))
    cut = [rule for rule, one in answer["rules"].items() if one["cut"]]
    notes += answer["notes"]
    if cut:
        notes.append("KiCad stops at 199 findings of a rule (%s): more of ours are not counted" % ", ".join(cut))
    return {"what": "findings", "same": same, "found": out, "aside": answer["skipped"], "notes": notes}


def _kind_of(layer):
    ends = {
        "Cu": "copper",
        "Mask": "solder mask",
        "Paste": "paste",
        "SilkS": "silkscreen",
        "Cuts": "outline",
        "CrtYd": "courtyard",
        "Fab": "drawing",
    }
    return ends.get(layer.split(".")[-1], "other layers")


class _Pieces:
    """A Gerber layer cut into its pieces, so that a small part of it is drawn without the rest."""

    def __init__(self, layer):
        self.layer, self.made = layer, None

    def near(self, box):
        """Those that reach into the box (nm), as a layer that raster.draw takes."""
        if self.made is None:
            self.made = []
            for item in self.layer.items:
                areas = item.polygons()
                spots = [spot for rings in areas for ring in rings for spot in ring]
                if spots:
                    xs, ys = zip(*spots)
                    bounds = min(xs), min(ys), max(xs), max(ys)
                    self.made.append((bounds, SimpleNamespace(dark=item.dark, polygons=lambda areas=areas: areas)))
        left, low, right, high = box
        return SimpleNamespace(
            items=[one for b, one in self.made if b[0] <= right and b[2] >= left and b[1] <= high and b[3] >= low]
        )


LETTERS = "the shape of a letter"


def _letters(place, boxes, sides):
    """Is all that differs at a place of compare_gerbers within texts (boxes in nm, y down) and a little room around them?
    "": no; else what kind of letters."""
    import numpy
    import raster

    step = 10_000
    wide, high = (round(place[side] * 5e5) + 2 * step for side in ("wide", "high"))
    x, y = round(place["x"] * 1e6), round(place["y"] * 1e6)
    area = [x - wide, y - high, x + wide, y + high]
    frame = raster.Frame(area, step)
    zone, fonts = frame.empty(), False
    for left, top, right, bottom, size, face in boxes:
        # (another font may make a text twice as wide)
        more = round(max(1.5 * size, right - left, bottom - top) if face else 0.45 * size)
        columns = [int(numpy.clip((v - frame.x) // frame.step, 0, frame.columns)) for v in (left - more, right + more)]
        rows = [int(numpy.clip((v - frame.y) // frame.step, 0, frame.rows)) for v in (-bottom - more, -top + more)]
        if columns[0] < columns[1] and rows[0] < rows[1]:
            zone[rows[0] : rows[1], columns[0] : columns[1]] = True
            fonts = fonts or bool(face)
    if not zone.any():
        return ""
    if not zone.all():
        one, two = (raster.draw(side.near(area), frame) for side in sides)
        off = one & ~raster.grown(two, 2) if place["in"] == "A" else two & ~raster.grown(one, 2)
        if (off & ~zone).any():
            return ""
    return "a font of the computer" if fonts else LETTERS


def _texts(boxes, theirs, layer):
    """Our letters are drawn by us, KiCad's are its own: the strokes differ. But each text has to be there, as big, and
    at the same place."""
    from fission180.ecad import gerber_read

    out = []
    strokes = [
        (min(x, x2), min(-y, -y2), max(x, x2), max(-y, -y2))
        for x, y, x2, y2 in ((*one.start, *one.end) for one in theirs.items if isinstance(one, gerber_read.Stroke))
    ]
    for box in boxes:
        left, top, right, bottom, size, face = box
        if face:
            continue  # another font has another width
        # (less room than what counts as off: a neighbour that gets in does no harm, a text that moved falls short)
        more = 0.2 * size
        near = [
            one for one in strokes
            if left - more <= one[0] and one[2] <= right + more and top - more <= one[1] and one[3] <= bottom + more
        ]  # fmt: skip
        spot = [(left + right) / 2e6, (top + bottom) / 2e6]
        if not near:
            areas = [one for one in theirs.items if not isinstance(one, (gerber_read.Stroke, gerber_read.Flash))]
            if not areas:
                out.append(
                    finding(
                        "%s: a text only ours" % _kind_of(layer), "%s: a text %.2f mm high" % (layer, size / 1e6), spot
                    )
                )
            continue
        ends = [f(one[n] for one in near) for n, f in enumerate((min, min, max, max))]
        off = max(abs(a - b) for a, b in zip(ends, box[:4]))
        if off > 0.25 * size:
            text = "%s: a text %.2f mm high, its edges off by up to %.3f mm" % (layer, size / 1e6, off / 1e6)
            out.append(finding("%s: a text at another place or size" % _kind_of(layer), text, spot, area=off / 1e6))
    return out


def gerbers(design):
    """Our Gerber of every layer that KiCad plotted, as pictures: what is off by more than 0.02 mm."""
    import baseline
    import compare_gerbers

    from fission180.ecad import gerber, gerber_read

    theirs = {path.name: path for path in baseline.load(design).gerbers if path.suffix != ".gbrjob"}
    if not theirs:
        raise NotCompared("KiCad plotted nothing")
    notes = []
    mine = _any_board(design, notes)
    names = list(mine.board.copper) + ["%s.%s" % (side, kind) for side in "FB" for kind in
                                       ("Adhes", "Paste", "SilkS", "Mask", "CrtYd", "Fab")]  # fmt: skip
    names += ["Dwgs.User", "Cmts.User", "Eco1.User", "Eco2.User", "Edge.Cuts", "Margin"]
    names += ["User.%d" % number for number in range(1, 46)]
    called = {gerber.file_name(design.board.stem, layer, None, mine.board): layer for layer in names}
    for layer in names:  # (KiCad 10 names the files of a KiCad 5 board by the old short names)
        old = "%s-%s.%s" % (design.board.stem, layer.replace(".", "_"), gerber.extension(layer))
        called.setdefault(old, layer)
    options = gerber.Options()
    boxed = set()  # those of `letters` that are cut out of a box
    letters = []  # (left, top, right, bottom, size, font) of every text of the layer in hand

    class Layers(gerber.Layers):
        silent = False

        def letters(self, text, style, *more, **others):
            if self.silent:
                return []
            ops = super().letters(text, style, *more, **others)
            cut = others.get("knockout") or any(getattr(one, "knockout", False) for one in more)
            spots = [spot for op in ops for spot in (op.points or [q for ring in op.rings for q in ring])]
            if spots:
                xs, ys = zip(*spots)
                letters.append((min(xs), min(ys), max(xs), max(ys), max(style.width, style.height), style.face))
                if cut:  # (cut out of a box: no strokes to look for, and the box shows in the picture)
                    boxed.add(letters[-1])
            return ops

    layers = Layers(mine, options)
    out, same, facts = [], 0, {}
    with tempfile.TemporaryDirectory(prefix="fission180-compare-") as folder:
        for name, path in theirs.items():
            layer = called.get(name)
            if layer is None:
                out.append(finding("a file name of KiCad's that we do not use", name))
                continue
            if name != gerber.file_name(design.board.stem, layer, None, mine.board):
                out.append(
                    finding(
                        "another name of a file",
                        "%s, ours: %s" % (name, gerber.file_name(design.board.stem, layer, None, mine.board)),
                    )
                )
            ours = Path(folder) / name
            letters.clear()
            boxed.clear()
            ours.write_text(gerber.layer_file(mine, layer, options, layers), encoding="utf-8")
            boxes = list(letters)
            sides = [gerber_read.read_file(one) for one in (ours, path)]
            answer = compare_gerbers.compare(*sides)
            out += _texts([one for one in boxes if one not in boxed], sides[1], layer)
            wide = max((min(p["wide"], p["high"]) for p in answer.places), default=0)
            facts[layer] = {
                "mm2": [round(answer.area_a, 3), round(answer.area_b, 3)],
                "off": [round(answer.only_a, 4), round(answer.only_b, 4)],
                "widest": round(wide, 3),
            }
            for text in answer.problems:
                out.append(finding("our reader did not understand a line", "%s: %s" % (layer, text)))
            same += answer.same and not answer.problems
            if boxes and _kind_of(layer) in ("copper", "solder mask", "paste", "outline"):
                # whatever of ours is no text must be there in KiCad's, also under a text
                layers.silent = True
                ours.write_text(gerber.layer_file(mine, layer, options, layers), encoding="utf-8")
                layers.silent = False
                bare = compare_gerbers.compare(gerber_read.read_file(ours), sides[1])
                for place in bare.places:
                    if place["in"] == "A":
                        text = "%s: %.4f mm2 beside a text" % (layer, place["area"])
                        spot = [place["x"], -place["y"]]
                        out.append(finding("%s: only ours" % _kind_of(layer), text, spot, area=place["area"]))
            pieces = [_Pieces(one) for one in sides]
            for place in answer.places:
                side = "only ours" if place["in"] == "A" else "only KiCad"
                text = "%s: %.4f mm2 in %.3f x %.3f mm" % (layer, place["area"], place["wide"], place["high"])
                more = {"area": place["area"], "layer": layer}
                side = _letters(place, boxes, pieces) or side
                out.append(finding("%s: %s" % (_kind_of(layer), side), text, [place["x"], -place["y"]], **more))
    return {"what": "layers", "same": same, "found": out, "facts": facts, "of": len(theirs), "notes": notes}


def _plain_board(design):
    from fission180.ecad import model

    made = model.Design(name=design.board.stem)
    read = _any_board(design, [])
    made.board, made.rules = read.board, read.rules
    return made


def drill(design):
    import fab_vs_kicad

    said, found = fab_vs_kicad.compare_drill(_plain_board(design), design.board, VERSION)
    number = int(re.search(r"\d+", said).group())
    out = [finding("a file only one side has" if "has this file" in one else "holes", one) for one in found]
    return {"what": "holes", "same": number if not out else 0, "found": out, "notes": [] if not out else [
        "with a difference the holes that are the same are not counted"]}  # fmt: skip


def positions(design):
    import fab_vs_kicad

    said, found = fab_vs_kicad.compare_positions(_plain_board(design), design.board, VERSION)
    number = int(re.search(r"\d+", said).group())
    return _rows(found, number, "parts", ("reference", "value", "package", "side", "x", "y", "turn"))


def bom(design):
    import fab_vs_kicad

    said, found = fab_vs_kicad.compare_bom(_schematic(design).with_suffix(".kicad_pcb"), VERSION)
    number = re.match(r"\d+", said)
    if not number:
        raise NotCompared(said)
    return _rows(found, int(number.group()), "lines", ("references", "value", "footprint", "quantity", "not fitted"))


def _rows(found, number, what, columns):
    """'only ours (...)' and 'only KiCad (...)' of one table: rows with the same first column belong together."""
    sides = {"ours": collections.defaultdict(list), "KiCad": collections.defaultdict(list)}
    for text in found:
        side, row = re.match(r"only (ours|KiCad) (.*)", text, re.S).groups()
        row = ast.literal_eval(row)
        sides[side][row[0]].append(row)
    out = []
    for name in sorted(set(sides["ours"]) | set(sides["KiCad"]), key=str):
        a, b = sides["ours"].get(name, []), sides["KiCad"].get(name, [])
        for one, two in zip(a, b):
            off = [column for column, x, y in zip(columns, one, two) if x != y]
            out.append(finding("another " + ", ".join(off), "%s here, KiCad says %s" % (one, two)))
        out += [finding("a row only ours", str(row)) for row in a[len(b) :]]
        out += [finding("a row only KiCad's", str(row)) for row in b[len(a) :]]
    lost = sum(map(len, sides["KiCad"].values()))
    return {"what": what, "same": number - lost, "found": out}


def board_through(design):
    """The board read and written by us: KiCad makes the same DRC, Gerber, drill and position files of it."""
    import board_through as through

    older = []
    _any_board(design, older)  # (says so when it takes KiCad 10's save, because we do not open the board itself)
    said, notes = through.compare(design.new_board if older else design.board, VERSION)
    out = [
        finding("DRC" if one.startswith("DRC") else re.sub(r".*[-/]", "", one.split(":")[0]).split(".")[0], one)
        for one in said
        if not one.startswith(("(", "    "))
    ]
    more = [one.strip() for one in said if one.startswith("    ")]
    for one in out:
        if one["kind"] == "DRC":
            one["text"] = " ".join([one["text"]] + more)[:600]
    return {
        "what": "boards",
        "same": int(not out),
        "found": out,
        "notes": older + notes + [s for s in said if s[:1] == "("],
    }


def schematic_through(design):
    """The schematic read and written by us: nothing is missing, KiCad finds the same netlist and ERC."""
    import kicad_files

    if design.schematic and design.schematic.suffix == ".sch":
        # KiCad 5's: is each pad on the net that the project's own board says (KiCad 5 took them from this schematic)?
        import compare_old

        answer = compare_old.compare(design.schematic, str(design.new_board))
        out = [
            finding("another net than on the board", "%s on the board is here %s" % (net, ours))
            for net, ours in answer["differ"]
        ]
        notes = ["KiCad 5's schematic: %d of %d nets are as on the board" % (answer["same"], answer["nets"])]
        return {"what": "schematics", "same": int(not out), "found": out, "notes": notes + answer["notes"]}
    answer = kicad_files.check_schematic(_schematic(design))
    out = [finding("a piece of the file " + one.split(": ")[1], one) for one in answer["lost"]]
    if answer["netlist"]:
        out.append(finding("KiCad's netlist", answer["netlist"]))
    lines = answer["erc"].split("\n")
    for line in lines if len(lines) == 1 else [lines[0].split(": ", 1)[1]] + lines[1:]:
        if line:  # ("+ rule severity sheet [things]", or without a sign where one took another's place)
            out.append(finding("KiCad's ERC: " + line.strip().lstrip("+- ").split(" ")[0], line.strip()))
    if not answer["same"]:
        out.append(finding("read again it is not the same", design.schematic.name))
    return {"what": "schematics", "same": int(not out), "found": out, "notes": answer["notes"]}


STEPS = {
    "netlist": (netlist, "Netlist: which pins are joined, and the parts"),
    "erc": (erc, "ERC: the check of the schematic"),
    "drc": (drc, "DRC: the check of the board"),
    "gerbers": (gerbers, "Gerber files: the picture of each layer"),
    "drill": (drill, "Drill files: every hole"),
    "positions": (positions, "Position file: where each part goes"),
    "bom": (bom, "Parts list (BOM)"),
    "board": (board_through, "The board saved by us: KiCad sees the same board"),
    "schematic": (schematic_through, "The schematic saved by us: KiCad sees the same schematic"),
}
USES = {  # the comparing scripts each step is made of (their imports are followed from there)
    "netlist": ["compare_netlist"],
    "erc": ["compare_erc"],
    "drc": ["compare_drc"],
    "gerbers": ["compare_gerbers"],
    "drill": ["fab_vs_kicad"],
    "positions": ["fab_vs_kicad"],
    "bom": ["fab_vs_kicad"],
    "board": ["board_through"],
    "schematic": ["kicad_files", "compare_old"],
}
BOARD = [MODULE / "fission180/ecad/kicad" / name for name in ("pcb.py", "pro.py")]
MORE = {"gerbers": [MODULE / "fission180/ecad/gerber.py"] + BOARD, "drc": BOARD, "drill": BOARD, "positions": BOARD}
# asking KiCad and fetching designs: a change there does not change an answer
QUIET = {"kicad_run", "kicad_image", "corpus", "baseline"}


# ----------------------------------------------------------------------------------------- what has not changed
@functools.cache
def _imports(path):
    """The files of ours that a file imports, also inside its functions."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.Import):
            names = [(HERE, one.name) for one in node.names] + [(MODULE, one.name) for one in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = path.parents[node.level - 1] if node.level else MODULE
            inner = (node.module or "").replace(".", "/")
            names = [(base / inner, one.name) for one in node.names]
            names += [(base, node.module)] if node.module else []
            names += [(HERE, node.module)] if node.module and not node.level else []
        for folder, name in names:
            if name.split(".")[0] in QUIET:
                continue
            for one in (folder / (name.replace(".", "/") + ".py"), folder / name.replace(".", "/") / "__init__.py"):
                if one.is_file():
                    found.add(one)
    return found


@functools.cache
def _code(step):
    todo = [HERE / (name + ".py") for name in USES[step]] + MORE.get(step, [])
    seen = set()
    while todo:
        path = todo.pop()
        if path not in seen:
            seen.add(path)
            todo += _imports(path)
    mark = hashlib.sha256()
    for path in sorted(seen):
        mark.update(path.read_bytes())
    # of this file only the step itself (and what it calls here) counts
    text = Path(__file__).read_text(encoding="utf-8")
    for node in ast.parse(text).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in (
            STEPS[step][0].__name__,
            "_rows",
            "finding",
            "_schematic",
            "_converted",
            "_texts",
            "_letters",
            "_Pieces",
            "_design",
            "_any_board",
            "_plain_board",
        ):
            mark.update(ast.unparse(node).encode())
    return mark.hexdigest()


def key(design, step):
    mark = hashlib.sha256(_code(step).encode())
    said = {k: v for k, v in design.entry.items() if k != "counts"}
    mark.update(json.dumps(said, sort_keys=True).encode())
    return mark.hexdigest()[:20]


def _file(name, step):
    return KEPT / ("%s-%s.json" % (name, step))


def known(name, step):
    try:
        return json.loads(_file(name, step).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# -------------------------------------------------------------------------------------------------- doing them
def one_step(name, step):
    """In a process of its own: does it and keeps the answer."""
    from fission180.ecad.kicad import mod

    design = corpus.design(name)
    start = time.monotonic()
    try:
        answer = dict({"state": "compared"}, **STEPS[step][0](design))
    except NotCompared as why:
        answer = {"state": "not compared", "why": str(why)}
    except kicad_run.KiCadError as why:
        answer = {"state": "not compared", "why": "KiCad: " + str(why).strip()[-300:]}
    except mod.BoardFileError as why:
        answer = {"state": "not compared", "why": "Fission 180 does not open it: %s" % why}
    except Exception as why:  # (a fault of ours is a finding, not the end of the list)
        traceback.print_exc()
        answer = {"state": "failed", "why": "%s: %s" % (type(why).__name__, str(why)[:300])}
    answer.update(design=name, step=step, key=key(design, step), seconds=round(time.monotonic() - start, 1))
    _write(name, step, answer)


def _write(name, step, answer):
    KEPT.mkdir(parents=True, exist_ok=True)
    draft = _file(name, step).with_suffix(".new%d" % time.monotonic_ns())
    draft.write_text(json.dumps(answer, default=str, ensure_ascii=False), encoding="utf-8")
    draft.replace(_file(name, step))


def _stop(number):
    """Ends a process of ours and everything it has started (KiCad sits in a process group of its own)."""
    children = collections.defaultdict(list)
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            children[int(stat.read_text().rsplit(")", 1)[1].split()[1])].append(int(stat.parent.name))
        except (OSError, ValueError, IndexError):
            continue
    todo = [number]
    while todo:
        one = todo.pop()
        todo += children[one]
        try:
            os.kill(one, signal.SIGKILL)
        except OSError:
            pass


def work(design, step, limit=LIMIT):
    """The answer; None when `limit` was shorter than LIMIT and did not do: then it is noted as a long one."""
    line = [sys.executable, str(Path(__file__).resolve()), "--one", design.id, step]
    with subprocess.Popen(line, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as run:
        slow = False
        try:
            said, _ = run.communicate(timeout=limit)
        except subprocess.TimeoutExpired:
            slow = True
            _stop(run.pid)
            said, _ = run.communicate()
    if slow and limit < LIMIT:
        _long(design, step).touch()
        return None
    answer = known(design.id, step)
    if slow or run.returncode or answer is None:
        answer = {
            "state": "timed out" if slow else "failed",
            "why": "stopped after %d seconds" % LIMIT if slow else said.strip()[-300:],
            "design": design.id, "step": step, "key": key(design, step), "seconds": LIMIT if slow else 0,
        }  # fmt: skip
        _write(design.id, step, answer)
    return answer


def _long(design, step):
    return KEPT / ("%s-%s.long" % (design.id, step))


# ------------------------------------------------------------------------------------------------ summing it up
WHOSE = {
    "ours": "our bug, to do",
    "wanted": "on purpose",
    "kicad": "KiCad's own oddity",
    "check": "the comparison, not the design",
    "open": "not looked into",
}


def causes():
    return json.loads(CAUSES.read_text(encoding="utf-8")) if CAUSES.exists() else []


def cause_of(listed, name, step, one):
    """(index in the list, whose, text) of one finding: the first entry that fits."""
    for index, cause in enumerate(listed):
        if cause["step"] != step or not re.search(cause.get("kind", ""), one["kind"]):
            continue
        if name in cause.get("designs", [name]) and re.search(cause.get("match", ""), one["text"], re.S):
            return index, cause["whose"], cause["cause"]
    return -1, "open", ""


def summed(designs):
    """compare_all.json: {design: {step: {...}}}, small."""
    listed, out = causes(), {}
    for design in designs:
        name = design.id
        out[name] = {}
        for step in STEPS:
            answer = known(name, step)
            if answer is None:
                continue
            short = {"state": answer["state"]}
            if answer["state"] != "compared":
                short["why"] = answer["why"]
            else:
                kinds = {}
                for one in answer["found"]:
                    index, whose, _text = cause_of(listed, name, step, one)
                    kind = kinds.setdefault("%s [%s]" % (one["kind"], whose), {"count": 0, "cause": index})
                    kind["count"] += 1
                    kind["whose"], kind["kind"] = whose, one["kind"]
                    if one.get("area", 0) > kind.get("area", 0) or "example" not in kind:
                        kind["example"], kind["place"] = one["text"][:180], one["place"]
                        if "area" in one:
                            kind["area"] = one["area"]
                short.update(
                    what=answer["what"], same=answer["same"], of=answer.get("of"), aside=answer.get("aside") or None
                )
                short["kinds"] = [
                    {k: v for k, v in kind.items() if v not in (None, "") and not (k == "cause" and v == -1)}
                    for kind in sorted(kinds.values(), key=lambda kind: -kind["count"])
                ]
                if step == "gerbers":
                    short["widest"] = max((f["widest"] for f in answer["facts"].values()), default=0)
                    short["mm2"] = [round(sum(f["mm2"][n] for f in answer["facts"].values()), 2) for n in (0, 1)]
                    short["off"] = [round(sum(f["off"][n] for f in answer["facts"].values()), 3) for n in (0, 1)]
            if answer["key"] != key(design, step):
                short["older"] = True
            out[name][step] = {k: v for k, v in short.items() if v is not None}
    return out


def _cell(text, most=150):
    text = re.sub(r"\s+", " ", str(text)).replace("|", "/").replace("`", "'")
    return text if len(text) <= most else text[: most - 3] + "..."


def tables(result):
    """The Markdown between the two marks of the report."""
    listed = causes()
    lines = [
        "| What is compared | Designs | without any difference | The same | Different | our bug | on purpose |"
        " KiCad's oddity | the comparison | not looked into |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    compared, letters = collections.Counter(), []
    for step, (_function, title) in STEPS.items():
        done = [steps[step] for steps in result.values() if steps.get(step, {}).get("state") == "compared"]
        compared[step] = len(done)
        count = collections.Counter()
        for row in done:
            for kind in row["kinds"]:
                if LETTERS in kind["kind"]:
                    letters.append(kind["count"])
                else:
                    count[kind["whose"]] += kind["count"]
        what = next((row["what"] for row in done), "")
        cells = [
            title,
            "%d of %d" % (len(done), len(result)),
            sum(all(LETTERS in kind["kind"] for kind in row["kinds"]) for row in done),
        ]
        cells += ["%d %s" % (sum(row["same"] for row in done), what), sum(count.values())]
        lines.append("| " + " | ".join(str(cell) for cell in cells + [count[name] for name in WHOSE]) + " |")
    older = sum(bool(row.get("older")) for steps in result.values() for row in steps.values())
    if letters:
        text = "Left out of the table: %d places in the Gerber files where a letter has another shape (see below: on purpose)."
        lines += ["", text % sum(letters)]
    if older:
        lines += ["", "%d answers are from before the latest change of the code they depend on." % older]
    lines += ["", "### Not compared", ""]
    apart = collections.defaultdict(list)
    for name, steps in result.items():
        for step in STEPS:
            row = steps.get(step, {"state": "not compared", "why": "not run yet"})
            if row["state"] != "compared":
                apart[(step, row["state"], row["why"])].append(name)
    for (step, state, why), names in apart.items():
        lines.append("- %s, %s: %s (%s)" % (step, state, _cell(why), ", ".join(names)))
    lines += ["" if apart else "Nothing.", "### Every kind of difference", ""]
    for step, (_function, title) in STEPS.items():
        rows = collections.OrderedDict()
        for name, steps in result.items():
            for kind in steps.get(step, {}).get("kinds", ()):
                row = rows.setdefault((kind["kind"], kind.get("cause", -1)), {"count": 0, "in": [], "most": -1})
                row["count"] += kind["count"]
                row["in"].append(name)
                row["whose"] = kind["whose"]
                weight = kind.get("area", kind["count"])
                if weight > row["most"]:
                    row.update(most=weight, name=name, example=kind["example"], place=kind.get("place"))
        lines += ["**%s**" % title, ""]
        if not rows:
            lines += [
                "No difference found in what was compared." if compared[step] else "Nothing was compared yet.",
                "",
            ]
            continue
        lines += [
            "| Difference | How many | Designs | Example | Cause | Whose |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for (kind, index), row in sorted(rows.items(), key=lambda one: (one[0][0], -one[1]["count"])):
            spot = " at (%s)" % ", ".join("%.3f" % v for v in row["place"]) if row["place"] else ""
            lines.append("| %s | %d | %d | %s%s: %s | %s | %s |" % (
                _cell(kind), row["count"], len(row["in"]), row["name"], spot, _cell(row["example"]),
                listed[index]["cause"] if index >= 0 else "", WHOSE[row["whose"]]))  # fmt: skip
        lines.append("")
    return "\n".join(lines).strip()


def piece(asked):
    """What is to do, for about a minute. 0: all is done; 1: there is more. In a short place (slot.sh --short, 90 seconds)
    what does not fit is left for a normal one."""
    start = time.monotonic()
    short = asked.place == "short"
    left = 0
    KEPT.mkdir(parents=True, exist_ok=True)
    for step in asked.only.split(","):
        for design in corpus.designs(asked.names):
            old = known(design.id, step)
            if old and old["key"] == key(design, step):
                continue
            if _long(design, step).exists() == short:
                left += not short  # (a normal place waits for what the short ones find to be long)
                continue
            if time.monotonic() - start > (45 if short else PIECE):
                left += 1
                continue
            with open(KEPT / ("%s-%s.lock" % (design.id, step)), "w", encoding="utf-8") as mine:
                try:
                    fcntl.flock(mine, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    continue  # another one is at it
                answer = work(design, step, 82 - (time.monotonic() - start) if short else LIMIT)
                if answer:
                    tell(answer, asked.show)
    return int(bool(left))


MARKS = "<!-- compare_all.py writes from here -->", "<!-- compare_all.py writes to here -->"


def write_down():
    result = summed(corpus.designs(fetch=False))
    lines = ['%s: {\n%s}' % (json.dumps(name), ",\n".join(
        "  %s: %s" % (json.dumps(step), json.dumps(row, ensure_ascii=False)) for step, row in steps.items()))
        for name, steps in result.items()]  # fmt: skip
    RESULT.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    text = REPORT.read_text(encoding="utf-8")
    if MARKS[0] in text:
        before, rest = text.split(MARKS[0], 1)
        after = rest.split(MARKS[1], 1)[1]
        REPORT.write_text(before + MARKS[0] + "\n\n" + tables(result) + "\n\n" + MARKS[1] + after, encoding="utf-8")
    return result


def tell(answer, show):
    line = "%-22s %-10s %6.1f s  " % (answer["design"], answer["step"], answer["seconds"])
    if answer["state"] != "compared":
        print(line + answer["state"].upper() + ": " + answer["why"], flush=True)
        return
    kinds = collections.Counter(one["kind"] for one in answer["found"])
    print(line + "%d %s the same, %d differences" % (answer["same"], answer["what"], len(answer["found"])), flush=True)
    for kind, number in kinds.most_common():
        print("    %5d %s" % (number, kind))
        for one in [one for one in answer["found"] if one["kind"] == kind][:show]:
            print("          %s %s" % (one["text"][:400], one["place"] or ""))


def main(argv):
    if argv[:1] == ["--one"]:
        one_step(*argv[1:3])
        return 0
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--only", default=",".join(STEPS))
    parser.add_argument("--minutes", type=float, default=1)
    parser.add_argument("--place", choices=("short", "normal"), default="normal", help=argparse.SUPPRESS)
    parser.add_argument("--again", action="store_true", help="also what has not changed")
    parser.add_argument("--show", type=int, default=0)
    parser.add_argument("--sum", action="store_true")
    asked = parser.parse_args(argv)
    if os.environ.get("FISSION180_SLOT"):
        return piece(asked)
    if not asked.sum:
        # Others wait for the same three places: take one for about a minute, then stand in line again.
        end = time.monotonic() + 60 * asked.minutes
        if asked.again:
            for step in asked.only.split(","):
                for design in corpus.designs(asked.names):
                    _file(design.id, step).unlink(missing_ok=True)
        mine = [sys.executable, str(Path(__file__).resolve())] + [one for one in argv if one != "--again"]
        slot = str(HERE / "slot.sh")

        def turns(place):
            line = [slot] + (["--short"] if place == "short" else []) + mine + ["--place", place]
            code = 1
            while code and time.monotonic() < end:
                code = subprocess.run(line, check=False).returncode
                if place == "normal" and code and not list(KEPT.glob("*.long")):
                    time.sleep(20)
            return code

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(turns, ("short", "normal")))
        print("nothing is left" if not any(codes) else "there is more to do: run it again")
    write_down()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
