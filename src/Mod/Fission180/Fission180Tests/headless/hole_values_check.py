# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole: values at the edge of what works, and a place that follows a parameter (the bug hunt of
2026-12-21, features-create). Real FreeCAD, no window; run by
Fission180Tests/unit/test_hole_values_freecad.py. Prints "hole check BAD <what>" for every failed
check and "hole check done <n>" at the end.

Before: a counterbore as wide or as deep as the hole said "BRep_API: command not done", one -1 mm
deep and a countersink of 180 degrees were left out without a word, Taper Tapped with the extent
All failed for the small sizes ("Could not revolve sketch": FreeCAD's through-all is so long that
the taper closes), and a parameter typed for X, Y or an edge distance was a number from then on."""

import math

import FreeCAD as App
import Part

from fission180 import extrude, hole, parameters

V = App.Vector
_count = [0]
BLOCK = 48000.0


def _print(ok, what):
    _count[0] += 1
    print("hole check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _block(name="hole", height=20.0):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    pts = [V(0, 0, 0), V(60, 0, 0), V(60, 40, 0), V(0, 40, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
    doc.recompute()
    base = extrude.make(body, sk, {"distance": height})
    doc.recompute()
    top = max(range(len(base.Shape.Faces)), key=lambda i: base.Shape.Faces[i].CenterOfMass.z)
    return doc, body, base, "Face%d" % (top + 1)


def _drill(options, height=20.0):
    doc, body, base, top = _block(height=height)
    step = hole.make_single(body, base, top, V(30, 20, height), options)
    doc.recompute()
    return doc, body, step


def values():
    bore = {"hole_type": "counterbore", "diameter": 5.0, "depth": 10.0, "drill_point": "flat"}
    sink = {"hole_type": "countersink", "diameter": 5.0, "depth": 10.0, "csink_diameter": 10.0}
    for name, options, says in (
        ("a counterbore as wide", dict(bore, cbore_diameter=5.0), "wider than the hole"),
        ("one as deep", dict(bore, cbore_diameter=9.0, cbore_depth=10.0), "as deep as the hole"),
        ("one 0 deep", dict(bore, cbore_diameter=9.0, cbore_depth=0.0), "more than 0"),
        ("one -1 deep", dict(bore, cbore_diameter=9.0, cbore_depth=-1.0), "more than 0"),
        ("a countersink of 180", dict(sink, csink_angle=180.0), "between 0 and 180"),
        ("a countersink of -90", dict(sink, csink_angle=-90.0), "between 0 and 180"),
    ):
        try:
            doc, body, _step = _drill(options)
            _print(False, "%s: refused (volume %.2f)" % (name, body.Shape.Volume))
        except hole.HoleError as exc:
            _print(says in str(exc), "%s: says %s" % (name, exc))
        App.closeDocument(App.ActiveDocument.Name)
    doc, body, _step = _drill(dict(bore, cbore_diameter=9.0, cbore_depth=3.0))
    want = BLOCK - math.pi * (20.25 * 3 + 6.25 * 7)
    _print(abs(body.Shape.Volume - want) < 1e-3, "a good counterbore: %.3f" % body.Shape.Volume)
    App.closeDocument(doc.Name)


def tapers():
    """Taper Tapped, All: a cone through the part, 1 in 16."""
    from fission180 import hole_tables

    for size in ("1/16", "1/8", "1/2"):
        doc, body, step = _drill({"tap_type": "taper", "taper_size": size, "extent": "all"})
        r = hole_tables.taper_thread("npt", size).minor / 2.0
        end = r - 20.0 / 32.0
        want = BLOCK - math.pi * 20.0 / 3.0 * (r * r + r * end + end * end)
        got = body.Shape.Volume
        _print("Invalid" not in step.State and abs(got - want) < 0.5, "%s through: %.2f (%.2f)" % (size, got, want))
        _print(hole.read(step)["extent"] == "all", "...read back as All")
        App.closeDocument(doc.Name)
    try:
        _drill({"tap_type": "taper", "taper_size": "1/16", "extent": "all"}, height=300.0)
        _print(False, "1/16 through 300 mm is refused")
    except hole.HoleError as exc:
        _print("too thick" in str(exc), "1/16 through 300 mm: says %s" % exc)
    App.closeDocument(App.ActiveDocument.Name)


def place():
    doc, body, step = _drill({"diameter": 5.0, "depth": 10.0})
    parameters.add_user(doc, "w", "mm", "12")

    def at():
        doc.recompute()
        p = hole.hole_point(step)
        return round(p.x, 4), round(p.y, 4)

    hole.move_to(step, (12.0, 17.0))
    hole.set_position_formulas(step, {"pos_x": "w", "pos_y": "w + 5"})
    _print(at() == (12, 17), "X w, Y w + 5: %s" % (at(),))
    parameters.set_user(doc, "w", "20")
    _print(at() == (20, 25), "...w = 20: %s" % (at(),))
    kept = hole.position_formulas(step)
    _print(kept.get("pos_x") == "w", "...read back: %s" % kept)
    hole.move_to(step, (30.0, 10.0))
    parameters.set_user(doc, "w", "7")
    _print(at() == (30, 10), "moved by hand, no formulas: %s" % (at(),))
    # an edge: Distance 1 follows, X as well cannot
    edge = next(
        "Edge%d" % (i + 1)
        for i, e in enumerate(step.BaseFeature.Shape.Edges)
        if all(abs(v.X) < 1e-6 and abs(v.Z - 20) < 1e-6 for v in e.Vertexes)
    )
    spot = hole.placed_face(step)
    hole.set_position(step, spot[0], spot[1], hole.hole_point(step), [((spot[0], edge), None)])
    hole.set_position_formulas(step, {"ref0": "w * 2"})
    _print(at() == (14, 10), "14 mm (w * 2) from an edge: %s" % (at(),))
    parameters.set_user(doc, "w", "10")
    _print(at() == (20, 10), "...w = 10: %s" % (at(),))
    App.closeDocument(doc.Name)


def met():
    """Whether a hole meets the part is seen from its wall, without measuring the part (1.2 s of opening the dialog on a
    big part); only where there is none to see is the part measured."""
    from fission180 import shape_checks

    asked, volume = [], shape_checks.volume
    shape_checks.volume = lambda shape: asked.append(1) or volume(shape)
    try:
        for what, options, sees in (
            ("simple", {"diameter": 6.0}, True),
            ("counterbore", {"diameter": 6.0, "hole_type": "counterbore"}, True),
            ("deeper than the part", {"diameter": 6.0, "extent": "all"}, True),
        ):
            doc, body, step = _drill(options)
            del asked[:]
            _print(not hole.misses(step) and bool(asked) != sees, "%s: it meets the part, %d measured" % (what, len(asked)))
            # another hole beside it, over nothing, then in the first one (its wall is there: nothing is taken away)
            top = "Face%d" % (max(range(len(step.Shape.Faces)), key=lambda i: step.Shape.Faces[i].CenterOfMass.z) + 1)
            for place, there in ((V(45, 20, 20), False), (V(90, 20, 20), True), (V(30, 20, 20), True)):
                more = hole.make_single(body, step, top, place, {"diameter": 6.0, "extent": "distance", "depth": 5.0})
                doc.recompute()
                hole.move_to(more, (place.x, place.y))  # (made beside the part, it starts at its rim)
                doc.recompute()
                _print(hole.misses(more) == there, "%s, one at X %d: misses %s" % (what, place.x, there))
                for name in (more.Name, hole.profile_sketch(more).Name):
                    doc.removeObject(name)
                body.Tip = step
                doc.recompute()
            App.closeDocument(doc.Name)
    finally:
        shape_checks.volume = volume


def main():
    for part in (values, tapers, place, met):
        try:
            part()
        except Exception as exc:
            import traceback

            _print(False, "%s: %s %s" % (part.__name__, exc, traceback.format_exc()[-600:]))
    print("hole check done %d" % _count[0], flush=True)
