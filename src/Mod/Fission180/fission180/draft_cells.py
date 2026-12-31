# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft of flat and round faces where the faces next to them need other edges than before, without GUI
code (drafting._occ_draft tries it last).

OpenCASCADE's draft moves the edges there are: it adds none and takes none away. Two bores that touch
in a line and are drafted apart need a new wall between them; a round boss drafted out over a bar that
stands off it has one simple answer that it refuses (or worse, gives wrong: drafting.blown). Here
nothing is moved. The room around the drafted faces is cut up by the surfaces themselves, each carried
on past its edges: those of the drafted faces as they were (old) and tilted (new), and those of the
other faces there.

A surface bounds the part only on some of its pieces: a floor inside its bore, a wall between its
floor and its rim. On which ones is read off the part as it was: a piece is told by the sides of the
neighbouring faces' surfaces it lies on. The same sides, now of the tilted surfaces, tell where the
drafted part is bounded. Rooms that nothing bounds from each other are one room; it is part or air as
that of it was which no drafted face has passed, and across a bound it is the other way round.

Where any of that is not clear (a boss's end that the wall has gone past, sides that were never seen
before) or a face would vanish, there is no answer from here: None, and the first refusal stands.

Only planes, and round faces about the pull direction, are drafted (as OpenCASCADE does), next to
planes, cylinders, cones, spheres and rings. Judged by exact parts built from cones and blocks, and by
OpenCASCADE's own drafts of made-up parts wherever it builds them.
"""

import math

from .piecewise import in_pieces

MOST = 16  # surfaces around the drafted faces (a drafted one counts twice, before and after): with more
# the room is not cut up. It takes seconds then, and of 150 made-up parts none with more had an answer
TINY = 1e-9  # mm3
SAME = 1e-7
PARALLEL = 1.0 - 1e-6


def _unit(vector):
    v = vector.__class__(vector)
    if v.Length > 1e-12:
        v.normalize()
    return v


class _Out(Exception):
    """This part is not for here."""


# -- the surfaces ---------------------------------------------------------------------------------
def _key(surface):
    """What tells a surface from every other one."""
    kind = surface.TypeId.replace("Part::Geom", "")

    def line(axis):
        first = next((c for c in (axis.x, axis.y, axis.z) if abs(c) > 1e-6), 1.0)
        return axis if first > 0 else axis * -1.0

    def told(*parts):
        numbers = []
        for part in parts:
            numbers += [part.x, part.y, part.z] if hasattr(part, "x") else [part]
        return (kind,) + tuple(round(n, 5) + 0.0 for n in numbers)

    if kind == "Plane":
        axis = line(_unit(surface.Axis))
        return told(axis, surface.Position.dot(axis))
    if kind == "Cylinder":
        axis = line(_unit(surface.Axis))
        return told(axis, surface.Center - axis * surface.Center.dot(axis), surface.Radius)
    if kind == "Cone":
        opens = _unit(surface.Axis) * math.copysign(1.0, surface.SemiAngle)
        return told(opens, surface.Apex, abs(surface.SemiAngle))
    if kind == "Sphere":
        return told(surface.Center, surface.Radius)
    if kind == "Toroid":
        return told(line(_unit(surface.Axis)), surface.Center, surface.MajorRadius, surface.MinorRadius)
    raise _Out(kind)


def _whole(surface, room):
    """`surface` as a face that goes right through the box `room`, its seam where it was."""
    kind = surface.TypeId.replace("Part::Geom", "")
    size, center = room.DiagonalLength, room.Center
    if kind == "Plane":
        u, v = surface.parameter(center)
        return surface.toShape(u - size, u + size, v - size, v + size)
    if kind in ("Sphere", "Toroid"):
        return surface.toShape()
    axis = _unit(surface.Axis)
    if kind == "Cylinder":
        middle = (center - surface.Center).dot(axis)
        return surface.toShape(0.0, 2.0 * math.pi, middle - size, middle + size)
    # the half of a cone that opens: v runs along its side, 0 at Center
    lean = surface.SemiAngle
    tip = -surface.Radius / math.sin(lean)
    middle = (center - surface.Center).dot(axis) / math.cos(lean)
    low, high = middle - size / math.cos(lean), middle + size / math.cos(lean)
    low, high = (max(low, tip), high) if lean > 0 else (low, min(high, tip))
    if high - low <= SAME:
        raise _Out("the other half of a cone")
    return surface.toShape(0.0, 2.0 * math.pi, low, high)


def _band(foot, axis, r0, r1, height, seam):
    """The side of a cone or cylinder, its seam in the direction `seam` from the axis."""
    import Part

    if abs(r0 - r1) < SAME:
        solid = Part.makeCylinder(r0, height, foot, axis)
    else:
        solid = Part.makeCone(r0, r1, height, foot, axis)
    band = max(solid.Faces, key=lambda f: 0 if f.Surface.TypeId == "Part::GeomPlane" else f.Area)
    u0, _u1, v0, v1 = band.ParameterRange
    now = band.valueAt(u0, 0.5 * (v0 + v1)) - foot
    now = now - axis * now.dot(axis)
    turn = math.degrees(math.atan2(now.cross(seam).dot(axis), now.dot(seam)))
    band.rotate(foot, axis, turn)
    return band


def _beyond(surface, point):
    """On which side of `surface` (as _whole carries it on) `point` lies."""
    kind = surface.TypeId.replace("Part::Geom", "")
    if kind == "Plane":
        return (point - surface.Position).dot(surface.Axis) > 0
    if kind == "Sphere":
        return (point - surface.Center).Length > surface.Radius
    axis = _unit(surface.Axis)
    foot = surface.Apex if kind == "Cone" else surface.Center
    height = (point - foot).dot(axis)
    radius = (point - foot - axis * height).Length
    if kind == "Cylinder":
        return radius > surface.Radius
    if kind == "Toroid":
        return math.hypot(radius - surface.MajorRadius, height) > surface.MinorRadius
    height *= math.copysign(1.0, surface.SemiAngle)
    return radius > max(0.0, height) * math.tan(abs(surface.SemiAngle))


class _Flat:
    """A flat face to draft: its plane turned about the line where it meets the fixed plane."""

    outward = True  # (what sides() calls out is out of the material)

    def __init__(self, face, origin, pull, tan_a):
        import Part

        surface = face.Surface
        out = _unit(face.normalAt(*surface.parameter(face.CenterOfMass)))
        lean = out.dot(pull)
        across = out - pull * lean
        if across.Length < 1e-6:
            raise _Out("across the pull")
        across = _unit(across)
        self.old = surface
        self.was, self.way = (surface.Position, out), across
        # a point of the hinge line: from the plane along the pull's plane to the fixed plane
        start = surface.Position
        start = start - pull * (start - origin).dot(pull)
        off = (surface.Position - start).dot(out)
        point = start + across * (off / across.dot(out))
        normal = _unit(across + pull * tan_a)
        self.new = Part.Plane(point, normal)
        self.now = (point, normal)

    def sides(self, point):
        """(out of the face as it was, out of the drafted one) for `point`."""
        return tuple((point - at).dot(out) > 0 for at, out in (self.was, self.now))

    def back(self, point):
        """Where `point` of the drafted face was."""
        at, out = self.was
        return point - self.way * ((point - at).dot(out) / self.way.dot(out))

    def faces(self, room):
        return _whole(self.old, room), _whole(self.new, room)


class _Round:
    """A cylinder or cone about the pull direction to draft: its radius at the fixed plane stays."""

    def __init__(self, face, origin, pull, tan_a, heights):
        surface = face.Surface
        axis = _unit(surface.Axis)
        if abs(axis.dot(pull)) < PARALLEL:
            raise _Out("not about the pull")
        self.pull, self.old = pull, surface
        self.center = surface.Center - pull * (surface.Center - origin).dot(pull)
        u0, u1, v0, v1 = face.ParameterRange
        point = face.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
        at = (point - self.center).dot(pull)
        radial = point - self.center - pull * at
        normal = face.normalAt(*surface.parameter(point))
        self.slope0 = 0.0
        if surface.TypeId == "Part::GeomCone":
            self.slope0 = math.tan(surface.SemiAngle) * math.copysign(1.0, axis.dot(pull))
        self.r0 = radial.Length - at * self.slope0
        self.outward = normal.dot(radial) > 0  # (False: a hole's wall, the material is out of it)
        self.slope = -tan_a if self.outward else tan_a
        start = surface.value(0.0, 0.0) - surface.Center
        self.seam = _unit(start - axis * start.dot(axis))
        if self.r0 <= SAME or min(self.r0 + h * self.slope for h in heights) <= 1e-6 * max(1.0, self.r0):
            raise _Out("narrows to a point")

    def sides(self, point):
        height = (point - self.center).dot(self.pull)
        radius = (point - self.center - self.pull * height).Length
        return tuple(radius > self.r0 + height * slope for slope in (self.slope0, self.slope))

    def back(self, point):
        height = (point - self.center).dot(self.pull)
        middle = self.center + self.pull * height
        return middle + _unit(point - middle) * (self.r0 + height * self.slope0)

    def faces(self, room):
        size = room.DiagonalLength
        middle = (room.Center - self.center).dot(self.pull)
        low, high = middle - size, middle + size
        if abs(self.slope) > 1e-12:  # (not past the point of the cone)
            tip = -self.r0 / self.slope
            low, high = (max(low, tip), high) if self.slope > 0 else (low, min(high, tip))
        radii = [r if r > 1e-9 else 0.0 for r in (self.r0 + h * self.slope for h in (low, high))]
        foot = self.center + self.pull * low
        return _whole(self.old, room), _band(foot, self.pull, *radii, high - low, self.seam)


# -- the draft ------------------------------------------------------------------------------------
@in_pieces
def draft(shape, names, hinge, pull, angle):
    """`shape` with the faces `names` (flat, or round about `pull`) tilted by `angle` degrees about the
    fixed plane (point, normal), or None when it is not for here."""
    try:
        return (yield from _draft(shape, list(names), hinge, _unit(pull), float(angle)))
    except _Out:
        return None
    except Exception as exc:  # (OpenCASCADE's own, on odd surfaces: the other ways are still tried)
        from . import log

        log("draft_cells: %s: %s" % (type(exc).__name__, exc))
        return None


def _draft(shape, names, hinge, pull, angle):
    import FreeCAD as App
    import Part

    from . import merge_faces
    from .draft_walls import piece_point
    from .drafting import _inner_point

    if len(shape.Solids) != 1:
        raise _Out("not one solid")
    origin, normal = hinge
    if abs(_unit(normal).dot(pull)) < PARALLEL:
        raise _Out("a fixed plane that is not square to the pull")
    tan_a = math.tan(math.radians(angle))
    faces = shape.Faces
    chosen = {int(name[4:]) - 1 for name in names}
    walls, furthest = {}, 0.0
    room = App.BoundBox()
    for i in chosen:
        face = faces[i]
        box = face.copy(False).BoundBox
        heights = _heights(box, pull, origin)
        kind = face.Surface.TypeId
        if kind == "Part::GeomPlane":
            wall = _Flat(face, origin, pull, tan_a)
        elif kind in ("Part::GeomCylinder", "Part::GeomCone"):
            wall = _Round(face, origin, pull, tan_a, _heights_of(face, pull, origin))
        else:
            raise _Out(kind)
        walls[_key(face.Surface)] = wall
        room.add(box)
        furthest = max(furthest, max(abs(h) for h in heights) * max(abs(tan_a), 0.1))
    room.enlarge(2.0 * furthest + 1.0)
    yield
    others, those = {}, {}
    for i, face in enumerate(faces):
        key = _key(face.Surface) if i in chosen else None
        if key is None:
            if not room.intersect(face.copy(False).BoundBox):  # (without its triangles)
                continue
            key = _key(face.Surface)
            if key in walls:  # (across a groove from a drafted face, in line with it)
                key += ("stays",)
            others.setdefault(key, face.Surface)
        those.setdefault(key, []).append(face)
    if len(others) + 2 * len(walls) > MOST:
        raise _Out("too many faces")
    keys, wall_at = list(walls) + list(others), list(walls.values())
    beside = _beside([those[key] for key in keys])
    yield
    old, new = [], []
    for wall in walls.values():
        was, now = wall.faces(room)
        old.append(was)
        new.append(now)
    surfaces = list(others.values())
    rest = [_whole(surface, room) for surface in surfaces]
    yield
    corner = App.Vector(room.XMin, room.YMin, room.ZMin)
    block = Part.makeBox(room.XLength, room.YLength, room.ZLength, corner)
    cut_up, images = block.generalFuse(old + new + rest)
    yield

    def sides(point):
        """The sides of all the surfaces `point` lies on, before and after the draft."""
        passed = [wall.sides(point) for wall in walls.values()]
        there = [_beyond(surface, point) for surface in others.values()]
        return [was for was, _now in passed] + there, [now for _was, now in passed] + there

    # the pieces of the surfaces, and which ones bounded the part
    pieces = _Kept()  # piece: (its surface's place in keys, True for an old one, a point of it, its sides)
    bounded = [[] for _key_ in keys]
    for k, image in enumerate(images[1:]):
        before = k < len(old)
        place = k if before else k - len(old)
        for piece in [f for part in image for f in part.Faces]:
            point = _inner_point(piece)
            was, now = ([told[i] for i in beside[place]] for told in sides(point))
            pieces.add(piece, (place, before, point, was, now))
            if before or place >= len(old):
                bound = any(face.isInside(point, 1e-6, True) for face in those[keys[place]])
                bounded[place].append((was, bound, piece))
        yield

    def passed(point, place):
        """True when other drafted faces than that of `place` have gone over `point`, a place where the part was bounded
        or a drafted face now is: it is in the middle of what they added, or of what they took away. (Not to be asked
        where a face only goes on past its old end: a sloping floor bounds what a wall that moved back leaves free.)"""
        ways = set()  # (True: a face that moved outward, False: one that moved back into the part)
        for i, wall in enumerate(wall_at):
            before, after = wall.sides(point)
            if i == place or before == after:
                continue
            start = wall.back(point)
            # (a face next to it that lies between ends its way: a bar's round wall, beside the step the bar goes into)
            ends = (surfaces[j - len(wall_at)] for j in beside[i] if j >= len(wall_at) and j != place)
            if any(_beyond(s, start) != _beyond(s, point) for s in ends):
                continue
            if any(_within(f, start) for f in those[keys[i]]):
                ways.add(before == wall.outward)
        # (one that moves back bounds what another one adds beside it: a groove in a cone, both tilted)
        if place < len(old):
            return ways == {wall_at[place].sides(point)[0] == wall_at[place].outward}
        return len(ways) == 1

    def bounds(face):
        """Whether `face`, a piece between two rooms, bounds the drafted part (None: not clear)."""
        said = False
        for place, before, point, was, now in pieces.all(face):
            if before:
                continue
            one = place < len(old) or next(b for _was, b, piece in bounded[place] if piece.isSame(face))
            if one and passed(point, place):
                continue
            if place < len(old) or was != now:
                if place < len(old):
                    point = wall_at[place].back(point)
                one = _like(bounded[place], now, point)
            said = True if one or said is True else one if said is False else None
        return said

    cells = [c for c in cut_up.Solids if c.Volume > TINY]
    between = _Kept()
    for i, cell in enumerate(cells):
        for face in cell.Faces:
            between.add(face, i)
    border, walled = set(), []
    group = list(range(len(cells)))

    def head(i):
        while group[i] != i:
            i = group[i]
        return i

    for face, there in between.items():
        if len(there) == 1:
            border.add(there[0])
            continue
        bound = bounds(face)
        if bound is False:
            group[head(there[0])] = head(there[1])
        else:
            walled.append((bound, there))
    yield
    was, answer = [], {}
    for i, cell in enumerate(cells):
        point = piece_point(cell)
        was.append(shape.isInside(point, SAME, False))
        before, after = sides(point)
        if before == after and answer.setdefault(head(i), was[i]) != was[i]:
            raise _Out("a room that is part and air")
    yield
    todo = True
    while todo:
        todo = False
        for bound, (a, b) in walled:
            a, b = head(a), head(b)
            if bound and (a in answer) != (b in answer):
                one, other = (a, b) if b in answer else (b, a)
                answer[one] = not answer[other]
                todo = True
    for bound, (a, b) in walled:
        a, b = answer.get(head(a)), answer.get(head(b))
        if a is None or b is None or (a == b) == bool(bound):
            raise _Out("a bound that is not clear")
    adds, cuts = [], []
    for i, cell in enumerate(cells):
        now = answer.get(head(i))
        if now is None:
            raise _Out("a room that was not there before")
        if now != was[i]:
            if i in border:
                raise _Out("it goes on past the room")
            (adds if now else cuts).append(cell)
    if not adds and not cuts:
        raise _Out("nothing moves")
    result = shape
    if cuts:
        result = result.cut(_joined(cuts))
        yield
    if adds:
        result = result.fuse(_joined(adds))
        yield
    solids = [s for s in result.Solids if s.Volume > TINY]
    if len(solids) != 1:
        raise _Out("%d solids" % len(solids))
    due = shape.Volume + sum(c.Volume for c in adds) - sum(c.Volume for c in cuts)
    out = merge_faces.refined(solids[0])
    yield
    if _in_pieces(out):  # (removeSplitter leaves the pieces of a cone apart)
        merged = merge_faces.refined(out, order=("unify",))
        yield
        if _sound(merged, shape, due):
            out = merged
    if not _sound(out, shape, due):
        raise _Out("not sound")
    out = out.Solids[0]
    if vanished(shape, out, names):
        raise _Out("a face vanished")
    return out


def _in_pieces(shape):
    """Is a cone of `shape` in pieces that can be joined? Not where they count the turn from different places:
    OpenCASCADE's UnifySameDomain never came back from such ones (2026-12-30, fixtures/least_cones.brep)."""
    import FreeCAD as App

    starts, pieces = {}, False
    for face in shape.Faces:
        if face.Surface.TypeId == "Part::GeomCone":
            start = face.Surface.Rotation.multVec(App.Vector(1, 0, 0))
            first = starts.setdefault(_key(face.Surface), start)
            if first is not start:
                pieces = True
                if first.getAngle(start) > 1e-6:
                    return False
    return pieces


def _within(face, point):
    """True when `point` lies on `face`, clear of its edges."""
    import Part

    vertex = Part.Vertex(point)
    if face.distToShape(vertex)[0] > 1e-6:
        return False
    return all(edge.distToShape(vertex)[0] > 1e-6 for edge in face.Edges)


def _joined(cells):
    """`cells`, each group of neighbours as one solid: its outer faces (many small tools make a boolean
    slow: 43 of them took 5.5 s, joined 0.7 + 1.5 s). A group that does not close stays as it is."""
    import Part

    faces, group = _Kept(), list(range(len(cells)))
    for i, cell in enumerate(cells):
        for face in cell.Faces:
            faces.add(face, i)

    def head(i):
        while group[i] != i:
            i = group[i]
        return i

    for _face, there in faces.items():
        if len(there) > 1:
            group[head(there[0])] = head(there[1])
    outer, members = {}, {}
    for i, cell in enumerate(cells):
        members.setdefault(head(i), []).append(cell)
    for face, there in faces.items():
        if len(there) == 1:
            outer.setdefault(head(there[0]), []).append(face)
    joined = []
    for i, those in members.items():
        if len(those) > 1:
            due = sum(cell.Volume for cell in those)
            try:
                solid = Part.Solid(Part.Shell(outer[i]))
                if solid.isValid() and abs(solid.Volume - due) < 1e-4 * due:
                    those = [solid]
            except Exception:
                pass  # (they are taken one by one)
        joined += those
    return joined


def _sound(out, shape, due):
    """True when `out`, made from `shape`, is one good solid with the volume `due`."""
    from .drafting import blown

    if len(out.Solids) != 1 or not out.isValid() or blown(out, shape):
        return False
    return abs(out.Volume - due) <= 1e-5 * max(1.0, due)


def vanished(shape, out, names):
    """True when `out`, `shape` with the faces `names` drafted, has no piece left of one of its surfaces:
    of one that stays, or as many new ones as were drafted (free-form faces are not looked for)."""

    def known(faces):
        keys = set()
        for face in faces:
            try:
                keys.add(_key(face.Surface))
            except _Out:
                continue
        return keys

    drafted = [shape.getElement(name) for name in names]
    stay = known(f for f in shape.Faces if not any(f.isSame(d) for d in drafted))
    left = known(out.Faces)
    free = sum(1 for f in out.Faces if not known([f]))
    return bool(stay - left) or len(left - stay) + free < len(known(drafted))


def crossing(out, pull, angle):
    """Two faces of `out`, a draft of faces by `angle` along `pull`, that run through each other (None: there are
    none): a drafted wall that has reached a face it has no corner with. OpenCASCADE moves each face for itself and
    does not see it. Two bosses drafted until they met counted as valid, with what they share counted twice in the
    volume (2026-12-30)."""
    import numpy as np

    from . import shape_checks

    pull, lean = _unit(pull), abs(math.radians(angle))
    boxes = shape_checks.face_boxes(out)
    walls = []
    for i, (face, _box) in enumerate(boxes):
        surface = face.Surface
        if surface.TypeId == "Part::GeomPlane":
            off = math.asin(min(1.0, abs(_unit(surface.Axis).dot(pull))))
        elif surface.TypeId == "Part::GeomCone" and abs(_unit(surface.Axis).dot(pull)) > PARALLEL:
            off = abs(surface.SemiAngle)
        else:
            continue
        if abs(off - lean) < 1e-6:
            walls.append(i)
    if not walls:
        return None
    low = np.array([(b.XMin, b.YMin, b.ZMin) for _face, b in boxes])
    high = np.array([(b.XMax, b.YMax, b.ZMax) for _face, b in boxes])
    corners = {}  # {place of a face: {hashCode: its corners with it}}

    def meet(i, j):
        """True when the faces i and j have a corner in common."""
        for k in (i, j):
            if k not in corners:
                corners[k] = {}
                for v in boxes[k][0].Vertexes:
                    corners[k].setdefault(v.hashCode(), []).append(v)
        few, many = sorted((corners[i], corners[j]), key=len)
        return any(a.isSame(b) for code, those in few.items() for a in those for b in many.get(code, ()))

    seen = set()
    for i in walls:
        wall = boxes[i][0]
        room = wall.copy(False).BoundBox  # (the box of a face with triangles can be too small)
        room.enlarge(0.02 * room.DiagonalLength + 1e-3)
        near = (low <= (room.XMax, room.YMax, room.ZMax)) & (high >= (room.XMin, room.YMin, room.ZMin))
        for j in np.nonzero(near.all(axis=1))[0].tolist():
            if j == i or (j, i) in seen:
                continue
            seen.add((i, j))
            if not meet(i, j) and wall.distToShape(boxes[j][0])[0] < SAME:
                return wall, boxes[j][0]
    return None


def ledge(shape, out, names):
    """A face of `out`, `shape` with the faces `names` drafted, on a flat or round surface that stays, but
    where no face of the part was on it (None: there is none). A wall that ends at a chamfer and is drafted
    in goes on down to the chamfer; draft_walls left a narrow step at its old end, which passed for a face
    of the part because a pocket's floor lay at the same height (2026-12-30)."""
    drafted = [shape.getElement(name) for name in names]
    stay = {}
    for face in shape.Faces:
        if not any(face.isSame(d) for d in drafted):
            try:
                stay.setdefault(_key(face.Surface), []).append(face)
            except _Out:
                continue
    for face in out.Faces:
        try:
            before = stay.get(_key(face.Surface))
        except _Out:
            continue
        if before and not any(face.common(one).Area > 1e-6 * face.Area for one in before):
            return face
    return None


def _like(known, now, point):
    """Whether a piece with the sides `now` bounds the part, by the pieces of the same surface before:
    [(sides, bound, piece)]. Those with the same sides, the nearest to `point` where they differ (a bar
    through a round post: the post's wall is open where the bar comes out, not behind it). With no such
    piece those that differ in one side: False when none of them does. None: it cannot be told."""
    import Part

    same = [(bound, piece) for sides, bound, piece in known if sides == now]
    if not same:
        near = {
            bound for sides, bound, _piece in known if sum(a != b for a, b in zip(sides, now)) == 1
        }
        return False if near == {False} else None
    if len({bound for bound, _piece in same}) == 1:
        return same[0][0]
    vertex = Part.Vertex(point)
    far = {}
    for bound, piece in same:
        off = piece.distToShape(vertex)[0]
        far[bound] = min(off, far.get(bound, off))
    return None if abs(far[True] - far[False]) < 1e-6 else far[True] < far[False]


class _Kept:
    """What is known of faces that several solids share (the same face, whichever way round)."""

    def __init__(self):
        self.by = {}

    def add(self, face, what):
        for known, all_ in self.by.setdefault(face.hashCode(), []):
            if known.isSame(face):
                all_.append(what)
                return
        self.by[face.hashCode()].append((face, [what]))

    def all(self, face):
        return next((all_ for known, all_ in self.by.get(face.hashCode(), ()) if known.isSame(face)), [])

    def items(self):
        return [entry for entries in self.by.values() for entry in entries]


def _beside(those):
    """For each of the lists of faces `those`: the places of the lists it has an edge or a corner with."""
    corners = []
    for faces in those:
        corners.append(
            {tuple(round(c, 5) + 0.0 for c in v.Point) for face in faces for v in face.Vertexes}
        )
    edges = [[e for face in faces for e in face.Edges] for faces in those]
    found = []
    for i, mine in enumerate(those):
        codes = {}
        for e in edges[i]:
            codes.setdefault(e.hashCode(), []).append(e)
        found.append(
            [
                j
                for j in range(len(those))
                if j != i
                and (
                    corners[i] & corners[j]
                    or any(e.isSame(o) for e in edges[j] for o in codes.get(e.hashCode(), ()))
                )
            ]
        )
    return found


def _heights(box, pull, origin):
    corners = [box.getPoint(i) for i in range(8)]
    values = [(p - origin).dot(pull) for p in corners]
    return min(values), max(values)


def _heights_of(face, pull, origin):
    from . import draft_walls

    return draft_walls._heights(face, pull, origin)
