# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat faces that OpenCASCADE made B-spline surfaces, taken as flat by every tool that needs a
flat face (fission180/flat_faces.py), run in real FreeCAD without a window
(Fission180Tests/unit/test_flat_bspline_walls_freecad.py runs it).

Luca's tapered prism (2026-12-18: a triangle extruded with a taper, Fission 180's own extrude)
has three walls that are OpenCASCADE loft's B-spline surfaces, flat as they are; so has a loft
from a 40 x 40 square to a 40 x 20 rectangle (its two upright walls). Before, a tool that asked
"is this face a Plane?" refused them or took them as curved:

  Create Sketch        no sketch target on a wall
  Full Round           "no two parallel side faces" on the loft's top
  Press Pull           a wall offset as a free-form face: 9 faces, its neighbours not extended
  Move (Faces)         "Only flat faces ... can be moved"
  Draft                "The fixed plane must be flat"
  Mirror               "The mirror plane must be flat"
  Offset Plane         "... is not flat"; Plane at Angle about the edge between two walls
                       started from another plane than theirs
  Hole                 placed on a wall as on a free-form face (it did not follow the wall)
  Joint                Between Two Faces: "needs flat faces"
  Measure              no angle between two walls
  Split (Extend)       the wall not carried on as its whole plane
  Emboss               laid on a wall as on a face "curved in two directions"

Each check measures the tool's own answer on the walls against the planes of the walls (read off
their poles). Prints "flat walls OK|BAD <what>" per check and "flat walls done <n>".
"""

import math

import FreeCAD as App
import Part

from fission180 import extrude_prism, flat_faces

V = App.Vector
SIN = math.sin
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("flat walls %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _run(what, fn):
    """fn()'s answer, or the exception it raised (printed as a failed check)."""
    try:
        return fn()
    except Exception as exc:
        _print(False, "%s raised %s: %s" % (what, type(exc).__name__, exc))
        return None


# -- parts ----------------------------------------------------------------------------------------
def tapered_prism():
    """A triangle (corners 30 mm from the axis) extruded 100 mm with a -5 degree taper."""
    pts = [
        V(
            30.0 * math.cos(math.radians(90 + 120 * k)),
            30.0 * math.sin(math.radians(90 + 120 * k)),
            0,
        )
        for k in range(3)
    ]
    face = Part.Face(Part.makePolygon(pts + [pts[0]]))
    return extrude_prism.tapered(face, V(0, 0, 100), -5.0, holes="fusion")


def rect_loft():
    """A ruled loft from a 40 x 40 square (z = 0) to a 40 x 20 rectangle (z = 30, y 10..30):
    its walls at x = 0 and x = 40 stand upright, parallel, and are B-spline surfaces."""
    a = Part.makePolygon([V(0, 0, 0), V(40, 0, 0), V(40, 40, 0), V(0, 40, 0), V(0, 0, 0)])
    b = Part.makePolygon([V(0, 10, 30), V(40, 10, 30), V(40, 30, 30), V(0, 30, 30), V(0, 10, 30)])
    return Part.makeLoft([a, b], True, True)


def walls(shape):
    return [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, start=1)
        if f.Surface.__class__.__name__ == "BSplineSurface"
    ]


def outward(face):
    u0, u1, v0, v1 = face.ParameterRange
    n = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    n.normalize()
    return n


def poles_plane(face):
    """(point, unit normal) of the plane the face's poles lie in, normal out of the part."""
    poles = [p for row in face.Surface.getPoles() for p in row]
    n = (poles[1] - poles[0]).cross(poles[2] - poles[0])
    n.normalize()
    if n.dot(outward(face)) < 0:
        n = n * -1.0
    return poles[0], n


def same_dir(a, b, tol=1e-9):
    a, b = V(a), V(b)
    a.normalize()
    b.normalize()
    return a.dot(b) > 1.0 - tol


def convex(planes, box=1000.0):
    """The solid inside all half-spaces (point, outward normal): a convex part."""
    solid = Part.makeBox(2 * box, 2 * box, 2 * box, V(-box, -box, -box))
    for point, normal in planes:
        half = Part.makeBox(4 * box, 4 * box, 2 * box, V(-2 * box, -2 * box, 0))
        half.Placement = App.Placement(point, App.Rotation(V(0, 0, 1), normal))
        solid = solid.cut(half)
    return solid


# -- the cases ------------------------------------------------------------------------------------
def case_parts(prism, loft):
    for label, shape, count in (("tapered prism", prism, 3), ("rect loft", loft, 2)):
        names = walls(shape)
        _print(
            len(names) == count and all(flat_faces.flat(shape.getElement(n)) for n in names),
            "%s: %d B-spline walls, flat (%s)" % (label, count, names),
        )
        plane = flat_faces.plane_of(shape.getElement(names[0]))
        point, normal = poles_plane(shape.getElement(names[0]))
        _print(
            plane is not None
            and abs(abs(V(plane.Axis).dot(normal)) - 1.0) < 1e-12
            and abs((plane.Position - point).dot(normal)) < 1e-9,
            "%s: plane_of is the plane of its poles" % label,
        )


def case_sketch(doc, prism_obj, wall):
    from fission180 import sketch_ui

    class Pick:
        Object = prism_obj
        SubElementNames = [wall]

    target = _run("sketch_target", lambda: sketch_ui.sketch_target([Pick()]))
    _print(target == (prism_obj, wall), "Create Sketch: a wall is a sketch target (%s)" % (target,))
    sketch = doc.addObject("Sketcher::SketchObject", "WallSketch")
    sketch.AttachmentSupport = [(prism_obj, wall)]
    sketch.MapMode = "FlatFace"
    doc.recompute()
    z = sketch.Placement.Rotation.multVec(V(0, 0, 1))
    _point, normal = poles_plane(prism_obj.Shape.getElement(wall))
    _print(
        "Invalid" not in sketch.State and same_dir(z, normal),
        "Create Sketch: attached flat on the wall, facing out (%s)" % list(sketch.State),
    )


def case_full_round(loft):
    from fission180 import fillet_sets

    top = [
        "Face%d" % i
        for i, f in enumerate(loft.Faces, start=1)
        if f.Surface.__class__.__name__ == "Plane" and f.CenterOfMass.z > 29.9
    ][0]
    sides = _run("side_faces", lambda: fillet_sets.side_faces(loft, top))
    upright = sorted(n for n in walls(loft) if abs(loft.getElement(n).CenterOfMass.x - 20.0) > 19.0)
    _print(
        sides is not None and sorted(sides) == upright,
        "Full Round: the loft's top rounds between its two upright B-spline walls (%s)" % (sides,),
    )
    size = _run(
        "full_round_size",
        lambda: fillet_sets.full_round_size(loft, [sides[0], top, sides[1]]) if sides else None,
    )
    _print(size is not None and abs(size - 20.0) < 1e-6, "Full Round: radius %r (20)" % size)


def case_press_pull(prism, wall):
    from fission180 import presspull_core

    face = prism.getElement(wall)
    for distance in (2.0, -2.0):
        result = _run("press_pull", lambda: presspull_core.press_pull(prism, [face], distance))
        if result is None:
            continue
        planes = []
        for f in prism.Faces:
            point, normal = (
                poles_plane(f)
                if f.Surface.__class__.__name__ == "BSplineSurface"
                else (f.Vertexes[0].Point, outward(f))
            )
            if f.isSame(face):
                point = point + normal * distance
            planes.append((point, normal))
        expect = convex(planes)
        apart = result.cut(expect).Volume + expect.cut(result).Volume
        kinds = sorted(set(f.Surface.__class__.__name__ for f in result.Faces))
        # (the walls rebuilt as planes, the upright edges as lines: flat_faces.as_planes)
        _print(
            result.isValid()
            and len(result.Faces) == 5
            and len(result.Vertexes) == 6
            and kinds == ["Plane"]
            and abs(result.Volume - expect.Volume) < 1e-9 * expect.Volume
            and apart < 1e-6,
            "Press Pull %+g mm on a wall: the wall moved, its neighbours carried on, all planes: "
            "%d faces, %d corners, %s, %.6f mm3 (%.6f)"
            % (
                distance,
                len(result.Faces),
                len(result.Vertexes),
                kinds,
                result.Volume,
                expect.Volume,
            ),
        )


def case_move_face(prism, wall):
    """Move Object Faces: a wall, and the cap over the walls, which go on to meet it."""
    from fission180 import move_face

    cap = max(range(len(prism.Faces)), key=lambda i: prism.Faces[i].CenterOfMass.z)
    for name, by in ((wall, V(2, 1, 0)), ("Face%d" % (cap + 1), V(0, 0, 4))):
        face = prism.getElement(name)
        what = "Move %s by %s" % (name, tuple(by))
        result = _run(what, lambda: move_face.move_faces(prism, [face], App.Placement(by, App.Rotation())))
        if result is None:
            continue
        planes = []
        for f in prism.Faces:
            spline = f.Surface.__class__.__name__ == "BSplineSurface"
            point, normal = poles_plane(f) if spline else (f.Vertexes[0].Point, outward(f))
            planes.append((point + by if f.isSame(face) else point, normal))
        expect = convex(planes)
        apart = result.cut(expect).Volume + expect.cut(result).Volume
        _print(
            result.isValid() and len(result.Faces) == 5 and apart < 1e-6,
            "%s: its plane moved, its neighbours carried on (%d faces, %.1e mm3 off)" % (what, len(result.Faces), apart),
        )


def case_draft(loft_obj):
    from fission180 import drafting

    loft = loft_obj.Shape
    wall = [n for n in walls(loft) if loft.getElement(n).CenterOfMass.x < 1.0][0]
    top = [
        "Face%d" % i
        for i, f in enumerate(loft.Faces, start=1)
        if f.Surface.__class__.__name__ == "Plane" and f.CenterOfMass.z > 29.9
    ][0]
    ref = (loft_obj, wall)
    spec = _run("build_spec", lambda: drafting.build_spec(ref, {"angle": 3.0}))
    if spec is None:
        return
    _print(
        drafting.needs_own_feature({}, loft, ref, [top]),
        "Draft: a B-spline wall as the fixed plane goes to Fission 180's own draft (FreeCAD's "
        "takes only a Plane)",
    )
    result = _run("draft_shape", lambda: drafting.draft_shape(loft, [top], spec))
    if result is None:
        return
    pull = V(spec["pull"])
    tops = [f for f in result.Faces if outward(f).z > 0.9]
    lean = [abs(outward(f).dot(pull)) for f in tops]
    _print(
        result.isValid() and len(tops) == 1 and abs(lean[0] - SIN(math.radians(3.0))) < 1e-9,
        "Draft 3 degrees of the top with the wall as the fixed plane: the top leans %s (sin 3 = "
        "%.9f)" % (["%.9f" % x for x in lean], SIN(math.radians(3.0))),
    )


def case_mirror(prism_obj, wall):
    from fission180 import pattern

    prism = prism_obj.Shape
    point, normal = poles_plane(prism.getElement(wall))
    found = _run("plane_of", lambda: pattern.plane_of((prism_obj, wall)))
    if found is None:
        return
    p, n = found
    _print(
        abs((p - point).dot(normal)) < 1e-9 and abs(abs(n.dot(normal)) - 1.0) < 1e-12,
        "Mirror: the wall is the mirror plane",
    )
    _print(
        pattern._flat_not_plane((prism_obj, wall)),
        "Mirror: across a B-spline wall it is Fission 180's own (FreeCAD's Mirrored takes only "
        "a Plane)",
    )
    image = pattern._moved(prism, ("mirror", p, n))
    c, ci = prism.CenterOfMass, image.CenterOfMass
    reflected = c - normal * (2.0 * (c - point).dot(normal))
    _print(
        abs(image.Volume - prism.Volume) < 1e-6 and (ci - reflected).Length < 1e-6,
        "Mirror: the image is the prism reflected in its wall",
    )


def case_construct(prism_obj, wall):
    from fission180 import construct

    prism = prism_obj.Shape
    point, normal = poles_plane(prism.getElement(wall))
    kinds = construct.kinds_of(prism_obj, wall)
    _print("plane" in kinds, "Offset Plane: a wall counts as a plane (%s)" % sorted(kinds))
    place = _run(
        "OffsetPlane",
        lambda: construct.compute("OffsetPlane", [(prism_obj, wall)], values={"distance": 5.0}),
    )
    if place is not None:
        z = place.Rotation.multVec(V(0, 0, 1))
        _print(
            abs(abs(z.dot(normal)) - 1.0) < 1e-9
            and abs((place.Base - point).dot(normal) - 5.0) < 1e-6,
            "Offset Plane 5 mm from the wall: parallel to it, 5 mm out (%.9f)"
            % (place.Base - point).dot(normal),
        )
    # Plane at Angle 0 about the edge between two walls: the plane of one of them
    edge = [
        "Edge%d" % i
        for i, e in enumerate(prism.Edges, start=1)
        if e.BoundBox.ZMin < 1e-6 and e.BoundBox.ZMax > 99.0
    ][0]
    place = _run(
        "PlaneAtAngle",
        lambda: construct.compute("PlaneAtAngle", [(prism_obj, edge)], values={"angle": 0.0}),
    )
    if place is not None:
        z = place.Rotation.multVec(V(0, 0, 1))
        normals = [poles_plane(prism.getElement(w))[1] for w in walls(prism)]
        _print(
            any(abs(abs(z.dot(n)) - 1.0) < 1e-9 for n in normals),
            "Plane at Angle 0 about the edge between two walls: the plane of a wall",
        )


def case_hole(doc, prism_obj, wall):
    from fission180 import hole

    prism = prism_obj.Shape
    face = prism.getElement(wall)
    _point, normal = poles_plane(face)
    sketch = doc.addObject("Sketcher::SketchObject", "HoleSketch")
    how = _run("_attach", lambda: hole._attach(sketch, None, prism_obj, wall, face.CenterOfMass))
    doc.recompute()
    z = sketch.Placement.Rotation.multVec(V(0, 0, 1))
    _print(
        how == "planar" and sketch.MapMode == "FlatFace" and same_dir(z, normal),
        "Hole on a wall: its sketch lies flat on the wall and follows it (%s, %s)"
        % (how, [s[1] for s in sketch.AttachmentSupport]),
    )


def case_joint(prism, wall):
    from fission180 import joints

    found = _run("joints._plane_of", lambda: joints._plane_of(prism, wall))
    if found is not None:
        _point, normal = poles_plane(prism.getElement(wall))
        _print(same_dir(found[1], normal), "Joint Between Two Faces: a wall is a flat face")


def case_measure(prism_obj):
    from fission180 import measure

    prism = prism_obj.Shape
    a, b = walls(prism)[:2]
    na, nb = poles_plane(prism.getElement(a))[1], poles_plane(prism.getElement(b))[1]
    expect = math.degrees(math.acos(abs(na.dot(nb))))
    got = _run(
        "measure.angle",
        lambda: measure.angle(measure.entity(prism_obj, a), measure.entity(prism_obj, b)),
    )
    _print(
        got is not None and abs(got - expect) < 1e-9,
        "Measure: the angle between two walls %r (%.9f)" % (got, expect),
    )


def case_split(prism_obj, wall):
    from fission180 import split

    prism = prism_obj.Shape
    point, normal = poles_plane(prism.getElement(wall))
    around = Part.makeBox(200, 200, 200, V(-100, -100, -50))
    tool = _run("tool_shape", lambda: split.tool_shape((prism_obj, wall), True, around))
    if tool is None:
        return
    face = tool.Faces[0]
    on = all(abs((v.Point - point).dot(normal)) < 1e-7 for v in tool.Vertexes)
    _print(
        face.Surface.__class__.__name__ == "Plane" and on and face.Area > 200 * 200,
        "Split with Extend: the wall is carried on as its whole plane (%s, %.0f mm2)"
        % (face.Surface.__class__.__name__, face.Area),
    )


def case_emboss(prism, wall):
    from fission180 import emboss

    face = prism.getElement(wall)
    point, normal = poles_plane(face)
    centre = face.CenterOfMass
    x = V(0, 0, 1).cross(normal)
    x.normalize()
    y = normal.cross(x)
    square = Part.Face(
        Part.makePolygon(
            [
                centre + normal * 5 + x * a + y * b
                for a, b in ((-5, -5), (5, -5), (5, 5), (-5, 5), (-5, -5))
            ]
        )
    )
    wrap = _run("Wrap", lambda: emboss.Wrap([face], centre + normal * 5, normal, x, y, {}))
    if wrap is None:
        return
    _print(
        emboss.surface_kind(face) == "plane" and wrap.kind == "plane" and not wrap.note,
        "Emboss: a wall is flat (%s, note %r)" % (wrap.kind, wrap.note),
    )
    tool = _run("tool_shape", lambda: emboss.tool_shape([square], wrap, 1.0, "emboss"))
    if tool is None:
        return
    heights = [(v.Point - point).dot(normal) for v in tool.Vertexes]
    _print(
        abs(tool.Volume - 100.0 * (1.0 + emboss.core.EPS)) < 1e-6
        and abs(max(heights) - 1.0) < 1e-6,
        "Emboss 1 mm of a 10 mm square on a wall: a straight block on it, 1 mm out (%.6f mm3, "
        "%.6f high)" % (tool.Volume, max(heights)),
    )


def main():
    doc = App.newDocument("FlatWalls")
    try:
        prism_obj = doc.addObject("Part::Feature", "Prism")
        prism_obj.Shape = tapered_prism()
        loft_obj = doc.addObject("Part::Feature", "Loft")
        loft_obj.Shape = rect_loft()
        doc.recompute()
        prism, loft = prism_obj.Shape, loft_obj.Shape
        wall = walls(prism)[2]  # (the wall OpenCASCADE's own test of flatness says no to)
        for case, args in (
            (case_parts, (prism, loft)),
            (case_sketch, (doc, prism_obj, wall)),
            (case_full_round, (loft,)),
            (case_press_pull, (prism, wall)),
            (case_move_face, (prism, wall)),
            (case_draft, (loft_obj,)),
            (case_mirror, (prism_obj, wall)),
            (case_construct, (prism_obj, wall)),
            (case_hole, (doc, prism_obj, wall)),
            (case_joint, (prism, wall)),
            (case_measure, (prism_obj,)),
            (case_split, (prism_obj, wall)),
            (case_emboss, (prism, wall)),
        ):
            try:
                case(*args)
            except Exception as exc:  # a case that breaks is a failed check, not a crash
                import traceback

                traceback.print_exc()
                _print(False, "%s raised %r" % (case.__name__, exc))
    finally:
        App.closeDocument(doc.Name)
    print("flat walls done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
