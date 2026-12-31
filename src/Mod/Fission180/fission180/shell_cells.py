# SPDX-License-Identifier: LGPL-2.1-or-later
"""The inside wall of a part made of flat and round faces, piece by piece (no Qt).

OpenCASCADE's thick solid moves all faces in at once and has to find out how the moved ones meet. It gives up where a
face gets lost on the way (a 1.5 mm chamfer and a 3 mm wall) and at many corners of a curved face with two flat ones (a
hole that breaks through the side): one hollow part in four of the night runs' random ones (2026-12-31), all of them
everyday shapes. Here nothing has to be found out:

- each face that stays is moved in alone, on its surface, which is a plane, a cylinder, a cone, a ball or a ring again,
  and larger than the face, so that it reaches the others;
- together they cut the part into pieces, each either all wall or all hollow;
- a point of each piece tells which: it is wall where the nearest of the faces is nearer than the wall is thick. Beside an
  inside corner, or past the edge of an opening, where the nearest place is an edge, the faces are thought to go on
  (walls with sharp corners, as the Shell's others are);
- the hollow pieces are cut out of the part.

It takes longer than the thick solid (a tenth of a second to a few), so it is the last way tried. None when the part has
other faces, or too many; the caller measures the wall."""

import math

import Part

from . import edge_kind, flat_faces

KINDS = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")
MOST_FACES = 60
MOST_PIECES = 600
NEAR = 1e-5  # mm: a point this near to the moved faces tells nothing
FAR = 3.0  # wall thicknesses from an inside corner in which its two walls may still meet
REACH = 2.6  # wall thicknesses that a moved face is larger than its own all round
SAME = 1e-7  # mm, or the sine of an angle


def _same_surface(one, other, kind):
    """Are they one plane, cylinder ...? (A hole that another one cuts in two has two faces.)"""
    if kind == "Plane":
        return one.Axis.cross(other.Axis).Length < SAME and abs((one.Position - other.Position).dot(one.Axis)) < SAME
    if kind == "Sphere":
        return (one.Center - other.Center).Length < SAME and abs(one.Radius - other.Radius) < SAME
    if one.Axis.cross(other.Axis).Length > SAME:
        return False
    if kind == "Toroid":
        sizes = one.MajorRadius - other.MajorRadius, one.MinorRadius - other.MinorRadius
        return (one.Center - other.Center).Length < SAME and all(abs(size) < SAME for size in sizes)
    if kind == "Cone":
        return (one.Apex - other.Apex).Length < SAME and abs(one.SemiAngle - other.SemiAngle) < SAME
    between = one.Center - other.Center
    return abs(one.Radius - other.Radius) < SAME and (between - one.Axis * between.dot(one.Axis)).Length < SAME


def _by_surface(faces):
    """[(kind, surface, does its outside lead away from its middle, the faces on it)]: two that lie in one another would
    be too much for the cutting."""
    groups = []
    for face in faces:
        kind, surface, away = flat_faces.kind(face), flat_faces.surface(face), _out_is_away(face)
        way = _way_out(face) if kind == "Plane" else None
        for known in groups:
            if known[0] == kind and known[2] == away and _same_surface(known[1], surface, kind):
                if way is None or way.dot(_way_out(known[3][0])) > 0:
                    known[3].append(face)
                    break
        else:
            groups.append((kind, surface, away, [face]))
    return groups


def _ranges(surface, faces, round_ways):
    """(u0, u1, v0, v1) of the faces on the surface; round_ways: which of u, v go round (all of it, for more than one
    face or one that crosses the seam)."""
    if len(faces) == 1 and type(faces[0].Surface).__name__ == type(surface).__name__:
        return list(faces[0].ParameterRange)
    spots = [surface.parameter(point) for face in faces for edge in face.Edges for point in edge.discretize(9)]
    out = []
    for k in (0, 1):
        out += [0.0, 2 * math.pi] if k in round_ways else [min(s[k] for s in spots), max(s[k] for s in spots)]
    return out


def _moved_surface(kind, surface, away, faces, wall, reach):
    """The surface `wall` further inside, as one face large enough to reach the others, or None: nothing is left of it."""
    inward = -1.0 if away else 1.0  # (of a round face: does moving in make it smaller?)
    u0, u1, v0, v1 = _ranges(surface, faces, {"Plane": (), "Toroid": (0, 1)}.get(kind, (0,)))
    moved = surface.copy()
    if kind == "Plane":
        moved.translate(_way_out(faces[0]) * -wall)
        return moved.toShape(u0 - reach, u1 + reach, v0 - reach, v1 + reach)
    if kind == "Cylinder":
        radius = surface.Radius + inward * wall
        if radius < 1e-6:
            return None
        moved.Radius = radius
        return moved.toShape(*_wider(u0, u1, reach / radius), v0 - reach, v1 + reach)
    if kind == "Sphere":
        radius = surface.Radius + inward * wall
        if radius < 1e-6:
            return None
        moved.Radius, more = radius, reach / radius
        return moved.toShape(*_wider(u0, u1, more), max(-math.pi / 2, v0 - more), min(math.pi / 2, v1 + more))
    if kind == "Toroid":
        small = surface.MinorRadius + inward * wall
        if small < 1e-6:
            return None
        moved.MinorRadius = small
        return moved.toShape(*_wider(u0, u1, reach / surface.MajorRadius), *_wider(v0, v1, reach / small))
    # a cone: the same further along its axis; v runs along its slant, from the circle Radius
    lean = surface.SemiAngle
    on = inward * wall / math.sin(lean)
    moved.translate(surface.Axis * -on)
    apex, more = -surface.Radius / math.sin(lean), on * math.cos(lean)
    low, high = v0 + min(more, 0.0) - reach, v1 + max(more, 0.0) + reach
    if (v0 + v1) / 2.0 > apex:
        low = max(low, apex)  # (right to its tip: a pinhole there, and nothing is cut)
    else:
        high = min(high, apex)
    return moved.toShape(*_wider(u0, u1, reach / max(surface.Radius, wall)), low, high) if low < high else None


def _way_out(face):
    return face.normalAt(*face.ParameterRange[::2])


def _wider(a, b, more):
    if b - a + 2 * more >= 2 * math.pi - 1e-9:
        return a, a + 2 * math.pi
    return a - more, b + more


def _out_is_away(face):
    """Does the way out of the part lead away from the round face's own middle?"""
    kind = flat_faces.kind(face)
    if kind == "Plane":
        return True
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    point, out = face.valueAt(u, v), face.normalAt(u, v)
    surface = face.Surface
    if kind == "Sphere":
        away = point - surface.Center
    else:
        axis = surface.Axis
        middle = surface.Apex if kind == "Cone" else surface.Center
        along = axis * (point - middle).dot(axis)
        away = point - middle - along
        if kind == "Toroid":
            ring = middle + away.normalize() * surface.MajorRadius
            away = point - ring
    return out.dot(away) > 0


class _Faces:
    """The faces that stay, asked how near a point is to them."""

    def __init__(self, faces, wall):
        self.faces, self.wall = faces, wall
        self.together = Part.makeCompound(faces)
        self.by_edge, self.by_corner = {}, {}
        for face in faces:
            for edge in face.Edges:
                self.by_edge.setdefault(edge.hashCode(), []).append((edge, face))
            for corner in face.Vertexes:
                self.by_corner.setdefault(corner.hashCode(), []).append((corner, face))
        self.away = {id(face): _out_is_away(face) for face in faces}
        self.edges, self.corners = self._known_edges(), self._known_corners()

    def depth(self, face, point):
        """How far inside the face's surface, thought to go on for ever, the point is."""
        surface, kind = face.Surface, flat_faces.kind(face)
        if kind == "Plane":
            return (face.valueAt(*face.ParameterRange[::2]) - point).dot(_way_out(face))
        if kind == "Sphere":
            off = (point - surface.Center).Length - surface.Radius
        else:
            axis = surface.Axis
            middle = surface.Apex if kind == "Cone" else surface.Center
            along = (point - middle).dot(axis)
            aside = (point - middle - axis * along).Length
            if kind == "Cylinder":
                off = aside - surface.Radius
            elif kind == "Toroid":
                off = math.hypot(aside - surface.MajorRadius, along) - surface.MinorRadius
            else:
                lean = surface.SemiAngle
                off = aside * math.cos(lean) - along * math.sin(lean)
        return -off if self.away[id(face)] else off

    def tells(self, point):
        """(is it wall, how plainly: mm, is the nearest place inside a face)"""
        near = self.together.distToShape(Part.Vertex(point))
        gap = near[0]
        if gap <= self.wall:
            return True, self.wall - gap, near[2][0][0] == "Face"
        most = min(self._corner_depths(point), default=None)
        if most is not None and most <= self.wall:
            return True, self.wall - most, False
        plainly = gap - self.wall if most is None else min(gap, most) - self.wall
        return False, plainly, any(info[0] == "Face" for info in near[2])

    def _corner_depths(self, point):
        """For each inside corner of the part that `point` lies behind (between the two walls that meet in it, where they
        go on until they cross; or the one wall, where it goes on to an open face): how far inside the farther one it
        is."""
        spot = Part.Vertex(point)
        far = FAR * self.wall
        for edge, sides in self.edges:
            if not edge.BoundBox.isInside(point) and not self._within(edge.BoundBox, point, far):
                continue
            gap, places, infos = edge.distToShape(spot)
            if gap > far or infos[0][0] != "Edge":
                continue
            foot = places[0][0]
            if self._behind(point - foot, foot, edge, sides, infos[0][2]):
                yield max(self.depth(face, point) for face, _side in sides)
        for corner, faces, ways in self.corners:
            way = point - corner
            if way.Length <= far and all(way.dot(other) <= 1e-9 for other in ways):
                depths = [self.depth(face, point) for face in faces]
                if min(depths) > -1e-7:
                    yield max(depths)

    def _within(self, box, point, far):
        gaps = (
            max(low - at, at - high, 0.0)
            for low, at, high in (
                (box.XMin, point.x, box.XMax),
                (box.YMin, point.y, box.YMax),
                (box.ZMin, point.z, box.ZMax),
            )
        )
        return math.sqrt(sum(gap * gap for gap in gaps)) <= far

    def _behind(self, way, foot, edge, sides, param):
        """Does `way`, from the edge's nearest place, lead away from both its faces, into the part?"""
        along = edge.tangentAt(param)
        for face, side in sides:
            u, v = face.Surface.parameter(foot)
            if way.dot(face.normalAt(u, v).cross(along) * side) > 1e-9 or self.depth(face, foot + way) < -1e-7:
                return False
        return True

    def _known_edges(self):
        """[(edge, ((face, +1 or -1: which side of the edge it lies on), ...))]: where two of the faces meet, or one
        ends at an open face."""
        out = []
        for found in self.by_edge.values():
            for i, (edge, face) in enumerate(found):
                if edge_kind.is_degenerate(edge) or any(same.isSame(edge) for same, _face in found[:i]):
                    continue
                others = [other for same, other in found[i + 1 :] if same.isSame(edge)]
                if others and others[0].isSame(face):
                    continue  # (a seam)
                middle = (edge.FirstParameter + edge.LastParameter) / 2.0
                at, along, sides = edge.valueAt(middle), edge.tangentAt(middle), []
                step = min(1e-2, edge.Length / 100.0)
                for one in [face] + others[:1]:
                    u, v = one.Surface.parameter(at)
                    way = one.normalAt(u, v).cross(along)
                    gaps = [one.distToShape(Part.Vertex(at + way * (step * sign)))[0] for sign in (1, -1)]
                    sides.append((one, 1 if gaps[0] < gaps[1] else -1))
                out.append((edge, tuple(sides)))
        return out

    def _known_corners(self):
        """[(its point, the faces that meet there, the ways its edges leave it)]"""
        out = []
        for found in self.by_corner.values():
            while found:
                corner = found[0][0]
                faces = [face for same, face in found if same.isSame(corner)]
                found = [(same, face) for same, face in found if not same.isSame(corner)]
                at, ways = corner.Point, []
                for face in faces:
                    for edge in face.Edges:
                        if edge_kind.is_degenerate(edge):
                            continue
                        for end, sign in ((edge.FirstParameter, 1.0), (edge.LastParameter, -1.0)):
                            if (edge.valueAt(end) - at).Length < 1e-6:
                                ways.append(edge.tangentAt(end) * sign)
                out.append((at, faces, ways))
        return out


def _points(piece):
    """Points inside a piece, the likeliest first."""
    middle = piece.CenterOfMass
    if piece.isInside(middle, 1e-7, False):
        yield middle
    size = max(1e-3, (piece.Volume / max(piece.Area, 1e-9)))
    for face in piece.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        for a, b in ((0.5, 0.5), (0.3, 0.35), (0.7, 0.62), (0.2, 0.8), (0.85, 0.15)):
            u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
            if not face.isPartOfDomain(u, v):
                continue
            at, way = face.valueAt(u, v), face.normalAt(u, v)
            for deep in (1.0, 0.3, 0.05):
                point = at - way * (size * deep)
                if piece.isInside(point, 1e-7, False):
                    yield point
            break


def _is_wall(piece, faces, asked=1):
    """True, False, or None: no point of the piece tells, or two of `asked` plain ones tell different things."""
    best, plain = None, []
    for point, _n in zip(_points(piece), range(12 + 2 * asked)):
        wall, plainly, face = faces.tells(point)
        if plainly < NEAR:
            continue
        if face:
            plain.append(wall)
            if len(plain) >= asked or wall != plain[0]:
                break
        elif best is None or plainly > best[1]:
            best = wall, plainly
    if plain:
        return plain[0] if all(wall == plain[0] for wall in plain) else None
    return None if best is None else best[0]


def _patches(groups, wall, reach):
    made = [_moved_surface(*group, wall, reach) for group in groups]
    return [patch for patch in made if patch is not None]


def _whole(cut, solid):
    return 1 < len(cut) <= MOST_PIECES and abs(sum(p.Volume for p in cut) - solid.Volume) < 1e-4 * solid.Volume


def _cut_at_once(solid, patches):
    if not patches:
        return None
    cut = [p for q in solid.generalFuse(patches)[1][0] for p in q.Solids]
    return cut if _whole(cut, solid) else None


def _cut_in_turn(solid, patches):
    """One face after the other, each right through the part. (All at once sometimes gives the part back uncut: two
    holes that overlap.)"""
    cut = [solid]
    for patch in patches:
        after = []
        for piece in cut:
            if piece.BoundBox.intersect(patch.BoundBox):
                two = [p for q in piece.generalFuse([patch])[1][0] for p in q.Solids]
                after += two if len(two) > 1 else [piece]
            else:
                after.append(piece)
        cut = after
        if len(cut) > MOST_PIECES:
            return None
    return cut if _whole(cut, solid) else None


def _planes_first(patches):
    return sorted(patches, key=lambda patch: flat_faces.kind(patch) != "Plane")


def _ways(solid, groups, wall):
    """The part cut up along the moved faces, in one way after the other. What a way gives may be wrong: pieces that are
    not cut, or not valid, for faces that touch; the same faces in another order cut it."""
    yield _cut_at_once(solid, _patches(groups, wall, REACH * wall + 0.37))
    patches = _patches(groups, wall, solid.BoundBox.DiagonalLength)
    for order in (list, lambda these: these[::-1], _planes_first):
        yield _cut_in_turn(solid, order(patches))


def pieces(solid, kept, wall):
    """([the pieces of `solid` that are wall], [those that are hollow]) for a wall of `wall` inside its faces `kept`, one
    way of cutting it up after the other: those that cannot be told apart are left out."""
    if len(solid.Faces) > MOST_FACES or any(flat_faces.kind(f) not in KINDS for f in kept):
        return
    faces = None
    for cut in _ways(solid, _by_surface(kept), wall):
        if cut is None:
            continue
        faces = faces or _Faces(kept, wall)
        found = _sorted_out(solid, cut, faces)
        if found is not None and found[1]:
            yield found


def _sorted_out(solid, cut, faces):
    """(walls, hollow) of the pieces, or None when one is neither, or both: not everything was cut."""
    walls, hollow = [], []
    for piece in cut:
        said = _is_wall(piece, faces, 6 if piece.Volume > 0.02 * solid.Volume else 1)
        if said is None:
            if piece.Volume > 1e-6:
                return None
            said = True
        (walls if said else hollow).append(piece)
    return walls, hollow


def _one_by_one(solid, hollow):
    for piece in sorted(hollow, key=lambda piece: -piece.Volume):
        solid = solid.cut(piece)
    return solid


def _as_one(solid, hollow):
    return solid.cut(hollow[0].multiFuse(hollow[1:]) if len(hollow) > 1 else hollow[0])


def shelled(solid, kept, wall):
    """`solid` with a wall `wall` thick inside its faces `kept` (the others are open), one way of making it after the
    other, for the caller to measure. The pieces share faces with each other and with the part, and OpenCASCADE loses its
    way in that at times: it gave a sliver of 0.002 mm3 back, or left two of three pieces in. So what is left is weighed,
    and else they are cut out in another way."""
    whole = solid.Volume
    for walls, hollow in pieces(solid, kept, wall):
        want = whole - sum(piece.Volume for piece in hollow)
        for cut in (lambda: solid.cut(hollow), lambda: _one_by_one(solid, hollow), lambda: _as_one(solid, hollow),
                    lambda: walls[0].multiFuse(walls[1:]).removeSplitter()):
            try:
                made = cut()
            except Exception:
                continue
            if made.Solids and abs(made.Volume - want) < 1e-4 * whole and made.isValid():
                yield made
                break
