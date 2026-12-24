#!/usr/bin/env python3
"""Compares fission180/ecad/pour.py with what KiCad pours on the same boards, zone by zone.

    <a python with shapely> tools/fission180/ecad/pour_check.py [--stored] [--drc] [--keep FOLDER] board.kicad_pcb ...

KiCad fills a copy of each board anew (kicad-cli pcb drc --refill-zones --save-board; `--stored`: take what the file holds).
For each zone and layer: both areas, and the area of the symmetric difference without what lies under the net's own pads,
tracks and vias (copper either way): `off`, and `thick`: only where it is wider than 20 um (the rest is how arcs are
drawn). Then every pour is measured against everything of another net: it may never be nearer than allowed."""

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src/Mod/Fission180"), str(ROOT / "tools/fission180/ecad")]

import shapely  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import kicad_run  # noqa: E402
from fission180.ecad import geom, items, model, place, pour  # noqa: E402
from fission180.ecad.kicad import pcb, pro  # noqa: E402


def load(path):
    """The Design of a board file, with the rules beside it."""
    path = Path(path)
    found = pcb.load(path.read_text("utf-8"))
    rules = found.rules or model.Rules()
    project, custom = path.with_suffix(".kicad_pro"), path.with_suffix(".kicad_dru")
    if project.exists():
        rules = pro.read(project.read_text("utf-8"), custom.read_text("utf-8") if custom.exists() else "")
    return model.Design(name=path.stem, board=found.board, rules=rules)


def refilled(path, folder):
    """A copy of the board that KiCad has filled anew."""
    path = Path(path)
    copy = Path(folder) / path.name
    if not copy.exists():
        beside = [one for one in (path.with_suffix(".kicad_pro"), path.with_suffix(".kicad_dru")) if one.exists()]
        done = kicad_run.run(
            10, ["pcb", "drc", "--refill-zones", "--save-board", "--format", "json", "-o", "OUT/report.json", "OUT/" + path.name],
            root=path.parent, outdir=folder, copied_in=[path] + beside, timeout=LIMIT)  # fmt: skip
        if not copy.exists() or done.code:
            copy.unlink(missing_ok=True)  # (never take a copy for filled that is not)
            raise kicad_run.KiCadError("KiCad did not fill it%s: %s" % (
                " within %d s" % LIMIT if done.code == 124 else "", done.text[-200:]))
    return copy


LIMIT = 120  # seconds for one call of KiCad (on some boards it hangs)
ABOUT = ("clearance", "hole_clearance", "copper_edge_clearance", "shorting_items", "starved_thermal", "isolated_copper",
         "copper_sliver", "connection_width", "zones_intersect", "items_not_allowed")


def drc(path, design, folder):
    """KiCad's findings about copper on its own fill and on ours: {rule: (KiCad's fill, ours)}."""
    ours = Path(folder) / ("ours-" + Path(path).name)
    ours.write_text(pcb.save(design.board)[0], "utf-8")
    for ending in (".kicad_pro", ".kicad_dru"):
        if Path(path).with_suffix(ending).exists():
            shutil.copy(Path(path).with_suffix(ending), ours.with_suffix(ending))
    out, new = {}, []
    before, after = (kicad_run.drc(one, 10, libraries=False, timeout=LIMIT) for one in (Path(path), ours))
    key = lambda one: (one["type"], tuple(sorted((i["x"], i["y"]) for i in one["items"])))  # noqa: E731
    known = {key(one) for one in before["findings"]}
    for number, told in enumerate((before, after)):
        for one in told["findings"]:
            if one["type"] in ABOUT:
                out.setdefault(one["type"], [0, 0])[number] += 1
                if number and key(one) not in known and one["type"] in ABOUT[:4]:
                    new.append(one)
        out.setdefault("unconnected", [0, 0])[number] = len(told["unconnected"])
    return out, new


def shape(polygons):
    made = [Polygon(p[0], p[1:]) for p in polygons if len(p[0]) > 2]
    return unary_union([one if one.is_valid else shapely.make_valid(one) for one in made]) if made else Polygon()


def compare(design, limit=0.02, show=print):
    """[(thick, off, ours, KiCad's, zone, layer, [places])], sorted, the worst first; design.board holds KiCad's pours."""
    board = design.board
    zones = [(z, None) for z in board.zones] + [(z, one) for one in board.footprints for z in one.zones]
    theirs = {(z.uid, layer): polygons for z, _ in zones for layer, polygons in z.filled.items()}
    start, cpu = time.time(), time.process_time()
    report = pour.fill(design)
    show("   filled in %.1f s (%.1f s of the processor)%s" % (
        time.time() - start, time.process_time() - cpu, "".join("\n   " + note for note in report.notes[:5])))
    state = items.Items(board, zones=False)
    own = {}
    for layer in board.copper:
        for one in state.on(layer):
            if one.net and one.kind in ("pad", "via", "track", "arc"):
                own.setdefault((layer, one.net), []).append(Polygon(geom.polygon(one.shape, 1000)[0]))
    out = []
    for zone, part in zones:
        if zone.keepout:
            continue
        for layer in place.expand_layers(zone.layers, board.copper):
            a, b = shape(zone.filled.get(layer, [])), shape(theirs.get((zone.uid, layer), []))
            off = a.symmetric_difference(b)
            if not off.is_empty and own.get((layer, zone.net)):
                off = off.difference(unary_union(own[layer, zone.net]))
            thick = off.buffer(-10_000)
            spots = sorted(getattr(thick, "geoms", [thick]), key=lambda one: -one.area)[:4]
            out.append((thick.area / 1e12, off.area / 1e12, a.area / 1e12, b.area / 1e12, zone, layer,
                        [tuple(round(v / 1e6, 2) for v in one.bounds) for one in spots if not one.is_empty]))
    out.sort(key=lambda one: -one[0])
    for thick, off, a, b, zone, layer, spots in out[:12]:
        if thick > limit:
            show("   %-14s %-7s ours %.3f  KiCad %.3f  off %.3f  thick %.3f  at %s" % (
                (zone.name or zone.net)[:14], layer, a, b, off, thick, spots))
    show("   %d pours: ours %.2f mm2, KiCad %.2f mm2, off %.3f mm2, thick %.3f mm2" % (
        len(out), sum(o[2] for o in out), sum(o[3] for o in out), sum(o[1] for o in out), sum(o[0] for o in out)))
    return out


def too_near(design, slack=1.0):
    """[(gap, wanted, Item, zone, layer)]: where a pour is nearer to another net than it may be."""
    job = pour._Job(design)
    out = []
    for zone in job.zones:
        for layer in place.expand_layers(zone.layers, design.board.copper):
            if layer not in design.board.copper:
                continue
            for polygon in job.placed(zone, zone.filled.get(layer, [])):
                area = geom.area(polygon)
                for one in job.items.near(layer, area.bounds, job.reach):
                    if one.kind != "zone" and (one.net != zone.net or not zone.net) and not job.ties(one, zone.net):
                        want = job.clearance(zone, one, layer)
                        gap = geom.closer(area, one.shape, want - slack)
                        if gap is not None:
                            out.append((gap, want, one, zone, layer))
                for one in job.items.near("holes", area.bounds, job.reach):
                    if (one.net != zone.net or one.kind == "npth") and job.reaches(one, layer):
                        want = job.beside_hole(zone, one, layer)
                        gap = geom.closer(area, one.shape, want - slack)
                        if gap is not None:
                            out.append((gap, want, one, zone, layer))
    return out


def main(argv):
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--stored", action="store_true")
    ask.add_argument("--drc", action="store_true", help="KiCad's DRC looks at our pours too")
    ask.add_argument("--keep", help="a folder for KiCad's copies (they are not made again)")
    ask.add_argument("boards", nargs="+")
    told = ask.parse_args(argv)
    folder = told.keep or tempfile.mkdtemp(prefix="fission180-pours-")
    Path(folder).mkdir(parents=True, exist_ok=True)
    missing = []
    for path in told.boards:
        try:
            path = path if told.stored else refilled(path, folder)
            design = load(path)
        except (RuntimeError, ValueError) as error:
            print("%s: NOT COMPARED: %s" % (Path(path).name, error), flush=True)
            missing.append(Path(path).name)
            continue
        board = design.board
        print("%s: %d layers, %d parts, %d pads, %d tracks, %d vias, %d zones" % (
            Path(path).name, len(board.copper), len(board.footprints), sum(len(f.pads) for f in board.footprints),
            len(board.tracks), len(board.vias), len(board.zones)), flush=True)
        compare(design)
        near = too_near(design)
        print("   nearer than allowed: %d %s" % (len(near), [(round(g), w, i, z.net, la) for g, w, i, z, la in near[:3]] or ""), flush=True)
        if told.drc:
            try:
                counts, new = drc(path, design, folder)
            except RuntimeError as error:
                print("   KiCad's DRC: NOT COMPARED: %s" % error, flush=True)
                missing.append(Path(path).name + " (DRC)")
                continue
            print("   KiCad's DRC (its pours, ours): %s" % ", ".join("%s %d, %d" % (k, *v) for k, v in sorted(counts.items())))
            for one in new[:4]:
                print("      new: %s %s" % (one["text"], [(i["text"][:60], i["x"], i["y"]) for i in one["items"]]), flush=True)
    if missing:
        print("NOT COMPARED: " + ", ".join(missing))
    if not told.keep:
        shutil.rmtree(folder)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
