# SPDX-License-Identifier: LGPL-2.1-or-later
"""Straight edges that OpenCASCADE made B-spline curves, taken as straight by the tools that need
a straight edge (fission180/edge_kind.py is_straight), run in real FreeCAD without a window
(Fission180Tests/unit/test_straight_bspline_edges_freecad.py runs it).

The upright edges of Luca's tapered prism (2026-12-18: a triangle extruded with a taper) are
OpenCASCADE loft's B-spline curves of degree 1, straight as they are. Before, a tool that asked
"is this edge a Line?" refused them or took them as curves:

  Asymmetric fillet    "it is a freeform (spline) curve, not a straight line or a circle"
  Pattern              "The direction must be a straight edge" (direction, circular axis)
  Move (rotate axis)   no axis
  Measure              no angle between two of them
  Revolve              "The axis must be straight"
  Joint / hole snaps   no midpoint snap on them from a wall
  Sketch Project       a spline in the sketch (FreeCAD's own projection: core patch #30, a
                       full build; reported here, not checked: stock FreeCAD gives a spline)

Each check measures the tool's own answer against the edge's ends. Prints "straight edges
OK|BAD|INFO <what>" per check and "straight edges done <n>".
"""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless.flat_bspline_walls_check import (
    outward,
    poles_plane,
    tapered_prism,
    walls,
)
from fission180 import edge_kind

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("straight edges %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _run(what, fn):
    try:
        return fn()
    except Exception as exc:
        _print(False, "%s raised %s: %s" % (what, type(exc).__name__, exc))
        return None


def uprights(shape):
    return [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, start=1)
        if e.BoundBox.ZMin < 1e-6 and e.BoundBox.ZMax > 99.0
    ]


def ends(edge):
    return edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)


def along(edge):
    a, b = ends(edge)
    d = b - a
    d.normalize()
    return d


def parallel(a, b, tol=1e-9):
    a, b = V(a), V(b)
    a.normalize()
    b.normalize()
    return abs(abs(a.dot(b)) - 1.0) < tol


def case_kind(shape, names):
    edges = [shape.getElement(n) for n in names]
    _print(
        all(e.Curve.__class__.__name__ == "BSplineCurve" for e in edges)
        and all(edge_kind.is_straight(e) and not edge_kind.is_line(e) for e in edges),
        "the prism's 3 upright edges are straight B-spline curves",
    )


def case_asymmetric(shape, name):
    from fission180 import blend, fillet_live, fillet_sets, flat_faces
    from Fission180Tests.headless.fillet_variable_asymmetric_check import spec_of

    row = {"radius_type": "asymmetric", "distance": 3.0, "distance2": 2.0}
    spec, flat = spec_of([row], [[name]])
    result = _run("Asymmetric", lambda: fillet_sets.compute(shape, spec, flat))
    if result is None:
        return
    edge = shape.getElement(name)
    a, b = ends(edge)
    d = along(edge)
    info = blend.ShapeInfo(shape)
    items, _square = fillet_sets.asymmetric_items(info, row, [name], True)
    _index, first, second = items[0]
    rounds = [f for f in result.Faces if not flat_faces.flat(f)]
    found = []
    for face, distance in zip(blend.faces_of(shape, edge), (first, second)):
        point, normal = poles_plane(face)
        best = None
        for r in rounds:
            for e in r.Edges:
                p, q = ends(e)
                mid = e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))
                if any(abs((x - point).dot(normal)) > 1e-7 for x in (p, q, mid)):
                    continue
                if (q - p).Length < 1e-6 or not parallel(q - p, d):
                    continue
                off = mid - a
                gap = (off - d * off.dot(d)).Length
                best = gap if best is None or gap < best else best
        found.append((best, distance))
    _print(
        result.isValid()
        and len(result.Solids) == 1
        and all(g is not None and abs(g - want) < 1e-6 for g, want in found),
        "Asymmetric 3 / 2 on an upright edge: the round meets each wall at its distance (%s)"
        % ["%.7f (%g)" % (g or -1, want) for g, want in found],
    )
    picture = _run("live picture", lambda: fillet_live.Picture(info, spec, [[name]]))
    if picture is not None:
        faces = Part.Compound(result.Faces)
        far = max(faces.distToShape(Part.Vertex(V(*p)))[0] for p in picture.points(spec))
        _print(far < 1e-5, "Asymmetric: the live picture is the result (%.2g mm off)" % far)


def case_pattern_move(obj, name):
    from fission180 import move, pattern

    edge = obj.Shape.getElement(name)
    got = _run("pattern.direction_of", lambda: pattern.direction_of((obj, name)))
    if got is not None:
        _print(parallel(got[1], along(edge)), "Pattern: an upright edge gives the direction")
    got = _run("pattern.axis_of", lambda: pattern.axis_of((obj, name)))
    if got is not None:
        _print(parallel(got[1], along(edge)), "Circular Pattern: an upright edge is the axis")
    _print(
        pattern._straight_not_line((obj, name)),
        "Pattern: about / along it, Fission 180's own pattern (FreeCAD's takes only a Line)",
    )
    got = _run("move.axis_of", lambda: move.axis_of(obj, name))
    _print(
        got is not None and parallel(got[1], along(edge)),
        "Move: an upright edge is a rotate axis (%s)" % (got,),
    )


def case_measure(obj, names):
    from fission180 import measure

    a, b = [obj.Shape.getElement(n) for n in names[:2]]
    expect = math.degrees(math.acos(min(1.0, abs(along(a).dot(along(b))))))
    got = _run(
        "measure.angle",
        lambda: measure.angle(measure.entity(obj, names[0]), measure.entity(obj, names[1])),
    )
    _print(
        got is not None and abs(got - expect) < 1e-9,
        "Measure: the angle between two upright edges %r (%.9f)" % (got, expect),
    )


def case_revolve(doc, obj, name):
    from fission180 import revolve

    edge = obj.Shape.getElement(name)
    ref = _run("axis_from_pick", lambda: revolve.axis_from_pick(obj, name))
    _print(ref == (obj, name), "Revolve: an upright edge is an axis (%s)" % (ref,))
    line = _run("axis_line", lambda: revolve.axis_line((obj, name)))
    if line is not None:
        a, _b = ends(edge)
        off = line[0] - a
        _print(
            parallel(line[1], along(edge))
            and (off - along(edge) * off.dot(along(edge))).Length < 1e-9,
            "Revolve: its axis line is the edge's line",
        )
    # FreeCAD's Revolution turns only about a Line: a hidden AxisLink (a line) stands in
    _print(revolve._bent_line(obj, name), "Revolve: the edge takes an AxisLink, a Line")
    link = doc.addObject("Part::Part2DObjectPython", "Axis")
    revolve.AxisLink(link)
    link.Source = obj
    link.SourceSub = name
    doc.recompute()
    made = link.Shape.Edges[0] if not link.Shape.isNull() and link.Shape.Edges else None
    _print(
        made is not None and edge_kind.is_line(made) and parallel(along(made), along(edge)),
        "Revolve: the AxisLink is a Line along the edge",
    )


def case_snaps(shape):
    from fission180 import hole_snaps

    wall = walls(shape)[0]
    face = shape.getElement(wall)
    middles = sorted(
        (e.valueAt(0.5 * (e.FirstParameter + e.LastParameter)) for e in face.Edges),
        key=lambda p: (p.x, p.y, p.z),
    )
    snaps = _run("hole_snaps.snaps", lambda: hole_snaps.snaps(shape, wall)) or []
    got = [s["point"] for s in snaps if s["kind"] == "midpoint"]
    _print(
        len(got) == 4 and all(any((p - q).Length < 1e-9 for q in got) for p in middles),
        "Joint / hole snaps: a wall gives the middles of its 4 edges, the 2 upright ones too (%d)"
        % len(got),
    )


def case_project(doc, obj, name):
    """Informative: FreeCAD's projection (core patch #30 makes it a line in a full build)."""
    sketch = doc.addObject("Sketcher::SketchObject", "Project")
    sketch.AttachmentSupport = [(obj, walls(obj.Shape)[0])]
    sketch.MapMode = "FlatFace"
    doc.recompute()
    sketch.addExternal(obj.Name, name)
    doc.recompute()
    kinds = [g.__class__.__name__ for g in sketch.ExternalGeo][2:]
    print("straight edges INFO Sketch Project of an upright edge gives %s" % kinds, flush=True)


def main():
    doc = App.newDocument("StraightEdges")
    try:
        obj = doc.addObject("Part::Feature", "Prism")
        obj.Shape = tapered_prism()
        doc.recompute()
        shape = obj.Shape
        names = uprights(shape)
        for case, args in (
            (case_kind, (shape, names)),
            (case_asymmetric, (shape, names[0])),
            (case_pattern_move, (obj, names[0])),
            (case_measure, (obj, names)),
            (case_revolve, (doc, obj, names[0])),
            (case_snaps, (shape,)),
            (case_project, (doc, obj, names[0])),
        ):
            try:
                case(*args)
            except Exception as exc:  # a case that breaks is a failed check, not a crash
                import traceback

                traceback.print_exc()
                _print(False, "%s raised %r" % (case.__name__, exc))
    finally:
        App.closeDocument(doc.Name)
    print("straight edges done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
