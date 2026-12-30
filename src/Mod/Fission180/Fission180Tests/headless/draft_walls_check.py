# SPDX-License-Identifier: LGPL-2.1-or-later
"""The draft of free-form walls (draft_walls) gives the drafted part or says no: never a part with
a wall left standing. Real FreeCAD, no window; run by Fission180Tests/unit/
test_draft_walls_freecad.py. Prints "[Fission 180] draft walls ok|BAD <what>" for every check and
"[Fission 180] draft walls done <n>" at the end.

The truth comes from elsewhere: a part made of two prisms, all its side walls drafted, is the two
drafted prisms joined (or the one less the other, that one drafted the other way), and each prism
alone is a single band all round. Made and true part are compared by their sections: OpenCASCADE's
volume is 1 % off on some of these sound shapes."""

import math
import os

import FreeCAD as App
import Part

from fission180 import draft_walls, drafting, value_limits

V = App.Vector
UP = V(0, 0, 1)
_DONE = [0]


def check(what, good, found=""):
    _DONE[0] += 1
    print("[Fission 180] draft walls %s %s %s" % ("ok" if good else "BAD", what, found))


def closed(points, z, height):
    curve = Part.BSplineCurve()
    curve.interpolate([V(x, y, z) for x, y in points], PeriodicFlag=True)
    return Part.Face(Part.Wire(curve.toShape())).extrude(V(0, 0, height)).Solids[0]


def blob(r, z, height):
    turns = [math.pi * i / 6 for i in range(12)]
    radii = [r * (1 + 0.18 * math.sin(3 * t)) for t in turns]
    return closed([(a * math.cos(t), a * math.sin(t)) for a, t in zip(radii, turns)], z, height)


def ellipse(r, z, height, at=(0, 0)):
    wire = Part.Wire(Part.Ellipse(V(at[0], at[1], z), 1.3 * r, 0.7 * r).toShape())
    return Part.Face(wire).extrude(V(0, 0, height)).Solids[0]


def tongue(r, z, height):
    """Two flat walls, a round and a free-form one."""
    curve = Part.BSplineCurve()
    curve.interpolate(
        [V(r, -0.6 * r, z), V(1.5 * r, -0.2 * r, z), V(1.3 * r, 0.3 * r, z), V(r, 0.6 * r, z)]
    )
    edges = [
        Part.LineSegment(V(-r, -0.6 * r, z), V(r, -0.6 * r, z)).toShape(),
        curve.toShape(),
        Part.LineSegment(V(r, 0.6 * r, z), V(-r, 0.6 * r, z)).toShape(),
        Part.Arc(V(-r, 0.6 * r, z), V(-1.6 * r, 0, z), V(-r, -0.6 * r, z)).toShape(),
    ]
    return Part.Face(Part.Wire(edges)).extrude(V(0, 0, height)).Solids[0]


def walls(shape):
    return ["Face%d" % i for i, face in enumerate(shape.Faces, 1) if draft_walls.is_wall(face, UP)]


def drafted(shape, angle, hinge=0.0, names=None):
    spec = {
        "type": "fixed",
        "sides": "one",
        "angle": angle,
        "angle2": angle,
        "plane": (V(0, 0, hinge), UP),
        "pull": UP,
    }
    return drafting.draft_shape(shape, names or walls(shape), spec)


def areas(shape, heights):
    found = []
    for z in heights:
        wires = shape.slice(UP, z)
        found.append(sum(f.Area for f in Part.makeFace(wires, "Part::FaceMakerBullseye").Faces))
    return found


def cuts(shape, heights):
    """areas() of a part with holes in its walls: a slice there is in several open pieces."""
    sheets = (Part.makePlane(80, 80, V(-40, -40, z)) for z in heights)
    return [sheet.common(shape).Area for sheet in sheets]


def right(what, made, truth, before, areas=areas):
    box = before.BoundBox
    heights = [box.ZMin + box.ZLength * k / 6.0 + 0.0123 for k in range(1, 6)]
    now, then, start = (areas(shape, heights) for shape in (made, truth, before))
    moved = max(abs(a - b) for a, b in zip(then, start))
    off = max(abs(a - b) for a, b in zip(now, then))
    # (a free-form wall is met within a few thousandths of a mm: its rows are approximations)
    check(what, made.isValid() and off < 0.004 * moved, "%.4f of %.4f mm2 off" % (off, moved))


def right_or_refused(what, part, angle, truth):
    try:
        right(what, drafted(part, angle), truth, part)
    except drafting.DraftError as exc:
        check(what, str(exc) == draft_walls.MISPLACED, exc)


def count(calls):
    """Counts the drafts made slab by slab."""
    real = drafting._sliced

    def sliced(*args, **more):
        calls.append(1)
        return real(*args, **more)

    drafting._sliced = sliced
    return real


def heights():
    """A slot that does not go through: the block's walls and the slot's have different heights."""
    block, slot = Part.makeBox(30, 21, 10, V(-15, -10.5, 0)), tongue(10, 4, 8)
    part = block.cut(slot).Solids[0]
    truth = drafted(block, 2.0).cut(drafted(slot, -2.0))
    right("a slot of another height", drafted(part, 2.0), truth, part)
    truth = drafted(block, -3.0).cut(drafted(slot, 3.0))
    right_or_refused("the same, the other way", part, -3.0, truth)


def direct():
    """What the engine makes in one go stays so: no slabs."""
    calls = []
    real = count(calls)
    try:
        low, high = blob(10, 0, 10), blob(6, 10, 4)
        part = low.fuse(high).Solids[0]
        right(
            "a boss on top",
            drafted(part, -1.0, 10.0),
            drafted(low, -1.0, 10.0).fuse(drafted(high, -1.0, 10.0)),
            part,
        )
        check("made in one go", not calls, len(calls))
    finally:
        drafting._sliced = real


def standing():
    """Nothing was tilted here, and the draft was reported as done."""
    part = blob(10, 0, 10).fuse(ellipse(8, 3, 12, (7, 5))).removeSplitter().Solids[0]
    truth = drafted(blob(10, 0, 10), 1.0).fuse(drafted(ellipse(8, 3, 12, (7, 5)), 1.0))
    right("two free-form prisms", drafted(part, 1.0), truth, part)
    check(
        "no search for a smaller angle after it",
        not value_limits.is_limit_error(draft_walls.MISPLACED),
    )


def on_its_own(shape, base):
    """The walls of `shape` that lie on the prism `base`."""
    found = []
    for name in walls(shape):
        point = drafting._inner_point(shape.getElement(name))
        if any(f.distToShape(Part.Vertex(point))[0] < 1e-6 for f in base.Faces):
            found.append(name)
    return found


def beside():
    """One of two ellipses drafted, the other one stays: each wall stops at a wall that is not
    drafted (its inside was made by pushing its surface sideways: no solid), and the smaller one
    comes out of a bulge again behind the corner."""
    big, small = ellipse(8, 0, 10), ellipse(6, 0, 10, (6, -3))
    part = big.fuse(small).removeSplitter().Solids[0]
    names = on_its_own(part, small)
    right(
        "beside a wall that stays",
        drafted(part, 2.0, names=names),
        big.fuse(drafted(small, 2.0)),
        part,
    )
    low, slim = blob(10, 0, 10), tongue(12, 0, 10)
    part = low.fuse(slim).removeSplitter().Solids[0]
    names = on_its_own(part, slim)
    right("beside a bulge", drafted(part, 3.0, names=names), low.fuse(drafted(slim, 3.0)), part)


def step():
    """The middle of a wall at the height of the step beside it: not the step's top is drafted."""
    part = tongue(6, 0, 10).fuse(ellipse(12, 0, 5, (8, -3))).removeSplitter().Solids[0]
    lost = []
    for name in walls(part):
        face = part.getElement(name)
        point = Part.Vertex(drafting._inner_point(face))
        if min(edge.distToShape(point)[0] for edge in face.Edges) < 1e-6:
            lost.append(name)
    check("a point inside a wall is not on its outline", not lost, lost)
    truth = drafted(tongue(6, 0, 10), 3.0).fuse(drafted(ellipse(12, 0, 5, (8, -3)), 3.0))
    right("a wall behind a step", drafted(part, 3.0), truth, part)


def upright():
    """The engine alone, on a rod round all the way only at its foot: its wall stood upright."""
    rod = Part.makeCylinder(5, 10).cut(Part.makeCylinder(5, 20, V(-2.5, 0, 2.5))).Solids[0]
    for angle in (-3.0, 3.0, -0.05):
        try:
            made = draft_walls.draft(rod, walls(rod), (V(), UP), UP, angle)
            left = drafting.undrafted(rod, made, walls(rod))
            wrong = [f for f in made.Faces if f.Surface.TypeId == "Part::GeomCylinder"]
            check(
                "a wall left standing, %g deg" % angle,
                not wrong and not left,
                (len(wrong), made.Volume),
            )
        except drafting.Unfit as exc:
            check("a wall left standing, %g deg" % angle, exc.nearly is None, "refused")


def measure():
    """Past its end a wall is measured along its own curve, not along a flat strip: a strip a few
    mm long was taken for the drafted wall."""
    whole = ellipse(12, 0, 10)
    part = whole.cut(Part.makeBox(40, 40, 40, V(3, -20, -5))).Solids[0]
    name = next(n for n in walls(part) if draft_walls.kind(part.getElement(n)) != "Plane")
    wall = draft_walls._Wall(part, name, V(), UP, math.tan(math.radians(2)), 100.0)
    x = 9.0
    past = V(x, 0.7 * 12 * math.sqrt(1 - (x / (1.3 * 12)) ** 2), 5)
    flat, bent = wall.side_of(past)[0], draft_walls._measure(wall, 0.35, 0.0).side_of(past)[0]
    check("measured along the curve", abs(bent) < 1e-6 and abs(flat) > 0.5, (flat, bent))


def slivers():
    """A sliver that has always been there is no reason to refuse; more is."""
    part, real = blob(10, 0, 10), draft_walls.misplaced
    moved = 0.5 * 10 * math.tan(math.radians(2)) * sum(part.getElement(n).Area for n in walls(part))
    truth = drafted(part, 2.0)
    try:
        for wrong, kept in ((0.002 * moved, True), (0.004 * moved, False)):
            draft_walls.misplaced = lambda *args: wrong
            drafting.forget()
            try:
                good = abs(drafted(part, 2.0).Volume - truth.Volume) < 1e-6
            except drafting.DraftError:
                good = False
            check(
                "slivers of %.1f per mille %s"
                % (1000 * wrong / moved, "stay" if kept else "do not"),
                good == kept,
            )
    finally:
        draft_walls.misplaced = real


def front():
    """A block with one free-form wall."""
    curve = Part.BSplineCurve()
    curve.interpolate([V(x, y, 0) for x, y in ((-15, 0), (-7, -5), (3, -3), (9, -8), (15, 0))])
    corners = [V(15, 0, 0), V(15, 20, 0), V(-15, 20, 0), V(-15, 0, 0)]
    wire = Part.Wire([curve.toShape()] + Part.makePolygon(corners).Edges)
    return Part.Face(wire).extrude(V(0, 0, 10)).Solids[0]


def holes():
    """A free-form wall with holes, pockets, a boss, a slanting top: the drafted wall without them,
    and they in it afterwards. The slab of such a wall left a collar round every hole that is not
    square to the wall (or the draft was refused), and split for half a minute."""
    block, real, slabs = front(), draft_walls._Wall.slab, []
    hole = Part.makeCylinder(1.5, 60, V(-6, -30, -7), V(0.1, 1, 0.4))
    pocket = Part.makeBox(4, 12, 4, V(1, -10, 3))
    boss = Part.makeCylinder(1.5, 12, V(10, -10, 5), V(0, 1, 0))
    above = Part.makeBox(200, 200, 100)
    above.Placement = App.Placement(V(-100, -100, 8), App.Rotation(V(1, 0.3, 0), 8), V(100, 100, 0))
    notch, shallow = Part.makeBox(4, 60, 4, V(-9, -30, 6)), Part.makeBox(5, 8, 3, V(-1, -10.2, 2))
    cases = {
        "holes and a boss": lambda s: s.cut([hole, pocket]).fuse(boss),
        "a slanting top and a notch": lambda s: s.cut([above, notch, shallow]),
    }
    draft_walls._Wall.slab = lambda *args: slabs.append(1) or real(*args)
    try:
        for what, worked in cases.items():
            part = worked(block).Solids[0]
            wall = [n for n in walls(part) if draft_walls.kind(part.getElement(n)) != "Plane"]
            wall = [n for n in wall if draft_walls.kind(part.getElement(n)) != "Cylinder"]
            for angle in (2.0, -3.0):
                truth = worked(drafted(block, angle, names=["Face1"]))
                made = drafted(part, angle, names=wall)
                right("%s, %g deg" % (what, angle), made, truth, part, cuts)
        check("no slab was split for them", not slabs, len(slabs))
    finally:
        draft_walls._Wall.slab = real


def collar():
    """The slab of a wall with a slanting hole in it leaves a thin collar round the hole, which stands as
    the wall did before: too little of it to be seen, and it counted as done. The slab is not asked first
    any more; when it is, it is refused, or right."""
    block = front()
    hole = Part.makeCylinder(1.5, 60, V(-6, -30, -7), V(0.1, 1, 0.4))
    part, broken = block.cut(hole).Solids[0], draft_walls.broken
    wall = next(n for n in walls(part) if draft_walls.kind(part.getElement(n)) not in ("Plane", "Cylinder"))
    draft_walls.broken = lambda *_of: []
    drafting.forget()
    try:
        for angle in (2.0, -3.0):
            truth, what = drafted(block, angle, names=["Face1"]).cut(hole), "a collar, %g deg" % angle
            try:
                made = drafted(part, angle, names=[wall])
                right(what, made, truth, part, cuts)
                check("%s: no face more" % what, len(made.Faces) == len(truth.Faces), len(made.Faces))
            except drafting.DraftError as exc:
                check("%s: refused" % what, True, exc)
    finally:
        draft_walls.broken = broken
        drafting.forget()


def one_surface():
    """A free-form wall in one surface with a face that is not picked, a pin in its groove: the draft said
    it was done, and the wall stood as before."""
    block = front()
    groove = Part.makeCylinder(4, 8, V(0, -10, 5), V(0, 1, 0))
    pin = Part.makeCylinder(2, 40, V(0, -10, 5), V(0, 1, 0)).common(block)
    part = block.cut(groove).fuse(pin).Solids[0]
    curved = [n for n in walls(part) if draft_walls.kind(part.getElement(n)) not in ("Plane", "Cylinder")]
    curved.sort(key=lambda n: -part.getElement(n).Area)
    try:
        made = drafted(part, 2.0, names=curved[:1])
        check("a wall beside a pin in its surface", False, made.Volume - part.Volume)
    except drafting.DraftError as exc:
        words = "%s lies in one surface with %s, which is not picked" % tuple(curved)
        check("a wall beside a pin in its surface", words in str(exc) and "Pick both" in str(exc), exc)
    truth = drafted(block, 2.0, names=["Face1"])
    truth = truth.cut(groove).fuse(truth.common(Part.makeCylinder(2, 40, V(0, -10, 5), V(0, 1, 0))))
    right("both of them", drafted(part, 2.0, names=curved), truth, part, cuts)


def halves():
    """A free-form side in two halves that go on smoothly, a hole through one of them: that half alone
    would tear away from the other when it is tilted outward. Said at once: every way was tried before,
    up to a minute and a half."""
    points = [V(x, y, 0) for x, y in ((-15, 0), (-9, -5), (0, -7))], [V(x, y, 0) for x, y in ((0, -7), (8, -5), (15, 0))]
    curves = [Part.BSplineCurve(), Part.BSplineCurve()]
    curves[0].interpolate(points[0], FinalTangent=V(1, 0, 0), InitialTangent=V(1, -1, 0))
    curves[1].interpolate(points[1], FinalTangent=V(1, 1, 0), InitialTangent=V(1, 0, 0))
    corners = [V(15, 0, 0), V(15, 20, 0), V(-15, 20, 0), V(-15, 0, 0)]
    wire = Part.Wire([c.toShape() for c in curves] + Part.makePolygon(corners).Edges)
    block = Part.Face(wire).extrude(V(0, 0, 10)).Solids[0]
    hole = Part.makeCylinder(1.5, 60, V(-6, -30, 5), V(0, 1, 0))
    part = block.cut(hole).Solids[0]
    curved = [n for n in walls(part) if draft_walls.kind(part.getElement(n)) not in ("Plane", "Cylinder")]
    first = next(n for n in curved if len(part.getElement(n).Edges) > 4)
    other = next(n for n in curved if n != first)
    real, tries = draft_walls.draft.pieces, []
    draft_walls.draft.pieces = lambda *of, **how: tries.append(1) or real(*of, **how)
    try:
        for angle in (-2.0, 2.0):
            try:
                made = drafted(part, angle, names=[first])
                check("one half alone, %g deg: tilted" % angle, angle > 0, made.Volume - part.Volume)
                there = Part.Vertex(-9, -5, 5)
                names = [n for n in walls(block) if block.getElement(n).distToShape(there)[0] < 1e-6]
                truth = drafted(block, angle, names=names).cut(hole)
                right("one half alone, %g deg" % angle, made, truth, part, cuts)
            except drafting.DraftError as exc:
                said = "%s goes on smoothly into %s, which is not picked" % (first, other) in str(exc)
                check("one half alone, %g deg: said at once" % angle, said and not tries, (exc, len(tries)))
            del tries[:]
    finally:
        draft_walls.draft.pieces = real
    names = ["Face%d" % i for i, f in enumerate(block.Faces, 1) if f.Surface.TypeId != "Part::GeomPlane"]
    for angle in (-2.0, 2.0):
        truth = drafted(block, angle, names=names).cut(hole)
        right("both halves, %g deg" % angle, drafted(part, angle, names=curved), truth, part, cuts)


def main():
    for case in (heights, direct, standing, beside, step, upright, measure, slivers, holes, collar, one_surface, halves):
        try:
            case()
        except Exception as exc:
            check(case.__name__, False, "%s: %s" % (type(exc).__name__, exc))
    print("[Fission 180] draft walls done %d" % _DONE[0], flush=True)
    os._exit(0)
