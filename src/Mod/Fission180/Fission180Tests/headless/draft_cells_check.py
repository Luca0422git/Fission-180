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
  no more   where OpenCASCADE's draft is good nothing else is built; what has no answer is refused still
"""

import math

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
    fine = off < 1e-3 and abs(made.Volume - exact.Volume) < 1e-2 and made.getTolerance(1) < 0.1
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


def main():
    for part in (broken_and_post, bores, step, walls, ledge, parted, no_more):
        try:
            part()
        except Exception as exc:
            import traceback

            _say(False, "%s raised %s %s" % (part.__name__, exc, traceback.format_exc()))
    print(
        "[Fission 180] draft cells done %d checks, %d bad" % (_count[0], _bad[0]), flush=True
    )
