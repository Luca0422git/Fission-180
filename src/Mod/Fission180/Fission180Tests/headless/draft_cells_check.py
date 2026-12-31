# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drafts that OpenCASCADE refuses or gives wrong although their answer is simple
(fission180/draft_cells.py), and wrong ones that counted as done, judged by exact parts put together
from cones and blocks. Real FreeCAD, no window; run by Fission180Tests/unit/test_draft_cells_freecad.py.
Prints "draft cells ok|BAD <what>" and at the end "draft cells done <n> checks, <n> bad".

  broken    a round post with a bar out of its side, the post drafted out by 25 deg: OpenCASCADE's
            solid is valid, a sixth too big, with corners 32 mm loose (drafting.blown): never given
  post      the same post at 25 and 30 deg: the cone and the bar; past the bar's end: refused
  bores     two bores that touch in one line, drafted apart: the wall that grows between them
  step      a Draft step of FreeCAD's that a change before it breaks like that (the bar moved up) becomes Fission
            180's own after the recompute and is right
  walls     draft_walls on its own: a slab's end left at a lying bar, and a wall in line across a groove taken
            along, are seen (they were given as done)
  ledge     a wall that ends at a chamfer goes on down to it: no narrow step is left at its old end
  parted    a wall round the corner from the picked one, parted by a bore, is drafted on both its sides
  met       two walls drafted out until they meet (two bosses, a slot through a post): what they share counts once
  many      the search for walls that meet stays quick with many walls round one floor
  beside    walls next to a sloping floor, and ones that move back while the one next to them grows
  barred    a wall that runs along a bar as well grows there no further than the bar's round wall
  rim       the sides of a block go in through a chamfered hole, until its round corners come to a point
  met step  the same in a Draft step of FreeCAD's whose angle a formula raises: it becomes Fission 180's own
  no more   where OpenCASCADE's draft is good nothing else is built; what has no answer is refused still
"""

import math
import os

import FreeCAD as App
import Part

V = App.Vector
UP, DOWN = V(0, 0, 1), V(0, 0, -1)
FLOOR = (V(0, 0, 0), UP)  # the fixed plane
_count, _bad = [0], [0]


def _say(ok, what):
    _count[0] += 1
    if not ok:
        _bad[0] += 1
    print("[Fission 180] draft cells %s %s" % ("ok" if ok else "BAD", what), flush=True)
    return ok


def _apart(a, b):
    return a.cut(b).Volume + b.cut(a).Volume


def _round(shape, radius):
    """The names of the upright round faces of that radius."""
    return [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, 1)
        if f.Surface.TypeId == "Part::GeomCylinder"
        and abs(f.Surface.Radius - radius) < 1e-6
        and abs(f.Surface.Axis.z) > 0.9
    ]


def _flat(shape, pred):
    return [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, 1)
        if f.Surface.TypeId == "Part::GeomPlane" and pred(f)
    ]


def _cone(radius, height, angle, at=None):
    """A post that opens upward by `angle` (closes when it is negative)."""
    at = at or V(0, 0, 0)
    if not angle:
        return Part.makeCylinder(radius, height, at)
    return Part.makeCone(radius, radius + height * math.tan(math.radians(angle)), height, at)


def _post(up, angle=0.0):
    bar = Part.makeCylinder(3, 20, V(0, 0, up), V(1, 0, 0))
    return _cone(8, 20, angle).fuse(bar).removeSplitter().Solids[0]


def _drafted(shape, names, angle):
    """(what the Draft step builds, None) or (None, its refusal)."""
    from fission180 import drafting

    drafting.forget()
    spec = {"type": "fixed", "pull": DOWN, "sides": "one", "angle": float(angle), "angle2": float(angle)}
    spec.update({"plane": FLOOR, "curves": None, "sweeps": []})
    try:
        return drafting.draft_shape(shape, names, spec), None
    except drafting.DraftError as exc:
        return None, str(exc)


def _right(made, why, exact, what):
    if made is None:
        return _say(False, "%s: refused: %s" % (what, why))
    off = _apart(made, exact)
    near = max(1e-2, 1e-6 * exact.Volume)  # (Volume itself is a little off on a large cone)
    fine = off < 1e-3 and abs(made.Volume - exact.Volume) < near and made.getTolerance(1) < 0.1
    return _say(
        fine and made.isValid(),
        "%s: %.4f, exact %.4f, apart %.5f, corners %.2g loose"
        % (what, made.Volume, exact.Volume, off, made.getTolerance(1)),
    )


def broken_and_post():
    from fission180 import drafting

    shape = _post(15)
    names = _round(shape, 8)
    drafting.forget()
    try:
        made = drafting._occ_direct(shape, names, FLOOR, DOWN, 25.0)
        _right(made, "", _post(15, 25), "OpenCASCADE's own draft of the post at 25 deg")
    except drafting.DraftError as exc:
        _say(True, "OpenCASCADE's draft of the post at 25 deg is not taken: %s" % exc)
    for up, angle in ((15, 5), (15, 25), (15, 30), (10, 30), (15, -10)):
        made, why = _drafted(_post(up), _round(_post(up), 8), angle)
        _right(made, why, _post(up, angle), "the post with a bar at %d, %d deg" % (up, angle))
    for angle in (45, -21):  # past the bar's end; so slim that the bar's hidden end would show
        made, why = _drafted(shape, names, angle)
        _say(made is None, "the post at %d deg has no answer: refused: %s" % (angle, why or made.Volume))


def bores():
    def part(angle=0.0):
        block = Part.makeCylinder(5, 10).common(Part.makeBox(20, 10, 20, V(-10, 0, -5)))
        for x, radius, floor in ((0.0, 3.0, 5.0), (5.0, 2.0, 2.5)):
            low = radius - floor * math.tan(math.radians(angle))
            block = block.cut(_cone(low, 11 - floor, -angle, V(x, 0, floor)))
        return block.Solids[0]

    shape = part()
    names = _round(shape, 3) + _round(shape, 2)
    _say(len(names) == 2, "two bores that touch: %s" % names)
    for angle in (3, 5, 8, -3):
        made, why = _drafted(shape, names, angle)
        _right(made, why, part(angle), "both bores at %d deg" % angle)


def step():
    """The bar moved up in an earlier step, so that FreeCAD's Draft gives the broken solid."""
    from fission180 import drafting
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftCells")
    try:
        doc.UndoMode = 1
        b = Builder(doc)
        for one in (
            {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 8]}]},
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 20},
            {"op": "sketch", "id": "s2", "plane": "YZ", "geometry": [{"circle": [0, 10, 3]}]},
            {"op": "extrude", "id": "e2", "profile": "s2", "distance": 20},
        ):
            b.run(one)
        doc.recompute()
        base = b.body.Tip
        floor = [o for o in b.body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
        options = dict(drafting.default_options(), angle=25.0, flip=True)
        names = _round(base.Shape, 8)
        feature = drafting.make(b.body, base, (floor, ""), names, options)
        name = feature.Name
        doc.recompute()
        if not _say(feature.TypeId == drafting.NATIVE, "FreeCAD's Draft builds it: %s" % feature.TypeId):
            return
        _right(b.body.Shape, "", _post(10, 25), "the bar at 10")
        doc.openTransaction("Move the bar")
        s2 = b.objects["s2"]
        s2.AttachmentOffset = App.Placement(V(0, 5, 0), App.Rotation())
        doc.recompute()
        if drafting.mend(doc):
            doc.recompute()
        doc.commitTransaction()
        new = doc.getObject(name)  # (the old step is gone)
        _say(new is not None and drafting.is_own(new), "the bar at 15: Fission 180's own draft now")
        _right(b.body.Shape, "", _post(15, 25), "the bar at 15")
        _say(drafting.mend(doc) == [], "nothing more to mend")
    finally:
        App.closeDocument(doc.Name)


def walls():
    from fission180 import draft_walls, drafting

    def alone(shape, names, angle, bent):
        draft_walls.forget()
        try:
            return draft_walls.draft(shape, names, FLOOR, DOWN, float(angle), bent=bent)
        except drafting.DraftError:
            return None

    def bars(angle=0.0):
        post = Part.makeCylinder(8, 30)
        bar = Part.makeCylinder(8, 20, V(0, 0, 15), V(1, 0, 0))
        return post.fuse([bar, _cone(4, 30, angle, V(20, 8, 0))]).removeSplitter().Solids[0]

    def groove(angle=0.0):
        plate = Part.makeBox(40, 30, 8).cut(Part.makeCylinder(2, 10, V(0, 7.5, -1)))
        if angle:
            deep = 8 * math.tan(math.radians(-angle))
            wedge = Part.Face(Part.makePolygon([V(0, 7.5, 0), V(0, 7.5, 8), V(deep, 7.5, 8), V(0, 7.5, 0)]))
            plate = plate.cut(wedge.extrude(V(0, 30, 0)))
        return plate.Solids[0]

    shape = bars()
    for bent in (False, True):
        made = alone(shape, _round(shape, 4), -3, bent)
        _say(
            made is None or _apart(made, bars(-3)) < 1e-2,
            "a post at a lying bar, bent %s: %s" % (bent, "refused" if made is None else made.Volume),
        )
    made, why = _drafted(shape, _round(shape, 4), -3)
    _right(made, why, bars(-3), "the post at the lying bar as a step")
    shape = groove()
    behind = _flat(shape, lambda f: abs(f.normalAt(0, 0).x + 1) < 1e-6 and f.CenterOfMass.y > 7.5)
    for bent in (False, True):
        made = alone(shape, behind, -10, bent)
        _say(
            made is None or _apart(made, groove(-10)) < 1e-2,
            "one of two walls in line, bent %s: %s" % (bent, "refused" if made is None else made.Volume),
        )
    made, why = _drafted(shape, behind, -10)
    _right(made, why, groove(-10), "one of two walls in line as a step")


def ledge():
    from fission180 import draft_cells, draft_walls

    def block(angle=0.0):
        """A block whose wall at x 0 ends at a chamfer, 3 mm up; a pocket's floor is as high."""
        whole = Part.makeBox(40, 30, 10).cut(Part.makeBox(10, 10, 10, V(20, 10, 3)))
        side = Part.makePolygon([V(0, 0, 0), V(3, 0, 0), V(0, 0, 3), V(0, 0, 0)])
        whole = whole.cut(Part.Face(side).extrude(V(0, 30, 0)))
        if angle:
            deep = 10 * math.tan(math.radians(-angle))
            wedge = Part.makePolygon([V(0, 0, 0), V(0, 0, 10), V(deep, 0, 10), V(0, 0, 0)])
            whole = whole.cut(Part.Face(wedge).extrude(V(0, 30, 0)))
        return whole.Solids[0]

    shape = block()
    wall = _flat(shape, lambda f: abs(f.normalAt(0, 0).x + 1) < 1e-6 and f.BoundBox.XMax < 1)
    of = (shape, wall, FLOOR, DOWN, -2.0)
    draft_walls.forget()
    made = draft_walls.draft(*of)
    off = _apart(made, block(-2))
    found = draft_cells.ledge(shape, made, wall)
    _say((found is not None) == (off > 1e-3), "a ledge at the chamfer (%.4f off) is seen: %s" % (off, found))
    _say(draft_cells.ledge(shape, block(-2), wall) is None, "none on the right one")
    made = draft_cells.draft(*of)
    _right(made, "no answer", block(-2), "the wall goes on down to the chamfer")
    made, why = _drafted(shape, wall, -2)
    _right(made, why, block(-2), "the same as a step")
    plain = Part.makeBox(40, 30, 10).cut(Part.makeBox(10, 10, 10, V(20, 10, 3))).Solids[0]
    _say(draft_cells.vanished(shape, plain, wall), "the chamfer gone: a face vanished")
    _say(not draft_cells.vanished(shape, block(-2), wall), "no face vanished in the right one")


def parted():
    """A wall goes on round a corner into one that a bore parts above its floor."""

    def block(angle=0.0):
        """20 x 20 x 10, the corner at 0, 0 round (2), a slot and half a bore from 2.5 up; the walls at x 0, y 0
        and x 20 lean out."""
        t = math.tan(math.radians(angle))

        def beside(foot, out):  # the room outside the wall that leans out from the line at `foot`
            along, lean = V(-out.y, out.x, 0), out * (10 * t) + V(0, 0, 10)
            end = Part.makePolygon([foot, foot + out * 20, foot + out * 20 + V(0, 0, 10), foot + lean, foot])
            end.translate(along * -40)
            return Part.Face(end).extrude(along * 80)

        if angle:
            whole = Part.makeBox(40, 30, 10, V(-10, -10, 0))
            for foot, out in ((V(0, 0, 0), V(-1, 0, 0)), (V(0, 0, 0), V(0, -1, 0)), (V(20, 0, 0), V(1, 0, 0))):
                whole = whole.cut(beside(foot, out))
            whole = whole.cut(Part.makeBox(12, 12, 10, V(-10, -10, 0)).cut(_cone(2, 10, angle, V(2, 2, 0))))
        else:  # as a person makes it
            whole = Part.makeBox(20, 20, 10)
            corner = [e for e in whole.Edges if all(v.Point.x**2 + v.Point.y**2 < 1e-9 for v in e.Vertexes)]
            whole = whole.makeFillet(2, corner)
        whole = whole.cut(Part.makeCylinder(5, 10, V(10, 0, 2.5)))
        return whole.cut(Part.makeBox(60, 2, 10, V(-30, 9, 2.5))).removeSplitter().Solids[0]

    shape = block()
    walls = _flat(shape, lambda f: abs(abs(f.normalAt(0, 0).x) - 1) < 1e-6)
    _say(len(walls) == 2, "two walls picked, the third goes on from one: %s" % walls)
    for angle in (3, -3):
        made, why = _drafted(shape, walls, angle)
        _right(made, why, block(angle), "a wall parted by a bore, %d deg" % angle)


def _leaning(y0, y1, angle, x0=0.0, x1=20.0, low=0.0, high=10.0):
    """A block from y0 to y1 at z 0, both sides leaning out by `angle`."""
    t = math.tan(math.radians(angle))
    end = [(y0 - low * t, low), (y1 + low * t, low), (y1 + high * t, high), (y0 - high * t, high)]
    end = [V(x0, y, z) for y, z in end]
    return Part.Face(Part.makePolygon(end + end[:1])).extrude(V(x1 - x0, 0, 0))


def met():
    """Two walls drafted out until they meet: what they share is there once, not twice and not missing."""
    base = Part.makeBox(30, 30, 10, V(-5, -5, -10))

    def bosses(angle=0.0):
        return base.fuse([_leaning(0, 6, angle), _leaning(10, 16, angle)]).removeSplitter().Solids[0]

    shape = bosses()
    sides = _flat(shape, lambda f: abs(f.normalAt(0, 0).y) > 0.9 and f.BoundBox.ZMax > 1)
    _say(len(sides) == 4, "the long sides of two bosses: %s" % sides)
    for angle in (8, 15, 30):  # (they meet at the top at 11.3)
        made, why = _drafted(shape, sides, angle)
        _right(made, why, bosses(angle), "two bosses at %d deg" % angle)

    def post(angle=0.0):
        """A round post with a slot from 2.5 up, its walls 4 apart at the floor plane."""
        rod = Part.makeCylinder(5, 10, V(10, 0, 0))
        far = 60.0  # (the outer side of each half, clear of the rod)
        halves = [_leaning(2, far, angle, low=2.5), _leaning(-far, -2, angle, low=2.5)]
        whole = rod.common(Part.makeBox(30, 30, 2.5, V(-5, -15, 0)))
        for half in halves:
            whole = whole.fuse(rod.copy().common(half))
        return whole.removeSplitter().Solids[0]

    shape = post()
    sides = _flat(shape, lambda f: abs(f.normalAt(0, 0).y) > 0.9)
    _say(len(sides) == 2, "a slot through a round post: %s" % sides)
    for angle in (10, 15, 30):  # (they meet at the top at 11.3)
        made, why = _drafted(shape, sides, angle)
        _right(made, why, post(angle), "the slot at %d deg" % angle)


def many():
    """The search for walls that meet reads the corners of each face once: with 1000 walls round one floor it read the
    floor's for every wall, 7 s after each recompute."""
    from fission180 import draft_cells, shape_checks

    class Read:
        """A face that counts how often its corners are asked."""

        times = 0

        def __init__(self, face):
            self.face = face

        def __getattr__(self, name):
            Read.times += name == "Vertexes"
            return getattr(self.face, name)

        def distToShape(self, other):
            return self.face.distToShape(getattr(other, "face", other))

    posts = [_leaning(y, y + 6, 3) for y in range(0, 100, 10)]
    shape = Part.makeBox(30, 110, 10, V(-5, -5, -10)).fuse(posts).removeSplitter().Solids[0]
    real = shape_checks.face_boxes
    shape_checks.face_boxes = lambda s: [(Read(face), box) for face, box in real(s)]
    try:
        met = draft_cells.crossing(shape, DOWN, 3)
    finally:
        shape_checks.face_boxes = real
    faces = len(shape.Faces)
    _say(met is None and 0 < Read.times <= faces, "ten bosses: the corners of %d faces read %d times" % (faces, Read.times))


def beside():
    """What counts as gone over by another wall, and what does not: a sloping floor goes on where a wall moves back from
    it, a groove across a post where the post grows; a groove or a notch in a leaning cone moves back while the cone
    grows. (Taken for gone over, about 40 drafts of 1500 made-up ones were refused.) Asked of draft_cells itself."""
    from fission180 import draft_cells

    def drafted(shape, names, angle):
        return draft_cells.draft(shape, names, FLOOR, DOWN, angle)

    def on_slope(angle=0.0):
        outline = Part.makePolygon([V(-20, -20, 0), V(20, -20, 0), V(20, -20, 9), V(-20, -20, 1), V(-20, -20, 0)])
        return Part.Face(outline).extrude(V(0, 40, 0)).fuse(_cone(8, 30, angle)).removeSplitter().Solids[0]

    shape = on_slope()
    for angle in (-10, -4, 6):
        _right(drafted(shape, _round(shape, 8), angle), "None", on_slope(angle), "a post on a sloping floor at %d deg" % angle)

    def across(angle=0.0):
        return _cone(6, 20, angle).cut(Part.makeCylinder(4, 40, V(-20, 6, 10), V(1, 0, 0))).Solids[0]

    shape = across()
    for angle in (5, 10):
        _right(drafted(shape, _round(shape, 6), angle), "None", across(angle), "a post with a groove across it at %d deg" % angle)

    def grooved(cone, angle=0.0):
        step = math.tan(math.radians(angle))
        tool = Part.makeCone(5 + step, 5 - 21 * step, 22, V(-10, 0, -1)) if angle else Part.makeCylinder(5, 22, V(-10, 0, -1))
        return cone.cut(tool).Solids[0]

    shape = grooved(Part.makeCone(10, 7.5, 20))
    names = ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if f.Surface.TypeId != "Part::GeomPlane"]
    for angle in (-3, -5):
        _right(drafted(shape, names, angle), "None", grooved(_cone(10, 20, angle), angle), "a groove in a cone at %d deg" % angle)

    def notched(cone, angle=0.0):
        step = math.tan(math.radians(angle))
        outline = [V(5 * step, 0, 5), V(30, 0, 5), V(30, 0, 11), V(11 * step, 0, 11), V(5 * step, 0, 5)]
        return cone.cut(Part.Face(Part.makePolygon(outline)).extrude(V(0, 30, 0))).Solids[0]

    shape = notched(Part.makeCone(10, 4, 10))
    names = _flat(shape, lambda f: abs(f.normalAt(0, 0).x) > 0.9)
    names += ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if f.Surface.TypeId == "Part::GeomCone"]
    for angle in (-5, 5):
        _right(drafted(shape, names, angle), "None", notched(_cone(10, 10, angle), angle), "a notch in a cone at %d deg" % angle)


def barred():
    """The wall of a step in a post runs along a bar as well: there it only grows as far as the bar's round wall."""
    from fission180 import draft_cells

    def block(outline, x, depth):
        return Part.Face(Part.makePolygon(outline + outline[:1])).extrude(V(depth, 0, 0) if x is None else V(0, depth, 0))

    def made(step=0.0):
        """The post r 8 with a step from 15 up and a bar r 3 out to 20, its walls tilted by atan(`step`)."""
        post = Part.makeCone(8, 8 + 30 * step, 30) if step else Part.makeCylinder(8, 30)
        cut = [V(-90, 15 * step, 15), V(-90, 90, 15), V(-90, 90, 31), V(-90, 31 * step, 31)]
        past = [V(20, -9, 0), V(20 + 40 * step, -9, 40), V(90, -9, 40), V(90, -9, 0)]
        bar = Part.makeCylinder(3, 60, V(0, 0, 15), V(1, 0, 0)).cut(block(past, 0, 18))
        if step:  # (what the step's wall adds along the bar fills the bar's own round)
            return post.cut(block(cut, None, 180)).fuse(bar).removeSplitter().Solids[0]
        return post.fuse(bar).cut(block(cut, None, 180)).removeSplitter().Solids[0]

    shape = made()
    names = _round(shape, 8) + _flat(shape, lambda f: abs(f.normalAt(0, 0).z) < 0.1)
    _say(len(names) == 3, "a post with a step and a bar: %s" % names)
    for angle in (20, 45):  # (45: the post grows round the bar)
        exact = made(math.tan(math.radians(angle)))
        _right(draft_cells.draft(shape, names, FLOOR, DOWN, angle), "None", exact, "its three walls at %d deg" % angle)


def rim():
    """The sides of a block drafted in past the chamfered rim of a hole near them, until the block's round corners come
    to a point: the same as the part without draft, cut to a block that tapers. A boss on top stays as it is. Asked of
    Fission 180's own ways only: OpenCASCADE's draft never ends at 9 deg in FreeCAD 1.1.4 (our core cures that)."""
    from fission180 import drafting

    high, turn = 30.0, 6.0  # (the point: atan(6 / 30) = 11.31 deg)

    def block(angle=0.0):
        """40 x 40 with corners r 6, its sides leaning in by `angle` from the floor plane."""
        lean = math.tan(math.radians(angle))
        inner = [V(6, 6, 0), V(34, 6, 0), V(34, 34, 0), V(6, 34, 0)]
        out = Part.makePolygon(inner + inner[:1])
        out = Part.Face(out).extrude(V(0, 0, high))
        for at in inner:
            post = Part.makeCone(turn, turn - high * lean, high, at) if angle else Part.makeCylinder(turn, high, at)
            out = out.fuse(post)
        for k in range(4):  # (the strip between two corners)
            a, b = inner[k], inner[(k + 1) % 4]
            away = (b - a).cross(UP).normalize()
            top = V(0, 0, high)
            strip = Part.makePolygon([a, a + away * turn, a + away * (turn - high * lean) + top, a + top, a])
            out = out.fuse(Part.Face(strip).extrude(b - a))
        return out.removeSplitter().Solids[0]

    hole = Part.makeCylinder(3, 60, V(20, 8, -10)).fuse(Part.makeCone(3, 4.8, 1.8, V(20, 8, high - 0.8)))
    shape = block().fuse(Part.makeCylinder(5, 8, V(20, 24, high))).cut(hole).removeSplitter().Solids[0]
    names = [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, 1)
        if (f.BoundBox.ZLength > 29.9 and f.Surface.TypeId == "Part::GeomPlane")
        or (f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - turn) < 1e-6)
    ]
    _say(len(names) == 8, "the sides of a block: %s" % names)
    over = Part.makeBox(60, 60, 20, V(-10, -10, high))
    for angle in (7, 9, 11, 11.3):  # (past the chamfer from 7.97 on, into the hole itself from 9.7 on)
        exact = shape.common(block(angle)).fuse(shape.common(over)).removeSplitter().Solids[0]
        made = drafting._anew(shape, names, FLOOR, UP, float(angle))
        _right(made, "", exact, "the block's sides at %s deg, past a hole's rim" % angle)
    try:
        made, why = drafting._anew(shape, names, FLOOR, UP, 11.5), ""
    except drafting.DraftError as exc:
        made, why = None, str(exc)
    _say(made is None, "past the corners' point (11.31 deg) it is refused: %s" % (why or made.Volume))


def met_step():
    """The angle of FreeCAD's Draft step raised by a formula until the walls meet: no dialog looks."""
    from fission180 import drafting
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftMet")
    try:
        doc.UndoMode = 1
        b = Builder(doc)
        for one in (
            {"op": "sketch", "id": "s3", "plane": "XY", "geometry": [{"rect": [-5, -10, 25, 26]}]},
            {"op": "extrude", "id": "e3", "profile": "s3", "distance": -5},
            {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 20, 6]}]},
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 10},
            {"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"rect": [0, 10, 20, 16]}]},
            {"op": "extrude", "id": "e2", "profile": "s2", "distance": 10},
        ):
            b.run(one)
        doc.recompute()
        base = b.body.Tip
        _say(abs(base.Shape.Volume - 7800) < 1e-3, "one body with two bosses: %.3f" % base.Shape.Volume)
        floor = [o for o in b.body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
        sides = _flat(base.Shape, lambda f: abs(f.normalAt(0, 0).y) > 0.9 and f.BoundBox.ZMax > 1)
        options = dict(drafting.default_options(), angle=8.0, flip=True)
        feature = drafting.make(b.body, base, (floor, ""), sides, options)
        name = feature.Name
        doc.recompute()
        _say(feature.TypeId == drafting.NATIVE, "FreeCAD's Draft builds it: %s" % feature.TypeId)
        plain = base.Shape.Volume - 2 * 20 * 6 * 10  # (without the bosses)

        def due(angle):  # each boss 20 long; what both cover is counted once
            t = math.tan(math.radians(angle))
            shared = max(0.0, 10 * t - 2) ** 2 / t
            return plain + 20 * (2 * (6 * 10 + 100 * t) - shared)

        got = b.body.Shape.Volume
        _say(abs(got - due(8)) < 1e-2, "apart at 8 deg: %.4f, exact %.4f" % (got, due(8)))
        doc.openTransaction("The angle")
        feature.Angle = 20.0
        doc.recompute()
        if drafting.mend(doc):
            doc.recompute()
        doc.commitTransaction()
        got = b.body.Shape.Volume
        _say(abs(got - due(20)) < 1e-2, "met at 20 deg: %.4f, exact %.4f" % (got, due(20)))
        new = doc.getObject(name)
        _say(new is not None and drafting.is_own(new), "it is Fission 180's own draft now")
        _say(drafting.mend(doc) == [], "nothing more to mend")
    finally:
        App.closeDocument(doc.Name)


def no_more():
    from fission180 import draft_cells

    calls, real = [], draft_cells.draft.pieces

    def counted(*args):
        calls.append(1)
        return real(*args)

    draft_cells.draft.pieces = counted
    try:
        box = Part.makeBox(20, 20, 10)
        side = _flat(box, lambda f: abs(f.normalAt(0, 0).x) > 0.9)[:1]
        made, why = _drafted(box, side, 5)
        _say(made is not None and not calls, "a block's side: OpenCASCADE's alone: %s" % (why or made.Volume))
        every = _flat(box, lambda f: abs(f.normalAt(0, 0).z) < 0.1)
        made, why = _drafted(box, every, -50)
        _say(made is None and calls, "its four sides past where the top closes: refused: %s" % why)
        # a rim with nothing across it: drafted apart, there is no face to close the gap
        sharp = Part.makeCone(8, 5, 10).cut(Part.makeCylinder(5, 10, V(0, 0, 5)))
        names = [
            "Face%d" % i for i, f in enumerate(sharp.Faces, 1) if f.Surface.TypeId != "Part::GeomPlane"
        ]
        made, why = _drafted(sharp, names, 20)
        _say(made is None, "a sharp rim pulled apart: refused: %s" % why)
    finally:
        draft_cells.draft.pieces = real


def turns():
    """Pieces of one cone are only joined where they count the turn from one place: OpenCASCADE never comes back from
    others (asked for here is only whether it would be tried)."""
    from fission180 import draft_cells

    cone = Part.makeCone(8, 5, 10)
    half = Part.makeBox(20, 40, 20, V(0, -20, -5))
    halves = Part.makeCompound([cone.cut(half), cone.common(half)])
    _say(draft_cells._in_pieces(halves), "two halves of a cone: joined")
    _say(not draft_cells._in_pieces(cone), "a whole cone: nothing to join")
    other = cone.cut(half)
    other.rotate(V(), V(0, 0, 1), 180)  # (the same cone, its other half, counted from the other side)
    turned = Part.makeCompound([cone.cut(half), other])
    _say(not draft_cells._in_pieces(turned), "halves that count the turn from two places: left")
    boss = Part.Shape()  # (a made-up drafted boss that a drafted free-form wall runs into: UnifySameDomain hangs on it)
    boss.importBrep(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "least_cones.brep"))
    _say(len(boss.Faces) == 5 and not draft_cells._in_pieces(boss), "the five pieces it hangs on: left")


def main():
    for part in (broken_and_post, bores, step, walls, ledge, parted, met, many, beside, barred, rim, met_step, no_more, turns):
        try:
            part()
        except Exception as exc:
            import traceback

            _say(False, "%s raised %s %s" % (part.__name__, exc, traceback.format_exc()))
    print(
        "[Fission 180] draft cells done %d checks, %d bad" % (_count[0], _bad[0]), flush=True
    )
