# SPDX-License-Identifier: LGPL-2.1-or-later
"""Box, Cylinder, Sphere, Torus, Coil, Pipe and Gear act on every body in their way, like
Extrude (primitive_bodies.py), in real FreeCAD without a window.

Known issue (docs/fission180/known-issues.md, until 2026-12-18): "A Box, Cylinder, Sphere,
Torus, Coil, Pipe or Gear that goes into two bodies cuts only the one it goes into most".
Fusion lists every body the shape passes through in its Objects To Cut. Plates of 40 x 30 x 5
mm (6000 mm3), each its own body, stacked (z 0-5, 10-15, 20-25) or side by side (x 0-40,
40-80); every volume below is worked out by hand here unless it says otherwise:

  box two plates       a 10 x 10 x 20 box cut through two plates: 5500 each
  cylinder three       a 10 mm cylinder, 30 high, through three: 6000 - 125 pi each
  intersect two        that box, Intersect: each plate keeps 10 x 10 x 5 = 500
  join two             a 10 x 10 x 15 box over the corner of two plates, Join: one body of
                       12000 + 1500 - 2 x 125, the other used up
  left out             the box cutting only the plate it was told to: 5500 and 6000
  edits                the box made 20 long: 5000 each; Cut -> Intersect -> Join; switched
                       off (Suppressed): 6000 again; removed: 6000
  sphere, torus        centred on the seam of two plates side by side: each loses a quarter
                       ball (125 pi / 3) / a quarter ring (pi^2 R r^2 / 2)
  pipe                 a 2 mm pipe along both side-by-side plates, at mid height: 40 pi each
  coil, gear           through two stacked plates: each plate loses what FreeCAD's own coil
                       (gear) solid shares with it (OCC, from the step's own solid)
  old way              a step without a list (made before, or by the AI tools): its own
                       body only, as before (5500 and 6000), saved and reopened the same
  reopen               the two-plate cut saved and opened again: 5500 each, recomputed too

    freecadcmd -c "from Fission180Tests.headless import primitive_bodies_check as c; c.main()"

Prints "[Fission 180] primitive bodies <case>: ok|FAIL <detail>" and "[Fission 180] primitive
bodies done <cases> <failed>". Fission180Tests/unit/test_primitive_bodies_freecad.py runs it.
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
TOL = 1e-6
RESULTS = []


def _say(case, ok, detail=""):
    RESULTS.append((case, bool(ok)))
    print(
        "[Fission 180] primitive bodies %s: %s %s" % (case, "ok" if ok else "FAIL", detail),
        flush=True,
    )


def _near(a, b, rel=1e-6):
    return abs(a - b) <= rel * max(1.0, abs(b))


def _plane(body, role="XY_Plane"):
    return [o for o in body.Origin.OriginFeatures if o.Role == role][0]


def _plates(where, doc_name="PrimBodies"):
    """Plates 40 x 30 x 5, one body each, at the given (x, z) corners."""
    from fission180 import primitives

    doc = App.newDocument(doc_name)
    found = []
    for i, (x, z) in enumerate(where, start=1):
        body = doc.addObject("PartDesign::Body", "Plate%d" % i)
        body.Placement = App.Placement(V(x, 0, z), App.Rotation())
        primitives.make(
            "box",
            (_plane(body), ""),
            {"x": 0, "y": 0, "length": 40, "width": 30, "height": 5, "operation": "join"},
        )
        doc.recompute()
        found.append(body)
    return doc, found


STACKED = [(0, 0), (0, 10), (0, 20)]
SIDE = [(0, 0), (40, 0)]


def _volumes(found):
    return [b.Shape.Volume for b in found]


def _close(doc):
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


# -- the cases ------------------------------------------------------------------------------
def box_two_plates():
    from fission180 import primitives

    doc, (a, b) = _plates(STACKED[:2])
    try:
        options = {"x": 10, "y": 10, "length": 10, "width": 10, "height": 20}
        options.update(operation="cut", bodies=[a, b])
        box = primitives.make("box", (_plane(a), ""), options)
        doc.recompute()
        vols = _volumes([a, b])
        _say(
            "box two plates: 5500 each",
            all(_near(v, 5500.0) for v in vols) and "Invalid" not in box.State,
            vols,
        )
        return doc, a, b, box
    except Exception:
        _close(doc)
        raise


def edits(doc, a, b, box):
    from fission180 import bodies, primitive_bodies, primitives

    try:
        box = primitives.update(box, options={"length": 20})
        doc.recompute()
        vols = _volumes([a, b])
        _say("edit: the box made 20 long, 5000 each", all(_near(v, 5000.0) for v in vols), vols)
        box = primitives.update(box, options={"length": 10, "operation": "intersect"})
        doc.recompute()
        vols = _volumes([a, b])
        _say("edit: Cut -> Intersect, 500 each", all(_near(v, 500.0) for v in vols), vols)
        box = primitives.update(box, options={"operation": "join"})
        doc.recompute()
        merged = a.Shape.Volume
        _say(
            "edit: Intersect -> Join, one body, the other used up",
            _near(merged, 12000.0 + 2000.0 - 1000.0) and b.Name in bodies.consumed(doc),
            (merged, bodies.consumed(doc)),
        )
        box = primitives.update(box, options={"operation": "cut"})
        doc.recompute()
        box.Suppressed = True
        doc.recompute()
        off = _volumes([a, b])
        box.Suppressed = False
        doc.recompute()
        on = _volumes([a, b])
        _say(
            "edit: switched off, 6000 each; on again, 5500",
            all(_near(v, 6000.0) for v in off) and all(_near(v, 5500.0) for v in on),
            (off, on),
        )
        followers = [f.Name for f in primitive_bodies.followers_of(box)]
        primitives.remove(box)
        doc.recompute()
        gone = [n for n in followers if doc.getObject(n) is not None]
        vols = _volumes([a, b])
        _say(
            "edit: removed, 6000 each, its step in the other body gone too",
            all(_near(v, 6000.0) for v in vols) and not gone,
            (vols, gone),
        )
    finally:
        _close(doc)


def cylinder_three():
    from fission180 import primitives

    doc, plates = _plates(STACKED)
    try:
        options = {"x": 20, "y": 15, "diameter": 10, "height": 30, "operation": "cut"}
        primitives.make("cylinder", (_plane(plates[0]), ""), dict(options, bodies=plates))
        doc.recompute()
        want = 6000.0 - math.pi * 25.0 * 5.0
        vols = _volumes(plates)
        _say(
            "cylinder three plates: 6000 - 125 pi each",
            all(_near(v, want) for v in vols),
            (vols, want),
        )
    finally:
        _close(doc)


def intersect_two():
    from fission180 import primitives

    doc, (a, b) = _plates(STACKED[:2])
    try:
        options = {"x": 10, "y": 10, "length": 10, "width": 10, "height": 20}
        options.update(operation="intersect", bodies=[a, b])
        primitives.make("box", (_plane(a), ""), options)
        doc.recompute()
        vols = _volumes([a, b])
        _say("intersect two plates: 500 each", all(_near(v, 500.0) for v in vols), vols)
    finally:
        _close(doc)


def join_two():
    from fission180 import bodies, primitives

    doc, (a, b) = _plates(STACKED[:2])
    try:
        options = {"x": 35, "y": 25, "length": 10, "width": 10, "height": 15}
        options.update(operation="join", bodies=[a, b])
        primitives.make("box", (_plane(a), ""), options)
        doc.recompute()
        want = 12000.0 + 1500.0 - 2 * 125.0
        _say(
            "join two plates: one body, the other used up",
            _near(a.Shape.Volume, want) and b.Name in bodies.consumed(doc),
            (a.Shape.Volume, want, bodies.consumed(doc)),
        )
    finally:
        _close(doc)


def left_out():
    from fission180 import primitive_bodies, primitives

    doc, (a, b) = _plates(STACKED[:2])
    try:
        options = {"x": 10, "y": 10, "length": 10, "width": 10, "height": 20}
        options.update(operation="cut", bodies=[a])
        box = primitives.make("box", (_plane(a), ""), options)
        doc.recompute()
        vols = _volumes([a, b])
        _say(
            "left out: only the plate in the list is cut",
            _near(vols[0], 5500.0)
            and _near(vols[1], 6000.0)
            and not primitive_bodies.followers_of(box),
            vols,
        )
    finally:
        _close(doc)


def old_way():
    """A step made without a list: its own body only, as before; saved and opened again."""
    from fission180 import primitive_bodies, primitives

    doc, (a, b) = _plates(STACKED[:2], "PrimBodiesOld")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-primbodies-"), "old.FCStd")
    try:
        options = {"x": 10, "y": 10, "length": 10, "width": 10, "height": 20}
        box = primitives.make("box", (_plane(a), ""), dict(options, operation="cut"))
        doc.recompute()
        first = _volumes([a, b])
        meta = primitives.load_meta(box)
        box = primitives.update(box, options={"length": 12})
        doc.recompute()
        edited = _volumes([a, b])
        doc.saveAs(path)
        name = box.Name
        _close(doc)
        doc = App.openDocument(path)
        doc.recompute()
        a, b = doc.getObject("Plate1"), doc.getObject("Plate2")
        box = doc.getObject(name)
        again = _volumes([a, b])
        _say(
            "old way: no list, its own body only (also edited, saved and reopened)",
            _near(first[0], 5500.0)
            and _near(first[1], 6000.0)
            and _near(edited[0], 5400.0)
            and _near(edited[1], 6000.0)
            and _near(again[0], 5400.0)
            and _near(again[1], 6000.0)
            and primitive_bodies.KEY not in meta
            and primitive_bodies.KEY not in primitives.load_meta(box)
            and not primitive_bodies.followers_of(box),
            (first, edited, again, meta),
        )
    finally:
        _close(doc)


def reopen():
    from fission180 import primitive_bodies, primitives

    doc, (a, b) = _plates(STACKED[:2], "PrimBodiesReopen")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-primbodies-"), "two.FCStd")
    try:
        options = {"x": 10, "y": 10, "length": 10, "width": 10, "height": 20}
        box = primitives.make("box", (_plane(a), ""), dict(options, operation="cut", bodies=[a, b]))
        doc.recompute()
        name = box.Name
        doc.saveAs(path)
        _close(doc)
        doc = App.openDocument(path)
        a, b = doc.getObject("Plate1"), doc.getObject("Plate2")
        opened = _volumes([a, b])
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        again = _volumes([a, b])
        box = doc.getObject(name)
        followers = primitive_bodies.followers_of(box)
        kinds = [type(getattr(f, "Proxy", None)).__name__ for f in followers]
        box = primitives.update(box, options={"length": 20})
        doc.recompute()
        edited = _volumes([a, b])
        _say(
            "reopen: 5500 each, recomputed too, then edited to 5000 each",
            all(_near(v, 5500.0) for v in opened + again)
            and kinds == ["PrimitiveFollower"]
            and all(_near(v, 5000.0) for v in edited),
            (opened, again, kinds, edited),
        )
    finally:
        _close(doc)


def sphere_torus():
    from fission180 import primitives

    for kind, options, lost in (
        ("sphere", {"diameter": 10}, math.pi * 125.0 / 3.0),
        (
            "torus",
            {"inner_diameter": 20, "torus_diameter": 4, "position": "center"},
            math.pi**2 * 10.0 * 4.0 / 2.0,
        ),
    ):
        doc, (a, b) = _plates(SIDE)
        try:
            options = dict(options, x=40, y=15, operation="cut", bodies=[a, b])
            primitives.make(kind, (_plane(a), ""), options)
            doc.recompute()
            vols = _volumes([a, b])
            _say(
                "%s on the seam of two plates: each loses a quarter" % kind,
                all(_near(v, 6000.0 - lost) for v in vols),
                (vols, 6000.0 - lost),
            )
        finally:
            _close(doc)


def pipe_two():
    import Sketcher  # noqa: F401  (the sketch type)

    from fission180 import pipe

    doc, (a, b) = _plates(SIDE)
    try:
        sk = a.newObject("Sketcher::SketchObject", "Path")
        sk.AttachmentSupport = [(_plane(a), "")]
        sk.MapMode = "FlatFace"
        sk.AttachmentOffset = App.Placement(V(0, 0, 2.5), App.Rotation())
        sk.addGeometry(Part.LineSegment(V(-5, 15, 0), V(85, 15, 0)))
        doc.recompute()
        options = {"section": "circular", "section_size": 2.0, "operation": "cut", "bodies": [a, b]}
        pipe.build([(sk, "Edge1")], options)
        doc.recompute()
        want = 6000.0 - math.pi * 40.0
        vols = _volumes([a, b])
        _say("pipe along two plates: 6000 - 40 pi each", all(_near(v, want) for v in vols), (vols, want))
    finally:
        _close(doc)


def _shares(feature, plates_before):
    """What the step's own solid (FreeCAD's) shares with each plate as it was."""
    from fission180 import primitive_bodies

    tool = primitive_bodies.lead_tool(feature)
    return [shape.common(tool).Volume for shape in plates_before]


def coil_gear():
    from fission180 import coil, gear

    cases = (
        (
            "coil",
            lambda ref, plates: coil.build(
                ref,
                {
                    "x": 20,
                    "y": 15,
                    "diameter": 10,
                    "revolutions": 3,
                    "height": 20,
                    "section_size": 2,
                    "operation": "cut",
                    "bodies": plates,
                },
            ),
        ),
        (
            "gear",
            lambda ref, plates: gear.build(
                ref,
                {
                    "x": 20,
                    "y": 15,
                    "module": 1,
                    "teeth": 12,
                    "hole": 3,
                    "thickness": 30,
                    "symmetric": True,
                    "operation": "cut",
                    "bodies": plates,
                },
            ),
        ),
    )
    for kind, make in cases:
        doc, (a, b) = _plates(STACKED[:2])
        try:
            before = [x.Shape.copy() for x in (a, b)]  # (a body's shape is placed)
            feature = make((_plane(a), ""), [a, b])
            doc.recompute()
            shares = _shares(feature, before)
            vols = _volumes([a, b])
            _say(
                "%s through two stacked plates: each loses what the %s shares with it"
                % (kind, kind),
                all(s > 1.0 for s in shares)
                and all(_near(v, 6000.0 - s, 1e-5) for v, s in zip(vols, shares)),
                (vols, shares),
            )
        finally:
            _close(doc)


def main():
    def first():
        edits(*box_two_plates())

    for case in (
        first,
        cylinder_three,
        intersect_two,
        join_two,
        left_out,
        old_way,
        reopen,
        sphere_torus,
        pipe_two,
        coil_gear,
    ):
        try:
            case()
        except Exception as exc:
            import traceback

            _say("ERROR", False, "%s %s" % (exc, traceback.format_exc()))
    failed = sum(1 for _c, ok in RESULTS if not ok)
    print("[Fission 180] primitive bodies done %d %d" % (len(RESULTS), failed), flush=True)
