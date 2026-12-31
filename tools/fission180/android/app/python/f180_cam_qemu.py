# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest: the toolpaths of MANUFACTURE in the APK's own program (libfission180_cmd.so, native/
fission_cmd.cpp) on Android's C library under qemu (qemu_check.sh). Not shipped in the APK. Runs unchanged in the PC's
freecadcmd for the reference numbers.

A plate with a pocket, a through hole and an open step gets a setup and one operation of each engine FreeCAD's CAM has
(libarea's pocket and profile, its adaptive clearing, facing, drilling), then a LinuxCNC program of them all. Writes
F180_QEMU_RESULTS (JSON) and prints one line per operation: how far the tool goes, how deep, how long it took.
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
    return s.cut(Part.makeBox(40, 8, 4, v(0, 52, 8))).removeSplitter()


def main():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc = App.newDocument("Cam")
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = plate()
    body.BaseFeature = base
    doc.recompute()
    shape = body.Shape
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 3, "top": 1, "bottom": 0}})
    floor = [(body, "Face%d" % i) for i, f in enumerate(shape.Faces, 1)
             if abs(f.BoundBox.ZMin - 6) < 1e-6 and f.BoundBox.ZLength < 1e-6]
    hole = [(body, "Face%d" % i) for i, f in enumerate(shape.Faces, 1)
            if isinstance(f.Surface, Part.Cylinder)]
    outline = [(body, "Edge%d" % i) for i, e in enumerate(shape.Edges, 1)
               if abs(e.BoundBox.ZMin) < 1e-6 and e.BoundBox.ZLength < 1e-6 and isinstance(e.Curve, Part.Line)]
    flat = core.make_tool("flat", 6)
    made = []
    numbers = {"face": 1, "drill": 3}  # (the flat end mill: 2)
    for kind, refs, tool in (("face", [], core.make_tool("face", 50)), ("pocket2d", floor, flat),
                             ("adaptive2d", floor, flat), ("contour2d", outline, flat),
                             ("drill", hole, core.make_tool("drill", 6))):
        start = time.time()
        try:
            op = cam.add_operation(setup, kind, refs, {"tool": dict(tool, number=numbers.get(kind, 2))})
            errors = cam.generate([op])
            if errors:
                raise RuntimeError(str(errors))
            stats = (cam.result(op) or {}).get("stats") or {}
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
