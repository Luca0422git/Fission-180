#!/usr/bin/env python3
"""Compares fission180/ecad/pour.py with what KiCad pours on the same boards, zone by zone.

    <a python with shapely> tools/fission180/ecad/pour_check.py [--stored] [--keep FOLDER] board.kicad_pcb ...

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
        for ending in (".kicad_pro", ".kicad_dru", ".kicad_pcb"):
            if path.with_suffix(ending).exists():
                shutil.copy(path.with_suffix(ending), copy.with_suffix(ending))
        root = kicad_run.where(10)
        import os
        import subprocess

        inside = Path(root) / "tmp" / copy.name  # (its /tmp is ours, or a folder of its own)
        shared = os.path.samefile(Path(root) / "tmp", "/tmp") if (Path(root) / "tmp").exists() else False
        if not shared or not str(copy).startswith("/tmp/"):
            raise SystemExit("--keep must be a folder under /tmp, and KiCad's own /tmp the same one (%s)" % inside)
        done = subprocess.run(
            ["chroot", str(root), "kicad-cli", "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
             "-o", str(copy.with_suffix(".json")), str(copy)], capture_output=True, text=True)  # fmt: skip
        if done.returncode:
            raise SystemExit("KiCad did not fill %s: %s" % (path.name, done.stderr or done.stdout))
    return copy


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
            for polygon in job.placed(zone, zone.filled.get(layer, [])):
                area = geom.area(polygon)
                for one in job.items.near(layer, area.bounds, job.reach):
                    if one.kind != "zone" and (one.net != zone.net or not zone.net):
                        want = job.clearance(zone, one, layer)
                        gap = geom.closer(area, one.shape, want - slack)
                        if gap is not None:
                            out.append((gap, want, one, zone, layer))
                for one in job.items.near("holes", area.bounds, job.reach):
                    if one.net != zone.net or one.kind == "npth":
                        gap = geom.closer(area, one.shape, design.rules.hole_clearance - slack)
                        if gap is not None:
                            out.append((gap, design.rules.hole_clearance, one, zone, layer))
    return out


def main(argv):
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--stored", action="store_true")
    ask.add_argument("--keep")
    ask.add_argument("boards", nargs="+")
    told = ask.parse_args(argv)
    folder = told.keep or tempfile.mkdtemp(prefix="pours-", dir="/tmp")
    Path(folder).mkdir(parents=True, exist_ok=True)
    for path in told.boards:
        design = load(path if told.stored else refilled(path, folder))
        board = design.board
        print("%s: %d layers, %d parts, %d pads, %d tracks, %d vias, %d zones" % (
            Path(path).name, len(board.copper), len(board.footprints), sum(len(f.pads) for f in board.footprints),
            len(board.tracks), len(board.vias), len(board.zones)), flush=True)
        compare(design)
        near = too_near(design)
        print("   nearer than allowed: %d %s" % (len(near), [(round(g), w, i, z.net, la) for g, w, i, z, la in near[:3]] or ""), flush=True)
    if not told.keep:
        shutil.rmtree(folder)


if __name__ == "__main__":
    main(sys.argv[1:])
