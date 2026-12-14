# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline's speed-ups give the answers they gave before, in real FreeCAD without a
window; run by Fission180Tests/unit/test_timeline_speed_freecad.py. Prints "timeline check BAD
<what>" for every failed check and "timeline check done <n>" at the end.

- _Twins (a step's edges / faces found again on a new base: the shape's lists and boxes read
  once) names the same elements as one _twin_name per element did (kept below as
  _old_twin_name), on a plate of 1,000 edges, its faces and an edge that moved;
"""

import FreeCAD as App
import Part

from fission180 import timeline_ops as ops

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("timeline check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    try:
        _twins()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s" % exc)
    print("timeline check done %d" % _count[0], flush=True)


def _old_twin_name(shape, element, tol=1e-6):
    """timeline_ops._twin_name as it was (lists and boxes read per element): the reference."""
    if element.ShapeType == "Edge":
        candidates, prefix = shape.Edges, "Edge"
    elif element.ShapeType == "Face":
        candidates, prefix = shape.Faces, "Face"
    else:
        return None
    box = element.BoundBox
    for i, c in enumerate(candidates):
        b = c.BoundBox
        if (
            abs(b.XMin - box.XMin) > tol
            or abs(b.XMax - box.XMax) > tol
            or abs(b.YMin - box.YMin) > tol
            or abs(b.YMax - box.YMax) > tol
            or abs(b.ZMin - box.ZMin) > tol
            or abs(b.ZMax - box.ZMax) > tol
        ):
            continue
        if prefix == "Edge":
            if abs(c.Length - element.Length) <= tol * 10:
                return "%s%d" % (prefix, i + 1)
        elif abs(c.Area - element.Area) <= tol * 100:
            return "%s%d" % (prefix, i + 1)
    return None


def _twins():
    plate = Part.makeBox(190, 210, 5)
    holes = [
        Part.makeCylinder(3, 5, V(5 + i * 10, 5 + j * 10, 0)) for i in range(18) for j in range(20)
    ]
    shape = plate.cut(Part.makeCompound(holes))
    edges = shape.Edges
    picked = [edges[i].copy() for i in range(0, len(edges), max(1, len(edges) // 20))][:20]
    picked += [face.copy() for face in shape.Faces[:6]]
    picked += [edges[3].translated(V(0.5, 0, 0)), shape.Vertexes[0], edges[7].copy()]
    old = [_old_twin_name(shape, e) for e in picked]
    twins = ops._Twins(shape)
    new = [twins.name(e) for e in picked]
    found = len(old) - old.count(None)
    _print(new == old, "the same names for %d elements (%d found)" % (len(old), found))
    _print(None in old and old.count(None) >= 2, "the moved edge and the vertex are not found")
    _print([ops._twin_name(shape, e) for e in picked] == old, "_twin_name alone as before")
