# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sign of a sketch offset in real FreeCAD without a window: a finished offset put on the
other side (fission180/sketch_offset_side.py, what a number less than 0 typed on its dimension
does), and the AI's sketch_modify, which has the Offset tool's sign.

Prints "side check OK ..." / "side check BAD ..." and "side check done N"."""

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
C = Sketcher.Constraint
_count = [0]


def _print(ok, text):
    _count[0] += 1
    print("side check %s %s" % ("OK" if ok else "BAD", text), flush=True)


def _sketch(doc, curves, fix=True):
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    n = len(curves)
    sk.addGeometry(curves)
    if n > 1:
        for i in range(n):
            j = (i + 1) % n
            if (curves[i].EndPoint - curves[j].StartPoint).Length < 1e-7:
                sk.addConstraint(C("Coincident", i, 2, j, 1))
    if fix:  # (its size and place, so that only the offset can move)
        points = [(i, p) for i, c in enumerate(curves) if hasattr(c, "EndPoint") for p in (1, 2)]
        for i, p in points:
            at = sk.getPoint(i, p)
            for kind, value in (("DistanceX", at.x), ("DistanceY", at.y)):
                sk.addConstraint(C(kind, -1, 1, i, p, value))
                if sk.solve() != 0 or sk.RedundantConstraints or sk.ConflictingConstraints:
                    sk.delConstraint(len(sk.Constraints) - 1)
                    sk.solve()
        for i, c in enumerate(curves):
            if c.TypeId == "Part::GeomCircle":
                sk.addConstraint(C("Radius", i, c.Radius))
                sk.addConstraint(C("DistanceX", -1, 1, i, 3, c.Center.x))
                sk.addConstraint(C("DistanceY", -1, 1, i, 3, c.Center.y))
    sk.solve()
    return sk


def _lines(points, closed=True):
    points = [V(*p) for p in points]
    ends = points[1:] + (points[:1] if closed else [])
    return [Part.LineSegment(a, b) for a, b in zip(points, ends)]


def _offset(sk, d, both=False):
    from fission180 import sketch_offset_build as build
    from fission180 import sketch_offset_core as core

    curves = {i: build.curve_of(g) for i, g in enumerate(sk.Geometry)}
    found = core.chains(curves)
    ways = (d, -d) if both else (d,)
    results = [(c, core.offset(c, curves, w)) for c in found for w in ways]
    return build.add_offset(sk, found, curves, results, abs(d))


def _made(sk, made):
    return [sk.Geometry[g] for g in made["curves"]]


def _as_new(sk, made, d):
    """How far the offset is from one made afresh at `d`, and its helper lines from their ends."""
    from fission180 import sketch_geometry
    from fission180 import sketch_offset_build as build
    from fission180 import sketch_offset_core as core

    originals = {i: build.curve_of(sk.Geometry[i]) for i in range(min(made["curves"]))}
    want = [
        build.part_geometry(c)
        for chain in core.chains(originals)
        for c in core.offset(chain, originals, d)
    ]
    return all(sketch_geometry.same_curve(a, b, 1e-6) for a, b in zip(_made(sk, made), want))


def _flip(sk, made, size):
    from fission180 import sketch_offset_side as side

    other = side.OtherSide(sk, made["dimension"], size)
    other.place()
    sk.setDatum(made["dimension"], App.Units.Quantity(size, App.Units.Length))
    code = sk.solve()
    clean = code == 0 and not sk.RedundantConstraints and not sk.ConflictingConstraints
    return clean and other.landed()


def _arc(centre, radius, a1, a2):
    return Part.ArcOfCircle(Part.Circle(V(*centre), V(0, 0, 1), radius), a1, a2)


def shapes():
    from math import pi

    square = [(0, 0), (40, 0), (40, 30), (0, 30)]
    # (a slot: the curves run smoothly into each other)
    slot = [
        Part.LineSegment(V(0, -10), V(30, -10)),
        _arc((30, 0), 10, -pi / 2, pi / 2),
        Part.LineSegment(V(30, 10), V(0, 10)),
        _arc((0, 0), 10, pi / 2, 3 * pi / 2),
    ]
    half = [_arc((0, 0), 20, 0, pi), Part.LineSegment(V(-20, 0), V(20, 0))]
    return (
        ("a rectangle", _lines(square)),
        ("a rectangle drawn clockwise", _lines(square[:1] + square[:0:-1])),
        ("a slot", slot),
        ("half a disc", half),
        ("a circle", [Part.Circle(V(5, 6), V(0, 0, 1), 20)]),
        ("one line", _lines([(0, 0), (30, 10)], closed=False)),
        ("an open chain", _lines([(0, 0), (30, 0), (50, 25), (50, 60)], closed=False)),
    )


def case_shapes():
    from fission180 import sketch_offset_side as side

    for name, curves in shapes():
        for start in (3.0, -3.0):
            doc = App.newDocument("Side")
            sk = _sketch(doc, [c.copy() for c in curves])
            made = _offset(sk, start)
            count = len(sk.Constraints)
            words = "%s, offset %g" % (name, start)
            _print(side.is_distance(sk, made["dimension"]), "%s: its dimension is known" % words)
            others = [i for i in range(count) if i != made["dimension"]]
            _print(
                not any(side.is_distance(sk, i) for i in others),
                "%s: no other constraint is taken for it" % words,
            )
            back = -5.0 if start > 0 else 5.0
            _print(_flip(sk, made, 5.0), "%s: to the other side, 5" % words)
            _print(_as_new(sk, made, back), "%s: it is the offset of %g" % (words, back))
            _print(len(sk.Constraints) == count, "%s: every constraint stays" % words)
            sk.setDatum(made["dimension"], App.Units.Quantity("4 mm"))
            sk.solve()
            again = -4.0 if start > 0 else 4.0
            _print(_as_new(sk, made, again), "%s: 4 typed then stays on that side" % words)
            _print(_flip(sk, made, 3.0), "%s: and back" % words)
            _print(_as_new(sk, made, start), "%s: it is the offset of %g" % (words, start))
            App.closeDocument(doc.Name)


def _refused(sk, made, size):
    from fission180 import sketch_offset_side as side

    try:
        side.OtherSide(sk, made["dimension"], size)
    except ValueError as exc:
        return str(exc)
    return ""


def case_refused():
    from fission180 import sketch_offset_side as side

    doc = App.newDocument("Side")
    sk = _sketch(doc, _lines([(0, 0), (40, 0), (40, 30), (0, 30)]))
    made = _offset(sk, 20.0)
    for size in (20.0, 30.0, 40.0):
        said = _refused(sk, made, size)
        _print("at most 14.99 mm" in said, "%g in a 30 high rectangle is refused: %s" % (size, said))
    g = made["curves"][0]
    sk.delGeometries([g])
    dims = [i for i in range(len(sk.Constraints)) if side.is_distance(sk, i)]
    said = _refused(sk, {"dimension": dims[0]}, 3.0) if dims else ""
    _print(said == side.CHANGED, "an offset with a side deleted is refused: %s" % said)
    App.closeDocument(doc.Name)

    doc = App.newDocument("Side")
    sk = _sketch(doc, _lines([(0, 0), (40, 0), (40, 30), (0, 30)]))
    made = _offset(sk, 3.0)
    before = len(sk.Constraints)
    sk.addConstraint(C("DistanceY", -1, 1, made["curves"][0], 1, -3.0))  # (the offset held)
    sk.setDriving(before, False)
    _print(_flip(sk, made, 4.0), "a driven dimension on the offset does not hold it")
    App.closeDocument(doc.Name)


def case_symmetric():
    from fission180 import sketch_offset_side as side

    doc = App.newDocument("Side")
    sk = _sketch(doc, [Part.Circle(V(0, 0), V(0, 0, 1), 20)])
    made = _offset(sk, 3.0, both=True)
    other = side.OtherSide(sk, made["dimension"], 5.0)
    _print(not other.changes, "an offset on both sides has no other side")
    _print(_flip(sk, made, 5.0), "its size is taken")
    radii = sorted(round(g.Radius, 6) for g in _made(sk, made))
    _print(radii == [15.0, 25.0], "5 on both sides: %s" % radii)
    App.closeDocument(doc.Name)


def case_ordinary():
    from fission180 import sketch_offset_side as side

    doc = App.newDocument("Side")
    sk = _sketch(doc, _lines([(0, 0), (40, 0), (40, 30), (0, 30)]), fix=False)
    size = sk.addConstraint(C("Distance", 0, 40.0))
    gap = sk.addConstraint(C("Distance", 0, 1, 2, 30.0))
    _print(not side.is_distance(sk, size), "a line's length is no offset")
    _print(not side.is_distance(sk, gap), "a point's distance from a line is no offset")
    App.closeDocument(doc.Name)


def main():
    import traceback

    for case in (case_shapes, case_refused, case_symmetric, case_ordinary):
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("side check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
