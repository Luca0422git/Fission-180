# SPDX-License-Identifier: LGPL-2.1-or-later
"""Full Round Fillet beyond a straight rib (gap G-45): the round that touches a centre face and
the two side faces beside it, where fillet_sets.full_round_plan's rib (a flat face square between
two parallel walls) is not what is there. Every surface made here is exact.

  planes    three flat faces, leaning or closing in on each other (a drafted rib, a fin that gets
            thinner): balls touching all three planes have their centres on a line and radii that
            grow evenly along it, so the round is a cylinder or a cone
  turned    three faces round one axis (a drafted ring or curved rib): a torus
  band      a flat centre face, or several joined smoothly, of one width between walls square to it
            (a curved rib, a loop's top): the corners' section swept along the wall
  rim       a centre face, or several joined smoothly, square between two flat parallel sides (a
            disc's rim, a handle, a slotted link's outside): the same, along the rim

What lies over the lines where the ball touches the sides comes off, the round goes on. Fusion:
"creates fillets that are tangent to three adjacent faces sets (with one or more faces tangent)"
(Autodesk, Inventor help; Fusion's API FullRoundFilletFaceSet rounds the centre's tangent faces too).
Raises SetError with a plain reason. No Qt.
"""

import math

import FreeCAD as App
import Part

from . import blend, merge_faces, seam_edges
from . import fillet_core as core
from .i18n import tr

TOL = 1e-4  # mm: a tangent point this near a side face is on it
SQUARE = 1e-6  # as a cosine

LOW = (
    tr("The side faces are lower than the round needs, so it would not fit. Full Round is for faces "
    "between tall side faces (the top of a rib or a wall).")
)
ENDS = (
    tr("The end of this face leans or runs at an angle, so the round cannot end there. Round a face "
    "whose ends run straight across it.")
)
STANDS = (
    tr("Something stands on this face, so the round cannot pass under it. Make the full round before "
    "that step.")
)
WIDTH = (
    tr("This face does not keep one width between its two side faces, and they are not flat, so it "
    "cannot be rounded fully here.")
)
KINDS = (
    tr("Full Round cannot follow these faces. It works between flat side faces, between round walls "
    "about one axis, and along a curved rib or rim of one width.")
)


# -- the faces around the centre --------------------------------------------------------------------
def _normal(face, point=None):
    """The outward normal of `face` at `point` (its middle without one)."""
    if point is None:
        u0, u1, v0, v1 = face.ParameterRange
        n = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    else:
        n = face.normalAt(*face.Surface.parameter(App.Vector(point)))
    n = App.Vector(n)
    n.normalize()
    return n


def _middle(edge):
    return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)


def _flat(face):
    from . import flat_faces

    return flat_faces.flat(face)


class Around:
    """The centre faces, and each edge round them with the face beyond it."""

    def __init__(self, shape, names):
        self.shape = shape
        self.names = list(names)
        self.faces = [blend.element(shape, n) for n in names]
        if any(f is None for f in self.faces):
            raise core.SetError(tr("A face of this full round no longer exists. Pick it again."))
        self.border = []  # (edge, name of the face beyond, that face, the centre face)
        for face in self.faces:
            for edge in face.Edges:
                if edge.Length < 1e-7 or seam_edges.is_seam(edge, face):
                    continue
                others = [f for f in blend.faces_of(shape, edge) if not f.isSame(face)]
                if not others or any(f.isSame(c) for f in others for c in self.faces):
                    continue
                name = blend.face_name(shape, others[0])
                self.border.append((edge, name, others[0], face))

    def sides(self):
        """The faces beyond, joined where they run on smoothly: [set of names], longest first."""
        from . import presspull_core

        length = {}
        for edge, name, _face, _center in self.border:
            length[name] = length.get(name, 0.0) + edge.Length
        left, groups = set(length), []
        while left:
            first = min(left)
            group = (set(presspull_core.tangent_chain(self.shape, [first])) & left) | {first}
            left -= group
            groups.append(group)
        groups.sort(key=lambda g: (-sum(length[n] for n in g), min(g)))
        return groups

    def edges_to(self, group):
        return [b for b in self.border if b[1] in group]

    def ends(self, side1, side2):
        return [b for b in self.border if b[1] not in side1 and b[1] not in side2]

    def rises(self, item):
        """True when the face beyond `item`'s edge goes up from the centre face: the part goes
        on there."""
        edge, _name, _face, center = item
        p = _middle(edge)
        n = _normal(center, p)
        out = edge.tangentAt((edge.FirstParameter + edge.LastParameter) / 2.0).cross(n)
        out.normalize()
        step = 1e-3
        if center.isInside(p + out * step, 1e-5, True):
            out = -out
        return self.shape.isInside(p + out * step + n * (0.02 * step), 1e-7, False)


def _on(faces, point):
    """Is `point` on one of the faces (a hole in one counts as the face)."""
    probe = Part.Vertex(point)
    for face in faces:
        if face.distToShape(probe)[0] < TOL:
            return True
        try:
            if len(face.Wires) > 1 and _flat(face):
                if Part.Face(face.OuterWire).distToShape(probe)[0] < TOL:
                    return True
        except Exception:
            pass
    return False


# -- three flat faces: a cylinder or a cone ---------------------------------------------------------
def _solve(rows, right):
    """x with rows[i].dot(x) == right[i] (three rows)."""
    a, b, c = rows
    det = a.dot(b.cross(c))
    if abs(det) < 1e-12:
        return None
    return (b.cross(c) * right[0] + c.cross(a) * right[1] + a.cross(b) * right[2]) * (1.0 / det)


def _half_space(point, normal, size):
    """A box of `size` whose one side is the plane; the material lies against the normal."""
    box = Part.makeBox(2 * size, 2 * size, size, App.Vector(-size, -size, -size))
    foot = App.Vector(point)
    box.Placement = App.Placement(foot, App.Rotation(App.Vector(0, 0, 1), App.Vector(normal)))
    return box


def _planes(around, side1, side2):
    shape, center = around.shape, around.faces[0]
    if len(around.faces) != 1 or not _flat(center):
        return None
    walls = [[b[2] for b in around.edges_to(g)] for g in (side1, side2)]
    if not all(_flat(f) for wall in walls for f in wall):
        return None
    nc = _normal(center)
    normals = [_normal(wall[0]) for wall in walls]
    for wall, n in zip(walls, normals):
        if any(_normal(f).dot(n) < 1 - 1e-9 for f in wall):
            return None
    n1, n2 = normals
    flat1, flat2 = n1 - nc * n1.dot(nc), n2 - nc * n2.dot(nc)
    if min(flat1.Length, flat2.Length) < 0.2 or flat1.normalize().dot(flat2.normalize()) > -0.5:
        return None  # (not on two sides of the face)
    dc = nc.dot(center.Vertexes[0].Point)
    d1, d2 = (n.dot(w[0].Vertexes[0].Point) for n, w in zip(normals, walls))
    along = (n1 - nc).cross(n2 - nc)
    if along.Length < 1e-9:
        return None
    along.normalize()
    grow = -nc.dot(along)  # the ball's radius grows this much a mm
    if grow < 0:
        along, grow = -along, -grow
    points = [p for e in center.Edges for p in e.discretize(9)]
    if any(n.dot(p) > d + TOL for p in points for n, d in ((n1, d1), (n2, d2))):
        raise core.SetError(WIDTH)
    places = [p.dot(along) for p in points]
    low, high = min(places), max(places)
    middle = (low + high) / 2.0
    ball = _solve([n1 - nc, n2 - nc, along], [d1 - dc, d2 - dc, middle])
    if ball is None:
        return None
    radius = dc - nc.dot(ball)

    def ball_at(place):
        t = place - middle
        return ball + along * t, radius + grow * t

    size = 4.0 * center.BoundBox.DiagonalLength + 4.0 * abs(radius) + 10.0
    for place in (low, high):
        if ball_at(place)[1] <= 1e-6:
            raise core.SetError(
                tr("The side faces meet before the end of this face, so the round has no size there.")
            )
    for k in (0.1, 0.25, 0.5, 0.75, 0.9):
        c, r = ball_at(low + (high - low) * k)
        if not all(_on(wall, c + n * r) for wall, n in zip(walls, normals)):
            raise core.SetError(LOW)
        if not _on([center], c + nc * r):
            raise core.SetError(ENDS)

    limits = []  # half spaces that end the round
    for item in around.ends(side1, side2):
        edge, _name, face, _c = item
        up = around.rises(item)
        straight = edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment")
        if straight:
            a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
            out = (b - a).cross(nc)
            out.normalize()
            if (center.CenterOfMass - a).dot(out) > 0:
                out = -out
            if all((p - a).dot(out) < 1e-6 for p in points):
                if not up and _flat(face) and _normal(face).dot(nc) > 1e-9:
                    out = _normal(face)  # it leans out: the round goes on to it
                limits.append((a, out))
                continue
        if up:
            raise core.SetError(STANDS)
    # the round itself, long enough for ends that lean out
    spare = 3.0 * ball_at(high)[1] + 1.0
    a_low, a_high = low - spare, high + spare
    if grow < 1e-9:
        start = ball_at(a_low)[0]
        tool = Part.makeCylinder(radius, a_high - a_low, start, along)
    else:
        # the balls touch the cone r cos(a) from the axis, r sin(a) back from their centres
        lean = grow / math.sqrt(1.0 - grow * grow)
        apex_place = middle - radius / grow
        apex = ball_at(apex_place)[0]
        a_low = max(a_low, apex_place + 1e-4)
        r_low, r_high = (lean * (a - apex_place) for a in (a_low, a_high))
        tool = Part.makeCone(
            r_low, r_high, a_high - a_low, apex + along * (a_low - apex_place), along
        )
    slab = _half_space(center.Vertexes[0].Point, nc, size)  # what lies over the touching lines
    chord = (along + n1 * grow).cross(n1 - n2)  # (the touching lines run to the cone's point)
    chord.normalize()
    cuts = [(ball + n1 * radius, n1), (ball + n2 * radius, n2)]
    cuts.append((ball + n1 * radius, chord if chord.dot(nc) < 0 else -chord))
    cuts.append((ball + along * (a_low - middle), -along))
    cuts.append((ball + along * (a_high - middle), along))
    for point, normal in cuts + limits:
        slab = slab.common(_half_space(point, normal, size))
    under = slab.common(shape).Solids
    if len(under) > 1:  # only what hangs on this face
        slab = Part.makeCompound([s for s in under if s.distToShape(center)[0] < 1e-6])
    return [slab.cut(tool)], (radius if grow < 1e-9 else None), []


# -- the corners' section, swept --------------------------------------------------------------------
def _is_line(edge):
    return edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment")


def _swept(section, edge):
    """`section`, standing at the start of `edge`, taken along it."""
    a, b = edge.FirstParameter, edge.LastParameter
    if _is_line(edge):
        return section.extrude(edge.valueAt(b) - edge.valueAt(a))
    if edge.Curve.TypeId == "Part::GeomCircle":
        # (the parameter's way round, whatever way the circle's own axis points)
        curve = edge.Curve
        axis = App.Vector(curve.Axis)
        if (edge.valueAt(a) - curve.Center).cross(axis).dot(edge.Curve.tangent(a)[0]) > 0:
            axis = -axis
        return section.revolve(curve.Center, axis, math.degrees(b - a))
    solid = Part.Wire([edge]).makePipeShell([section.OuterWire], True, False)
    if solid.isNull() or not solid.isValid():
        raise core.SetError(tr("The round could not be taken along this edge."))
    return solid


def _samples(edge):
    a, b = edge.FirstParameter, edge.LastParameter
    return [edge.valueAt(a + (b - a) * k) for k in (0.03, 0.25, 0.5, 0.75, 0.97)]


def _check_walls(items, walls, across_of, depth_of, width):
    """The round touches both side walls all along."""
    for item in items:
        for p in _samples(item[0]):
            x, y = across_of(item, p), depth_of(item, p)
            foot = y * (width / 2.0)
            if not _on(walls[0], p + foot) or not _on(walls[1], p + x * width + foot):
                raise core.SetError(LOW)


def _band(around, side1, side2):
    """A flat band of one width between walls square to it."""
    if not all(_flat(f) for f in around.faces):
        return None
    n = _normal(around.faces[0])
    if any(_normal(f).dot(n) < 1 - 1e-9 for f in around.faces):
        return None
    runs = [around.edges_to(side1), around.edges_to(side2)]
    for run in runs:
        for item in run:
            if any(abs(_normal(item[2], p).dot(n)) > SQUARE for p in _samples(item[0])):
                return None
    if not all(runs):
        return None
    walls = [[item[2] for item in run] for run in runs]
    # lead with the wall whose edges are simplest (lines and arcs sweep exactly)
    if sum(i[0].Curve.TypeId.startswith("Part::GeomBSpline") for i in runs[0]) > sum(
        i[0].Curve.TypeId.startswith("Part::GeomBSpline") for i in runs[1]
    ):
        runs.reverse()
        walls.reverse()
    other = Part.makeCompound([item[0] for item in runs[1]])
    middle = _middle(runs[0][0][0])
    width = other.distToShape(Part.Vertex(middle))[0]

    def across_of(item, p):
        return -_normal(item[2], p)  # (the wall faces away from the band)

    def depth_of(_item, _p):
        return -n

    for item in runs[0]:
        for p in _samples(item[0])[1:4]:
            q = p + across_of(item, p) * width
            if other.distToShape(Part.Vertex(q))[0] > TOL:
                raise core.SetError(WIDTH)
    for item in around.ends(side1, side2):
        if not around.rises(item) and _normal(item[2], _middle(item[0])).dot(n) > 1e-9:
            raise core.SetError(ENDS)
    _check_walls(runs[0], walls, across_of, depth_of, width)
    ends = around.ends(side1, side2)
    near = Part.makeCompound([item[0] for item in runs[0]])
    for item in ends:
        for p in _samples(item[0]):
            if near.distToShape(Part.Vertex(p))[0] > width + TOL:
                raise core.SetError(WIDTH)
    return _capped(around, runs[0], ends, across_of, n, width)


def _layer(faces, way):
    layers = [f.extrude(way) for f in faces]
    return layers[0] if len(layers) == 1 else layers[0].multiFuse(layers[1:])


def _capped(around, run, ends, across_of, n, width):
    """A band: its layer comes off and a half round swept along the wall goes on. (The two corner
    pieces cut away instead left the round as two faces; swept along a spline they touch along
    the band's middle only nearly, and the kernel's cut left pieces out.)"""
    r = width / 2.0

    def section(item, p):
        x = across_of(item, p)
        a, b = p - n * r, p + x * width - n * r
        arc = Part.Arc(a, p + x * r, b).toShape()
        return Part.Face(Part.Wire([arc, Part.makeLine(b, a)]))

    caps = [
        _swept(section(item, item[0].valueAt(item[0].FirstParameter)), item[0]) for item in run
    ]
    layer = _layer(around.faces, -n * r)
    if ends and not _square_ends(run, ends, across_of, width):
        for item, p, way in _free_ends(run):
            caps.append(section(item, p).extrude(way * (2.0 * width)))
        cap = caps[0].multiFuse(caps[1:])
        caps = cap.common(layer).Solids
    return [layer], r, caps


def _rimmed(run, depth_of, n, width):
    """A rim: a strip as deep as the round comes off and a half round goes on. Along a free curve
    the strip is a hair wider outside and the round rooted a little in the part: their walls
    follow the part's only nearly there."""
    r = width / 2.0
    off, on = [], []
    for item in run:
        p = item[0].valueAt(item[0].FirstParameter)
        x, y = -n, depth_of(item, p)
        a, b = p + y * r, p + x * width + y * r
        hair, deep = (0.0, 0.0) if _exact(item[0]) else (0.02, 0.25 * r)
        outer = [a, p - y * hair, p + x * width - y * hair, b, a]
        off.append(_swept(Part.Face(Part.makePolygon(outer)), item[0]))
        root = [b, b + y * deep, a + y * deep, a] if deep else [b, a]
        arc = Part.Arc(a, p + x * r, b).toShape()
        sides = [Part.makeLine(q, w) for q, w in zip(root, root[1:])]
        section = Part.Face(Part.Wire([arc] + sides))
        on.append(_swept(section, item[0]))
    return off, r, on


def _exact(edge):
    return _is_line(edge) or edge.Curve.TypeId == "Part::GeomCircle"


def _square_ends(run, ends, across_of, width):
    """True when the band's two ends run straight across it: the swept pieces end right."""
    free = _free_ends(run)
    if len(free) != 2 or len(ends) != 2:
        return False
    for item, p, way in free:
        q = p + across_of(item, p) * width
        for edge, _name, _face, _center in ends:
            points = [v.Point for v in edge.Vertexes]
            if _is_line(edge) and all(min((a - b).Length for b in points) < 1e-5 for a in (p, q)):
                break
        else:
            return False
    return True


def _free_ends(run):
    """[(item, end point, the unit way out of the run)] of an open run's two ends."""
    ends = []
    for item in run:
        edge = item[0]
        for t, sign in ((edge.FirstParameter, -1.0), (edge.LastParameter, 1.0)):
            p = edge.valueAt(t)
            shared = 0
            for other in run:
                if other is not item:
                    shared += any((v.Point - p).Length < 1e-6 for v in other[0].Vertexes)
            if not shared and not edge.isClosed():
                way = App.Vector(edge.tangentAt(t)) * sign
                # (tangentAt follows the edge's direction, which may run against its curve)
                step = edge.valueAt(t - sign * 1e-3 * (edge.LastParameter - edge.FirstParameter))
                if way.dot(p - step) < 0:
                    way = -way
                ends.append((item, p, way.normalize()))
    return ends


def _rim(around, side1, side2):
    """A rim of one width square between two flat parallel sides."""
    runs = [around.edges_to(side1), around.edges_to(side2)]
    if not all(runs):
        return None
    walls = [[item[2] for item in run] for run in runs]
    if not all(_flat(f) for wall in walls for f in wall):
        return None
    n = _normal(walls[0][0])
    if any(_normal(f).dot(n) < 1 - 1e-9 for f in walls[0]):
        return None
    if any(_normal(f).dot(n) > -1 + 1e-9 for f in walls[1]):
        return None
    for run in runs:
        for item in run:
            if any(abs(_normal(item[3], p).dot(n)) > SQUARE for p in _samples(item[0])):
                return None
    width = abs((walls[1][0].Vertexes[0].Point - walls[0][0].Vertexes[0].Point).dot(n))

    def across_of(_item, _p):
        return -n

    def depth_of(item, p):
        return -_normal(item[3], p)

    for item in around.ends(side1, side2):
        edge = item[0]
        if not _is_line(edge) or abs(edge.tangentAt(edge.FirstParameter).dot(n)) < 1 - 1e-9:
            raise core.SetError(ENDS)
        p = _middle(edge)
        if not around.rises(item) and _normal(item[2], p).dot(_normal(item[3], p)) > 1e-9:
            raise core.SetError(ENDS)
    _check_walls(runs[0], walls, across_of, depth_of, width)
    for item in runs[0]:
        edge = item[0]
        if edge.Curve.TypeId == "Part::GeomCircle":
            p = edge.valueAt(edge.FirstParameter)
            inward = (edge.Curve.Center - p).dot(depth_of(item, p)) > 0
            if inward and edge.Curve.Radius < width / 2.0 + 1e-6:
                raise core.SetError(
                    tr("This face bends too tightly for a round of half its width ({radius} mm).",
                       radius="%g" % round(width / 2.0, 4))
                )
    return _rimmed(runs[0], depth_of, n, width)


# -- three faces round one axis: a torus -----------------------------------------------------------
def _axis_of(faces):
    for face in faces:
        if face.Surface.TypeId in ("Part::GeomCylinder", "Part::GeomCone"):
            s = face.Surface
            return App.Vector(s.Center), App.Vector(s.Axis).normalize()
    return None


def _round_about(face, center, axis):
    s = face.Surface
    if _flat(face):
        return abs(abs(_normal(face).dot(axis)) - 1.0) < 1e-9
    if s.TypeId not in ("Part::GeomCylinder", "Part::GeomCone"):
        return False
    off = App.Vector(s.Center) - center
    return abs(abs(s.Axis.dot(axis)) - 1.0) < 1e-9 and (off - axis * off.dot(axis)).Length < 1e-6


def _turned(around, side1, side2):
    if len(around.faces) != 1:
        return None
    face = around.faces[0]
    walls = [[b[2] for b in around.edges_to(g)] for g in (side1, side2)]
    found = _axis_of([face] + walls[0] + walls[1])
    if found is None or not all(walls):
        return None
    center, axis = found
    if not all(_round_about(f, center, axis) for f in [face] + walls[0] + walls[1]):
        return None
    if any(len({b[1] for b in around.edges_to(g)}) != 1 for g in (side1, side2)):
        return None
    probe = _middle(around.edges_to(side1)[0][0])
    out = (probe - center) - axis * (probe - center).dot(axis)
    out.normalize()

    def section(f, p):
        """The face's line in the half plane through the axis and `out`: (n, n.dot(line))."""
        rel = p - center
        height = rel.dot(axis)
        away = rel - axis * height
        n = _normal(f, p)
        flat = away * (1.0 / away.Length)
        nr, nz = n.dot(flat), n.dot(axis)
        return nr, nz, nr * away.Length + nz * height

    def point_on(items):
        return _middle(items[0][0])

    e1, e2 = around.edges_to(side1), around.edges_to(side2)
    lines = [
        section(e1[0][2], point_on(e1)),
        section(face, point_on(e1)),
        section(e2[0][2], point_on(e2)),
    ]
    (a1, b1, d1), (a0, b0, d0), (a2, b2, d2) = lines
    m = [[a1 - a0, b1 - b0, d1 - d0], [a2 - a0, b2 - b0, d2 - d0]]
    det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
    if abs(det) < 1e-12:
        return None
    rho = (m[0][2] * m[1][1] - m[0][1] * m[1][2]) / det
    high = (m[0][0] * m[1][2] - m[0][2] * m[1][0]) / det
    r = d0 - a0 * rho - b0 * high
    if r <= 1e-6 or rho <= 1e-6:
        raise core.SetError(LOW)

    # from where to where round the axis
    ends = around.ends(side1, side2)
    if ends:
        if len(ends) != 2:
            raise core.SetError(ENDS)
        for item in ends:
            edge = item[0]
            p, q = edge.Vertexes[0].Point - center, edge.Vertexes[-1].Point - center
            if not _is_line(edge) or abs(p.cross(q).dot(axis)) > 1e-6 * max(1.0, p.Length * q.Length):
                raise core.SetError(ENDS)
            mid = _middle(edge)
            if not around.rises(item) and _normal(item[2], mid).dot(_normal(face, mid)) > 1e-9:
                raise core.SetError(ENDS)
        lead = e1[0][0]
        if len(e1) != 1:
            return None
        start = lead.valueAt(lead.FirstParameter)
        turn = math.degrees(lead.LastParameter - lead.FirstParameter)
        curve_axis = App.Vector(lead.Curve.Axis)
        spin = curve_axis if (start - lead.Curve.Center).cross(
            lead.Curve.tangent(lead.FirstParameter)[0]
        ).dot(curve_axis) > 0 else -curve_axis
        out = (start - center) - axis * (start - center).dot(axis)
        out.normalize()
    else:
        turn, spin = 360.0, axis

    def at(x, z):
        return center + out * x + axis * z

    ball = at(rho, high)

    def meet(l1, l2):
        d = l1[0] * l2[1] - l1[1] * l2[0]
        return at((l1[2] * l2[1] - l1[1] * l2[2]) / d, (l1[0] * l2[2] - l1[2] * l2[0]) / d)

    def touch(line):
        return ball + (out * line[0] + axis * line[1]) * r

    walls_at = App.Rotation(spin, turn / 2.0) if ends else App.Rotation()
    for line, wall in ((lines[0], walls[0]), (lines[2], walls[1])):
        if not _on(wall, center + walls_at.multVec(touch(line) - center)):
            raise core.SetError(LOW)
    t1, t2 = touch(lines[0]), touch(lines[2])
    corners = [t1, meet(lines[0], lines[1]), meet(lines[2], lines[1]), t2, t1]
    layer = Part.Face(Part.makePolygon(corners)).revolve(center, spin, turn)
    cap = Part.Face(Part.Wire([Part.Arc(t1, touch(lines[1]), t2).toShape(), Part.makeLine(t2, t1)]))
    return [layer], r, [cap.revolve(center, spin, turn)]


# -- the way in --------------------------------------------------------------------------------------
WAYS = (_planes, _turned, _band, _rim)


_LAST = []  # [(shape, key, answer)]: the dialog asks for the sides, the size and the round in turn


def cutters(shape, centers, side1, side2):
    key = (tuple(centers), tuple(sorted(side1)), tuple(sorted(side2)))
    for known, its, answer in _LAST:
        if its == key and known.isSame(shape):
            break
    else:
        try:
            answer = _cutters(shape, centers, side1, side2)
        except core.SetError as exc:
            answer = exc
        _LAST.insert(0, (shape, key, answer))
        del _LAST[12:]
    if isinstance(answer, core.SetError):
        raise core.SetError(str(answer))
    return answer


def _cutters(shape, centers, side1, side2):
    """(solids to cut away, the radius or None when it varies, solids to put on after that) of
    the full round of the faces named `centers` between the sides (sets of names)."""
    around = Around(shape, centers)
    reason = None
    for way in WAYS:
        try:
            found = way(around, set(side1), set(side2))
        except core.SetError as exc:
            reason = reason or exc
            continue
        if found is not None and found[0]:
            return found
    raise reason or core.SetError(KINDS)


def centers_of(shape, center, chain):
    """The centre faces: with `chain` the ones that carry on smoothly from it too."""
    if not chain:
        return [center]
    from . import presspull_core

    names = list(presspull_core.tangent_chain(shape, [center]))
    return [center] + [n for n in names if n != center]


def find_sides(shape, center, chain=True):
    """(side face, side face) for a clicked centre face, longest edges first, or SetError with
    the best pair's reason."""
    reason = None
    tried = centers_of(shape, center, chain)
    for centers in [tried] + ([[center]] if len(tried) > 1 else []):
        around = Around(shape, centers)
        groups = around.sides()[:5]
        for i, a in enumerate(groups):
            for b in groups[i + 1 :]:
                try:
                    cutters(shape, centers, a, b)
                except core.SetError as exc:
                    reason = reason or exc
                    continue
                return _beside(around, a, center), _beside(around, b, center)
    raise reason or core.SetError(KINDS)


def _beside(around, group, center):
    """The face of `group` next to the clicked face itself (the step keeps its name)."""
    own = blend.element(around.shape, center)
    near = [b for b in around.edges_to(group) if b[3].isSame(own)] or around.edges_to(group)
    return max(near, key=lambda b: (b[0].Length, b[1]))[1]


def _grown(around, name):
    for group in around.sides():
        if name in group:
            return group
    return {name}


def _found(shape, side1, center, side2, chain):
    tried = centers_of(shape, center, chain)
    reason = None
    for centers in [tried] + ([[center]] if len(tried) > 1 else []):
        around = Around(shape, centers)
        beyond = {b[1] for b in around.border}
        if side1 not in beyond or side2 not in beyond:
            reason = reason or core.SetError(
                tr("The side faces of this full round no longer lie beside it. Pick it again.")
            )
            continue
        try:
            return cutters(shape, centers, _grown(around, side1), _grown(around, side2))
        except core.SetError as exc:
            reason = reason or exc
    raise reason


def used_centers(shape, side1, center, side2, chain=True):
    """The faces the round replaces: the clicked one, and the ones joined to it when they are
    rounded with it."""
    names = centers_of(shape, center, chain)
    if len(names) == 1:
        return names
    try:
        around = Around(shape, names)
        cutters(shape, names, _grown(around, side1), _grown(around, side2))
        return names
    except core.SetError:
        return [center]


def radius(shape, side1, center, side2, chain=True):
    return _found(shape, side1, center, side2, chain)[1]


def build(shape, side1, center, side2, chain=True):
    """`shape` with the centre face replaced by the round."""
    pieces, r, caps = _found(shape, side1, center, side2, chain)
    # a hole through the round stays a hole
    caps = [c if c.cut(shape).Volume < 1e-3 * c.Volume else c.common(shape) for c in caps]
    away = sum(p.common(shape).Volume for p in pieces)
    away -= sum(c.common(p).Volume for c in caps for p in pieces)
    for tolerance in (0.0, 1e-6, 1e-5, 1e-4):
        for one_by_one in (False, True):
            result = shape
            for part in [[p] for p in pieces] if one_by_one else [pieces]:
                result = result.cut(part, tolerance) if tolerance else result.cut(part)
            if caps:
                result = result.fuse(caps, tolerance) if tolerance else result.fuse(caps)
            if len(result.Solids) != len(shape.Solids) or not result.isValid():
                continue
            if abs(shape.Volume - result.Volume - away) < 1e-3 * away:
                return result if caps else _one_round(result)
    raise core.SetError(tr("The kernel could not build this full round."))


def _one_round(result):
    """Cut out, the round is two faces that meet along its top: made one. Only that: a face a
    person split stays split."""
    merged = merge_faces.refined(result, order=("unify", "splitter"), what="full round")  # no-tr (the log)
    return merged if len(merged.Faces) == len(result.Faces) - 1 else result
