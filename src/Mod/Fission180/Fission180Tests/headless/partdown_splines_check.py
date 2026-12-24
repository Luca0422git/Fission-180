# SPDX-License-Identifier: LGPL-2.1-or-later
"""Splines with "fit": "centripetal" (fission180/ai/spline_fit.py) in a sketch, through the AI tools' own
executor, in FreeCAD without a window. Run by Fission180Tests/unit/test_partdown_freecad.py. Prints
"partdown OK|BAD <what>" per check and "partdown splines done <n>".

- the curve in the sketch, and after an extrude, is the one of spline_fit (its halfway places are proved
  against SciPy in unit/test_spline_fit.py)
- its points are shown as fit points, can be dragged after Unfix, and the curve stays smooth and closed
- the sketch is fully defined, and all of it is there after save and open
- a spline without "fit" is what it always was"""

import json
import os
import tempfile

import FreeCAD as App
import Part

RING = [[12, 0], [9, 8], [-2, 10], [-11, 1], [-4, -7], [6, -6]]
RING_HALFWAY = [[11.625312742, 4.199831018], [-8.124801855, 6.386634584], [1.136025022, -7.515752833]]
WAVE = [[60, 0], [57, 7], [46, 9], [41, 4], [30, 6]]
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("partdown %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def call(tool, **args):
    from fission180.ai import headless

    answer = headless.call(tool, args)
    if answer["is_error"]:
        _print(False, "%s %s: %s" % (tool, json.dumps(args)[:200], answer["text"][:300]))
    return answer["text"]


def design(geometry):
    for doc in list(App.listDocuments().values()):
        App.closeDocument(doc.Name)
    call("new_design")
    call("create_sketch", plane="XY", geometry=geometry)
    return App.ActiveDocument.getObject("Sketch1")


def far(curve, points):
    edge = curve.toShape()
    return max(edge.distToShape(Part.Vertex(App.Vector(x, y, 0)))[0] for x, y in points)


def fit_points(sketch):
    return [i for i in range(sketch.GeometryCount) if isinstance(sketch.Geometry[i], Part.Point)]


def drag(sketch, curve, number, to):
    """Unfix one fit point of `curve`, drag it there: the others stay, the curve runs through all."""
    from fission180 import sketch_fit_points

    points = sketch_fit_points.points(sketch, curve)
    was = [App.Vector(sketch.Geometry[i].X, sketch.Geometry[i].Y, 0) for i in points]
    call("sketch_constraint", sketch="Sketch1", kind="unfix", items=[{"curve": points[number]}])
    sketch.moveGeometry(points[number], 1, App.Vector(to[0], to[1], 0))
    App.ActiveDocument.recompute()
    was[number] = App.Vector(to[0], to[1], 0)
    off = far(sketch.Geometry[curve], [(p.x, p.y) for p in was])
    _print(off < 1e-6, "a dragged fit point: the curve runs through it and the others (%.1e off)" % off)
    moved = max((App.Vector(sketch.Geometry[i].X, sketch.Geometry[i].Y, 0) - p).Length for i, p in zip(points, was))
    _print(moved < 1e-6, "... which stayed where they were: %.1e" % moved)


def closed_one():
    sketch = design([{"spline_loop": RING, "fit": "centripetal", "name": "ring"}])
    curve = sketch.Geometry[0]
    _print(far(curve, RING + RING_HALFWAY) < 1e-7, "the closed curve: %.1e off" % far(curve, RING + RING_HALFWAY))
    _print(curve.isPeriodic() and curve.Continuity == "C2", "it is periodic: %s" % curve.Continuity)
    _print(sketch.solve() == 0 and sketch.DoF == 0, "fully defined: %d free" % sketch.DoF)
    points = fit_points(sketch)
    _print(len(points) == len(RING), "%d fit points shown" % len(points))
    drag(sketch, 0, 3, (-13, 3))
    moved = sketch.Geometry[0]
    _print(moved.Continuity == "C2" and sketch.Shape.Wires[0].isClosed(), "... and stays smooth and closed")


def open_one():
    line = [{"line": [30, 0, 60, 0]}, {"spline": WAVE, "fit": "centripetal"}, {"line": [30, 6, 30, 0]}]
    sketch = design([{"segments": line, "name": "tab"}])
    from fission180.ai import spline_def, spline_fit

    wanted = spline_def.build(spline_fit.through(WAVE), lambda p: App.Vector(p[0], p[1], 0))
    ends = (wanted.FirstParameter, wanted.LastParameter)
    places = [wanted.value(ends[0] + (ends[1] - ends[0]) * k / 40.0) for k in range(41)]
    off = far(sketch.Geometry[1], [(p.x, p.y) for p in places])
    _print(off < 1e-9, "the open curve in the sketch: %.1e off" % off)
    _print(sketch.solve() == 0 and sketch.DoF == 0, "fully defined: %d free" % sketch.DoF)
    _print(len(fit_points(sketch)) == len(WAVE), "its %d points are fit points" % len(WAVE))
    call("extrude", profile="Sketch1", distance=4)
    from fission180 import mass_exact

    folder = tempfile.mkdtemp(prefix="fission180-partdown-")
    path = os.path.join(folder, "tab.FCStd")
    area = mass_exact.area(Part.Face(Part.Wire([e for e in [wanted.toShape()] + [
        Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)).toShape()
        for a, b in (((30, 6), (30, 0)), ((30, 0), (60, 0)))]])))  # fmt: skip
    doc = App.ActiveDocument
    for when in ("made", "opened again"):
        body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
        size = mass_exact.volume(body.Shape)
        _print(abs(size - 4 * area) < 1e-6 * size, "the solid, %s: %.4f of %.4f mm3" % (when, size, 4 * area))
        if when == "made":
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            doc = App.openDocument(path)
            sketch = doc.getObject("Sketch1")
            _print(far(sketch.Geometry[1], [(p.x, p.y) for p in places]) < 1e-9, "saved and opened: the same curve")
            _print(len(fit_points(sketch)) == len(WAVE), "... with its fit points")
            again = doc
    sketch = again.getObject("Sketch1")
    call("sketch_constraint", sketch="Sketch1", kind="unfix", items=[{"curve": 1}])
    _print(sketch.DoF > 8, "Unfix on the curve frees all of its points: %d free" % sketch.DoF)
    again.undo()
    again.recompute()
    drag(again.getObject("Sketch1"), 1, 2, (45, 11))


def as_before():
    sketch = design([{"spline_loop": RING}])
    old = Part.BSplineCurve()
    old.interpolate([App.Vector(x, y, 0) for x, y in RING], PeriodicFlag=True)
    same = [(a - b).Length for a, b in zip(old.getPoles(), sketch.Geometry[0].getPoles())]
    _print(max(same) < 1e-9 and not fit_points(sketch), "without fit it is what it was")
    from fission180.ai import headless

    for wrong in (
        {"spline_loop": RING, "fit": "chordal"},
        {"circle": [0, 0, 3], "fit": "centripetal"},
        {"segments": [{"spline": WAVE, "fit": "centripetal", "tangents": [[1, 0], [1, 0]]}, {"line": [30, 6, 60, 0]}]},
    ):
        answer = headless.call("create_sketch", {"plane": "XY", "geometry": [wrong]})
        _print(answer["is_error"] and "fit" in answer["text"], "refused: %s" % answer["text"][:120])


def main():
    import traceback

    for case in (closed_one, open_one, as_before):
        try:
            case()
        except Exception:
            _print(False, "%s: %s" % (case.__name__, traceback.format_exc()))
    print("partdown splines done %d" % _checks["n"], flush=True)
