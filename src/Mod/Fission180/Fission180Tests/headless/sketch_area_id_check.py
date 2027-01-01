# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step keeps its sketch areas when the sketch changes (fission180/sketch_area_id.py): the
book report's drone ("Not changed: with Arm_Length = 60, Extrude 1 would break: Sub shape not
found: Sketch.InternalFace56"). Real FreeCAD, no window; run by
Fission180Tests/unit/test_sketch_area_id_freecad.py. Prints "areas check BAD <what>" for every
failed check and "areas check done <n>" at the end.

lens      two overlapping circles, the lens between them extruded; the second circle is moved
          past the first and back, further away and almost onto it: FreeCAD loses the lens
          each time ("?InternalFace3"), the extrude finds it again, also under another number
plate     the acceptance test: a 6 x 6 grid of squares with a hole in one of them (37 areas),
          the 18 squares of a checkerboard extruded; the grid's pitch (a named dimension all
          the others follow) is changed four times, then the hole is moved onto lines and
          corners of the grid (FreeCAD alone then loses a square without a word): every
          time the same 18 squares, as a solid whose volume is known
offset    the same through the hidden helper an extrude with Start: Offset uses
revolve   a revolve of one of several areas follows too
legacy    a design saved without the notes: they are taken before its first change (in
          memory: the design is not changed by being opened) and the extrude follows
undo      a pitch change undone and redone
elsewhere the area taken into another body, a line drawn across another area, Undo and Redo
cut       lines drawn across several picked areas, also while a circle is moved: all the
          pieces stay
slivers   areas thinner than any real profile are not offered
reopened  one design with an Extrude (18 areas), a Revolve (2 areas), a Sweep (1 area) and a
          Loft (an area to an area of a second sketch), all of areas of the parametric plate:
          saved, closed and opened they are whole (GitHub's run after the extrude merge showed
          a loft and a revolve "empty after reopen"; it was the scenarios' label lookup);
          every step touched and rebuilt: the same; the pitch changed after reopening: each
          follows, to volumes worked out by hand; saved and opened once more
large     areas of hundreds of lines and arcs: the quicker way to work them out finds the same
crank     a design whose links FreeCAD marks as lost while it reads the file (heal)
outline   several areas that touch, extruded: one of them vanishes under a changed size and comes back, or the outline
          they make together grows over other curves: it stays that outline, and the areas picked come back
"""

import json
import math
import os
import tempfile

import FreeCAD as App
import Part
import Sketcher

from fission180 import extrude, loft, revolve, sketch_area_fill, sketch_area_id, sweep

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("areas check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _doc(name):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    plane = [o for o in body.Origin.OutList if getattr(o, "Role", "") == "XY_Plane"][0]
    sk.AttachmentSupport = (plane, [""])
    sk.MapMode = "FlatFace"
    return doc, body, sk


def _valid(obj):
    state = list(obj.State)
    return "Invalid" not in state and "Error" not in state and not obj.Shape.isNull()


def _named_by_area(sk, area, tol=0.01):
    return [n for n, f in extrude.regions(sk) if abs(f.Area - area) < tol]


# -- lens ----------------------------------------------------------------------------------------
def _lens_area(r, d):
    d = abs(d)
    return 2 * r * r * math.acos(d / (2 * r)) - d / 2.0 * math.sqrt(4 * r * r - d * d)


def lens():
    doc, body, sk = _doc("areas_lens")
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), False)
    sk.addGeometry(Part.Circle(V(12, 0, 0), V(0, 0, 1), 10), False)
    sk.addConstraint(Sketcher.Constraint("Radius", 0, 10.0))
    sk.addConstraint(Sketcher.Constraint("Radius", 1, 10.0))
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 3, 1, 3, 12.0))
    doc.recompute()
    name = _named_by_area(sk, _lens_area(10, 12))
    _print(len(name) == 1, "the lens is one of the three areas (%s)" % name)
    pad = extrude.build([(sk, name[0])], {"distance": 5.0, "operation": "new_body"})
    doc.recompute()
    _print(_valid(pad), "the lens extruded")
    _print(sketch_area_id.PROP in pad.PropertiesList, "the extrude notes what bounds its area")
    note = sketch_area_id.load(pad).get("Profile", [[None, None, {}]])[0][2] or {}
    _print(
        note.get("bounds") == [["g1", "l"], ["g2", "l"]],
        "inside both circles (%s)" % note.get("bounds"),
    )
    for d in (-12.0, 12.0, 15.0, -5.0, 8.0):
        sk.delConstraint(2)
        sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 3, 1, 3, d))
        doc.recompute()
        want = _lens_area(10, d) * 5.0
        ok = _valid(pad) and abs(pad.Shape.Volume - want) < 1e-3 * want
        _print(
            ok,
            "circle moved to %g: still the lens (%.2f, expected %.2f, %s)"
            % (d, pad.Shape.Volume if not pad.Shape.isNull() else 0.0, want, pad.Profile[1]),
        )
        meta = extrude.load_meta(pad).get("profiles")
        _print(
            meta == [[sk.Name, pad.Profile[1][0]]],
            "the step's note names the same area (%s)" % meta,
        )
    App.closeDocument(doc.Name)


# -- the plate -----------------------------------------------------------------------------------
N = 6
HOLE_R = 2.0


def _plate(name, pitch=10.0):
    """A 6 x 6 grid of squares, every line placed by a dimension that follows the named
    dimension "pitch", and a hole in the square (2, 2)."""
    doc, body, sk = _doc(name)
    size = N * pitch
    lines = []
    for k in range(N + 1):
        lines.append(
            sk.addGeometry(Part.LineSegment(V(k * pitch, 0, 0), V(k * pitch, size, 0)), False)
        )
    for k in range(N + 1):
        lines.append(
            sk.addGeometry(Part.LineSegment(V(0, k * pitch, 0), V(size, k * pitch, 0)), False)
        )
    vertical, horizontal = lines[: N + 1], lines[N + 1 :]
    for g in vertical:
        sk.addConstraint(Sketcher.Constraint("Vertical", g))
    for g in horizontal:
        sk.addConstraint(Sketcher.Constraint("Horizontal", g))
    first = sk.addConstraint(
        Sketcher.Constraint("DistanceX", vertical[0], 1, vertical[1], 1, pitch)
    )
    sk.renameConstraint(first, "pitch")
    sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, vertical[0], 1, 0.0))
    for k in range(2, N + 1):
        c = sk.addConstraint(
            Sketcher.Constraint("DistanceX", vertical[0], 1, vertical[k], 1, k * pitch)
        )
        sk.setExpression("Constraints[%d]" % c, "Constraints.pitch * %d" % k)
    for k in range(N + 1):
        if k == 0:
            sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, horizontal[0], 1, 0.0))
        else:
            c = sk.addConstraint(
                Sketcher.Constraint("DistanceY", -1, 1, horizontal[k], 1, k * pitch)
            )
            sk.setExpression("Constraints[%d]" % c, "Constraints.pitch * %d" % k)
    for g in vertical:  # every line as long as the grid
        sk.addConstraint(Sketcher.Constraint("PointOnObject", g, 1, horizontal[0]))
        sk.addConstraint(Sketcher.Constraint("PointOnObject", g, 2, horizontal[N]))
    for g in horizontal:
        sk.addConstraint(Sketcher.Constraint("PointOnObject", g, 1, vertical[0]))
        sk.addConstraint(Sketcher.Constraint("PointOnObject", g, 2, vertical[N]))
    hole = sk.addGeometry(Part.Circle(V(2.5 * pitch, 2.5 * pitch, 0), V(0, 0, 1), HOLE_R), False)
    sk.addConstraint(Sketcher.Constraint("Radius", hole, HOLE_R))
    cx = sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, hole, 3, 2.5 * pitch))
    sk.setExpression("Constraints[%d]" % cx, "Constraints.pitch * 2.5")
    cy = sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, hole, 3, 2.5 * pitch))
    sk.setExpression("Constraints[%d]" % cy, "Constraints.pitch * 2.5")
    doc.recompute()
    return doc, body, sk


def _set_pitch(doc, sk, pitch):
    sk.setDatum("pitch", App.Units.Quantity("%g mm" % pitch))
    doc.recompute()


def _checker(sk, pitch):
    """The names of the checkerboard's 18 squares (i + j even), the square with the hole as
    the ring around it."""
    picked = []
    for name, face in extrude.regions(sk):
        c = face.CenterOfMass
        i, j = int(c.x // pitch), int(c.y // pitch)
        if face.Area < math.pi * HOLE_R**2 + 1e-6:
            continue  # the hole's disc
        if (i + j) % 2 == 0:
            picked.append(name)
    return picked


def _checker_volume(pitch, height):
    return (18 * pitch * pitch - math.pi * HOLE_R**2) * height


def _cells(shape, pitch):
    """Which squares the solid stands on: {(i, j)} from its bottom faces."""
    found = set()
    for face in shape.Faces:
        c = face.CenterOfMass
        if abs(c.z) < 1e-6 and face.Surface.TypeId == "Part::GeomPlane":
            found.add((int(c.x // pitch), int(c.y // pitch)))
    return found


WANTED = {(i, j) for i in range(N) for j in range(N) if (i + j) % 2 == 0}


def _plate_follows(doc, sk, feature, what, pitches=(12.0, 8.0, 15.0, 10.0), height=3.0):
    for pitch in pitches:
        _set_pitch(doc, sk, pitch)
        shape = feature.Shape
        want = _checker_volume(pitch, height)
        ok = _valid(feature) and abs(shape.Volume - want) < 1e-6 * want
        _print(
            ok,
            "%s, pitch %g: valid, %.3f mm3 (expected %.3f)"
            % (what, pitch, 0.0 if shape.isNull() else shape.Volume, want),
        )
        if _valid(feature):
            cells = _cells(shape, pitch)
            _print(
                cells == WANTED,
                "%s, pitch %g: the same 18 squares (%d, %s)"
                % (what, pitch, len(cells), sorted(cells ^ WANTED)[:4]),
            )


def _hole_dims(sk):
    """The two dimensions that place the hole, freed from the pitch."""
    hole = [i for i, g in enumerate(sk.Geometry) if type(g).__name__ == "Circle"][0]
    dims = [i for i, k in enumerate(sk.Constraints) if k.First == -1 and k.Second == hole]
    for i in dims:
        sk.setExpression("Constraints[%d]" % i, None)
    return dims


# Where the hole is put, and how much of its disc then lies in picked squares (the disc is
# an area of its own, never picked, so that much is missing from the 18 squares).
HOLE_STOPS = (
    ((15.0, 25.0), 0.0),  # inside a square that is not picked
    ((20.0, 25.0), 0.5),  # on the line between that one and a picked one
    ((25.0, 25.0), 1.0),  # inside the picked square (2, 2)
    ((30.0, 30.0), 0.5),  # on a corner: two of the four squares around it are picked
    ((25.0, 20.0), 0.5),  # on the line under the picked square
    ((35.0, 25.0), 0.0),  # inside another square that is not picked
)


def _hole_follows(doc, sk, feature, what, stops=HOLE_STOPS, height=3.0):
    dims = _hole_dims(sk)
    for (x, y), share in stops:
        sk.setDatum(dims[0], App.Units.Quantity("%g mm" % x))
        sk.setDatum(dims[1], App.Units.Quantity("%g mm" % y))
        doc.recompute()
        want = (18 * 100.0 - share * math.pi * HOLE_R**2) * height
        shape = feature.Shape
        ok = _valid(feature) and abs(shape.Volume - want) < 1e-6 * want
        _print(
            ok,
            "%s, hole at (%g, %g): valid, %.3f mm3 (expected %.3f)"
            % (what, x, y, 0.0 if shape.isNull() else shape.Volume, want),
        )
        if _valid(feature):
            cells = _cells(shape, 10.0)
            _print(
                cells == WANTED,
                "%s, hole at (%g, %g): the same 18 squares (%d, %s)"
                % (what, x, y, len(cells), sorted(cells ^ WANTED)[:4]),
            )


def plate():
    doc, body, sk = _plate("areas_plate")
    areas = extrude.regions(sk)
    _print(len(areas) == N * N + 1, "37 areas (%d)" % len(areas))
    picked = _checker(sk, 10.0)
    _print(len(picked) == 18, "18 squares picked (%d)" % len(picked))
    feature = extrude.build(
        [(sk, name) for name in picked], {"distance": 3.0, "operation": "new_body"}
    )
    doc.recompute()
    _print(
        _valid(feature) and abs(feature.Shape.Volume - _checker_volume(10.0, 3.0)) < 1e-3,
        "extruded: %.3f" % feature.Shape.Volume,
    )
    # the pitch four times (FreeCAD alone gets this right: nothing but the size changes)
    _plate_follows(doc, sk, feature, "plate")
    # the hole moved over lines and corners: the curves around the squares change, FreeCAD
    # alone loses a square without a word (5100 mm3 instead of 5381.15 at (20, 25))
    _hole_follows(doc, sk, feature, "plate")
    App.closeDocument(doc.Name)


def offset():
    doc, body, sk = _plate("areas_offset")
    picked = _checker(sk, 10.0)
    feature = extrude.build(
        [(sk, name) for name in picked],
        {"distance": 3.0, "operation": "new_body", "start": "offset", "start_offset": 5.0},
    )
    doc.recompute()
    binders = [o for o in doc.Objects if o.TypeId == "PartDesign::SubShapeBinder"]
    _print(
        len(binders) == 1, "a start offset carries the areas in a hidden helper (%d)" % len(binders)
    )
    _print(
        bool(binders) and sketch_area_id.PROP in binders[0].PropertiesList,
        "the helper notes what bounds them",
    )
    for pitch in (12.0, 8.0, 15.0, 10.0):
        _set_pitch(doc, sk, pitch)
        want = _checker_volume(pitch, 3.0)
        ok = _valid(feature) and abs(feature.Shape.Volume - want) < 1e-6 * want
        _print(
            ok,
            "offset, pitch %g: valid, %.3f (expected %.3f)"
            % (pitch, 0.0 if feature.Shape.isNull() else feature.Shape.Volume, want),
        )
    meta = extrude.load_meta(feature).get("profiles") or []
    now = set(_checker(sk, 10.0))
    _print(
        {sub for _n, sub in meta} == now,
        "the step's note lists the 18 squares as they are named now",
    )
    App.closeDocument(doc.Name)


def revolved():
    doc, body, sk = _doc("areas_revolve")
    # two rectangles side by side, 5 and 10 away from the Y axis; the outer one is revolved
    for x0, x1 in ((5.0, 9.0), (10.0, 14.0)):
        pts = [V(x0, 0, 0), V(x1, 0, 0), V(x1, 6, 0), V(x0, 6, 0)]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
    sk.addGeometry(Part.Circle(V(12, 3, 0), V(0, 0, 1), 1.0), False)
    move = sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 8, 3, 12.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 8, 3, 3.0))
    sk.addConstraint(Sketcher.Constraint("Radius", 8, 1.0))
    for g in range(8):
        sk.addConstraint(Sketcher.Constraint("Block", g))
    doc.recompute()
    ring = _named_by_area(sk, 24.0 - math.pi)
    _print(len(ring) == 1, "the outer rectangle around the hole is one area (%s)" % ring)
    axis = [o for o in body.Origin.OutList if getattr(o, "Role", "") == "Y_Axis"][0]
    feature = revolve.build([(sk, ring[0])], (axis, ""), {"operation": "new_body", "angle": 360.0})
    doc.recompute()
    _print(_valid(feature), "revolved")
    _print(sketch_area_id.PROP in feature.PropertiesList, "the revolve notes what bounds its area")
    # the hole moves into the inner rectangle: the outer one is whole now, and still the one
    sk.setDatum(move, App.Units.Quantity("7 mm"))
    doc.recompute()
    want = math.pi * (14.0**2 - 10.0**2) * 6.0
    ok = _valid(feature) and abs(feature.Shape.Volume - want) < 1e-6 * want
    _print(
        ok,
        "the hole moved to the other rectangle: the revolve is the whole outer one "
        "(%.2f, expected %.2f)" % (0.0 if feature.Shape.isNull() else feature.Shape.Volume, want),
    )
    App.closeDocument(doc.Name)


def legacy():
    doc, body, sk = _plate("areas_legacy")
    picked = _checker(sk, 10.0)
    feature = extrude.build(
        [(sk, name) for name in picked], {"distance": 3.0, "operation": "new_body"}
    )
    doc.recompute()
    feature.removeProperty(sketch_area_id.PROP)  # as a design made before wave 7
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_areas_"), "legacy.FCStd")
    doc.saveAs(path)
    names = (sk.Name, feature.Name)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    sk, feature = doc.getObject(names[0]), doc.getObject(names[1])
    _print(sketch_area_id.PROP not in feature.PropertiesList, "opened without the notes")
    _hole_follows(doc, sk, feature, "legacy", stops=HOLE_STOPS[:3])
    _print(
        sketch_area_id.PROP in feature.PropertiesList, "the notes are saved with the first change"
    )
    App.closeDocument(doc.Name)


def undo():
    doc, body, sk = _plate("areas_undo")
    doc.UndoMode = 1
    picked = _checker(sk, 10.0)
    feature = extrude.build(
        [(sk, name) for name in picked], {"distance": 3.0, "operation": "new_body"}
    )
    doc.recompute()
    doc.openTransaction("pitch 14")
    _set_pitch(doc, sk, 14.0)
    doc.commitTransaction()
    want = _checker_volume(14.0, 3.0)
    _print(_valid(feature) and abs(feature.Shape.Volume - want) < 1e-6 * want, "pitch 14")
    doc.undo()
    doc.recompute()
    want = _checker_volume(10.0, 3.0)
    _print(
        _valid(feature) and abs(feature.Shape.Volume - want) < 1e-6 * want,
        "Undo: pitch 10 again, valid (%.3f)"
        % (0.0 if feature.Shape.isNull() else feature.Shape.Volume),
    )
    _print(_cells(feature.Shape, 10.0) == WANTED, "Undo: the same 18 squares")
    doc.redo()
    doc.recompute()
    want = _checker_volume(14.0, 3.0)
    _print(
        _valid(feature) and abs(feature.Shape.Volume - want) < 1e-6 * want,
        "Redo: pitch 14, valid (%.3f)" % (0.0 if feature.Shape.isNull() else feature.Shape.Volume),
    )
    _print(_cells(feature.Shape, 14.0) == WANTED, "Redo: the same 18 squares")
    App.closeDocument(doc.Name)


def elsewhere():
    """FreeCAD linked "edge1" in the area's place after the Redo: the other body had no profile any more."""
    doc, _body, sk = _doc("Elsewhere")
    sk.MakeInternals = True
    doc.UndoMode = 1
    for x, y, w, h in ((0, 0, 30, 20), (20, 5, 20, 8)):
        n, p = sk.GeometryCount, [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
        sk.addGeometry([Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)], False)
        sk.addConstraint([Sketcher.Constraint("Coincident", n + i, 2, n + (i + 1) % 4, 1) for i in range(4)])
    sk.addGeometry(Part.Circle(V(6, 16, 0), V(0, 0, 1), 1), False)
    doc.recompute()
    area = 30 * 20 - 10 * 8 - math.pi
    other = doc.addObject("PartDesign::Body", "Other")
    copy = other.newObject("PartDesign::SubShapeBinder", "Copy")
    copy.Support = [(sk, tuple(_named_by_area(sk, area)))]
    doc.recompute()
    pad = other.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = copy, 3
    doc.recompute()

    def right(what):
        _print(_valid(pad) and abs(pad.Shape.Volume - 3 * area) < 1e-6 and len(copy.Shape.Faces) == 1,
               "elsewhere, %s: the same area (%s)" % (what, copy.Support[0][1]))

    right("made")
    doc.openTransaction("Line")
    sk.addGeometry(Part.LineSegment(V(38, 5, 0), V(38, 13, 0)), False)
    doc.recompute()
    doc.commitTransaction()
    right("a line drawn")
    for what in (doc.undo, doc.redo, doc.undo, doc.redo):
        what()
        doc.recompute()
        right(what.__name__)
    App.closeDocument(doc.Name)


def slivers():
    from fission180 import sketch_area_id_core as core

    doc, body, sk = _doc("areas_slivers")
    # two squares sharing a side that is drawn twice, 1e-7 mm apart: a crack between them
    for x0, x1 in ((0.0, 10.0), (10.0000001, 20.0)):
        pts = [V(x0, 0, 0), V(x1, 0, 0), V(x1, 10, 0), V(x0, 10, 0)]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
    sk.addGeometry(Part.LineSegment(V(10, 0, 0), V(10.0000001, 0, 0)), False)
    sk.addGeometry(Part.LineSegment(V(10, 10, 0), V(10.0000001, 10, 0)), False)
    doc.recompute()
    offered = extrude.profile_regions(sk)
    _print(
        all(f.Area > 1.0 for _n, f in offered),
        "no sliver is offered as a profile (%s)" % [round(f.Area, 9) for _n, f in offered],
    )
    _print(len(offered) == 2, "the two squares are (%d)" % len(offered))
    _print(core.slivers([1e-6, 100.0], [20.0, 40.0]) == [0], "the rule")
    App.closeDocument(doc.Name)


# -- save, reopen, change a parameter ------------------------------------------------------------
def _cell(sk, pitch, i, j):
    """The name of the grid's square (i, j)."""
    for name, face in extrude.regions(sk):
        c = face.CenterOfMass
        if int(c.x // pitch) == i and int(c.y // pitch) == j and face.Area > 0.5 * pitch * pitch:
            return name
    return None


def _reopened_volumes(pitch):
    """By hand: the checkerboard 3 high; the squares (2, 0) and (3, 0) turned about the Y
    axis (a ring from 2 to 4 pitches, one pitch high); the square (5, 5) swept 20 up; the
    square (0, 4) lofted to a 10 x 10 square 10 above it (a frustum of squares)."""
    return {
        "extrude": _checker_volume(pitch, 3.0),
        "revolve": math.pi * ((4 * pitch) ** 2 - (2 * pitch) ** 2) * pitch,
        "sweep": pitch * pitch * 20.0,
        "loft": 10.0 / 3.0 * (pitch * pitch + 100.0 + pitch * 10.0),
    }


def _reopened_check(doc, names, pitch, what):
    want = _reopened_volumes(pitch)
    for kind in ("extrude", "revolve", "sweep", "loft"):
        feature = doc.getObject(names[kind])
        got = 0.0 if feature is None or feature.Shape.isNull() else feature.Shape.Volume
        ok = feature is not None and _valid(feature) and abs(got - want[kind]) < 1e-4 * want[kind]
        _print(ok, "%s: the %s is whole (%.3f, expected %.3f)" % (what, kind, got, want[kind]))


def reopened():
    doc, body, sk = _plate("areas_reopened")
    origin = {getattr(o, "Role", ""): o for o in body.Origin.OutList}
    # a path for the sweep: 20 straight up from the origin, on the XZ plane
    path = body.newObject("Sketcher::SketchObject", "Path")
    path.AttachmentSupport = (origin["XZ_Plane"], [""])
    path.MapMode = "FlatFace"
    path.addGeometry(Part.LineSegment(V(0, 0, 0), V(0, 20, 0)), False)
    # the loft's other end: a 10 x 10 square (and a second one beside it) 10 above the plate
    top = body.newObject("Sketcher::SketchObject", "Top")
    top.AttachmentSupport = (origin["XY_Plane"], [""])
    top.MapMode = "FlatFace"
    top.AttachmentOffset = App.Placement(V(0, 0, 10), App.Rotation())
    for x0 in (0.0, 10.0):
        pts = [V(x0, 40, 0), V(x0 + 10, 40, 0), V(x0 + 10, 50, 0), V(x0, 50, 0)]
        for i in range(4):
            top.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
    doc.recompute()
    upper = [n for n, f in extrude.regions(top) if f.CenterOfMass.x < 10.0]
    _print(len(upper) == 1, "the loft's upper square is one of two areas (%s)" % upper)
    made = {}
    # (a rebuild after each, as every command does: a step asked for as a new body goes
    # into a body that is still empty, and a body is empty until its first step is built)
    made["extrude"] = extrude.build(
        [(sk, name) for name in _checker(sk, 10.0)], {"distance": 3.0, "operation": "new_body"}
    )
    doc.recompute()
    made["revolve"] = revolve.build(
        [(sk, _cell(sk, 10.0, 2, 0)), (sk, _cell(sk, 10.0, 3, 0))],
        (origin["Y_Axis"], ""),
        {"operation": "new_body", "angle": 360.0},
    )
    doc.recompute()
    made["sweep"] = sweep.make(
        [(sk, _cell(sk, 10.0, 5, 5))], [(path, "Edge1")], {"operation": "new_body"}
    )
    doc.recompute()
    made["loft"] = loft.make(
        [(sk, _cell(sk, 10.0, 0, 4)), (top, upper[0])], {"operation": "new_body"}
    )
    doc.recompute()
    names = {kind: feature.Name for kind, feature in made.items()}
    _reopened_check(doc, names, 10.0, "made")
    folder = tempfile.mkdtemp(prefix="fission180_areas_")
    file_name = os.path.join(folder, "reopened.FCStd")
    doc.saveAs(file_name)
    sketch = sk.Name
    App.closeDocument(doc.Name)

    doc = App.openDocument(file_name)
    _reopened_check(doc, names, 10.0, "saved and opened")
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
    _reopened_check(doc, names, 10.0, "every step rebuilt after opening")
    _set_pitch(doc, doc.getObject(sketch), 12.0)
    _reopened_check(doc, names, 12.0, "pitch 12 after opening")
    cells = _cells(doc.getObject(names["extrude"]).Shape, 12.0)
    _print(cells == WANTED, "pitch 12 after opening: the same 18 squares (%d)" % len(cells))
    doc.save()
    App.closeDocument(doc.Name)

    doc = App.openDocument(file_name)
    _reopened_check(doc, names, 12.0, "saved and opened again")
    _set_pitch(doc, doc.getObject(sketch), 8.0)
    _reopened_check(doc, names, 8.0, "pitch 8 after the second opening")
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "no step in error (%s)" % bad)
    App.closeDocument(doc.Name)


# -- cut and moved ---------------------------------------------------------------------------------
def cut_and_moved():
    """Two overlapping circles, the whole left one extruded (its crescent and the lens): lines
    drawn across both, one more across all the pieces, and a line drawn and a circle moved in
    one edit (the sketch is computed once, at Finish Sketch). The extrude stays the whole left
    circle each time (before: pieces dropped without a word)."""
    doc, body, sk = _doc("areas_cut")
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20), False)
    sk.addGeometry(Part.Circle(V(24, 0, 0), V(0, 0, 1), 20), False)
    doc.recompute()
    names = [n for n, f in extrude.regions(sk)
             if any(f.isInside(V(x, 3, 0), 1e-6, True) for x in (-12, 12))]
    pad = extrude.build([(sk, n) for n in names], {"distance": 5.0, "operation": "new_body"})
    doc.recompute()
    want = 5 * math.pi * 400

    def said(what):
        volume = pad.Shape.Volume if not pad.Shape.isNull() else 0.0
        _print(_valid(pad) and abs(volume - want) < 1e-5 * want,
               "cut, %s: %.2f, expected %.2f (%s)" % (what, volume, want, pad.Profile[1]))

    def line(*ends):
        sk.addGeometry(Part.LineSegment(V(*ends[:2], 0), V(*ends[2:], 0)), False)

    said("the left circle")
    line(12, -25, 13, 25)
    doc.recompute()
    said("a line across the lens")
    line(-25, 2, 60, 3)
    doc.recompute()
    said("a line across every piece")
    line(-25, -9, 60, -4)
    sk.moveGeometry(1, 3, V(20, 5, 0), 0)
    doc.recompute()
    said("another line, and the right circle moved, in one edit")
    App.closeDocument(doc.Name)
    # a circle drawn inside the area is a hole in it, as before (not a piece), also with a
    # line across drawn in the same edit; crossing lines cut out an inner piece: that stays
    for what, curves, less in (
        ("a circle drawn inside is a hole", [Part.Circle(V(-8, 0, 0), V(0, 0, 1), 4)], 16),
        ("a circle inside and a line across in one edit",
         [Part.Circle(V(-8, 0, 0), V(0, 0, 1), 4),
          Part.LineSegment(V(5, -30, 0), V(5, 30, 0))], 16),
        ("four lines that cut out an inner square",
         [Part.LineSegment(V(x, -30, 0), V(x, 30, 0)) for x in (-5, 5)]
         + [Part.LineSegment(V(-30, y, 0), V(30, y, 0)) for y in (-5, 5)], 0),
    ):  # fmt: skip
        doc, body, sk = _doc("areas_hole")
        sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20), False)
        doc.recompute()
        pad = extrude.build([(sk, "InternalFace1")], {"distance": 5.0, "operation": "new_body"})
        doc.recompute()
        sk.addGeometry(curves, False)
        doc.recompute()
        want = 5 * math.pi * (400 - less)
        _print(_valid(pad) and abs(pad.Shape.Volume - want) < 1e-5 * want,
               "cut, %s: %.2f, expected %.2f (%s)"
               % (what, pad.Shape.Volume, want, pad.Profile[1]))
        App.closeDocument(doc.Name)


# -- a design whose links FreeCAD loses as it reads the file ---------------------------------------
def crank():
    """A crank arm: two circles and their two outer tangents, the three areas extruded; the arm
    made longer and its end bigger, saved, opened. FreeCAD marked two of the three areas
    "?InternalFace1" as it read the file, and the next change of the extrude failed with "Sub
    shape not found" (2026-12-22, replay_solid_crank_arm)."""

    def area(small, apart):
        lean = math.asin((20 - small) / apart)
        side = math.sqrt(apart**2 - (20 - small) ** 2)
        return (20 + small) * side + 400 * (math.pi / 2 + lean) + small**2 * (math.pi / 2 - lean)

    doc, body, sk = _doc("areas_crank")
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20), False)
    sk.addGeometry(Part.Circle(V(100, 0, 0), V(0, 0, 1), 12), False)
    for side in (1, -1):
        sk.addGeometry(Part.LineSegment(V(1.6, 19.936 * side, 0), V(100.96, 11.9616 * side, 0)), False)
    C = Sketcher.Constraint
    sk.addConstraint([
        C("Diameter", 0, 40), C("Coincident", 0, 3, -1, 1), C("Diameter", 1, 24), C("PointOnObject", 1, 3, -1),
        C("Tangent", 2, 1, 0), C("Tangent", 3, 1, 0), C("Tangent", 2, 2, 1), C("Tangent", 3, 2, 1),
        C("Distance", -1, 1, 1, 3, 100),
    ])  # fmt: skip
    doc.recompute()
    names = [n for n, _f in extrude.regions(sk)]
    pad = extrude.build([(sk, n) for n in names], {"distance": 24.0, "operation": "new_body"})
    doc.recompute()
    want = 24 * area(12, 100)
    _print(len(names) == 3 and _valid(pad) and abs(pad.Shape.Volume - want) < 1e-6 * want,
           "crank: %.3f, expected %.3f" % (pad.Shape.Volume, want))
    sk.setDatum(8, App.Units.Quantity("120 mm"))
    doc.recompute()
    sk.setDatum(2, App.Units.Quantity("30 mm"))
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-areas-"), "crank.FCStd")
    doc.saveAs(path)
    label, holds = pad.Name, list(pad.Profile[1])
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    pad = doc.getObject(label)
    from fission180 import sketch_area_id, timeline_ops

    # (as in a large design in the window: it was looked for lost areas before FreeCAD marked them, and the step was
    # computed first, 2026-12-24)
    sketch_area_id._LOOKS[doc.Name] = sketch_area_id.LOOKS
    doc.recompute()
    failed = not _valid(pad)
    timeline_ops.settle(doc)
    want = 24 * area(15, 120)
    _print(failed and _valid(pad) and abs(pad.Shape.Volume - want) < 1e-6 * want and list(pad.Profile[1]) == holds,
           "crank opened, computed too early (%s) and settled: %s %s %.3f, expected %.3f"
           % ("failed" if failed else "did not fail", pad.getStatusString(), pad.Profile[1], pad.Shape.Volume, want))
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    pad = doc.getObject(label)
    print("areas check info opened: %s" % (pad.Profile[1],), flush=True)
    pad.Length = 26
    doc.recompute()
    want = 26 * area(15, 120)
    _print(_valid(pad) and abs(pad.Shape.Volume - want) < 1e-6 * want and list(pad.Profile[1]) == holds,
           "crank opened and made thicker: %s %s %.3f, expected %.3f"
           % (pad.getStatusString(), pad.Profile[1], pad.Shape.Volume, want))
    App.closeDocument(doc.Name)
    # opened by an AI app without the window: up to date at once, so the first Undo puts the shapes back
    from fission180 import undo_fast
    from fission180.ai import headless

    host = headless.HeadlessHost()
    said = headless.call("open_design", {"path": path}, host)
    doc = App.ActiveDocument
    pad = doc.getObject(label)
    left = [o.Name for o in doc.Objects if "Touched" in o.State]
    _print(not said["is_error"] and list(pad.Profile[1]) == holds and not left,
           "crank opened by an AI app: areas %s, still to compute: %s" % (pad.Profile[1], left))
    doc.openTransaction("Thicker")
    pad.Length = 26
    doc.recompute()
    doc.commitTransaction()
    before = dict(undo_fast.stats)
    said = headless.call("undo", {}, host)
    want = 24 * area(15, 120)
    _print(not said["is_error"] and abs(pad.Shape.Volume - want) < 1e-6 * want and undo_fast.stats["rebuilt"] == before["rebuilt"],
           "crank opened by an AI app, changed and undone without building it again: %.3f, expected %.3f, %s, %s"
           % (pad.Shape.Volume, want, before, undo_fast.stats))
    App.closeDocument(doc.Name)


def _teeth(many, low, high, arcs, turn=1):
    """A ring of teeth: slanted flanks, and arcs (or lines) at the tip and the root."""
    at = lambda r, k: V(r * math.cos(turn * math.pi * k / many / 2), r * math.sin(turn * math.pi * k / many / 2))  # noqa: E731
    out = []
    for k in range(0, 4 * many, 4):
        spots = [at(low, k), at(high, k + 1), at(high, k + 2), at(low, k + 3), at(low, k + 4)]
        middles = {1: at(high, k + 1.5), 3: at(low, k + 3.5)}
        for i, (a, b) in enumerate(zip(spots, spots[1:])):
            out.append(Part.ArcOfCircle(a, middles[i], b) if arcs and i in middles else Part.LineSegment(a, b))
    return out


def _moved(curves, by):
    for curve in curves:
        curve.translate(by)
    return curves


def large():
    import time

    wave = Part.BSplineCurve()
    wave.interpolate([V(-60, -3), V(-20, 4), V(20, -4), V(60, 3)])
    cases = {
        "teeth": _teeth(40, 30, 34, True) + [Part.Circle(V(0, 0), V(0, 0, 1), 8)],
        "teeth the other way round, a hole of teeth": _teeth(30, 30, 34, True, -1) + _teeth(20, 12, 15, False),
        "teeth cut by a line and a wave": _teeth(40, 30, 34, True)
        + [Part.LineSegment(V(-50, 10), V(50, 13)), wave, Part.Circle(V(0, -18), V(0, 0, 1), 5)],
        "small teeth in the corner of a sketch": _moved(_teeth(24, 3, 3.4, True), V(900, 700)),
    }
    many = sketch_area_id.MANY_EDGES
    for name, drawn in cases.items():
        doc, _body, sk = _doc("Large")
        sk.addGeometry(drawn, False)
        doc.recompute()
        faces, own = [f for _n, f in extrude.regions(sk)], sketch_area_id.curves(sk)
        start = time.monotonic()
        quick = [sketch_area_id.signature(f, own) for f in faces]
        middle = time.monotonic()
        try:
            sketch_area_id.MANY_EDGES = 10**9
            exact = [sketch_area_id.signature(f, own) for f in faces]
        finally:
            sketch_area_id.MANY_EDGES = many
        print("areas check info %s: %d areas, %.2f s and %.2f s" % (name, len(faces), middle - start, time.monotonic() - middle), flush=True)  # fmt: skip
        _print(faces and max(len(f.Edges) for f in faces) > many and quick == exact and all(q["bounds"] for q in quick),
               "large, %s: the same as one by one" % name)  # fmt: skip
        App.closeDocument(doc.Name)


# -- the outline that several areas make together ------------------------------------------------------
def _crossed(name, high=20.0, across=8.0):
    """A rectangle 20 wide and `high`, its middle 5 up, and a second one 60 wide and `across` round the origin:
    what the tester's boss over the edge of a pocket is. -> doc, sketch, set(high=, across=)."""
    doc, body, sk = _doc(name)
    rect = {}
    for what, wide, tall, up in (("high", 20.0, high, 5.0), ("across", 60.0, across, 0.0)):
        first = sk.GeometryCount
        x, y = wide / 2.0, tall / 2.0
        corners = [V(-x, up - y, 0), V(x, up - y, 0), V(x, up + y, 0), V(-x, up + y, 0)]
        sk.addGeometry([Part.LineSegment(corners[i], corners[(i + 1) % 4]) for i in range(4)], False)
        sk.addGeometry(Part.Point(V(0, up, 0)), True)
        for i in range(4):
            sk.addConstraint(Sketcher.Constraint("Coincident", first + i, 2, first + (i + 1) % 4, 1))
            sk.addConstraint(Sketcher.Constraint("Vertical" if i % 2 else "Horizontal", first + i))
        sk.addConstraint(Sketcher.Constraint("Symmetric", first, 1, first + 2, 1, first + 4, 1))
        if up:
            sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, first + 4, 1, 0.0))
            sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, first + 4, 1, up))
        else:
            sk.addConstraint(Sketcher.Constraint("Coincident", first + 4, 1, -1, 1))
        sk.addConstraint(Sketcher.Constraint("Distance", first, wide))
        rect[what] = sk.addConstraint(Sketcher.Constraint("Distance", first + 1, tall))
    doc.recompute()

    def change(**sizes):
        for what, number in sizes.items():
            sk.setDatum(rect[what], App.Units.Quantity("%g mm" % number))
        doc.recompute()

    return doc, sk, change


def _at(sk, *points):
    """The sketch's areas these points lie in."""
    return [n for n, f in extrude.regions(sk) if any(f.isInside(V(x, y, 0), 1e-6, True) for x, y in points)]


def outline():
    def made(name, points, **sizes):
        doc, sk, change = _crossed(name, **sizes)
        names = _at(sk, *points)
        _print(len(names) == len(points), "outline, %s: %d areas picked" % (name, len(names)))
        pad = extrude.build([(sk, n) for n in names], {"distance": 5.0, "operation": "new_body"})
        doc.recompute()

        def said(what, low, high):
            volume, box = pad.Shape.Volume if not pad.Shape.isNull() else 0.0, pad.Shape.BoundBox
            want = 100.0 * (high - low)
            ok = _valid(pad) and abs(volume - want) < 1e-5 * want and abs(box.YMin - low) + abs(box.YMax - high) < 1e-5
            _print(ok, "outline, %s, %s: %.2f, expected %.2f (%s)" % (name, what, volume, want, pad.Profile[1]))
            _print(extrude.load_meta(pad).get("profiles") == [[sk.Name, n] for n in pad.Profile[1]],
                   "outline, %s, %s: the step's own note says the same" % (name, what))

        return doc, sk, change, said

    # the whole rectangle, in three areas: y -5..-4, -4..4 and 4..15
    doc, sk, change, said = made("whole", [(0, -4.5), (0, 0), (0, 10)])
    said("as drawn", -5, 15)
    change(across=12)
    said("its lowest area gone", -5, 15)
    change(high=24)
    said("... and back with the next size", -7, 17)
    change(across=60)
    said("one area only", -7, 17)
    change(across=8)
    said("three again", -7, 17)
    change(across=40, high=20)
    said("both sizes changed in one edit", -5, 15)
    change(across=12)
    for what in ("opened again", "opened, its notes those of an older version"):
        path = os.path.join(tempfile.mkdtemp(), "outline.FCStd")
        pad = [o for o in doc.Objects if o.TypeId == "PartDesign::Pad"][0]
        if "older" in what:
            notes = sketch_area_id.load(pad)
            setattr(pad, sketch_area_id.PROP, json.dumps({p: [e[:3] for e in rows] for p, rows in notes.items()}))
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        sk = doc.getObject("Sketch")
        pad = [o for o in doc.Objects if o.TypeId == "PartDesign::Pad"][0]
        before = len(pad.Profile[1])
        number = [i for i, c in enumerate(sk.Constraints) if c.Type == "Distance"][3]
        for size in (8, 12):
            sk.setDatum(number, App.Units.Quantity("%d mm" % size))
            doc.recompute()
            _print(before == 2 and _valid(pad) and abs(pad.Shape.Volume - 2000) < 0.01,
                   "outline, whole, %s, %d across: %.2f, expected 2000 (%s)" % (what, size, pad.Shape.Volume, pad.Profile[1]))
    App.closeDocument(doc.Name)
    # one area that grows over curves it did not touch
    doc, sk, change, said = made("grown", [(0, 0)], across=60.0)
    change(high=80)
    said("higher than the other one", -35, 45)
    change(high=20)
    said("small again", -5, 15)
    App.closeDocument(doc.Name)
    # two of the three: the lowest one was never picked, and is not taken when it comes back
    doc, sk, change, said = made("two", [(0, 0), (0, 10)])
    said("as drawn", -4, 15)
    change(across=6)
    said("their edge moved", -3, 15)
    change(across=12)
    said("no lowest one", -5, 15)
    change(across=8)
    said("as drawn again", -4, 15)
    App.closeDocument(doc.Name)
    # only the lowest one: gone, and the same one when it comes back
    doc, sk, change, said = made("lowest", [(0, -4.5)])
    change(across=12)
    change(across=8)
    said("gone and back", -5, -4)
    App.closeDocument(doc.Name)
    # two circles moved apart and over each other again: the whole left one, in two areas
    doc, body, sk = _doc("areas_apart")
    sk.addGeometry([Part.Circle(V(x, 0, 0), V(0, 0, 1), 20) for x in (0, 24)], False)
    doc.recompute()
    pad = extrude.build([(sk, n) for n in _at(sk, (-12, 3), (12, 3))], {"distance": 5.0, "operation": "new_body"})
    doc.recompute()
    for x in (50, 24, 10):
        sk.moveGeometry(1, 3, V(x, 0, 0), 0)
        doc.recompute()
        _print(_valid(pad) and abs(pad.Shape.Volume - 2000 * math.pi) < 0.05 and abs(pad.Shape.BoundBox.XMax - 20) < 1e-4,
               "outline, circles %d apart: %.2f, expected %.2f (%s)" % (x, pad.Shape.Volume, 2000 * math.pi, pad.Profile[1]))
    # picked again by hand: from now on that is what it is made from
    lobe = _at(sk, (-12, 3))
    pad.Profile = (sk, lobe)
    doc.recompute()
    small = pad.Shape.Volume
    for x in (50, 10):
        sk.moveGeometry(1, 3, V(x, 0, 0), 0)
        doc.recompute()
    _print(_valid(pad) and abs(pad.Shape.Volume - small) < 0.01,
           "outline, other areas picked: %.2f, expected %.2f (%s)" % (pad.Shape.Volume, small, pad.Profile[1]))
    App.closeDocument(doc.Name)


def main():
    sketch_area_fill.install()  # (also installs the follower, as at start-up)
    for case in (lens, plate, offset, revolved, legacy, undo, elsewhere, slivers, reopened,
                 cut_and_moved, large, crank, outline):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("areas check done %d" % _count[0], flush=True)
