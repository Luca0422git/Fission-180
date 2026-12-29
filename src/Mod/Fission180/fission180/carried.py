# SPDX-License-Identifier: LGPL-2.1-or-later
"""The faces of a step that keeps no names (Press Pull, Delete Face, Split Body, Scale, Move of a
body...), told by the faces of the step before it.

FreeCAD numbers the faces of such a step anew, so nothing above it knew where a face came from: a
fillet on an imported bracket was found again by its place and size only, and after a Press Pull put
before it, or an edit of one, it stood on whatever was nearest. Here a face of the step is the face
of the step before it on the same surface, at the same spot. One that was moved (the face that was
pushed) is the one between the same neighbours. A body that was only moved or scaled has its faces in
the same order. What cannot be told without doubt is "". lineage.py asks; no GUI code.
"""

from . import lineage, taken_over

_KEPT = {}  # (document, step) -> _Step
TOL = 1e-6
INSIDE, OUTSIDE = "/WALL", "/OUT"  # after an origin: that face again, on the far side of a Shell's wall
# An imported body (Insert's too), and the shapes with faces in a fixed order: "Box.f3".
SOURCES = ("Part::Feature",) + tuple(
    "PartDesign::%s%s" % (way, shape)
    for way in ("Additive", "Subtractive")
    for shape in ("Box", "Cylinder", "Cone", "Sphere", "Torus", "Ellipsoid", "Prism", "Wedge")
)


def forget(doc_name):
    for key in [key for key in _KEPT if key[0] == doc_name]:
        del _KEPT[key]


def origin(owner, name, steps, began, sketches):
    """The origin of the face of a nameless step that face `name` of `owner` goes back to: `began`
    is what it was called there, `steps` what was done to it since (lineage.history)."""
    if any(kind != "F" for _tag, _did, kind in steps):
        return ""  # (made from an edge: a round, a bevel)
    maker = None
    if steps and steps[-1][0]:
        maker = _by_number(owner.Document, steps[-1][0])
        if maker is not None and maker.TypeId in SOURCES:
            return _of_source(maker, began[4:]) if began[4:].isdigit() else ""
    elif steps:
        index = _of_a_helper(owner, steps, began)
        if index is not None:
            return index[0].origin(index[1], sketches)
    step, seen = owner, 0
    if owner.TypeId == "PartDesign::Body" and owner.Tip is not None:
        step = owner.Tip  # (the body has the shape of its last step, face by face)
    if maker is not None:
        step = _from_there(step, maker)
    while step is not None and seen < 10000:
        seen += 1
        here = _step(step)
        if here is not None:
            index = here.called(began)
            if index:
                return here.origin(index, sketches)
        step = getattr(step, "BaseFeature", None)
    return ""


def _from_there(step, maker):
    """`maker`, the step the oldest part of a face's name speaks of, when it lies behind `step`: the steps
    in between did not number that face (all their names were read for every face: 60 steps, 3 s)."""
    behind, seen = step, 0
    while behind is not None and seen < 10000:
        if behind is maker:
            return maker
        behind, seen = getattr(behind, "BaseFeature", None), seen + 1
    return step


def _of_a_helper(owner, steps, began):
    """(_Step, number of its face) when the oldest step a face's name speaks of worked with shapes that belong
    to no step; else None. The face a saw cut leaves is "Face1" of the cutting tool there: it was taken for
    Face1 of the imported body, and a sketch on it went to the part's other end, without a word."""
    first = next((i for i in reversed(range(len(steps))) if steps[i][0]), -1)
    if first >= 0:
        maker = _by_number(owner.Document, steps[first][0])
    else:  # (a face of that step itself)
        maker = owner.Tip if owner.TypeId == "PartDesign::Body" else owner
    here = _step(maker) if maker is not None and getattr(maker, "BaseFeature", None) else None
    index = here.under(tuple(steps[first + 1 :]), began) if here is not None else 0
    return (here, index) if index else None


def _of_source(maker, index):
    """The origin of a face of an imported solid. One taken over from another design (taken_over.py)
    has names for its faces; one without is not known: its number says nothing after an update."""
    return "" if taken_over.is_one(maker) else "%s.f%s" % (maker.Name, index)


def _by_number(doc, number):
    """The object with this number (its ID), or None. (FreeCAD finds it itself: looked for among the objects of a
    design of 2,500, each of the hundreds a recompute asks for took a millisecond.)"""
    try:
        return doc.getObject(number)
    except (OverflowError, TypeError):  # (no number an object can have)
        return None


def _step(step):
    """The _Step of a step, a new one when its shape or the one before it changed."""
    shape = getattr(step, "Shape", None)
    if shape is None or shape.isNull():
        return None
    key = (step.Document.Name, step.Name)
    kept = _KEPT.get(key)
    base = getattr(step, "BaseFeature", None)
    before = base.Shape if base is not None else None
    if kept is None or not kept.is_of(shape, before):
        kept = _KEPT[key] = _Step(step, shape, base, before)
    return kept


def _surface_key(face):
    """[numbers] that two faces on the same surface share, by the kind of surface, or None."""
    from . import refind

    surface = face.Surface
    kind = surface.TypeId
    if kind != refind.PLANE and refind._flat(face):
        plane = face.findPlane()
        kind, at, axis = refind.PLANE, plane.Position, plane.Axis
    elif kind == refind.PLANE:
        at, axis = surface.Position, surface.Axis
    if kind == refind.PLANE:
        axis = _one_way(axis)
        return kind, [axis.x, axis.y, axis.z, at.dot(axis)]
    if kind in ("Part::GeomCylinder", "Part::GeomCone", "Part::GeomToroid"):
        axis = _one_way(surface.Axis)
        centre = surface.Apex if kind == "Part::GeomCone" else surface.Center
        numbers = [axis.x, axis.y, axis.z]
        if kind == "Part::GeomCylinder":
            centre = centre - axis * centre.dot(axis)
            numbers.append(surface.Radius)
        elif kind == "Part::GeomCone":
            numbers.append(abs(surface.SemiAngle))
        else:
            numbers += [surface.MajorRadius, surface.MinorRadius]
        return kind, numbers + [centre.x, centre.y, centre.z]
    if kind == "Part::GeomSphere":
        c = surface.Center
        return kind, [surface.Radius, c.x, c.y, c.z]
    return kind, None


def _one_way(axis):
    for value in (axis.x, axis.y, axis.z):
        if abs(value) > 1e-9:
            return axis if value > 0 else axis * -1.0
    return axis


class _Step:
    def __init__(self, step, shape, base, before):
        self.step, self.shape, self.base, self.before = step, shape, base, before
        self._names = self._unders = None
        self._befores, self._walls = None, {}
        self._origins = {}

    def is_of(self, shape, before):
        if not self.shape.isSame(shape):
            return False
        return before is None if self.before is None else before is not None and self.before.isSame(before)

    def _tails(self):
        """What was read of the names already in this recompute, or for this one shape's faces."""
        return lineage.tails_of(self.step.Document) or lineage.Tails()

    def called(self, began):
        """The number of the face that later steps' names call `began`, or 0. Only of a step that
        numbers its faces anew."""
        if self._names is None:
            self._names = {}
            count = self.shape.countElement("Face")
            if self.shape.ElementMapSize == 0 or not self.shape.getElementMappedName("Face1"):
                self._names = {"Face%d" % i: i for i in range(1, count + 1)}
            else:
                twice, tails = set(), self._tails()
                for i in range(1, count + 1):
                    # (one step back tells it: faces with a long history were read to its end, one by one)
                    steps, text = lineage.history(self.shape, "Face%d" % i, tails, most=1)
                    if len(steps) > 1 or not lineage._ANEW.match(text):
                        continue
                    if text in self._names:
                        twice.add(text)
                    self._names[text] = i
                for text in twice:
                    del self._names[text]
        return self._names.get(began, 0)

    def under(self, steps, began):
        """The number of the one face with this history here, or 0."""
        if self._unders is None:
            self._unders, tails = {}, self._tails()
            for i in range(1, self.shape.countElement("Face") + 1):
                older, text = lineage.history(self.shape, "Face%d" % i, tails)
                key = (tuple(older), text)
                self._unders[key] = 0 if key in self._unders else i
        return self._unders.get((steps, began), 0)

    def origin(self, index, sketches):
        if self.base is None or self.before is None or self.before.isNull():
            if self.step.TypeId in SOURCES:
                return _of_source(self.step, index)
            return ""
        if index not in self._origins:
            if self._befores is None:
                self._befores = faces_before(self.step, self.shape, self.before)
                self._walls = walls_before(self.step, self.shape, self.before, self._befores)
            was, side = self._walls.get(index) or (self._befores.get(index, 0), "")
            made = lineage.origin(self.base, "Face%d" % was, sketches) if was else ""
            self._origins[index] = made and made + side
        return self._origins[index]


def faces_before(step, shape, before):
    """{number of a face of `shape`: the number of the face of `before` it is}: `step` made the one
    of the other. Only what is sure."""
    now, old = shape.Faces, before.Faces
    if only_placed(step) and _same_order(now, old):
        return {i: i for i in range(1, len(now) + 1)}
    size = max(1.0, before.BoundBox.DiagonalLength)
    found = _on_the_same(now, old, size)
    _between_the_same(shape, before, now, old, found)
    return found


def walls_before(step, shape, before, found):
    """{number of a face a Shell made: (the number of the face of `before` it is the other side of,
    INSIDE or OUTSIDE)}: the floor inside is the bottom's, whatever the corners beside it are."""
    from . import shelling

    if not shelling.is_shell(step):
        return {}
    depths = [d for d in shelling.thicknesses(shelling.read(step)[2]) if d > 0]
    old = before.Faces
    size = max(1.0, before.BoundBox.DiagonalLength)
    walls = {}
    for i, face in enumerate(shape.Faces, start=1):
        spot = None if i in found else _inside(face)
        if spot is None:
            continue
        way = face.normalAt(*face.Surface.parameter(spot))
        fits = []
        for k, other in enumerate(old, start=1):
            side = _behind(spot, way, other, depths, size)
            if side:
                fits.append((k, side))
        if len(fits) == 1:
            walls[i] = fits[0]
    return walls


def _behind(spot, way, face, depths, size):
    """INSIDE or OUTSIDE when `spot` lies straight behind or before `face`, as far as a wall is
    thick; None otherwise."""
    import Part

    if not any(_near_box(face.BoundBox, spot, d) for d in depths):
        return None
    away, pairs, _info = face.distToShape(Part.Vertex(spot))
    if not any(abs(away - d) <= TOL * size for d in depths):
        return None
    there = pairs[0][0]
    normal = face.normalAt(*face.Surface.parameter(there))
    out = (spot - there).dot(normal) / away
    if abs(out) < 1 - 1e-6 or abs(normal.dot(way)) < 1 - 1e-6:
        return None
    return OUTSIDE if out > 0 else INSIDE


def _near_box(box, spot, d):
    return (
        box.XMin - 1.01 * d <= spot.x <= box.XMax + 1.01 * d
        and box.YMin - 1.01 * d <= spot.y <= box.YMax + 1.01 * d
        and box.ZMin - 1.01 * d <= spot.z <= box.ZMax + 1.01 * d
    )


def only_placed(step):
    """A step that only moves, turns or scales the body."""
    from . import bodies, move, scale

    return bodies.kind(step) == move.FISSION180_TYPE or scale.is_scale(step)


def _same_order(now, old):
    """The faces one by one of the same kind, with as many edges."""
    return len(now) == len(old) and all(
        a.Surface.TypeId == b.Surface.TypeId and len(a.Edges) == len(b.Edges)
        for a, b in zip(now, old)
    )


def _on_the_same(now, old, size):
    """The faces that lie on the surface of just one face of the other, and over it."""
    grid, points = {}, _Points()
    for i, face in enumerate(old, start=1):
        kind, numbers = _surface_key(face)
        grid.setdefault(kind, []).append((i, numbers))
    found = {}
    for i, face in enumerate(now, start=1):
        kind, numbers = _surface_key(face)
        near = [
            k
            for k, other in grid.get(kind, ())
            if (numbers is None) == (other is None)
            and (numbers is None or all(abs(a - b) <= TOL * size for a, b in zip(numbers, other)))
        ]
        if numbers is not None and len(near) == 1:
            found[i] = near[0]
        elif near:
            over = [k for k in near if points.over((0, i), face, (1, k), old[k - 1], size)]
            if len(over) == 1:
                found[i] = over[0]
    return found


class _Points:
    """A point inside each face and the box around it, worked out once: the sides of a gear's teeth
    are all of one kind of surface, each was looked at for every other (minutes for one recompute)."""

    def __init__(self):
        self._boxes, self._spots = {}, {}

    def _box(self, key, face):
        if key not in self._boxes:
            self._boxes[key] = face.BoundBox
        return self._boxes[key]

    def _spot(self, key, face):
        if key not in self._spots:
            self._spots[key] = _inside(face)
        return self._spots[key]

    def over(self, key, face, other_key, other, size):
        """A point of `face` lies on `other`, or one of `other` on `face`."""
        reach = 1e-3 * size  # (a box is a little too big, never too small)
        box, other_box = self._box(key, face), self._box(other_key, other)
        if not _boxes_meet(box, other_box, reach):
            return False
        for one, mine, there, two in (
            (key, face, other_box, other), (other_key, other, box, face)
        ):  # fmt: skip
            spot = self._spot(one, mine)
            if spot is not None and _near_box(there, spot, reach):
                if two.isInside(spot, TOL * size, True):
                    return True
        return False


def _boxes_meet(a, b, reach):
    return (
        a.XMin <= b.XMax + reach and b.XMin <= a.XMax + reach
        and a.YMin <= b.YMax + reach and b.YMin <= a.YMax + reach
        and a.ZMin <= b.ZMax + reach and b.ZMin <= a.ZMax + reach
    )  # fmt: skip


def _inside(face):
    """A point inside a face: the middle of its range when that is well inside, else the middle of its
    largest triangle, back on the surface."""
    import Part

    u0, u1, v0, v1 = face.ParameterRange
    u, v, du, dv = (u0 + u1) / 2, (v0 + v1) / 2, (u1 - u0) / 20, (v1 - v0) / 20
    try:
        if all(face.isPartOfDomain(u + a * du, v + b * dv)
               for a, b in ((0, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))):  # fmt: skip
            return face.valueAt(u, v)
    except Exception:
        pass
    points, triangles = face.tessellate(max(0.05, face.BoundBox.DiagonalLength / 50.0))
    if not triangles:
        return None
    a, b, c = max(
        triangles,
        key=lambda t: (points[t[1]] - points[t[0]]).cross(points[t[2]] - points[t[0]]).Length,
    )
    middle = (points[a] + points[b] + points[c]) / 3.0
    try:
        return face.Surface.projectPoint(middle, "NearestPoint")
    except Exception:
        return Part.Vertex(middle).distToShape(face)[1][0][1]


def _beside(shape):
    """{number of a face: {numbers of the faces it shares an edge with}}"""
    by_edge, beside = {}, {}
    for i, face in enumerate(shape.Faces, start=1):
        beside[i] = set()
        for edge in face.Edges:
            by_edge.setdefault(edge.hashCode(), set()).add(i)
    for faces in by_edge.values():
        for i in faces:
            beside[i] |= faces - {i}
    return beside


def _between_the_same(shape, before, now, old, found):
    """What was moved: the face among the same neighbours, facing the same way."""
    left = [i for i in range(1, len(now) + 1) if i not in found]
    spare = [k for k in range(1, len(old) + 1) if k not in set(found.values())]
    if not left or not spare:
        return
    beside, were = _beside(shape), _beside(before)
    known = set(found.values())
    pairs = {}
    for i in left:
        mine = {found[n] for n in beside[i] if n in found}
        if len(mine) < 2:
            continue
        fits = [k for k in spare if were[k] & known == mine and _alike(now[i - 1], old[k - 1])]
        if len(fits) == 1:
            pairs.setdefault(fits[0], []).append(i)
    for k, mine in pairs.items():
        if len(mine) == 1:
            found[mine[0]] = k


def _alike(face, other):
    a, b = _surface_key(face), _surface_key(other)
    if a[0] != b[0] or a[1] is None or b[1] is None:
        return False
    return a[0] == "Part::GeomSphere" or all(abs(x - y) <= 1e-6 for x, y in zip(a[1][:3], b[1][:3]))
