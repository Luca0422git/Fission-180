# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step made from a whole sketch (step rules 5: the AI's) whose profile a person then picks
again in its dialog no longer goes back to the whole sketch (sketch_area_id.forget_whole):
Extrude, Revolve, Sweep and Loft. Before 2026-12-21 only Extrude forgot: one area picked, the
sketch then drawn again, and the step silently took every area of it. Real FreeCAD, no
window; run by Fission180Tests/unit/test_whole_note_freecad.py. Prints "note check BAD
<what>" for every failed check and "note check done <n>" at the end.
"""

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("note check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _noted(feature):
    from fission180 import sketch_area_id as ids

    return any(getattr(o, ids.WHOLE, "") for o in ids._holders(feature))


def _builder(name):
    from fission180.ai.ops.core import Builder

    App.newDocument(name)
    return Builder(App.ActiveDocument)


def _area_at(sketch, x, y):
    from fission180 import extrude

    placement = sketch.getGlobalPlacement()
    point = placement.multVec(App.Vector(x, y, 0))
    return [n for n, f in extrude.regions(sketch) if f.isInside(point, 1e-6, True)][0]


def _draw_again(sketch, rects):
    """Every curve deleted, new rectangles drawn (one recompute for each)."""
    import Part

    sketch.delGeometries(list(range(len(sketch.Geometry))))
    sketch.Document.recompute()
    V = App.Vector
    for x0, y0, x1, y1 in rects:
        ends = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
        sketch.addGeometry([Part.LineSegment(a, b) for a, b in zip(ends, ends[1:] + ends[:1])])
    sketch.Document.recompute()


RING = [{"rect": [10, 0, 14, 5]}, {"circle": [12, 2, 1]}]  # (whole: the ring around the hole)
TWO = [{"rect": [10, 0, 14, 5]}, {"rect": [20, 0, 24, 5]}]


def _made(kind):
    """(Sweep with a taper, Loft with Tangent Edges Merge: Fission 180's own step before and
    after, so the step stays the same object and could keep its note.)
    (the step made from the whole sketch and noted, its sketch, build(profiles, step))."""
    from fission180 import extrude, loft, revolve, sketch_area_id, sweep

    b = _builder(kind)
    b.run({"op": "sketch", "id": "s1", "plane": "XZ" if kind == "revolve" else "XY",
           "geometry": TWO if kind != "loft" else RING})
    sketch = b.objects["s1"]
    if kind == "extrude":
        def build(profiles, step):
            return extrude.build(profiles, {"distance": 5.0, "operation": "new_body"}, feature=step)
    elif kind == "revolve":
        axis = [o for o in b.body.Origin.OutList if getattr(o, "Role", "") == "Z_Axis"][0]

        def build(profiles, step):
            return revolve.build(profiles, (axis, ""), {"operation": "new_body"}, feature=step)
    elif kind == "sweep":
        b.run({"op": "sketch", "id": "p", "plane": "XZ",
               "geometry": [{"line": [12, 0, 12, 30]}]})
        path = b.objects["p"]
        sketch.Document.recompute()

        def build(profiles, step):
            return sweep.build(profiles, [(path, "Edge1")], [],
                               {"operation": "new_body", "taper": 1.0}, feature=step)
    else:
        b.run({"op": "sketch", "id": "top", "plane": "XY", "offset": 20,
               "geometry": RING})
        top = b.objects["top"]

        def build(profiles, step):
            other = _area_at(top, 12, 2) if profiles[0][1] else ""  # (the disc, or all of it)
            return loft.build(profiles + [(top, other)], [], [],
                              {"operation": "new_body", "merge": True}, feature=step)
    step = build([(sketch, "")], None)
    sketch.Document.recompute()
    sketch_area_id.note_whole(step)
    return step, sketch, build


def case(kind):
    step, sketch, build = _made(kind)
    doc = sketch.Document
    _print(_noted(step), "%s: made from the whole sketch, its areas noted" % kind)
    whole = step.Shape.Volume
    step = build([(sketch, "")], step)
    doc.recompute()
    _print(_noted(step), "%s: OK in its dialog with the same profile: still noted" % kind)
    name = _area_at(sketch, 12, 2)
    step = build([(sketch, name)], step)
    doc.recompute()
    one = step.Shape.Volume
    _print(0 < one <= whole, "%s: one area picked instead (%.3f of %.3f)" % (kind, one, whole))
    _print(not _noted(step), "%s: ... the whole-sketch note is gone" % kind)
    # another curve, then drawn again: the step must not turn into the whole sketch
    import Part

    sketch.addGeometry(Part.Circle(App.Vector(60, 30, 0), App.Vector(0, 0, 1), 3))
    doc.recompute()
    _print(abs(step.Shape.Volume - one) < 1e-6 * one,
           "%s: a circle drawn beside: as it was (%.3f)" % (kind, step.Shape.Volume))
    _draw_again(sketch, [(10, 0, 14, 5), (20, 0, 24, 5), (30, 0, 34, 5)])
    links = [subs for p in ("Profile", "Profiles") if p in step.PropertiesList
             for _o, subs in _pairs(getattr(step, p)) if _o is sketch]
    _print(links and all(s and all(s) for s in links),
           "%s: drawn again: not turned into the whole sketch (%s)" % (kind, links))
    App.closeDocument(doc.Name)


def _pairs(value):
    from fission180 import sketch_area_id

    return sketch_area_id._pairs(value)


def main():
    from fission180 import sketch_area_fill

    sketch_area_fill.install()
    for kind in ("extrude", "revolve", "sweep", "loft"):
        try:
            case(kind)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (kind, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("note check done %d" % _count[0], flush=True)
