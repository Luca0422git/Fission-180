# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sweep and Pipe along a path with sharp corners, one curve of it given and Chain Selection on:
the whole connected path is followed and the corners are mitred, as in Fusion. Real FreeCAD, no
window; run by Fission180Tests/unit/test_path_corners_freecad.py. Prints "corners check BAD
<what>" for every failed check and "corners check done <n>" at the end.

A section of radius 1.5 mitred at its corners holds area x path length (exactly between straight
legs; within 1 % where an arc runs into the corner).
"""

import math
import traceback

import FreeCAD as App
import Part

from .sketch_profiles_check import V, arc, circle, line

R = 1.5
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("corners check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def bow(x0, y0, x1, y1, x2, y2):
    return Part.Arc(V(x0, y0, 0), V(x1, y1, 0), V(x2, y2, 0))


def bspline(*points):
    curve = Part.BSplineCurve()
    curve.interpolate([V(x, y, 0) for x, y in points])
    return curve


# name: (the path's curves, how many of them one click on the first takes)
PATHS = {
    "one square corner": ([line(0, 0, 0, 20), line(0, 20, 30, 20)], 2),
    "a U": ([line(0, 0, 0, 20), line(0, 20, 30, 20), line(30, 20, 30, -5)], 3),
    "a sharp zigzag": ([line(0, 0, 0, 20), line(0, 20, 17.32, 10), line(17.32, 10, 17.32, 40)], 3),
    "a bend, then a corner": (
        [line(0, 0, 0, 20), arc(10, 20, 10, 90, 180), line(10, 30, 30, 30), line(30, 30, 30, 10)],
        4,
    ),
    "a closed frame": (
        [line(0, -10, 0, 10), line(0, 10, 30, 10), line(30, 10, 30, -10), line(30, -10, 0, -10)],
        4,
    ),
    "a line into an arc": ([line(0, 0, 0, 20), bow(0, 20, 10, 25, 20, 20)], 2),
    "a line into an arc the other way": ([line(0, 0, 0, 20), bow(0, 20, 10, 15, 20, 20)], 2),
    "line, arc, line": (
        [line(0, 0, 0, 20), bow(0, 20, 10, 25, 20, 20), line(20, 20, 20, 0)],
        3,
    ),
    "a line into a spline": (
        [line(0, 0, 0, 20), bspline((0, 20), (10, 22), (20, 30), (30, 28))],
        2,
    ),
    "a fork: the way straight on": (
        [line(0, 0, 0, 20), line(0, 20, 0, 40), line(0, 20, 30, 20)],
        2,
    ),
    "a fork with no way straight on": (
        [line(0, 0, 0, 20), line(0, 20, 20, 30), line(0, 20, 30, 20)],
        1,
    ),
}


def _design(curves_):
    doc = App.newDocument("corners")
    body = doc.addObject("PartDesign::Body", "Body")
    plane = {getattr(o, "Role", ""): o for o in body.Origin.OutList}
    sketches = []
    for role, geometry in (("XY_Plane", circle(0, 0, R)), ("XZ_Plane", curves_)):
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(plane[role], "")]
        sketch.MapMode = "FlatFace"
        sketch.addGeometry(geometry, False)
        sketches.append(sketch)
    doc.recompute()
    return doc, sketches[0], sketches[1]


def _first(path):
    """The path's edge at the start of the first line drawn."""
    for i, edge in enumerate(path.Shape.Edges, start=1):
        if edge.Curve.TypeId == "Part::GeomLine" and abs(edge.CenterOfMass.x) < 1e-9:
            if edge.CenterOfMass.z < 20:
                return "Edge%d" % i
    raise ValueError("the first line")


def built(kind, name, geometry, count):
    from fission180 import curves, pipe, sweep, timeline_ops

    doc, profile, path = _design(geometry)
    try:
        start = _first(path)
        names = curves.path_chain(path, start)
        picks = pipe.expand([(path, start)], True)
        _print(names[0] == start and len(names) == count and [s for _o, s in picks] == names,
               "%s, %s: %d curves in the chain, expected %d (%s)"
               % (kind, name, len(names), count, names))  # fmt: skip
        if kind == "sweep":
            step = sweep.build([(profile, "InternalFace1")], [(path, n) for n in names], [],
                               {"operation": "new_body"})  # fmt: skip
        else:
            step = pipe.build(picks, {"section_size": 2 * R, "operation": "new_body"})
        doc.recompute()
        length = sum(path.Shape.getElement(n).Length for n in names)
        want = math.pi * R * R * length
        shape = step.Shape
        near = 0.01 if any(path.Shape.getElement(n).Curve.TypeId != "Part::GeomLine"
                           for n in names) else 1e-5  # fmt: skip
        _print(abs(shape.Volume / want - 1) < near and shape.isValid() and len(shape.Solids) == 1
               and timeline_ops.problem(step) == ("", ""),
               "%s, %s: %.3f, expected %.3f, valid %s (%s)" % (kind, name, shape.Volume, want,
               shape.isValid(), timeline_ops.problem(step)))  # fmt: skip
    finally:
        App.closeDocument(doc.Name)


def bodies():
    """Edges of a body: the rounded rim of a plate in one click; a sharp box edge alone."""
    from fission180 import curves

    box = Part.makeBox(40, 30, 10)
    rounded = box.makeFillet(5, [e for e in box.Edges if abs(e.tangentAt(0).z) > 0.9])
    doc = App.newDocument("rim")
    for shape, count in ((rounded, 8), (box, 1)):
        obj = doc.addObject("Part::Feature", "Plate")
        obj.Shape = shape
        top = [i for i, e in enumerate(shape.Edges, start=1)
               if e.CenterOfMass.z > 9.9 and e.Curve.TypeId == "Part::GeomLine"]  # fmt: skip
        for chain in (curves.path_chain, curves.chain):
            found = chain(obj, "Edge%d" % top[0])
            _print(len(found) == count and all(shape.getElement(n).CenterOfMass.z > 9.9
                                               for n in found),
                   "a plate's rim: %s, expected %d" % (found, count))  # fmt: skip
    App.closeDocument(doc.Name)


CORNER = [line(0, 0, 0, 20), line(0, 20, 30, 20)]


def _swept(profile, path, names, rail, options):
    from fission180 import sweep

    return sweep.build([(profile, "InternalFace1")], [(path, n) for n in names],
                       [(path, n) for n in rail], dict(options, operation="new_body"))  # fmt: skip


def rails():
    """A guide rail beside a path with a corner, one curve of each clicked: the profile keeps its
    size beside a rail at the same distance, and grows with one that leaves (every scaling)."""
    from fission180 import curves

    disc = math.pi * R * R
    beside = [line(3, 0, 3, 17), line(3, 17, 30, 17)]
    leaving = [line(3, 0, 6, 14), line(6, 14, 30, 11)]
    grown = {"none": disc * 50, "scale": None, "stretch": None}
    for what, curves_, volumes in (("beside", beside, dict.fromkeys(grown, disc * 50)),
                                   ("leaving", leaving, grown)):  # fmt: skip
        for scaling, want in volumes.items():
            doc, profile, path = _design(CORNER + curves_)
            starts = {}
            for i, edge in enumerate(path.Shape.Edges, start=1):
                ends = [v.Point for v in edge.Vertexes]
                for x in (0, 3):
                    if any((p - V(x, 0, 0)).Length < 1e-6 for p in ends):
                        starts[x] = curves.path_chain(path, "Edge%d" % i)
            _print([len(starts[x]) for x in (0, 3)] == [2, 2], "path and rail: %s" % starts)
            options = {"type": "rail", "scaling": scaling}
            step = _swept(profile, path, starts[0], starts[3], options)
            doc.recompute()
            shape = step.Shape
            if want is None:  # the leg to x = 30 ends 3 times (9 / 3) as wide: 3 or 9 times the area
                cut = sum(Part.Face(w).Area for w in shape.slice(V(1, 0, 0), 29.9999))
                near = abs(cut / (disc * (9 if scaling == "scale" else 3)) - 1) < 1e-2
            else:
                cut, near = 0, abs(shape.Volume - want) < 0.02
            _print(near and shape.isValid() and len(shape.Solids) == 1,
                   "a rail %s, %s: %.3f, expected %s, at the end %.3f, valid %s"
                   % (what, scaling, shape.Volume, want, cut, shape.isValid()))  # fmt: skip
            App.closeDocument(doc.Name)


def tapered():
    """A taper goes on evenly round the corner; a sweep of an older design keeps its shape."""
    doc, profile, path = _design(CORNER)
    step = _swept(profile, path, ["Edge1", "Edge2"], [], {"taper": 2.0})
    doc.recompute()
    shape = step.Shape
    grow = math.tan(math.radians(2.0))
    for along, normal, at in ((2, V(0, 0, 1), 2), (40, V(1, 0, 0), 20), (48, V(1, 0, 0), 28)):
        area = sum(Part.Face(w).Area for w in shape.slice(normal, at))
        want = math.pi * (R + along * grow) ** 2
        _print(abs(area / want - 1) < 5e-3, "taper at %d: %.3f, expected %.3f" % (along, area, want))
    _print(shape.isValid() and len(shape.Solids) == 1, "the tapered sweep is one valid solid")
    whole = shape.Volume
    step.MitredCorners = False
    step.touch()
    doc.recompute()
    _print(abs(step.Shape.Volume - whole) > 1, "a step of an older design: %.3f, not %.3f"
           % (step.Shape.Volume, whole))  # fmt: skip
    App.closeDocument(doc.Name)


def cannot():
    """What the kernel cannot carry round a corner is said in plain words, nothing is made."""
    from fission180 import sweep

    for what, geometry, options, word in (
        ("turns back", [line(0, 0, 0, 20), line(0, 20, 0.2, 0)], {}, "sharper"),
        ("a twist", CORNER, {"twist": 90.0}, "turned"),
        ("not turning", CORNER, {"orientation": "parallel"}, "Orientation Perpendicular"),
        ("a taper past an arc", PATHS["a line into an arc"][0], {"taper": 1.0}, "Round that corner"),
    ):
        doc, profile, path = _design(geometry)
        before = len(doc.Objects)
        try:
            _swept(profile, path, ["Edge1", "Edge2"], [], options)
            _print(False, "%s was swept" % what)
        except sweep.SweepError as exc:
            _print(word in str(exc) and len(doc.Objects) == before, "%s: %s" % (what, exc))
        App.closeDocument(doc.Name)


def by_an_ai():
    """The AI's sf_sweep and sf_pipe: round the corner from step rules 8 on, not before."""
    from fission180.ai.ops import core, primitive_ops, step_rules, sweep_loft_ops  # noqa: F401

    class Builder:
        pass

    doc, _profile, path = _design([line(0, 0, 0, 20), line(0, 20, 30, 20)])
    builder = Builder()
    builder.objects, builder.ops = {"p": path}, {"p": "sketch"}
    for rules, count in ((8, 2), (7, 1)):
        corners = step_rules.chains_corners({"rules": rules})
        found = sweep_loft_ops.curves_of(builder, {"sketch": "p", "at": [0, 10]}, "here", corners)
        piped = primitive_ops._path(
            builder, {"id": "x", "rules": rules, "path": {"sketch": "p", "edge": 1}}
        )
        _print(len(found) == count and len(piped) == count,
               "rules %d: %d and %d curves, expected %d" % (rules, len(found), len(piped), count))
    App.closeDocument(doc.Name)


def main():
    from fission180 import sketch_area_fill

    sketch_area_fill.install()  # (as at start-up)
    cases = [(built, (kind, name, *PATHS[name])) for kind in ("sweep", "pipe") for name in PATHS]
    cases += [(case, ()) for case in (bodies, rails, tapered, cannot, by_an_ai)]
    for case, args in cases:
        try:
            case(*args)
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s %s raised %s: %s" % (case.__name__, args[:2], type(exc).__name__, exc))
            for name in list(App.listDocuments()):
                App.closeDocument(name)
    print("corners check done %d" % _count[0], flush=True)
