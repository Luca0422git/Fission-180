# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest: the toolpaths of MANUFACTURE in the APK's own program (libfission180_cmd.so, native/
fission_cmd.cpp) on Android's C library under qemu (qemu_check.sh). Not shipped in the APK. Runs unchanged in the PC's
freecadcmd for the reference numbers.

A plate with a pocket, a groove, two through holes, an open step and a dome gets a setup and one operation of every kind
MANUFACTURE's ribbon has (manufacture_core.OPERATIONS: a kind without a line in PICKS below fails here), then a LinuxCNC
program of them all. Writes F180_QEMU_RESULTS (JSON) and prints one line per operation: how far the tool goes, how deep,
how long it took.
"""
import json
import os
import sys
import time
import traceback

import FreeCAD as App
import Part

RESULTS = {"android": hasattr(sys, "getandroidapilevel"), "operations": {}, "failed": []}


def say(text):
    # (straight out: FreeCAD's own output is still on its way when os._exit() ends this)
    os.write(1, ("[Fission 180] qemu-cam: %s\n" % text).encode())


def plate():
    v = App.Vector
    s = Part.makeBox(80, 60, 12)
    s = s.cut(Part.makeBox(30, 20, 6, v(8, 8, 6)))
    s = s.cut(Part.makeCylinder(3, 12, v(60, 42, 0)))
    s = s.cut(Part.makeCylinder(6, 12, v(15, 41, 0)))
    s = s.cut(Part.makeBox(20, 6, 3, v(28, 38, 9)))
    dome = Part.makeSphere(14, v(60, 18, 2)).common(Part.makeBox(40, 40, 20, v(40, 0, 10)))
    return s.cut(Part.makeBox(80, 8, 4, v(0, 52, 8))).fuse(dome).removeSplitter()


# kind -> what is picked of the plate (picks(), below), the tool and its number, what else is asked for
PICKS = {
    "face": ("", ("face", 50), 1, {}),
    "adaptive2d": ("floor", ("flat", 6), 2, {}),
    "pocket2d": ("floor", ("flat", 6), 2, {}),
    "contour2d": ("outline", ("flat", 6), 2, {}),
    "slot": ("groove", ("flat", 6), 2, {}),
    "trace": ("rim", ("chamfer", 6), 3, {}),
    "engrave": ("rim", ("chamfer", 6), 3, {}),
    "chamfer2d": ("rim", ("chamfer", 6), 3, {}),
    "thread": ("wide", ("thread", 6), 4, {}),
    "bore": ("wide", ("flat", 6), 2, {}),
    "circular": ("wide", ("flat", 6), 2, {}),
    "drill": ("hole", ("drill", 6), 5, {}),
    "adaptive3d": ("", ("flat", 6), 2, {}),
    "pocket3d": ("floor", ("flat", 6), 2, {}),
    "parallel": ("", ("ball", 6), 6, {}),
    "contour3d": ("", ("ball", 6), 6, {}),
    "scallop": ("", ("ball", 6), 6, {}),
    "pencil": ("", ("ball", 6), 6, {}),
    "spiral": ("", ("ball", 6), 6, {}),
    "radial": ("", ("ball", 6), 6, {}),
}


def picks(body):
    """What PICKS names, as [(body, "Face3")...]."""
    def flat(shape, z, x):
        box = shape.BoundBox
        return abs(box.ZMin - z) < 1e-6 and box.ZLength < 1e-6 and box.XMin > x[0] - 1e-6 and box.XMax < x[1] + 1e-6

    def straight(edge):
        return not edge.Degenerated and isinstance(edge.Curve, Part.Line)  # (a dome's tip has no curve to ask for)

    faces = list(enumerate(body.Shape.Faces, 1))
    edges = [(i, e) for i, e in enumerate(body.Shape.Edges, 1) if straight(e)]
    holes = [(i, f) for i, f in faces if isinstance(f.Surface, Part.Cylinder)]
    found = {
        "": [],
        "floor": ["Face%d" % i for i, f in faces if flat(f, 6, (8, 38))],
        "groove": ["Face%d" % i for i, f in faces if flat(f, 9, (28, 48))],
        "hole": ["Face%d" % i for i, f in holes if abs(f.Surface.Radius - 3) < 1e-6],
        "wide": ["Face%d" % i for i, f in holes if abs(f.Surface.Radius - 6) < 1e-6],
        "outline": ["Edge%d" % i for i, e in edges if flat(e, 0, (0, 80))],
        "rim": ["Edge%d" % i for i, e in edges if flat(e, 12, (8, 38)) and e.BoundBox.YMax < 28.1 and e.BoundBox.YMin > 7.9],
    }
    return {name: [(body, sub) for sub in subs] for name, subs in found.items()}


def main():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc = App.newDocument("Cam")
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = plate()
    body.BaseFeature = base
    doc.recompute()
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 3, "top": 1, "bottom": 0}})
    refs = picks(body)
    made = []
    for kind in core.OPERATIONS:
        if kind not in PICKS:
            RESULTS["failed"].append(kind)
            say("FAIL %s: a kind this test does not know" % kind)
            continue
        what, tool, number, options = PICKS[kind]
        start = time.time()
        try:
            if what and not refs[what]:
                raise RuntimeError("the plate has no %r" % what)
            op = cam.add_operation(setup, kind, refs[what], dict(options, tool=dict(core.make_tool(*tool), number=number)))
            errors = cam.generate([op])
            if errors:
                raise RuntimeError(str(errors))
            stats = (cam.result(op) or {}).get("stats") or {}
            if not stats.get("cut_length"):
                raise RuntimeError("nothing is cut: %s" % (cam.result(op) or {}))
            made.append(op)
            row = {"seconds": round(time.time() - start, 2), "cut": round(stats.get("cut_length") or 0.0, 2),
                   "bounds": [round(v, 3) for v in stats.get("bounds") or []], "lines": len(cam.program(op).splitlines())}
            RESULTS["operations"][kind] = row
            say("OK   %s: %s" % (kind, row))
        except Exception as exc:  # noqa: BLE001 - every kind is tried
            say(traceback.format_exc())
            RESULTS["failed"].append(kind)
            say("FAIL %s: %s" % (kind, exc))
    try:
        posted = cam.post_process(setup, "linuxcnc", ops=made)
        RESULTS["program_lines"] = len(posted["gcode"].splitlines())
        info = cam.engine_info()
        RESULTS["posts"], RESULTS["ocl"] = len(info.get("posts") or []), info.get("ocl")
        say("OK   program: %d lines, %d posts to choose from, 3D cutting (OpenCAMLib): %s"
            % (RESULTS["program_lines"], RESULTS["posts"], RESULTS["ocl"]))
        if not RESULTS["posts"]:
            raise RuntimeError("no post processors found")
    except Exception as exc:  # noqa: BLE001
        say(traceback.format_exc())
        RESULTS["failed"].append("program")
        say("FAIL program: %s" % exc)


try:
    main()
except Exception as exc:  # noqa: BLE001
    say(traceback.format_exc())
    RESULTS["failed"].append("start: %s" % exc)
    say("FAIL %s" % exc)
if os.environ.get("F180_QEMU_RESULTS"):
    with open(os.environ["F180_QEMU_RESULTS"], "w", encoding="utf-8") as handle:
        json.dump(RESULTS, handle, indent=1)
say("DONE %d operations, failed: %s" % (len(RESULTS["operations"]), RESULTS["failed"] or "none"))
sys.stdout.flush()
os._exit(1 if RESULTS["failed"] else 0)
