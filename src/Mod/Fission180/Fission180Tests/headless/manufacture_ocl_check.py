# SPDX-License-Identifier: LGPL-2.1-or-later
"""manufacture_ocl, which stands in for OpenCAMLib where there is none (the Quest's app), beside the library itself (run by
Fission180Tests/unit/test_manufacture_ocl_freecad.py): the same points along lines and arcs, over a dome on a plate and a
lofted knob, for flat, bull nose and ball; then MANUFACTURE's 3D Parallel and 3D Contour with both. Prints "ocl check BAD
<what>" for every failed check and "ocl check done <n>"."""

import re
import sys
import time

import FreeCAD as App

from Fission180Tests.headless import manufacture_surface_check as surface
from Fission180Tests.headless.manufacture_hunt_check import make_doc

COUNT = [0]
CUTTERS = (("flat", "CylCutter", (6.0, 20.0)), ("bull", "BullCutter", (8.0, 1.5, 20.0)), ("ball", "BallCutter", (6.0, 20.0)))


def _print(ok, what, detail=""):
    COUNT[0] += 1
    print("\nocl check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def library():
    try:
        import ocl
    except ImportError:
        import opencamlib as ocl
    return ocl


def points_of(ocl, shape, cutter):
    """Where the tool's tip goes along eleven lines and two arcs."""
    stl = ocl.STLSurf()
    corners, facets = shape.tessellate(0.02)
    for facet in facets:
        stl.addTriangle(ocl.Triangle(*[ocl.Point(*corners[i]) for i in facet]))
    box, path = shape.BoundBox, ocl.Path()
    for i in range(11):
        y = box.YMin - 2.0 + (box.YLength + 4.0) * i / 10.0
        path.append(ocl.Line(ocl.Point(box.XMin - 5, y, 0), ocl.Point(box.XMax + 5, y + 3.0, 0)))
    middle = ocl.Point(box.Center.x, box.Center.y, 0)
    for left in (True, False):
        path.append(ocl.Arc(ocl.Point(middle.x + 11, middle.y, 0), ocl.Point(middle.x, middle.y + 11, 0), middle, left))
    drop = ocl.PathDropCutter()
    drop.setSTL(stl)
    drop.setCutter(getattr(ocl, cutter[1])(*cutter[2]))
    drop.setZ(box.ZMin - 1.0)
    drop.setSampling(0.37)
    drop.setPath(path)
    drop.run()
    return [(p.x, p.y, p.z) for p in drop.getCLPoints()]


def check_points():
    from fission180 import manufacture_ocl

    real = library()
    for name in ("dome", "knob"):
        shape = getattr(surface, name)()
        for cutter in CUTTERS:
            begun = time.time()
            ours = points_of(manufacture_ocl, shape, cutter)
            took = time.time() - begun
            theirs = points_of(real, shape, cutter)
            what = "%s, %s: %d points" % (name, cutter[0], len(theirs))
            if len(ours) != len(theirs):
                _print(False, what, "ours are %d" % len(ours))
                continue
            aside = max(max(abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in zip(ours, theirs))
            _print(aside < 1e-6, what + " in the same places", aside)
            off = sorted((abs(a[2] - b[2]), a, b) for a, b in zip(ours, theirs))
            _print(off[-1][0] < 1e-4, what + " as high", off[-3:])
            print("\nocl check time %s %.2f s" % (what, took))


def moves(op):
    """The cut's points: (x, y, z) after each G1 of the toolpath."""
    from fission180 import manufacture as cam

    now, out = {"X": 0.0, "Y": 0.0, "Z": 0.0}, []
    for line in cam.program(op).splitlines():
        words = dict((w[0], float(w[1:])) for w in re.findall(r"[XYZ]-?[\d.]+(?:e-?\d+)?", line))
        now.update(words)
        if re.match(r"G0?1\b", line) and words:
            out.append((now["X"], now["Y"], now["Z"]))
    return out


def check_operations():
    """Made with ours first (the library hidden from Python), then with the library."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    real, hidden = library(), {}
    for name in ("ocl", "opencamlib"):
        hidden[name] = sys.modules.pop(name, None)
        sys.modules[name] = None  # (what "import ocl" fails with)
    cam._INFO.clear()
    doc, _body = make_doc(surface.dome())
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 1, "top": 1, "bottom": 0}})
    ops = {}
    try:
        _print(cam.available("parallel")[0] and cam.available("contour3d")[0], "offered without the library")
        for kind in ("parallel", "contour3d"):
            for tool in (core.make_tool("ball", 6), core.make_tool("flat", 6)):
                op = cam.add_operation(setup, kind, [], {"tool": tool})
                begun = time.time()
                errors = cam.generate([op])
                name = "%s, %s" % (kind, tool["type"])
                _print(not errors, name, errors)
                ops[name] = (op, moves(op), time.time() - begun)
        import Path.Op.Surface as parallel
        import Path.Op.Waterline as contour

        _print(parallel.ocl.__name__.endswith("manufacture_ocl"), "ours was used", parallel.ocl)
    finally:
        for name, module in hidden.items():
            sys.modules.pop(name, None)
            if module is not None:
                sys.modules[name] = module
        cam._INFO.clear()
    parallel.ocl = contour.ocl = real
    for name, (op, ours, took) in ops.items():
        begun = time.time()
        cam.generate([op])
        theirs = moves(op)
        print("\nocl check time %s: ours %.1f s, the library %.1f s" % (name, took, time.time() - begun))
        _print(len(ours) > 50 and abs(len(ours) - len(theirs)) <= 0.02 * len(theirs), name + ": as many moves", (len(ours), len(theirs)))
        low, high = [[f(p[k] for p in some) for k in range(3)] for f in (min, max) for some in (ours,)]
        low2, high2 = [[f(p[k] for p in some) for k in range(3)] for f in (min, max) for some in (theirs,)]
        _print(max(abs(a - b) for a, b in zip(low + high, low2 + high2)) < 0.02, name + ": as far and as deep", (low, high, low2, high2))
        if len(ours) == len(theirs):
            off = max(max(abs(a[k] - b[k]) for k in range(3)) for a, b in zip(ours, theirs))
            _print(off < 0.02, name + ": the same way", off)
    App.closeDocument(doc.Name)


def main():
    for name, check in (("points", check_points), ("operations", check_operations)):
        try:
            check()
        except Exception as exc:
            import traceback

            _print(False, name, "%s: %s" % (exc, traceback.format_exc()[-900:]))
    print("\nocl check done %d" % COUNT[0], flush=True)
