#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The EAGLE import (fission180/ecad/eagle.py) against EAGLE's own files and against KiCad's import of the same boards.

    python3 tools/fission180/ecad/compare_eagle.py --fetch                      the designs of others below, into the cache
    python3 tools/fission180/ecad/compare_eagle.py [--no-kicad] [--drc] [--copper] [--say] [file.sch | file.brd | folder ...]

Prints one line for each design:
    nets     pads that our netlist joins otherwise than the signals of the EAGLE board do / pads in all; "x: ..." in words
    sync     what "Update PCB" would still change right after the import
    kicad    the board as KiCad's own import has it: parts, pads that lie elsewhere (> 1 um), pads on another net, the
             difference in track length (mm) and in vias and drills
    ours     the project that we write, read by KiCad: pads that its netlist joins otherwise than EAGLE's board does
    drc      findings of our own check, pours filled (--drc); "open": connections not routed, and EAGLE's own number
    copper   mm2 of copper that differ from KiCad's import, layer by layer, pours left out (--copper; needs shapely)
Heavy: run it through slot.sh. The differences that are known, with their reasons: docs/fission180/dev/tracks/electronics-eagle.md.
"""

import argparse
import io
import math
import sys
import tempfile
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src/Mod/Fission180"))

import kicad_run as kicad  # noqa: E402
from fission180.ecad import connect, drc, eagle, eagle_brd, eagle_xml, geom, items, model, netlist, place, pour, sync  # noqa: E402
from fission180.ecad.kicad import pcb, project  # noqa: E402

# (their licences: docs/fission180/dev/tracks/electronics-eagle.md; the files stay in the cache, never in this repository)
DESIGNS = [
    "sparkfun/RedBoard", "sparkfun/ESP32_Thing", "sparkfun/Pro_Micro", "sparkfun/OpenLog", "sparkfun/MPU-9250_Breakout",
    "sparkfun/SAMD51_Thing_Plus", "sparkfun/MicroMod_Artemis_Processor", "sparkfun/BigEasyDriver", "sparkfun/MicroView",
    "sparkfun/Qwiic_Relay", "sparkfun/Simultaneous_RFID_Tag_Reader", "sparkfun/FreeSoC2", "sparkfun/Teensy_Arduino_Shield_Adapter",
    "adafruit/Adafruit-Feather-M0-Basic-Proto-PCB", "adafruit/Adafruit-MPR121-PCB", "adafruit/Adafruit-GEMMA-M0-PCB",
    "adafruit/Adafruit-Metro-328-PCB", "adafruit/Adafruit-PyPortal-PCB", "adafruit/Adafruit-Grand-Central-PCB",
    "adafruit/Adafruit-Circuit-Playground-Express-PCB", "adafruit/Adafruit-ItsyBitsy-RP2040-PCB", "adafruit/Adafruit-Feather-RP2040-PCB",
    "adafruit/Adafruit-PyGamer-PCB", "adafruit/Adafruit-RGB-Matrix-HAT-PCB", "adafruit/Adafruit-Metro-ESP32-S2-PCB",
    "PX4/Hardware", "open-ephys/acquisition-board", "openenergymonitor/emonPi", "pinoccio/hardware-pinoccio", "watterott/SilentStepStick",
]


def cache():
    """The cache of the main checkout (the worktrees share it)."""
    for parent in (ROOT, *ROOT.parents):
        if (parent / ".git").is_dir():
            return parent / ".fission180-cache/ecad/eagle"
    return ROOT / ".fission180-cache/ecad/eagle"


def fetch():
    for name in DESIGNS:
        folder = cache() / name.replace("/", "_")
        if folder.exists():
            continue
        with urllib.request.urlopen("https://codeload.github.com/%s/zip/HEAD" % name, timeout=120) as answer:
            files = zipfile.ZipFile(io.BytesIO(answer.read()))
        folder.mkdir(parents=True)
        for one in files.infolist():
            path = Path(one.filename)
            if path.suffix.lower() in (".sch", ".brd") and one.file_size < 60e6:
                (folder / path.name.replace(" ", "_")).write_bytes(files.read(one))
            elif path.stem.lower() in ("license", "licence", "copying") and len(path.parts) == 2:
                (folder / "LICENSE-of-it.txt").write_bytes(files.read(one))
        print("%s: %d files" % (name, len(list(folder.iterdir()))))


def apart(one, other):
    """The pads that are joined otherwise in `one` than in `other` ({pad: net}, the names do not matter), of those both have.
    The pads of one part that is joined to nothing else (one pin with several pads) are left out."""
    parts = defaultdict(set)
    for (reference, _pad), net in one.items():
        parts[net].add(reference)
    other = {pad: net for pad, net in other.items() if not (net.startswith(("alone ", "unconnected-(")) and pad in one and len(parts[one[pad]]) == 1)}
    both = Counter((one[pad], other[pad]) for pad in one if pad in other)
    best, back = {}, {}
    for (a, b), count in both.items():
        best[a] = max(best.get(a, (0, "")), (count, b))
        back[b] = max(back.get(b, (0, "")), (count, a))
    same = {(a, b) for a, (_n, b) in best.items() if back[b][1] == a}
    return sorted(pad for pad in one if pad in other and (one[pad], other[pad]) not in same)


def with_all(nets, pads):
    """{pad: net}; a pad without one has one of its own."""
    return {pad: nets.get(pad) or "alone %s.%s" % pad for pad in pads}


def spots(board, dx=0, dy=0):
    """{(reference, pad): [(x, y), ...]} and {(reference, pad): net} of a board."""
    where, nets = defaultdict(list), {}
    for one in board.footprints:
        for pad in one.pads:
            if pad.number and one.reference:
                x, y = place.pad_position(one, pad)
                where[one.reference, pad.number].append((x - dx, y - dy))
                nets[one.reference, pad.number] = pad.net
    return {key: sorted(found) for key, found in where.items()}, nets


def length(track):
    a, b = (track.x1, track.y1), (track.x2, track.y2)
    if track.mid is None:
        return math.dist(a, b)
    return geom.arc_length(a, track.mid, b)


def drills(board):
    found = Counter(pad.drill for one in board.footprints for pad in one.pads if pad.drill)
    return found + Counter(via.drill for via in board.vias)


def kicads_import(path):
    result = kicad.run(10, ["pcb", "import", "--format", "eagle", "-o", "OUT/a.kicad_pcb", Path(path)])
    if "a.kicad_pcb" not in result.files:
        return None, (result.text.strip().splitlines() or ["exit code %d" % result.code])[-1]
    return pcb.load(result.files["a.kicad_pcb"].decode("utf-8").replace("UNDEFINED", "User.45")).board, ""


def beside(ours, theirs):
    """Our board and KiCad's of the same file: a sentence and the differences."""
    known = {one.reference for one in ours.footprints}
    for one in theirs.footprints:  # (a name without a number: KiCad's import calls "PWR" PWR0, "3/5V" UNK3/5V0, "3V1" UNK3V1)
        name = one.reference
        if name.startswith("UNK_HOLE_"):
            model.set_field(one, "Reference", "HOLE%d" % (int(name[9:]) + 1))
        elif name not in known:
            plain = name.removeprefix("UNK")
            model.set_field(one, "Reference", next((other for other in (name[:-1], plain, plain[:-1]) if other in known), name))
    dx, dy = ours.origin
    here, nets = spots(ours, dx, dy)
    there, their_nets = spots(theirs)
    moved = [key for key in here if key in there and (len(here[key]) != len(there[key]) or any(math.dist(a, b) > 1000 for a, b in zip(here[key], there[key])))]
    other = apart(with_all(nets, here), with_all(their_nets, there))
    tracks = (sum(map(length, ours.tracks)) - sum(map(length, theirs.tracks))) / 1e6
    parts = {one.reference for one in ours.footprints if one.reference}, {one.reference for one in theirs.footprints if one.reference}
    drilled, wanted = drills(ours), drills(theirs)
    said = "kicad: %d/%d parts, %d/%d pads elsewhere, %d on other nets, tracks %+.2f mm, %d/%d vias, %d drills differ" % (
        len(parts[0] & parts[1]), len(parts[1]), len(moved), len(here), len(other), tracks, len(ours.vias), len(theirs.vias),
        sum(((drilled - wanted) + (wanted - drilled)).values()))
    more = []
    for name, found in (("parts only here", parts[0] - parts[1]), ("parts only there", parts[1] - parts[0]), ("elsewhere", moved), ("other nets", other)):
        if found:
            more.append("%s: %s" % (name, ", ".join(one if isinstance(one, str) else "%s.%s" % one for one in sorted(found)[:12])))
    if drilled != wanted:
        more.append("drills (mm: how many more here): %s" % {k / 1e6: drilled[k] - wanted[k] for k in sorted(set(drilled) | set(wanted)) if drilled[k] != wanted[k]})
    return said, more


# ------------------------------------------------------------------------------------------------- as areas
def _area(board, layer, dx=0, dy=0):
    from shapely import affinity
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union

    made = []
    for one in items.everything(board, texts=False):
        if one.layer != layer or one.kind in ("zone", "text"):
            continue
        if getattr(one.thing, "kind", "") == "npth" and not layer.endswith(".Paste"):
            continue  # (a hole: KiCad's import gives it a ring of copper around, which EAGLE's has not)
        shape = one.shape
        if shape.filled and len(shape.points) > 2:
            made.append(Polygon(shape.points, shape.holes).buffer(shape.radius))
        else:
            made.append((LineString(shape.points) if len(shape.points) > 1 else Point(shape.points[0])).buffer(shape.radius))
    return affinity.translate(unary_union(made), -dx, -dy)


def areas(ours, theirs, layers=()):
    """{layer: (mm2 only here, mm2 only there, mm2 there)}, thin seams (2 um) left out, and the worst places."""
    out, worst = {}, []
    for layer in layers or ours.copper + ["F.Mask", "B.Mask", "F.Paste", "B.Paste"]:
        a, b = _area(ours, layer, *ours.origin), _area(theirs, layer)
        more, less = a.difference(b.buffer(2000)), b.difference(a.buffer(2000))
        out[layer] = more.area / 1e12, less.area / 1e12, b.area / 1e12
        for sign, area in (("+", more), ("-", less)):
            for piece in sorted(getattr(area, "geoms", [area]), key=lambda one: -one.area)[:4]:
                if piece.area > 1e9:
                    spot = piece.representative_point()
                    worst.append("%s%.3f mm2 on %s at EAGLE's (%.2f, %.2f)" % (sign, piece.area / 1e12, layer, spot.x / 1e6, -spot.y / 1e6))
    return out, worst


# ------------------------------------------------------------------------------------------------ one design
def one_design(path, args):
    sch, brd = eagle.partner(path)
    started = time.time()
    try:
        design, report = eagle.read_design(sch, brd)
    except eagle.EagleFileError as exc:
        return ["refused: %s" % exc], []
    line, more = ["%.1f s" % (time.time() - started)], []
    if args.say:
        more += report.notes
    signals = eagle_brd.signals_of(eagle_xml.parse(brd.read_bytes(), brd.name)) if brd else {}
    truth = signals
    if sch:
        nets = netlist.build(design.schematic)
        mine = {key: net for key, net in nets.pads.items() if key[1]}
        if brd:
            _where, on_board = spots(design.board)
            truth = with_all(signals, on_board)
            other = apart(mine, truth)
            line.append("nets %d/%d" % (len(other), len([key for key in mine if key in truth])))
            if other:
                more.append("x: " + ", ".join("%s.%s" % one for one in other[:12]))
            changes = sync.board_from_schematic(design).texts
            line.append("sync %d" % len(changes))
            more += ["sync: " + one for one in changes[:6]]
    if brd and not args.no_kicad:
        theirs, why = kicads_import(brd)
        if theirs is None:
            line.append("kicad: cannot import it (%s)" % why)
        else:
            said, differ = beside(design.board, theirs)
            line.append(said)
            more += differ
            if args.copper:
                found, worst = areas(design.board, theirs)
                line.append("copper " + ", ".join("%s +%.2f -%.2f of %.0f" % ((layer,) + three) for layer, three in found.items()))
                more += worst
    if sch and not args.no_kicad:
        with tempfile.TemporaryDirectory(prefix="fission180-eagle-") as folder:
            written = project.save_project(design, folder, "x")
            said = [kicad.opens(Path(folder) / ("x" + end)) for end in ((".kicad_pcb", ".kicad_sch") if brd else (".kicad_sch",))]
            if any(said):
                line.append("ours: KiCad does not open it")
                more += [one for one in said if one]
            else:
                theirs = kicad.netlist(Path(folder) / "x.kicad_sch")
                back = {pin: name for name, pins in theirs["nets"].items() for pin in pins}
                other = apart(back, truth if brd else mine)
                line.append("ours in KiCad: %d parts, nets %d/%d" % (len(theirs["parts"]), len(other), len(back)))
                if other:
                    more.append("KiCad joins otherwise: " + ", ".join("%s.%s" % one for one in other[:12]))
            if args.say:
                more += ["saving: " + one for one in written.notes]
    if brd and args.drc:
        before = connect.Connections(design.board).open_count
        pour.fill(design)
        found = drc.check(design)
        after = connect.Connections(design.board).open_count
        line.append("drc %s; open %d, %d poured, EAGLE %d" % (dict(Counter(one.rule for one in found).most_common(8)), before, after, report.counts["not routed"]))
        if args.say:
            more += ["%s: %s" % (one.rule, one.text) for one in found[:60]]
    return line, more


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path)
    for name in ("--fetch", "--no-kicad", "--drc", "--copper", "--say"):
        parser.add_argument(name, action="store_true")
    args = parser.parse_args(argv)
    if args.fetch:
        return fetch()
    files = {}
    for path in args.paths or [cache()]:
        found = [path] if path.is_file() else sorted(one for end in ("*.sch", "*.brd") for one in path.rglob(end))
        for one in found:
            files.setdefault(one.with_suffix(""), one)
    for path in files.values():
        try:
            line, more = one_design(path, args)
        except Exception as exc:  # (one that fails must not hide the others)
            if args.say:
                raise
            line, more = ["FAILS: %s: %s" % (type(exc).__name__, exc)], []
        print("%s/%s: %s" % (path.parent.name, path.stem, "; ".join(line)))
        for one in more:
            print("      " + one)
        sys.stdout.flush()


if __name__ == "__main__":
    sys.exit(main())
