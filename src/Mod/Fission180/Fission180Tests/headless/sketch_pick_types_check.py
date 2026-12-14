# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch pick tools' curve lookups with the curve types and polylines kept in the
tool's snapping lists (efficiency sweep S13-01, S13-05), in real FreeCAD without a window;
run by Fission180Tests/unit/test_sketch_pick_types_freecad.py. On a 121- and a 351-curve
sketch (lines, circles, arcs, a point, projected nothing) Geometry.type_of must equal
sketch_draw._type_of for every index (axes and out-of-range ones too), and curve_at /
curves_under must give what the old per-curve _type_of lookups gave at pointer places on,
near and off the curves; Geometry.curve_points must equal sketch_draw.curve_points. Prints
"pick types ok|BAD <what>" and "pick types done <n>"."""

import math

import FreeCAD as App
import Part

from fission180 import sketch_constrain_tools as ctools
from fission180 import sketch_draw as draw

V = App.Vector
LINE = ("Part::GeomLineSegment",)
ROUND = ("Part::GeomArcOfCircle", "Part::GeomCircle")
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("pick types %s %s" % ("ok" if ok else "BAD", what), flush=True)


def build_sketch(squares, circles, name):
    doc = App.newDocument(name)
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    for k in range(squares):
        x, y = (k % 10) * 30.0, (k // 10) * 30.0
        pts = [V(x, y, 0), V(x + 20, y, 0), V(x + 20, y + 20, 0), V(x, y + 20, 0)]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for k in range(circles):
        sk.addGeometry(Part.Circle(V(k * 7.0, -40, 0), V(0, 0, 1), 3))
    for k in range(5):
        arc = Part.ArcOfCircle(Part.Circle(V(k * 9.0, -60, 0), V(0, 0, 1), 3), 0.0, 2.0)
        sk.addGeometry(arc, k % 2 == 1)  # some construction
    sk.addGeometry(Part.Point(V(1, 2, 0)))
    doc.recompute()
    return doc, sk


def _places(squares, circles):
    """Pointer places on, near and off the curves: edge middles and corners of some squares,
    the tops of some circles, points on the arcs, and a grid between them."""
    out = []
    for k in range(0, squares, max(1, squares // 8)):
        x, y = (k % 10) * 30.0, (k // 10) * 30.0
        out += [(x + 10, y), (x + 20, y + 10.4), (x, y + 20.6), (x + 5, y + 21.5), (x, y)]
    for k in range(0, circles, max(1, circles // 6)):
        out += [(k * 7.0, -37.0), (k * 7.0 + 3.3, -40.0)]
    for k in range(5):
        out += [(k * 9.0 + 3 * math.cos(1.0), -60 + 3 * math.sin(1.0)), (k * 9.0 - 3, -60)]
    out += [(x * 13.1, y * 11.9 - 65) for x in range(0, 24, 5) for y in range(0, 12, 4)]
    return out


def old_curve_at(geo, raw, tol, kinds=None, own=False):
    best = None
    for g, curve in geo.hits:
        if own and g < 0:
            continue
        if kinds is not None and draw._type_of(geo.sketch, g) not in kinds:
            continue
        if not draw.icore.near_curve(raw, curve, tol):
            continue
        d = draw.icore.curve_distance(raw, curve)
        if best is None or d < best[1]:
            best = (g, d)
    return best


def old_curves_under(geo, raw, tol, kinds=None):
    hits = geo.hits
    if kinds is not None:
        hits = [(g, c) for g, c in hits if draw._type_of(geo.sketch, g) in kinds]
    return draw.icore.curves_under(raw, hits, tol)


def main():
    for squares, circles in ((25, 15), (75, 45)):
        doc, sk = build_sketch(squares, circles, "PickTypes%d" % squares)
        geo = draw.Geometry(sk)
        n = sk.GeometryCount
        label = "%d curves" % n
        wrong = [g for g in range(-6, n + 3) if geo.type_of(g) != draw._type_of(sk, g)]
        _print(not wrong, "%s: type_of is _type_of for every index %s" % (label, wrong[:5]))
        places = _places(squares, circles)
        for what, new, old in (
            (
                "curves_under(CURVES)",
                lambda r: geo.curves_under(r, 1.0, kinds=ctools.CURVES),
                lambda r: old_curves_under(geo, r, 1.0, ctools.CURVES),
            ),
            (
                "curves_under(any)",
                lambda r: geo.curves_under(r, 1.0),
                lambda r: old_curves_under(geo, r, 1.0),
            ),
            (
                "curve_at(LINE)",
                lambda r: geo.curve_at(r, 1.0, kinds=LINE),
                lambda r: old_curve_at(geo, r, 1.0, LINE),
            ),
            (
                "curve_at(round, own)",
                lambda r: geo.curve_at(r, 1.0, kinds=ROUND, own=True),
                lambda r: old_curve_at(geo, r, 1.0, ROUND, own=True),
            ),
        ):
            differ = [r for r in places if new(r) != old(r)]
            found = sum(1 for r in places if old(r))
            _print(
                not differ and found >= 5,
                "%s: %s gives the old answers at %d places (%d with a curve) %s"
                % (label, what, len(places), found, differ[:3]),
            )
        wrong = [g for g in range(-3, n + 1) if geo.curve_points(g) != draw.curve_points(sk, g)]
        _print(not wrong, "%s: curve_points is the same polylines %s" % (label, wrong[:5]))
        kept = geo.curve_points(0)
        kept.append((9.0, 9.0))
        _print(geo.curve_points(0) == draw.curve_points(sk, 0), "%s: a changed copy" % label)
        App.closeDocument(doc.Name)
    print("pick types done %d" % _count[0], flush=True)
