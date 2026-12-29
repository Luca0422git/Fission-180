# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rounds and bevels that end at a corner. Run in real FreeCAD without a window
(Fission180Tests/unit/test_fillet_arc_ends_freecad.py runs it).

1. The blend swept from its section (fission180/fillet_section.py: the route for what OpenCASCADE's own run refuses) went
   wrong at its open ends, and the solid was sound all the same: three quarters round a box's corner were rounded for one
   quarter only (each end's wall was taken for a cut through the whole round), and where the end's wall leans, a sliver
   stayed sharp (the tool ended before it had passed the wall). Each is built here at sizes OpenCASCADE builds as well,
   and must be the same solid.
2. A fillet of the very radius of the arc it runs along, ending at a sharp corner, ended FreeCAD on Linux
   (fillet_sets.dead). That size is not given to OpenCASCADE any more: this program ends without its last line if it is.

Prints "[Fission 180] arc ends OK|BAD <what>" per check, then "... done <n>"."""

import FreeCAD as App
import Part

from fission180 import blend, fillet_section, fillet_sets

V = App.Vector
_checks = {"n": 0}


def _say(ok, what):
    _checks["n"] += 1
    print("[Fission 180] arc ends %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _joined(*shapes):
    one = shapes[0].fuse(list(shapes[1:])).removeSplitter()
    return one.Solids[0]


def _arc(shape, radius, z):
    """The number of the open arc of `radius` at the height `z` (the one furthest along x, where there are two)."""
    found = []
    for i, edge in enumerate(shape.Edges, 1):
        if edge.Curve.TypeId != "Part::GeomCircle" or edge.isClosed():
            continue
        if abs(edge.Curve.Radius - radius) < 1e-9 and abs(edge.Curve.Center.z - z) < 1e-9:
            found.append(
                (round(edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0).x, 6), i)
            )
    return max(found)[1]


def _line(shape, a, b):
    for i, edge in enumerate(shape.Edges, 1):
        ends = [v.Point for v in edge.Vertexes]
        if len(ends) == 2 and sorted(min((p - q).Length for p in ends) for q in (a, b))[-1] < 1e-9:
            return i
    raise ValueError("no such edge")


def _disc(radius, height, at=V()):
    """A cylinder whose seam looks along -x, away from the edge that is blended (it would part it in two)."""
    disc = Part.makeCylinder(radius, height)
    disc.rotate(V(), V(0, 0, 1), 180)
    disc.translate(at)
    return disc


def _prism(points, height):
    points = [V(*p, 0) for p in points]
    return Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, height))


def _kernel(kind, shape, index, size):
    edges = [shape.Edges[index - 1]]
    return shape.makeFillet(size, edges) if kind == "fillet" else shape.makeChamfer(size, edges)


def _same(what, shape, index, sizes, route=None):
    """The swept blend is the solid OpenCASCADE's own run makes."""
    for kind, size in sizes:
        right = _kernel(kind, shape, index, size)
        made = (route or fillet_section.build)(kind, shape, [(index, size, size)])
        change = abs(right.Volume - shape.Volume)
        off = None if made is None else abs(made.Volume - right.Volume) / change
        _say(
            off is not None and off < 1e-3 and made.isValid(),
            "%s, %s %g: %s"
            % (what, kind, size, "not built" if off is None else "off by %.2g" % off),
        )


def corner_boss():
    """A round boss on a box's corner, as high as the box: three quarters of its rim."""
    return _joined(Part.makeBox(20, 20, 10), Part.makeCylinder(5, 10))


def side_boss():
    """A round boss on the middle of a box's side: half its rim."""
    return _joined(Part.makeBox(20, 10, 10), Part.makeCylinder(3, 10, V(20, 5, 0)))


def swept():
    part = corner_boss()
    both = [("fillet", 1.0), ("fillet", 4.0), ("chamfer", 1.0), ("chamfer", 4.0)]
    _same("three quarters round a corner", part, _arc(part, 5, 10), both)
    part = _joined(Part.makeBox(20, 20, 10), Part.makeCylinder(5, 10, V(2, 2, 0)))
    _same("more than that, off the corner", part, _arc(part, 5, 10), both[:1] + both[2:3])
    part = _prism([(0, 0), (30, 0), (55, 11.66), (0, 11.66)], 10)  # (its end wall leans 65 degrees)
    _same("a straight edge to a leaning wall", part, _line(part, V(0, 0, 10), V(30, 0, 10)), both)
    # 40 degrees of a disc's rim between two walls that lean 45 degrees: the part widens from the rim on
    part = _disc(12, 10).common(
        _prism([(20.08, 0), (-2.32, 10.44), (-14, 10.44), (-14, -10.44), (-2.32, -10.44)], 10)
    )
    part = part.Solids[0]
    leaning = [("fillet", 1.0), ("fillet", 3.0), ("chamfer", 1.0), ("chamfer", 3.0)]
    _same("an arc between leaning walls", part, _arc(part, 12, 10), leaning)
    # an inside corner: the foot of a round post at the end of a wall that is narrower than it
    wall = Part.makeBox(20, 6, 20, V(0, 17, 0))
    part = _joined(Part.makeBox(40, 40, 5), wall, _disc(5, 20, V(20, 20, 0)))
    foot = _arc(part, 5, 5)
    _same("the foot of a post", part, foot, both[:1] + both[2:3])
    _same("the foot of a post, the other way", part, foot, both[:1], fillet_section.overhang)


def _asked(shape, index, size):
    """(the solid or None, how often OpenCASCADE was asked for this very round of the part itself)."""
    asked, real = [], fillet_sets._kernel_once

    def once(kind, part, items, tag=None):
        if part.isSame(shape) and any(abs(a - size) < 1e-9 for _i, a, _b in items):
            asked.append(items)
        return real(kind, part, items, tag)

    fillet_sets._kernel_once = once
    try:
        spec = {"kind": "fillet", "sets": [{"radius_type": "constant", "radius": size, "count": 1}]}
        made = fillet_sets.compute(shape, spec, ["Edge%d" % index])
    except blend.BlendError:
        made = None
    finally:
        fillet_sets._kernel_once = real
    return made, len(asked)


def dead_size():
    for what, part, radius, z in (
        ("half a boss's rim", side_boss(), 3.0, 0.0),
        ("three quarters of one", corner_boss(), 5.0, 10.0),
    ):
        index = _arc(part, radius, z)
        near, asked = _asked(part, index, radius - 0.01)
        _say(
            near is not None and asked > 0,
            "%s: 0.01 mm less than its radius is asked for and fits" % what,
        )
        made, asked = _asked(part, index, radius)
        _say(asked == 0, "%s: its very radius is not asked for (%d)" % (what, asked))
        change = part.Volume - near.Volume
        _say(
            made is None or abs(made.Volume - near.Volume) < 0.02 * change,
            "%s: nothing, or the whole round" % what,
        )
        names = blend.blended_edges(blend.info_of(part), ["Edge%d" % index])
        try:  # (the dialog's own check of a plain fillet)
            blend.check_build("fillet", blend.info_of(part), names, {"radius": radius})
        except blend.BlendError:
            pass
        _say(True, "%s: the dialog's check came back" % what)


def fine_sizes():
    """What fits at exactly the radius still goes to OpenCASCADE."""
    rounded = Part.makeBox(20, 20, 10)
    upright = [e for e in rounded.Edges if abs(e.tangentAt(0).z) > 0.9]
    rounded = rounded.makeFillet(3, upright)
    lone = Part.makeCylinder(3, 10)
    rim = next(i for i, e in enumerate(lone.Edges, 1) if e.isClosed())
    hole = Part.makeBox(20, 20, 10).cut(
        Part.makeCylinder(4, 10)
    )  # (a quarter bite: the ball rolls outside it)
    bevelled = _joined(Part.makeBox(20, 10, 10), Part.makeCylinder(3, 10, V(20, 5, 0)))
    for what, part, index, radius, fits in (
        ("a box with round corners", rounded, _arc(rounded, 3, 10), 3.0, True),
        ("a whole rim", lone, rim, 3.0, True),
        ("a bite out of a corner", hole, _arc(hole, 4, 10), 4.0, True),
        ("another size", bevelled, _arc(bevelled, 3, 10), 2.0, True),
    ):
        _say(not fillet_sets.dead(part, [(index, radius, radius)]), "%s: not dead" % what)
        made, asked = _asked(part, index, radius)
        _say(asked > 0 and (made is not None) == fits, "%s: asked for and built" % what)


def main():
    for part in (swept, dead_size, fine_sizes):
        try:
            part()
        except Exception as exc:
            _say(False, "%s stopped: %r" % (part.__name__, exc))
    print("[Fission 180] arc ends done %d" % _checks["n"], flush=True)
