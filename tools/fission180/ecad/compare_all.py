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
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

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
    if design.schematic.suffix == ".sch":
        raise NotCompared("a schematic of KiCad 5: kicad-cli and Fission 180 do not read those")
    return design.schematic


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
    return {"what": "nets", "same": max(0, nets - bad), "found": out}


def erc(design):
    import baseline
    import compare_erc

    path = _schematic(design)
    known = baseline.load(design).erc
    if known is None:
        raise NotCompared("KiCad gave no ERC report")
    compare_erc.files.kept = lambda folder, path, kind, ask: known
    missing, extra, same, _took = compare_erc.compare(path)
    aside = collections.Counter()
    out = []
    for side, many in (("only KiCad", missing), ("only ours", extra)):
        for one in many:
            rule, level, sheet, things, text, place = one
            if side == "only KiCad" and rule in set(compare_erc.erc.NOT_CHECKED) | compare_erc.LIBRARIES:
                aside[rule] += 1
            elif side == "only ours" and rule in compare_erc.OURS | compare_erc.LIBRARIES:
                aside[rule + " (only we check it)"] += 1
            else:
                text = "%s (%s) on %s, %s" % (text, level, sheet, " ".join(things))
                if place and side == "only ours":
                    place = [v / 1e6 for v in place]
                out.append(finding("%s: %s" % (rule, side), text, place))
    return {"what": "findings", "same": same, "found": out, "aside": aside}


@functools.cache
def _design(path):
    """The board with its rules, as a Design: those of the project beside it, or (KiCad 5) those in the board's own file."""
    import compare_drc
    from fission180.ecad.kicad import pcb

    made = compare_drc.load(path)
    if not path.with_suffix(".kicad_pro").exists():
        made.rules = pcb.load(path.read_text(encoding="utf-8")).rules or made.rules
    return made


def drc(design):
    import baseline
    import compare_drc

    from fission180.ecad.kicad.mod import BoardFileError

    board, notes = design.board, []
    try:
        made = _design(board)
    except BoardFileError:  # KiCad 4 or older: KiCad 10's save of it, with the rules of a new design
        made = _design(design.new_board)
        notes.append("the old file's rules could not be read: a new design's rules")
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
            out.append(finding(rule + ": only KiCad", "%s | %s" % (f["text"], things), place))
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


def _inside(place, box):
    """Is a place of compare_gerbers (mm, y up) within a text (nm, y down) and the room around it?"""
    left, top, right, bottom, size = (value / 1e6 for value in box)
    more = 0.35 * size
    x, y, wide, high = place["x"], -place["y"], place["wide"] / 2, place["high"] / 2
    return left - more <= x - wide and x + wide <= right + more and top - more <= y - high and y + high <= bottom + more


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
        left, top, right, bottom, size = box
        more = 0.5 * size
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
        off = max(abs(a - b) for a, b in zip(ends, box))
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
    mine = _design(design.board)
    names = list(mine.board.copper) + ["%s.%s" % (side, kind) for side in "FB" for kind in
                                       ("Adhes", "Paste", "SilkS", "Mask", "CrtYd", "Fab")]  # fmt: skip
    names += ["Dwgs.User", "Cmts.User", "Eco1.User", "Eco2.User", "Edge.Cuts", "Margin"]
    names += ["User.%d" % number for number in range(1, 46)]
    called = {gerber.file_name(design.board.stem, layer, None, mine.board): layer for layer in names}
    options = gerber.Options()
    letters = []  # (left, top, right, bottom, size) of every text of the layer in hand

    class Layers(gerber.Layers):
        def letters(self, text, style, *more, **others):
            ops = super().letters(text, style, *more, **others)
            spots = [spot for op in ops for spot in (op.points or [q for ring in op.rings for q in ring])]
            if spots:
                xs, ys = zip(*spots)
                letters.append((min(xs), min(ys), max(xs), max(ys), max(style.width, style.height)))
            return ops

    layers = Layers(mine, options)
    out, same, facts = [], 0, {}
    with tempfile.TemporaryDirectory(prefix="fission180-compare-") as folder:
        for name, path in theirs.items():
            layer = called.get(name)
            if layer is None:
                out.append(finding("a file name of KiCad's that we do not use", name))
                continue
            ours = Path(folder) / name
            letters.clear()
            ours.write_text(gerber.layer_file(mine, layer, options, layers), encoding="utf-8")
            boxes = list(letters)
            sides = [gerber_read.read_file(one) for one in (ours, path)]
            answer = compare_gerbers.compare(*sides)
            out += _texts(boxes, sides[1], layer)
            wide = max((min(p["wide"], p["high"]) for p in answer.places), default=0)
            facts[layer] = {
                "mm2": [round(answer.area_a, 3), round(answer.area_b, 3)],
                "off": [round(answer.only_a, 4), round(answer.only_b, 4)],
                "widest": round(wide, 3),
            }
            for text in answer.problems:
                out.append(finding("our reader did not understand a line", "%s: %s" % (layer, text)))
            same += answer.same and not answer.problems
            for place in answer.places:
                side = "only ours" if place["in"] == "A" else "only KiCad"
                text = "%s: %.4f mm2 in %.3f x %.3f mm" % (layer, place["area"], place["wide"], place["high"])
                more = {"area": place["area"], "layer": layer}
                if any(_inside(place, box) for box in boxes):
                    side = "the shape of a letter"
                out.append(finding("%s: %s" % (_kind_of(layer), side), text, [place["x"], -place["y"]], **more))
    return {"what": "layers", "same": same, "found": out, "facts": facts, "of": len(theirs)}


def _plain_board(design):
    from fission180.ecad import model

    made = model.Design(name=design.board.stem)
    made.board = _design(design.board).board
    made.rules = _design(design.board).rules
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

    _schematic(design)
    if design.schematic != design.board.with_suffix(".kicad_sch"):
        raise NotCompared("the schematic has another name than the board")
    said, found = fab_vs_kicad.compare_bom(design.board, VERSION)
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

    said, notes = through.compare(design.board, VERSION)
    out = [
        finding("DRC" if one.startswith("DRC") else re.sub(r".*[-/]", "", one.split(":")[0]).split(".")[0], one)
        for one in said
        if not one.startswith(("(", "    "))
    ]
    more = [one.strip() for one in said if one.startswith("    ")]
    for one in out:
        if one["kind"] == "DRC":
            one["text"] = " ".join([one["text"]] + more)[:600]
    return {"what": "boards", "same": int(not out), "found": out, "notes": notes + [s for s in said if s[:1] == "("]}


def schematic_through(design):
    """The schematic read and written by us: nothing is missing, KiCad finds the same netlist and ERC."""
    import kicad_files

    answer = kicad_files.check_schematic(_schematic(design))
    out = [finding("a piece of the file " + one.split(": ")[1], one) for one in answer["lost"]]
    out += [finding("KiCad's " + name, answer[name]) for name in ("netlist", "erc") if answer[name]]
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
    "gerbers": ["compare_drc", "compare_gerbers"],
    "drill": ["compare_drc", "fab_vs_kicad"],
    "positions": ["compare_drc", "fab_vs_kicad"],
    "bom": ["fab_vs_kicad"],
    "board": ["board_through"],
    "schematic": ["kicad_files"],
}
MORE = {"gerbers": [MODULE / "fission180/ecad/gerber.py"]}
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
        if isinstance(node, ast.FunctionDef) and node.name in (
            STEPS[step][0].__name__,
            "_rows",
            "finding",
            "_schematic",
            "_texts",
            "_inside",
            "_design",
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
    design = corpus.design(name)
    start = time.monotonic()
    try:
        answer = dict({"state": "compared"}, **STEPS[step][0](design))
    except NotCompared as why:
        answer = {"state": "not compared", "why": str(why)}
    except kicad_run.KiCadError as why:
        answer = {"state": "not compared", "why": "KiCad: " + str(why).strip()[-300:]}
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


def work(design, step):
    line = [sys.executable, str(Path(__file__).resolve()), "--one", design.id, step]
    try:
        done = subprocess.run(
            ["timeout", str(LIMIT)] + line, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False
        )
    except OSError as why:
        return {"state": "failed", "why": str(why)}
    answer = known(design.id, step)
    if done.returncode or answer is None or answer["key"] != key(design, step):
        slow = done.returncode == 124
        answer = {
            "state": "timed out" if slow else "failed",
            "why": "stopped after %d seconds" % LIMIT if slow else done.stdout.strip()[-300:],
            "design": design.id, "step": step, "key": key(design, step), "seconds": LIMIT if slow else 0,
        }  # fmt: skip
        _write(design.id, step, answer)
    return answer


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
    compared = collections.Counter()
    for step, (_function, title) in STEPS.items():
        done = [steps[step] for steps in result.values() if steps.get(step, {}).get("state") == "compared"]
        compared[step] = len(done)
        count = collections.Counter()
        for row in done:
            for kind in row["kinds"]:
                count[kind["whose"]] += kind["count"]
        what = next((row["what"] for row in done), "")
        cells = [title, "%d of %d" % (len(done), len(result)), sum(not row["kinds"] for row in done)]
        cells += ["%d %s" % (sum(row["same"] for row in done), what), sum(count.values())]
        lines.append("| " + " | ".join(str(cell) for cell in cells + [count[name] for name in WHOSE]) + " |")
    older = sum(bool(row.get("older")) for steps in result.values() for row in steps.values())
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
    """What is to do, for about a minute. 0: all is done; 1: there is more."""
    end = time.monotonic() + PIECE
    left = 0
    for step in asked.only.split(","):
        for design in corpus.designs(asked.names):
            old = known(design.id, step)
            if old and old["key"] == key(design, step):
                continue
            if time.monotonic() > end:
                left += 1
                continue
            KEPT.mkdir(parents=True, exist_ok=True)
            with open(KEPT / ("%s-%s.lock" % (design.id, step)), "w", encoding="utf-8") as mine:
                try:
                    fcntl.flock(mine, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    continue  # another one is at it
                tell(work(design, step), asked.show)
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
    parser.add_argument("--jobs", type=int, default=2, help="so many at once (each takes a place of slot.sh)")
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
        line = [str(HERE / "slot.sh"), sys.executable, str(Path(__file__).resolve())]
        line += [one for one in argv if one != "--again"]

        def turns(_number):
            code = 1
            while code == 1 and time.monotonic() < end:
                code = subprocess.run(line, check=False).returncode
            return code

        with concurrent.futures.ThreadPoolExecutor(asked.jobs) as pool:
            codes = list(pool.map(turns, range(asked.jobs)))
        print("nothing is left" if not any(codes) else "there is more to do: run it again")
    write_down()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
