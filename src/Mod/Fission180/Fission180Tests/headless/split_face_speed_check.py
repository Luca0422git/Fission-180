# SPDX-License-Identifier: LGPL-2.1-or-later
"""Split Face's look after every recompute keeps its answers per step (efficiency wave, S14-15:
split_face._Looks): an answer is given again only for the very same shape and the same lines,
and it is the answer _merged_away / _still_there give. Real FreeCAD, no window; run by
Fission180Tests/unit/test_split_face_speed_freecad.py. Prints "split check BAD <what>" for every
failed check, "split check done <n>" at the end and "split check time ..." for the record.

Also here: closed outlines of several curves (a rectangle, a slot, two splines) on a flat face, a cylinder and a
ball. On the round ones every outline but a single circle was refused until 2026-12-23: "The splitting tool ends in
the middle of the face". The patch's area is worked out by formula."""

import math
import types

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import split_face as sf

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("split check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def plate(nx, ny):
    big = Part.makeBox(20 + nx * 23, 20 + ny * 22, 20)
    cuts = [
        Part.makeBox(8, 8, 10, V(10 + ix * 23, 10 + iy * 22, 10))
        for ix in range(nx)
        for iy in range(ny)
    ]
    return big.cut(Part.makeCompound(cuts)) if cuts else big


def lines_on(shape):
    """A line that is an edge of the shape, one across its top face (no edge there: merged),
    one far away (on nothing)."""
    top = max(shape.Faces, key=lambda f: f.CenterOfMass.z)
    box = top.BoundBox
    edge = shape.Edges[0].copy()
    across = Part.LineSegment(
        V(box.XMin + 1, box.YMin + 1, box.ZMax), V(box.XMin + 1, box.YMax - 1, box.ZMax)
    )
    far = Part.LineSegment(V(500, 500, 500), V(501, 500, 500))
    return [edge, across.toShape(), far.toShape()]


class Counted:
    """Counts the calls of split_face's two looks while a check runs."""

    def __init__(self):
        self.calls = 0
        self.merged, self.still = sf._merged_away, sf._still_there_at

    def __enter__(self):
        def merged(lines, shape):
            self.calls += 1
            return self.merged(lines, shape)

        def still(lines, shape):
            self.calls += 1
            return self.still(lines, shape)

        sf._merged_away, sf._still_there_at = merged, still
        return self

    def __exit__(self, *_exc):
        sf._merged_away, sf._still_there_at = self.merged, self.still


def check_answers_and_memo():
    step, second = (types.SimpleNamespace(Name=name) for name in ("Pad001", "Pad002"))
    doc = types.SimpleNamespace(Name="SplitCheck", Objects=[step, second])
    names = {"Pad001", "Pad002"}  # the steps the pass looks at
    shape = plate(2, 2)
    lines = lines_on(shape)
    want_merged = sf._merged_away(lines, shape)
    want_kept = sf._still_there(lines, shape)
    _print(want_merged is True, "a line across a face with no edge there: merged away")
    _print(
        len(want_kept) == 1 and want_kept[0] is lines[0], "only the line on an edge is still there"
    )
    with Counted() as counted:
        looks = sf._Looks(doc, names)
        got = (looks.merged_away(step, lines, shape), looks.still_there(step, lines, shape))
        _print(got[0] == want_merged and got[1] == want_kept, "first pass: the same answers")
        _print(counted.calls == 2, "first pass: worked out (%d)" % counted.calls)
        looks = sf._Looks(doc, names)  # the next settle: the same shape and lines (new line objects)
        again = [line.copy() for line in lines]
        got = (looks.merged_away(step, again, shape), looks.still_there(step, again, shape))
        _print(counted.calls == 2, "next pass, nothing changed: answered from the kept ones")
        _print(
            got[0] == want_merged and len(got[1]) == 1 and got[1][0] is again[0],
            "...the same answers, with this pass's lines",
        )
        looks = sf._Looks(doc, names)
        other = plate(2, 2)  # the step recomputed: a new shape, alike
        looks.merged_away(step, again, other)
        _print(counted.calls == 3, "a new shape (the step recomputed): worked out again")
        looks = sf._Looks(doc, names)
        moved = again[:1] + [again[1].translated(V(0, 1e-7, 0))] + again[2:]
        looks.merged_away(step, moved, other)
        _print(counted.calls == 4, "a line moved by 1e-7 mm: worked out again")
        looks = sf._Looks(doc, names)
        looks.merged_away(second, moved, other)
        _print(counted.calls == 5, "another step: its own answer")
        _print(
            ("Pad001", "merged") not in sf._LOOKS["SplitCheck"],
            "a step looked at that needs no answer any more is let go",
        )
        looks = sf._Looks(doc, {"Pad001"})  # a change that reached the first step only
        _print(("Pad002", "merged") in sf._LOOKS["SplitCheck"], "a step the change did not reach keeps its answer")
        doc.Objects = [step]
        looks = sf._Looks(doc, {"Pad001"})
        _print(("Pad002", "merged") not in sf._LOOKS["SplitCheck"], "a deleted step's answer is let go")
        sf.forget_looks("SplitCheck")
        _print("SplitCheck" not in sf._LOOKS, "a closed document's answers are let go")
    _print(
        sf._merged_away([], shape) is False and sf._still_there([], shape) == [],
        "no lines: nothing merged, nothing kept",
    )
    empty = Part.Shape()
    _print(
        sf._merged_away(lines, empty) is False and sf._still_there(lines, empty) == [],
        "an empty shape",
    )
    wire = Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0)])
    _print(sf._merged_away(lines, wire) is False, "a shape with no faces: nothing merged")


def _slot():
    up = V(0, 0, 1)
    return [
        Part.LineSegment(V(-6, -4, 0), V(6, -4, 0)),
        Part.ArcOfCircle(Part.Circle(V(6, 0, 0), up, 4), -math.pi / 2, math.pi / 2),
        Part.LineSegment(V(6, 4, 0), V(-6, 4, 0)),
        Part.ArcOfCircle(Part.Circle(V(-6, 0, 0), up, 4), math.pi / 2, 3 * math.pi / 2),
    ]


def _rectangle():
    p = [V(-6, -4, 0), V(6, -4, 0), V(6, 4, 0), V(-6, 4, 0)]
    return [Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)]


def _two_splines():
    out = []
    for ring in ([(-6, 0), (-2, 4), (3, 3), (6, 0)], [(6, 0), (2, -5), (-3, -2), (-6, 0)]):
        curve = Part.BSplineCurve()
        curve.interpolate([V(x, y, 0) for x, y in ring])
        out.append(curve)
    return out


def _height(where, x, y):
    """(how high the face is over x, y; how much larger a small piece of it is than its shadow)."""
    if where == "box":
        return 10.0, 1.0
    if where == "cylinder":  # (along X, radius 15)
        z = math.sqrt(15.0**2 - y * y)
        return z, 15.0 / z
    z = math.sqrt(20.0**2 - x * x - y * y)
    return z, 20.0 / z


def _area(where, curves):
    """The patch's area: the stretch over the outline's shadow, summed by Green's theorem (inside: Simpson's)."""

    def inner(x, y, n=40):  # integral of the stretch from y = 0 to y
        step = y / n
        values = [_height(where, x, k * step)[1] for k in range(n + 1)]
        return step / 3 * (values[0] + values[-1] + 4 * sum(values[1:-1:2]) + 2 * sum(values[2:-1:2]))

    total = 0.0
    for curve in curves:
        a, b, n = curve.FirstParameter, curve.LastParameter, 400
        points = [curve.value(a + (b - a) * (k + 0.5) / n) for k in range(n)]
        ends = [curve.value(a + (b - a) * k / n).x for k in range(n + 1)]
        total -= sum(inner(p.x, p.y) * (ends[k + 1] - ends[k]) for k, p in enumerate(points))
    return abs(total)


def outlines_of_several_curves():
    """A closed outline inside a face makes one patch, whatever it is drawn with."""
    for where in ("box", "cylinder", "ball"):
        for draw in (_slot, _rectangle, _two_splines):
            doc = App.newDocument("SplitOutline")
            body = doc.addObject("PartDesign::Body", "Body")
            if where == "box":
                base = body.newObject("PartDesign::AdditiveBox", "Box")
                base.Length, base.Width, base.Height = 60, 40, 10
                base.Placement.Base = V(-30, -20, 0)
            elif where == "cylinder":
                base = body.newObject("PartDesign::AdditiveCylinder", "Cylinder")
                base.Radius, base.Height = 15, 60
                base.Placement = App.Placement(V(-30, 0, 0), App.Rotation(V(0, 1, 0), 90))
            else:
                base = body.newObject("PartDesign::AdditiveSphere", "Ball")
                base.Radius = 20
            sketch = doc.addObject("Sketcher::SketchObject", "Outline")
            sketch.Placement.Base = V(0, 0, 10 if where == "box" else 40)
            curves = draw()
            sketch.addGeometry(curves)
            doc.recompute()
            wanted = _height(where, 0, 0)[0]
            face = next(
                n
                for n, f in enumerate(base.Shape.Faces, 1)
                if f.distToShape(Part.Vertex(0, 0, wanted))[0] < 1e-6
            )
            options = {"faces": (base, ["Face%d" % face]), "tool": (sketch, "")}
            if where != "box":
                up = next(o for o in body.Origin.OriginFeatures if o.Role == "Z_Axis")
                options.update(split_type="vector", direction=(up, ""))
            name = "%s, %s" % (where, draw.__name__.strip("_"))
            try:
                step = sf.build(options)
                doc.recompute()
                shape, volume = step.Shape, base.Shape.Volume
                patch = [f for f in shape.Faces if f.distToShape(Part.Vertex(0, 0, wanted))[0] < 1e-6]
                area = _area(where, curves)
                _print(step.isValid() and len(patch) == 1, "%s: one patch %s" % (name, step.getStatusString()))
                _print(
                    abs(sum(f.Area for f in patch) / area - 1) < 1e-3,
                    "%s: its area %.4f, by formula %.4f" % (name, sum(f.Area for f in patch), area),
                )
                _print(abs(shape.Volume / volume - 1) < 1e-6, "%s: the body is as large as before" % name)
            except Exception as exc:
                _print(False, "%s: %s" % (name, exc))
            App.closeDocument(doc.Name)


def time_them():
    shape = plate(20, 15)
    lines = lines_on(shape)
    faces = shape.countElement("Face")

    def best(fn, runs=3):
        out = []
        for _ in range(runs):
            start = work_clock.start()
            fn()
            out.append(work_clock.since(start) * 1000.0)
        return min(out), max(out)

    step = types.SimpleNamespace(Name="Pad")
    doc = types.SimpleNamespace(Name="SplitTime", Objects=[step])
    looks = sf._Looks(doc, {"Pad"})
    looks.merged_away(step, lines, shape)
    looks.still_there(step, lines, shape)

    def settle():
        again = sf._Looks(doc, {"Pad"})
        again.merged_away(step, lines, shape)
        again.still_there(step, lines, shape)

    old = best(lambda: (sf._merged_away(lines, shape), sf._still_there(lines, shape)))
    new = best(settle)
    sf.forget_looks("SplitTime")
    print(
        "split check time one later step per settle, %d faces: old %.0f..%.0f ms, "
        "unchanged step %.2f..%.2f ms" % (faces, old[0], old[1], new[0], new[1]),
        flush=True,
    )


def main(timing=False):
    for check in (check_answers_and_memo, outlines_of_several_curves) + ((time_them,) if timing else ()):
        try:
            check()
        except Exception as exc:
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("split check done %d" % _count[0], flush=True)
