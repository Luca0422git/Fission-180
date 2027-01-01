# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a recompute of a big design asks of its shapes, asked with less work and answered the same (speed round,
2026-12-29), in real FreeCAD without a window (unit/test_same_answers_quicker_freecad.py runs it). Work is counted, not
timed. The parts are made up here.

  read     shape_read.of(...) gives what the attribute gives, for faces, edges and corners.
  changed  shape_checks.changed_faces finds what holding every face against every other finds, also when a step takes the
           first faces away, and holds each face against a few only.
  origins  the names of a step that keeps none (Press Pull) are read one step back, not to their beginning, and the
           origins are those of before.
  merge    a merge that merged nothing is not looked at edge by edge, and says so; a real one is.
  info     which edges can be rounded is worked out once for a part, however often a value is typed.
  inside   which points a solid holds is told as Shape.isInside tells it, the solid read once for all of them; a boolean's
           check reads each solid once, passes a right result and refuses a wrong one.
  beside   ... and where that reader is slow, by the nearest face or edge: the same answers.
  domain   which places a face covers is told as Face.isPartOfDomain tells it, the face read once for all of them.
  within   an Offset Face inside a sketch that covers a part of one of its faces does not join what all of them give, and
           its material is that of before, also where the sketch reaches the end of a face or two of them.
  same     the face or edge clicked on a body is looked for in the body's last step at its own number first.
  drawn    the triangles of a picture are about as near the shape as asked, far fewer than Part's own, and none stay in the
           shape; the padded box of a drawn round face holds the round face, not only its triangles.

Prints "[Fission 180] same answers OK|BAD <what>" per check, and "... done <n>"."""

import itertools

import FreeCAD as App
import Part

from fission180 import blend, boolean_guard, carried, draft_live, drawn_look, inside_solid, lineage, merge_faces
from fission180 import near_faces, presspull, presspull_core, presspull_within, refind, shape_checks, shape_read, shelling

V = App.Vector
_checks = {"n": 0}


def _say(ok, what):
    _checks["n"] += 1
    print("[Fission 180] same answers %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _plate(holes=8, more=0):
    """A plate with holes x holes bores, and `more` bosses cut into it."""
    shape = Part.makeBox(10.0 * holes, 10.0 * holes, 6.0)
    bores = [Part.makeCylinder(2.0, 6.0, V(10 * i + 5, 10 * k + 5, 0)) for i in range(holes) for k in range(holes)]
    shape = shape.cut(bores)
    if more:
        shape = shape.cut([Part.makeBox(1.0, 1.0, 1.0, V(10 * i, 10, 5.5)) for i in range(1, 1 + more)])
    return shape


def _numbers(value):
    if hasattr(value, "TypeId"):
        return value.TypeId
    if isinstance(value, (list, tuple)):
        return [_numbers(one) for one in value]
    if hasattr(value, "hashCode"):
        return value.hashCode()
    return str(value)


def _read():
    part = _plate(2)
    for kind, items, names in (
        ("Shape", part.Faces + part.Edges, ("BoundBox", "Orientation", "Edges", "Vertexes")),
        ("Face", part.Faces, ("Surface", "Area", "ParameterRange", "CenterOfMass", "Length")),
        ("Edge", part.Edges, ("Curve", "FirstParameter", "LastParameter", "Length")),
        ("Vertex", part.Vertexes, ("Point",)),
    ):
        for name in names:
            read = shape_read.of(name, kind)
            _say(all(_numbers(read(one)) == _numbers(getattr(one, name)) for one in items), "read %s of a %s" % (name, kind))
    a, b = part.Faces[0], part.Faces[1]
    _say(shape_read.of("isPartner")(a, a) and not shape_read.of("isPartner")(a, b), "read a method")
    try:
        shape_read.of("NoSuchThing")
        _say(False, "read what no shape has")
    except AttributeError:
        _say(True, "read what no shape has")


def _held_against_all(before, after):
    old, new, taken = before.Faces, [], set()
    for face in after.Faces:
        hit = next((i for i, other in enumerate(old) if i not in taken and face.isPartner(other)), None)
        if hit is None:
            new.append(face)
        else:
            taken.add(hit)
    return [face for i, face in enumerate(old) if i not in taken], new


def _changed():
    plate = _plate(8)
    shell = Part.makeCompound(plate.Faces)
    for what, before, after in (
        ("a cut", plate, _cut_again(plate)),
        ("nothing", plate, plate),
        ("the first ten faces gone", shell, Part.makeCompound(plate.Faces[10:])),
        ("ten faces before the others", Part.makeCompound(plate.Faces[10:]), shell),
        ("the other way round", shell, Part.makeCompound(plate.Faces[::-1])),
        ("nothing in common", plate, _plate(3)),
    ):
        codes = lambda some: sorted(face.hashCode() for face in some)  # noqa: E731
        gone, new = shape_checks.changed_faces(before, after)
        was_gone, was_new = _held_against_all(before, after)
        _say(codes(gone) == codes(was_gone) and codes(new) == codes(was_new), "changed faces: %s" % what)
    asked, real = [0], shape_read.of("isPartner")

    def counted(a, b):
        asked[0] += 1
        return real(a, b)

    shape_read._FOUND[("Shape", "isPartner")] = counted
    try:
        after = _cut_again(plate)
        shape_checks.changed_faces(plate, after)
    finally:
        shape_read._FOUND[("Shape", "isPartner")] = real
    faces = len(plate.Faces) + len(after.Faces)
    _say(0 < asked[0] <= 6 * faces, "changed faces: %d questions for %d faces" % (asked[0], faces))


def _cut_again(plate):
    return plate.cut([Part.makeBox(1.0, 1.0, 1.0, V(10 * i, 10, 5.5)) for i in range(1, 7)])


def _pushed(steps=12):
    """A block with a row of pockets, one step each, and a face of it pushed at the end."""
    doc = App.newDocument("SameAnswers")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Outline")
    _square(sketch, 0, 0, 10.0 * steps, 20)
    pad = body.newObject("PartDesign::Pad", "Block")
    pad.Profile, pad.Length = sketch, 10
    doc.recompute()
    for i in range(steps):
        drawn = body.newObject("Sketcher::SketchObject", "Hole")
        drawn.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        _square(drawn, 10 * i + 3, 5, 4, 4)
        cut = body.newObject("PartDesign::Pocket", "Pocket")
        cut.Profile, cut.Length = drawn, 3
        doc.recompute()
    top = max(range(len(body.Shape.Faces)), key=lambda i: body.Shape.Faces[i].CenterOfMass.x)
    push = presspull.make(body, body.Tip, ["Face%d" % (top + 1)], 2.0)
    doc.recompute()
    return doc, push


def _square(sketch, x, y, wide, high):
    at = [V(x, y, 0), V(x + wide, y, 0), V(x + wide, y + high, 0), V(x, y + high, 0)]
    for a, b in zip(at, at[1:] + at[:1]):
        sketch.addGeometry(Part.LineSegment(a, b), False)


def _origins():
    doc, push = _pushed()
    try:
        _say(push.isValid() and bool(push.Shape.Solids), "origins: the part is built")
        reads, real = [0], lineage._read

        def counted(hasher, number, index):
            reads[0] += 1
            return real(hasher, number, index)

        sketches = lineage.sketches_of(doc)
        faces = range(1, len(push.Shape.Faces) + 1)
        base = push.BaseFeature
        lineage._read = counted
        try:
            for step in (push, base):
                here = carried._Step(step, step.Shape, None, None)
                reads[0], count = 0, step.Shape.countElement("Face")
                here.called("Face1")
                _say(reads[0] <= 4 * count, "origins: %d names read for the %d faces of %s" % (reads[0], count, step.Name))
        finally:
            lineage._read = real
        found = [lineage.origin(push, "Face%d" % i, sketches) for i in faces]
        _say(sum(1 for one in found if one) >= len(found) - 2, "origins: told of a pushed part's faces")
        _say(len({one for one in found if one}) == sum(1 for one in found if one), "origins: each its own")
        same = refind.Pool(push.Shape, push)
        _say([same.origin(i) for i in faces] == found, "origins: asked again the same")
        _say(carried._by_number(doc, push.ID) is push, "origins: an object by its number")
        _say(carried._by_number(doc, 10**6) is None and carried._by_number(doc, 1 << 80) is None, "origins: no such number")
    finally:
        App.closeDocument(doc.Name)


def _merge():
    looked, real = [0], merge_faces._kept

    def counted(*args):
        looked[0] += 1
        return real(*args)

    merge_faces._kept = counted
    try:
        plate = _plate(4)
        out = merge_faces.refined(plate)
        _say(looked[0] == 0 and merge_faces.untouched(out), "merge: nothing to merge, nothing looked at")
        _say(out.isValid() and len(out.Faces) == len(plate.Faces) and abs(out.Volume - plate.Volume) < 1e-6, "merge: the same solid")
        two = Part.makeBox(10, 10, 10).fuse(Part.makeBox(10, 10, 10, V(10, 0, 0)))
        out = merge_faces.refined(two)
        _say(looked[0] == 1 and not merge_faces.untouched(out), "merge: a real one is looked at")
        _say(len(out.Faces) == 6 and len(two.Faces) == 10, "merge: two boxes are one")
        _say(not merge_faces.untouched(None) and not merge_faces.untouched(two), "merge: another shape is not it")
    finally:
        merge_faces._kept = real


def _info():
    plate = _plate(3)
    first = blend.info_of(plate)
    _say(first.sharp("Edge1") == blend.ShapeInfo(plate).sharp("Edge1"), "info: the same answer")
    _say(blend.info_of(plate.copy()) is not first, "info: another part, another one")
    _say(blend.info_of(plate) is first, "info: once for a part")
    _say(blend.info_of(plate.reversed()) is not first, "info: not for the part inside out")


def _inside_often(solid):
    """Many points in parts of few faces, each a tenth of a second long by the check's own clock."""
    beats, real, slow = itertools.count(), inside_solid._clock, inside_solid.SLOW_S
    inside_solid.SLOW_S = 1e9  # (the nearest face: _inside_beside)
    inside_solid._clock = lambda: next(beats) * 0.1
    spots = [V(4 * i, 4 * i, 1) for i in range(6)]
    want = [solid.isInside(p, 1e-6, True) for p in spots]
    try:
        inside_solid._SPENT[0] = 0.0
        first, second = inside_solid.Inside(solid), inside_solid.Inside(solid)
        got = [first.holds(spots[0], 1e-6, True), second.holds(spots[1], 1e-6, True), first.holds(spots[2], 1e-6, True)]
        _say(first._asked is False and "found" not in inside_solid._OCC, "inside: nor for a few points in them")
        got += [first.holds(p, 1e-6, True) for p in spots[3:]]
        _say(bool(first._asked), "inside: the solid is read once isInside took as long as reading in the reader")
        _say(got == want, "inside: the same answers before and after")
        inside_solid._OCC["found"] = None  # (a FreeCAD without pythonocc)
        made, real_made = [], inside_solid.Inside._made
        inside_solid.Inside._made = lambda self: made.append(1) or real_made(self)
        try:
            third = inside_solid.Inside(solid)
            got = [third.holds(p, 1e-6, True) for p in spots]
        finally:
            inside_solid.Inside._made = real_made
        _say(got == want and len(made) == 1, "inside: without pythonocc isInside is asked, and it is not looked for again")
    finally:
        inside_solid._clock, inside_solid.SLOW_S = real, slow
        inside_solid._SPENT[0] = 0.0
        inside_solid._OCC.clear()


def _inside_beside():
    """Where the reader is slow the nearest face is asked first, or the two at the nearest edge: the same answers."""
    hole = Part.makeCylinder(3.0, 30.0, V(8, 8, -5)).fuse([Part.makeCone(6.0, 0.5, 6.0, V(8, 8, 4)), Part.makeCylinder(3.5, 60.0, V(-10, 9, 5), V(1, 0.1, 0))])
    part = Part.makeBox(30, 20, 10).fuse(Part.makeCylinder(6.0, 8.0, V(22, 10, 8))).cut(hole).removeSplitter()
    slow, inside_solid.SLOW_S = inside_solid.SLOW_S, -1.0
    try:
        for what, solid in (("crossing holes and a cone", part), ("a plate", _plate(3)), ("a torus", Part.makeTorus(9, 3))):
            solid = solid.Solids[0]
            box, held = solid.BoundBox, inside_solid.Inside(solid)
            points = [
                V(box.XMin + box.XLength * (i + 0.13) / 9.0, box.YMin + box.YLength * (k + 0.27) / 9.0, box.ZMin + box.ZLength * (j + 0.41) / 9.0)
                for i in range(9) for k in range(9) for j in range(9)
            ]  # fmt: skip
            for point in points[: inside_solid.TRIED]:
                held.holds(point, 1e-6, True)
            told = sum(held._beside(point) is not None for point in points)
            wrong = [p for p in points if held.holds(p, 1e-6, True) != solid.isInside(p, 1e-6, True)]
            wrong += [p for p in points if held.holds(p, 0.05, False) != solid.isInside(p, 0.05, False)]
            _say(told > 0.9 * len(points), "beside: %d of %d points of %s told by what is nearest" % (told, len(points), what))
            _say(not wrong, "beside: %s, %d wrong" % (what, len(wrong)))
    finally:
        inside_solid.SLOW_S = slow


def _inside():
    _inside_beside()
    inside_solid._OCC.clear()
    inside_solid._SPENT[0] = 0.0
    few = inside_solid.Inside(_plate(2).Solids[0])
    few.holds(V(1, 1, 1), 1e-6, True)
    _say(few._asked is False and "found" not in inside_solid._OCC, "inside: nothing read in for a part of few faces")
    _inside_often(_plate(2).Solids[0])
    inside_solid.FEW[0] = 0
    ball = Part.makeSphere(7.0, V(5, 5, 5))
    for what, solid in (("a plate", _plate(3)), ("a ball less a box", ball.cut(Part.makeBox(9, 9, 9))), ("a torus", Part.makeTorus(9, 3))):
        solid = solid.Solids[0]
        box, held = solid.BoundBox, inside_solid.Inside(solid)
        points = [
            V(box.XMin + box.XLength * i / 6.0, box.YMin + box.YLength * k / 6.0, box.ZMin + box.ZLength * j / 6.0)
            for i in range(7) for k in range(7) for j in range(7)
        ]  # fmt: skip
        points += [vertex.Point for vertex in solid.Vertexes[:6]]
        wrong = [
            (point, tol, on)
            for point in points
            for tol, on in ((1e-6, True), (2e-4, False), (2e-4, True))
            if held.holds(point, tol, on) != solid.isInside(point, tol, on)
        ]
        _say(bool(held._asked) and not wrong, "inside: %d points of %s, %d wrong" % (3 * len(points), what, len(wrong)))
    made, real = [], inside_solid.Inside._made
    inside_solid.Inside._made = lambda self: made.append(self.solid) or real(self)
    try:
        plate = _plate(4)
        tools = [Part.makeBox(5, 5, 20, V(10 * i, 0, -5)) for i in range(4)]
        facts = boolean_guard._Facts(plate, tools)
        _say(boolean_guard.judge(plate.cut(tools), facts, "cut") == ([], []), "inside: a right cut passes")
        # (at most two readings of a solid of the base and the result: as a body, and for its own probes)
        _say(0 < len(made) <= 2 * (2 + len(tools)), "inside: %d solids read" % len(made))
        _say(any(boolean_guard.judge(plate, facts, "cut")), "inside: a cut that cut nothing does not")
    finally:
        inside_solid.Inside._made = real


def _domain():
    ball = Part.makeSphere(20.0).cut([Part.makeCylinder(1.0, 60.0, V(5 * i - 10, 5 * k - 10, -30), V(0, 0, 1))
                                      for i in range(5) for k in range(5)])  # fmt: skip
    for what, faces in (("a plate", _plate(4).Faces), ("a ball with holes", ball.Faces)):
        face = max(faces, key=lambda f: len(f.Edges))
        u0, u1, v0, v1 = face.ParameterRange
        places = [(u0 + (u1 - u0) * i / 40.0, v0 + (v1 - v0) * k / 40.0) for i in range(-1, 42) for k in range(-1, 42)]
        domain = inside_solid.Domain(face)
        wrong = [p for p in places if domain.holds(*p) != face.isPartOfDomain(*p)]
        _say(bool(domain._reader) and not wrong, "domain: %d places on %s, %d wrong" % (len(places), what, len(wrong)))
    few = inside_solid.Domain(Part.makeBox(1, 1, 1).Faces[0])
    _say(all(few.holds(0.5, -0.5) for _ in range(9)) and few._reader is False, "domain: a plain face is just asked")
    asked, real = [], inside_solid.Domain.holds
    inside_solid.Domain.holds = lambda self, u, v: asked.append(self) or real(self, u, v)
    try:
        spots = list(shelling._each_spot(max(_plate(4).Faces, key=lambda f: len(f.Edges)), shelling.ROOM_SPOTS))
    finally:
        inside_solid.Domain.holds = real
    _say(len(spots) > 20 and len(set(map(id, asked))) == 1 and bool(asked[0]._reader),
         "domain: a Shell reads a face with holes once for its %d places" % len(asked))  # fmt: skip


def _within():
    """A block with a slanted face beside its top: both are pushed in."""
    outline = [V(0, 0, 0), V(40, 0, 0), V(40, 0, 6), V(20, 0, 10), V(0, 0, 10)]
    block = Part.Face(Part.makePolygon(outline + outline[:1])).extrude(V(0, 30, 0))
    faces = sorted((f for f in block.Faces if presspull_core.face_normal(f).z > 0.5), key=lambda f: f.CenterOfMass.x)
    _say(len(faces) == 2, "within: a top and a slope")
    joined, real = [], presspull_within._at_a_wall
    presspull_within._at_a_wall = lambda slab, *rest: joined.append(slab.Volume) or real(slab, *rest)
    try:
        for what, x, wide, asked in (
            ("inside the top", 5, 8, 0), ("inside the slope", 25, 8, 1), ("across the corner", 15, 10, None),
            ("up to the corner", 10, 10, None), ("over the end of the top", -5, 12, None),
        ):  # fmt: skip
            area = Part.Face(Part.makePolygon([V(x, 8, 0), V(x + wide, 8, 0), V(x + wide, 18, 0), V(x, 18, 0), V(x, 8, 0)]))
            prism = presspull_within.reach(block, [area], V(0, 0, 1), 0)
            for distance in (-1.5, 1.5):
                del joined[:]
                piece = presspull_within.material(block, faces, distance, prism)
                moved = presspull_core.press_pull(block, faces, distance, False)
                whole = (moved.cut(block) if distance > 0 else block.cut(moved)).common(prism)
                _say(abs(piece.Volume - whole.Volume) < 1e-6 or _joined_volume(faces, distance, prism, piece),
                     "within: %s, %g mm: %.4f, all faces moved %.4f" % (what, distance, piece.Volume, whole.Volume))  # fmt: skip
                if asked is not None:
                    alone = presspull_core.slab(faces[asked], distance).Volume
                    _say(len(joined) == 1 and abs(joined[0] - alone) < 1e-6, "within: %s, one face's alone" % what)
    finally:
        presspull_within._at_a_wall = real


def _joined_volume(faces, distance, prism, piece):
    """What the way of before gave: the slabs of all faces joined, then cut to the prism."""
    slabs = [presspull_core.slab(face, distance) for face in faces]
    return abs(slabs[0].multiFuse(slabs[1:]).common(prism).Volume - piece.Volume) < 1e-6


class _Asked:
    """A list that counts what is taken out of it."""

    def __init__(self, items):
        self.items, self.taken = items, 0

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        self.taken += 1
        return self.items[i]


def _same():
    plate = _plate(3)

    class Clicked:
        Shape = plate.copy()

    class Info:
        faces, edges = _Asked(plate.Faces), _Asked(plate.Edges)

    last = "Face%d" % len(plate.Faces)
    _say(blend.same_element(Clicked, last, Info) == last and Info.faces.taken == 1, "same: a face, its number first")
    last = "Edge%d" % len(plate.Edges)
    _say(blend.same_element(Clicked, last, Info) == last and Info.edges.taken == 1, "same: an edge, its number first")
    Info.faces, Info.edges = _Asked(plate.Faces[::-1]), _Asked(plate.Edges[::-1])
    for kind, there in (("Face", Info.faces), ("Edge", Info.edges)):
        many = len(there)
        found = [blend.same_element(Clicked, "%s%d" % (kind, i), Info) for i in range(1, many + 1)]
        _say(found == ["%s%d" % (kind, many + 1 - i) for i in range(1, many + 1)], "same: %ss numbered otherwise" % kind)
    Clicked.Shape = Part.makeBox(1, 2, 3)
    _say(blend.same_element(Clicked, "Face1", Info) is None, "same: a face that is not there")


def _drawn():
    for what, shape in (("a plate", _plate(3)), ("a ball", Part.makeSphere(20.0))):
        shape = shape.copy()
        off = 0.002 * shape.BoundBox.DiagonalLength
        points, triangles = drawn_look.triangles(shape, off)
        own = shape.copy(False).tessellate(off)[1]
        _say(len(triangles) < 0.5 * len(own), "drawn: %s, %d triangles, not %d" % (what, len(triangles), len(own)))
        middles = [(points[a] + points[b] + points[c]) / 3 for a, b, c in triangles[:: 1 + len(triangles) // 50]]
        far = max(Part.Vertex(p).distToShape(Part.Compound(shape.Faces))[0] for p in middles)
        _say(far < 2 * off, "drawn: %s, %.3f off it (asked: %.3f)" % (what, far, off))
        there = []
        for face in shape.Faces:
            try:
                there += face.getUVNodes()
            except Exception:
                pass  # (a face without triangles has none to give)
        _say(not there, "drawn: %s keeps no triangles" % what)
    post = Part.makeCylinder(20.0, 10.0)
    side = next("Face%d" % i for i, f in enumerate(post.Faces, 1) if f.Surface.TypeId == "Part::GeomCylinder")
    picture = draft_live.Picture(post, [side], {"pull": V(0, 0, 1), "plane": (V(0, 0, 0), V(0, 0, 1))})
    own = post.copy(False).getElement(side).tessellate(picture.deflection)[0]
    _say(8 < len(picture.points) < 0.5 * len(own), "drawn: a Draft works out %d points, not %d" % (len(picture.points), len(own)))
    ball = Part.makeSphere(20.0)
    ball.tessellate(5.0)
    low = near_faces.padded(ball.Faces[0])
    _say(max(low[:3]) <= -20.0 and min(low[3:]) >= 20.0, "drawn: the box of a drawn ball holds the ball")


def main():
    for check in (_read, _changed, _origins, _merge, _info, _inside, _domain, _within, _same, _drawn):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _say(False, "%s raised %s" % (check.__name__, exc))
    print("[Fission 180] same answers done %d" % _checks["n"], flush=True)
