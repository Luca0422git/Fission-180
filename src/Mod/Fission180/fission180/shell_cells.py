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
import time

import FreeCAD as App
import Part

from . import edge_kind, flat_faces, inside_solid, merge_faces, near_faces, seam_edges, shape_box

KINDS = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")
MOST_FACES = 60  # of a part that is cut along all its moved faces at once
MOST_GROUPED = 400  # ... and group by group (76 faces take 3 seconds)
MOST_PIECES = 600
LONGEST = 120.0  # seconds (a part of thirty faces takes about ten for each way; a slow computer gets its turn too)
HALVINGS = 3  # so often a piece is halved where a cut through it is missed
NEAR = 1e-5  # mm: a point this near to the moved faces tells nothing
FAR = 3.0  # wall thicknesses from an inside corner in which its two walls may still meet
REACH = 2.6  # wall thicknesses that a moved face is larger than its own all round
SAME = 1e-7  # mm, or the sine of an angle
WEIGHED = 5e-4  # of a volume: FreeCAD's own is up to 0.03 % off where two round walls cross (its pieces' are nearer)
IN_GROUPS, WITH_CARE = "in groups", "with care"  # (among the ways of cutting: not all of it at once, shell_groups)  # no-tr
NEARLY = 1e-3  # mm: how exactly a wall is measured
SMOOTH = 1e-3  # the sine of the angle between two faces that run into each other
MOST_MEASURED = 400  # faces of a part whose wall is measured all round


class AllWall(Exception):
    """The walls meet everywhere: nothing of the part is hollow."""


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


class _Rim:
    """The edges where the faces that stay run smoothly into an opening (a rounded edge above it). The wall ends below
    such an edge, straight under it: what lies past it, under the opening, is not behind the round any more."""

    def __init__(self, solid, kept, wall):
        self.wall, self.edges, self.ways = wall, [], []  # (the ways are out of the part)
        stay, seen = {}, set()
        for face in kept:
            for edge in face.Edges:
                stay.setdefault(edge.hashCode(), []).append((edge, face))
        for face in solid.Faces:
            if flat_faces.kind(face) != "Plane" or any(face.isSame(other) for other in kept):
                continue
            way = _way_out(face)
            for edge in face.Edges:
                if edge_kind.is_degenerate(edge) or edge.hashCode() in seen:
                    continue
                at = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                for same, other in stay.get(edge.hashCode(), ()):
                    if same.isSame(edge) and way.cross(other.normalAt(*other.Surface.parameter(at))).Length < SMOOTH:
                        self.edges.append((edge, other))
                        self.ways.append(way)
                        seen.add(edge.hashCode())
                        break
        self.together = Part.makeCompound([edge for edge, _face in self.edges]) if self.edges else None
        self.known = {edge.hashCode() for edge, _face in self.edges}
        self.faces = list({id(face): face for _edge, face in self.edges}.values())

    def knives(self, faces=None):
        """[(a wall straight down from such an edge, the box in which it matters)], those of `faces` only."""
        mine = None if faces is None else {id(face) for face in faces}
        out = []
        for (edge, face), way in zip(self.edges, self.ways):
            if mine is None or id(face) in mine:
                knife = edge.copy()
                knife.translate(way * (0.37 * self.wall))
                knife = knife.extrude(way * (-1.97 * self.wall))
                out += [(one, _around([face], FAR * self.wall + 0.37)) for one in knife.Faces]
        return out

    def holds(self, edge):
        return edge.hashCode() in self.known and any(edge.isSame(other) for other, _face in self.edges)

    def near(self, foot):
        return self.together is not None and self.together.distToShape(Part.Vertex(foot))[0] < 1e-6


class _Faces:
    """The faces that stay, asked how near a point is to them."""

    def __init__(self, faces, wall, rim=None):
        self.faces, self.wall, self.rim = faces, wall, rim if rim is not None and rim.edges else None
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
        off = _off(kind, surface, point)
        return -off if self.away[id(face)] else off

    def tells(self, point):
        """(is it wall, how plainly: mm, is the nearest place inside a face)"""
        near = self.together.distToShape(Part.Vertex(point))
        if self.rim is not None and near[0] < 2.0 * self.wall and self.rim.near(near[1][0][0]):
            near = self._past_the_rim(point)
        gap = near[0]
        if gap <= self.wall:
            return True, self.wall - gap, near[2][0][0] == "Face"
        most = min(self.corner_depths(point), default=None)
        if most is not None and most <= self.wall:
            return True, self.wall - most, False
        plainly = gap - self.wall if most is None else min(gap, most) - self.wall
        return False, plainly, any(info[0] == "Face" for info in near[2])

    def _past_the_rim(self, point):
        """As distToShape, without the faces that `point` lies past the rim of."""
        spot, best = Part.Vertex(point), (math.inf, [], [("Vertex",) * 6])
        mine = {id(face) for face in self.rim.faces}
        for face in self.faces:
            if self._within(shape_box.roomy(face), point, best[0]):
                found = face.distToShape(spot)
                if found[0] < best[0] and not (id(face) in mine and self.rim.near(found[1][0][0])):
                    best = found
        return best

    def corner_depths(self, point):
        """For each inside corner of the part that `point` lies behind (between the two walls that meet in it, where they
        go on until they cross; or the one wall, where it goes on to an open face): how far inside the farther one it
        is."""
        spot = Part.Vertex(point)
        far = FAR * self.wall
        for edge, sides in self.edges:
            if not self._within(shape_box.roomy(edge), point, far):
                continue
            gap, places, infos = edge.distToShape(spot)
            if gap > far or infos[0][0] != "Edge":
                continue
            foot = places[0][0]
            if self._behind(point - foot, foot, edge, sides, infos[0][2]):
                yield max(self.depth(face, point) for face, _side in sides)
        for corner, faces, ways in self.corners:
            if self.rim is not None and self.rim.near(corner):
                continue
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
        """Does `way`, from the edge's nearest place, lead away from both its faces, into the part? (Where the air between
        the two is a narrow wedge, under a boss that stands out over a bevel, it may be past one of them that is thought
        to go on: the wall is as thick as the other one asks. Random parts, 2026-12-31.)"""
        along, deep = edge.tangentAt(param), []
        for face, side in sides:
            u, v = face.Surface.parameter(foot)
            if way.dot(face.normalAt(u, v).cross(along) * side) > 1e-9:
                return False
            deep.append(self.depth(face, foot + way) >= -1e-7)
        return any(deep)

    def _known_edges(self):
        """[(edge, ((face, +1 or -1: which side of the edge it lies on), ...))]: where two of the faces meet, or one
        ends at an open face."""
        out = []
        for found in self.by_edge.values():
            for i, (edge, face) in enumerate(found):
                if edge_kind.is_degenerate(edge) or any(same.isSame(edge) for same, _face in found[:i]):
                    continue
                others = [(same, other) for same, other in found[i + 1 :] if same.isSame(edge)]
                if self.rim is not None and self.rim.holds(edge):
                    continue  # (the wall ends right below it)
                if (others and others[0][1].isSame(face)) or seam_edges.is_seam(edge, face):
                    continue  # (or it was thought to end at an open face: a cone went on far past its end, a wall 0.4 mm
                    # too thick beside a drilled hole's tip; random part 769 of seed 22)
                middle = (edge.FirstParameter + edge.LastParameter) / 2.0
                at, along, sides = edge.valueAt(middle), edge.tangentAt(middle), []
                step = min(1e-2, edge.Length / 100.0)
                for its, one in [(edge, face)] + others[:1]:
                    u, v = one.Surface.parameter(at)
                    way = one.normalAt(u, v).cross(along)
                    gaps = [one.distToShape(Part.Vertex(at + way * (step * sign)))[0] for sign in (1, -1)]
                    if abs(gaps[0] - gaps[1]) < step / 2.0:  # (OpenCASCADE found no place inside the face: a hole's
                        gaps = [0.0, step] if its.Orientation == "Forward" else [step, 0.0]  # cut off floor)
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
                    tip, its = _round_the_tip(face, at), []
                    for edge in face.Edges:
                        if edge_kind.is_degenerate(edge):
                            continue
                        for end, sign in ((edge.FirstParameter, 1.0), (edge.LastParameter, -1.0)):
                            if (edge.valueAt(end) - at).Length < 1e-6:
                                its.append(edge.tangentAt(end) * sign)
                    ways += tip + its + ([] if tip else _into_the_face(face, at, its))
                out.append((at, faces, ways))
        return out


def _into_the_face(face, at, ways):
    """The way into a face from its corner `at`, where its two edges there (`ways`) lead straight away from each other or
    turn round it: those two alone do not say on which side it lies. (A hole that the part's side cuts off has no seam,
    and its rim a corner where the seam was: random part 717 of seed 21.)"""
    if len(ways) != 2:
        return []
    one, two = ways
    try:
        normal = face.normalAt(*face.Surface.parameter(at))
    except Exception:
        return []  # (a cone's own tip)
    between = one + two
    straight = between.Length < 1e-3
    way = (normal.cross(one) if straight else between).normalize()
    step = min([1e-2] + [edge.Length / 100.0 for edge in face.Edges if not edge_kind.is_degenerate(edge)])
    there, back = (face.distToShape(Part.Vertex(at + way * (step * sign)))[0] for sign in (1, -1))
    if straight:
        return [way if there < back else way * -1.0]
    return [way * -1.0] if there > step / 10.0 and back < step / 10.0 else []


def _round_the_tip(face, at):
    """The ways that a cone leaves its own tip `at`, all round ([] when it is not that): its one edge there, the seam, is
    only one of them."""
    surface = face.Surface
    if type(surface).__name__ != "Cone" or (surface.Apex - at).Length > 1e-6:
        return []
    u0, u1, v0, v1 = face.ParameterRange
    end = v0 if (face.valueAt(u0, v0) - at).Length > (face.valueAt(u0, v1) - at).Length else v1
    ways = [face.valueAt(u0 + (u1 - u0) * i / 16.0, end) - at for i in range(16)]
    return [way.normalize() for way in ways]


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
    """[(the moved face, the box in which it matters)]: beyond FAR walls from the face it belongs to no piece asks for it
    (_Faces.tells), and it would only cut the whole part into more and more pieces."""
    made = [(_moved_surface(*group, wall, reach), _around(group[3], FAR * wall + 0.37)) for group in groups]
    return [(patch, box) for patch, box in made if patch is not None]


def _around(faces, more):
    box = App.BoundBox()
    for face in faces:
        box.add(shape_box.roomy(face))
    box.enlarge(more)
    return box


def _whole(cut, solid):
    sizes = [piece.Volume for piece in cut]  # (below 0: a piece turned inside out)
    return 1 < len(cut) <= MOST_PIECES and min(sizes) > 0 and abs(sum(sizes) - solid.Volume) < WEIGHED * solid.Volume


def _cut_at_once(solid, patches):
    if not patches:
        return None
    cut = [p for q in solid.generalFuse([patch for patch, _box in patches])[1][0] for p in q.Solids]
    return cut if _whole(cut, solid) else None


def _cut_in_turn(solid, patches):
    """One face after the other, each right through the part. (All at once sometimes gives the part back uncut: two
    holes that overlap.)"""
    cut = [solid]
    for patch, near in patches:
        cut = [p for piece in cut for p in _parted(piece, patch, near)]
        if len(cut) > MOST_PIECES:
            return None
    return cut if _whole(cut, solid) else None


def _parted(piece, patch, near, halvings=None):
    """`piece` cut along `patch`, if it comes into the box `near`: [its parts]. OpenCASCADE misses some of these cuts, where two round walls cross at an
    unlucky angle; with `halvings` such a piece is cut once more with the seam of the round face in another place, then
    cut across first, that often: its halves come apart."""
    box = shape_box.roomy(piece)
    if not box.intersect(near) or not box.intersect(shape_box.roomy(patch)):
        return [piece]
    if not isinstance(patch, Part.Face):  # (several moved faces in one: shell_tubes)
        halvings = None
    for turn in (0.0,) if halvings is None else (0.0, 57.0, 133.0, 211.0):
        two = [p for q in piece.generalFuse([_turned(patch, turn)])[1][0] for p in q.Solids]
        if halvings is None or _is_right(piece, two, patch):
            break
    else:
        if halvings:
            middle = _through_its_middle(patch, piece) if halvings == HALVINGS else []
            halves = [piece]
            for knife in middle:
                halves = [p for half in halves for p in _parted(half, knife, near)]
            return [p for half in (halves if middle else _halves(piece)) for p in _parted(half, patch, near, halvings - 1)]
    return two if len(two) > 1 else [piece]


def _turned(patch, degrees):
    if not degrees or type(patch.Surface).__name__ == "Plane":
        return patch
    surface = patch.Surface
    patch = patch.copy()
    middle = surface.Apex if type(surface).__name__ == "Cone" else surface.Center
    patch.rotate(middle, getattr(surface, "Axis", App.Vector(0, 0, 1)), degrees)
    return patch


def _through_its_middle(patch, piece):
    """For a ring or a ball: faces through its middle that part it where a round runs into its neighbours."""
    surface, reach = patch.Surface, 2.0 * piece.BoundBox.DiagonalLength + patch.BoundBox.DiagonalLength
    kind = type(surface).__name__
    if kind == "Sphere":
        ways = (App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1))
    elif kind == "Toroid":
        ways = (surface.Axis,)
    else:
        return []
    knives = [Part.Plane(surface.Center, way).toShape(-reach, reach, -reach, reach) for way in ways]
    if kind == "Toroid":
        ring = Part.Cylinder()
        ring.Center, ring.Axis, ring.Radius = surface.Center, surface.Axis, surface.MajorRadius
        knives.append(ring.toShape(0, 2 * math.pi, -reach, reach))
    return knives


def _is_right(piece, two, patch):
    """Are `two` all of the piece, sound, each on one side of the patch's surface?"""
    surface = patch.Surface
    if len(two) > 1:
        sizes = [p.Volume for p in two]
        if min(sizes) <= 0 or abs(sum(sizes) - piece.Volume) > WEIGHED * piece.Volume or not all(p.isValid() for p in two):
            return False
    whole = two if len(two) > 1 else [piece]
    return not any(_on_both_sides(p, surface) for p in whole) and not _still_in(whole, patch)


def _still_in(cut, patch):
    """Does a place on the round patch lie inside one of the pieces? A ring or a ball that touches the piece's walls and
    crosses none of them is on no side of them (the rounded mouth of a hole: the moved round lay in the hollow, and the
    sharp corner behind it, which is wall, was cut away with it, 2026-12-31)."""
    if type(patch.Surface).__name__ not in ("Toroid", "Sphere"):
        return False
    u0, u1, v0, v1 = patch.ParameterRange
    shares = (0.04, 0.21, 0.37, 0.46, 0.63, 0.71, 0.88)
    spots = [patch.valueAt(u0 + (u1 - u0) * a, v0 + (v1 - v0) * b) for a in shares for b in shares]
    for piece in cut:
        box = shape_box.roomy(piece)
        near = [spot for spot in spots if box.isInside(spot)]
        if near:
            holds = inside_solid.Inside(piece).holds
            if any(holds(spot, NEARLY, False) for spot in near):
                return True
    return False


def _on_both_sides(piece, surface):
    """Does some of the piece lie on either side of the surface, which goes right through it?"""
    kind, sides = type(surface).__name__, set()
    for spot in _all_over(piece):
        off = _off(kind, surface, spot)
        if abs(off) > NEARLY:
            sides.add(off > 0)
            if len(sides) == 2:
                return True
    return False


def _all_over(piece):
    """Places on its edges and its faces."""
    for edge in piece.Edges:
        if not edge_kind.is_degenerate(edge):
            yield from edge.discretize(9)
    for face in piece.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        for a in (0.1, 0.3, 0.5, 0.7, 0.9):
            for b in (0.1, 0.3, 0.5, 0.7, 0.9):
                u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
                if face.isPartOfDomain(u, v):
                    yield face.valueAt(u, v)


def _off(kind, surface, point):
    """How far beside the surface the point is, away from its middle or axis (a plane: along its axis)."""
    if kind == "Plane":
        return (point - surface.Position).dot(surface.Axis)
    if kind == "Sphere":
        return (point - surface.Center).Length - surface.Radius
    axis = surface.Axis
    middle = surface.Apex if kind == "Cone" else surface.Center
    along = (point - middle).dot(axis)
    aside = (point - middle - axis * along).Length
    if kind == "Cylinder":
        return aside - surface.Radius
    if kind == "Toroid":
        return math.hypot(aside - surface.MajorRadius, along) - surface.MinorRadius
    return aside * math.cos(surface.SemiAngle) - along * math.sin(surface.SemiAngle)


def _halves(piece):
    """The piece cut across, a little off its middle, at right angles to its longest side."""
    box = piece.BoundBox
    size = [box.XLength, box.YLength, box.ZLength]
    k, reach = size.index(max(size)), 2.0 * box.DiagonalLength
    way = [0.0, 0.0, 0.0]
    way[k] = 1.0
    at = box.Center
    at[k] += 0.0317 * size[k]
    knife = Part.Plane(at, App.Vector(*way)).toShape(-reach, reach, -reach, reach)
    return [p for q in piece.generalFuse([knife])[1][0] for p in q.Solids]


def _cut_with_care(solid, patches):
    """As _cut_in_turn, each cut looked at, and made in halves where it was missed: the longest way."""
    cut = [solid]
    for patch, near in patches:
        cut = [p for piece in cut for p in _parted(piece, patch, near, HALVINGS)]
        if len(cut) > MOST_PIECES:
            return None
    return cut if _whole(cut, solid) else None


def _planes_first(patches):
    return sorted(patches, key=lambda patch: flat_faces.kind(patch[0]) != "Plane")


def _ways(solid, groups, wall, rim):
    """The part cut up along the moved faces, in one way after the other. What a way gives may be wrong: pieces that are
    not cut, or not valid, for faces that touch; the same faces in another order cut it. No new way is
    begun after LONGEST seconds."""
    begun = time.perf_counter()
    yield IN_GROUPS
    if len(solid.Faces) > MOST_FACES:
        yield WITH_CARE
        return
    yield _cut_at_once(solid, _patches(groups, wall, REACH * wall + 0.37) + rim.knives())
    yield WITH_CARE
    patches = _patches(groups, wall, solid.BoundBox.DiagonalLength) + rim.knives()
    for order in (list, lambda these: these[::-1], _planes_first, None):
        if time.perf_counter() - begun > LONGEST:
            return
        yield _cut_in_turn(solid, order(patches)) if order else _cut_with_care(solid, patches)


def pieces(solid, kept, wall):
    """([the pieces of `solid` that are wall], [those that are hollow]) for a wall of `wall` inside its faces `kept`, one
    way of cutting it up after the other: those that cannot be told apart are left out. (The walls are [] where only the
    hollow is known: shell_groups.) Raises AllWall when nothing is hollow."""
    from . import shell_groups

    if len(solid.Faces) > MOST_GROUPED or any(flat_faces.kind(f) not in KINDS for f in kept):
        return
    faces, rim = None, _Rim(solid, kept, wall)
    for cut in _ways(solid, _by_surface(kept), wall, rim):
        if cut is None:
            continue
        faces = faces or _Faces(kept, wall, rim)
        if cut in (IN_GROUPS, WITH_CARE):
            found = shell_groups.hollow(solid, faces, cut is WITH_CARE)
            if found:
                yield [], found
            elif found is not None:
                raise AllWall()
            continue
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


def at_once(solid, hollow):
    return solid.cut(hollow)


def one_by_one(solid, hollow):
    for piece in sorted(hollow, key=lambda piece: -piece.Volume):
        solid = solid.cut(piece)
    return solid


def as_one(solid, hollow):
    return solid.cut(hollow[0].multiFuse(hollow[1:]) if len(hollow) > 1 else hollow[0])


def not_where_it_should_be(solid, kept, removed, made, wall):
    """A place on an inside face of `made` (`solid` with a wall `wall` thick, `removed` taken away) that is not that far
    inside the part's faces `kept`, or None. OpenCASCADE's thick solid may stop the hollow half way, at the foot of a post
    say, and call it valid: its walls are nowhere too thin, and too thick in one place (two random parts in a hundred,
    2026-12-31)."""
    if len(solid.Faces) > MOST_MEASURED or any(flat_faces.kind(f) not in KINDS for f in kept):
        return None
    old = {face.hashCode() for face in solid.Faces}
    nearly = max(NEARLY, wall / 1000.0)  # (where a flat wall runs into a round one, a sliver 0.002 mm thick may be left)
    skin = near_faces.Near(kept, near_faces.padded)
    openings = [face.Surface for face in removed]
    rims = [edge for face in removed for edge in face.Edges if not edge_kind.is_degenerate(edge)]
    faces = None
    for face in made.Faces:
        if face.hashCode() in old:
            continue
        for point in _some_spots(face):
            gap = skin.distance(point)
            if gap < NEARLY or abs(gap - wall) < nearly or any(_lies_on(surface, point) for surface in openings):
                continue  # (on the part's outside, right, or on the rim of an opening)
            if gap < wall:
                if rims and Part.Compound(rims).distToShape(Part.Vertex(point))[0] <= gap + NEARLY:
                    continue  # (a rim that stands across the wall, where a round runs into the opening)
                return point
            faces = faces or _Faces(kept, wall)
            if min(faces.corner_depths(point), default=math.inf) > wall + nearly:
                return point
    # and just past the wall, below the part's own faces, there is nothing
    beyond = wall + max(1e-2, 0.02 * wall)
    solid_there = inside_solid.Inside(made, many=True).holds
    for face in kept:
        for point, way in _some_spots(face, True):
            far = point - way * beyond
            if skin.distance(far) < beyond - NEARLY or not solid_there(far, 1e-6, False):
                continue
            faces = faces or _Faces(kept, wall)
            if min(faces.corner_depths(far), default=math.inf) > beyond - NEARLY:
                return far
    return None


def _some_spots(face, ways=False):
    u0, u1, v0, v1 = face.ParameterRange
    found = 0
    for a, b in ((0.5, 0.5), (0.21, 0.23), (0.77, 0.79), (0.24, 0.76), (0.78, 0.22), (0.06, 0.5), (0.94, 0.5), (0.5, 0.06), (0.5, 0.94)):
        u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
        if face.isPartOfDomain(u, v):
            yield (face.valueAt(u, v), face.normalAt(u, v)) if ways else face.valueAt(u, v)
            found += 1
            if found == 3:
                return


def _lies_on(surface, point):
    try:
        return surface.projectPoint(point, "LowerDistance") < NEARLY
    except Exception:
        return False


def shelled(solid, kept, wall):
    """`solid` with a wall `wall` thick inside its faces `kept` (the others are open), one way of making it after the
    other, for the caller to measure. The pieces share faces with each other and with the part, and OpenCASCADE loses its
    way in that at times: it gave a sliver of 0.002 mm3 back, or left two of three pieces in. So what is left is weighed,
    and else they are cut out in another way."""
    whole = solid.Volume
    for walls, hollow in pieces(solid, kept, wall):
        want = whole - sum(piece.Volume for piece in hollow)
        for cut in (lambda: at_once(solid, hollow), lambda: one_by_one(solid, hollow), lambda: as_one(solid, hollow),
                    lambda: merge_faces.refined(walls[0].multiFuse(walls[1:])) if walls else solid.cut(hollow[::-1])):
            try:
                made = cut()
            except Exception:
                continue
            if made.Solids and abs(made.Volume - want) < WEIGHED * whole and made.isValid():
                yield made
                break
