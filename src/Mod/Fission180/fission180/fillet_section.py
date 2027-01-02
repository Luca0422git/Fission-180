# SPDX-License-Identifier: LGPL-2.1-or-later
"""A fillet or chamfer built from its cross-section, where OpenCASCADE's own blend gives up.
No Qt.

OpenCASCADE walks a blend along its edge on the two faces and stops where one of them ends
under it: the book's 20 mm chamfer in the inner corner of the Tensegrity Tower's arm was
"limited to 1.79 mm", the spot where the frame's top face narrows to the width of the arm
(wave 7, book parity report). The bevel itself is plain geometry there: a triangle, 20 mm
along each face, swept along the edge. That is what this module builds:

  the section   in the plane across the edge: the corner, 'size 1' along the first face,
                'size 2' along the second; a chamfer joins the two points with a line, a
                fillet with the arc that is tangent to both faces (fillet_core.section).
                The corner point is pushed a hair out of the part (into it for an inside
                corner) so that the tool crosses the part's faces and never lies in them.
  the sweep     along a straight edge between two flat faces: an extrusion. Along a circle
                between a flat face and a cylinder or cone about the same axis (or two of
                those): a revolution. A chain of such edges that run into each other
                smoothly is one tool.
  the ends      an open end is cut off by the flat faces that meet the edge there, on the
                edge's side of each (the wall an outside edge runs into; the side of the
                arm an inside corner ends at).
  the part      an outside (convex) edge: the tool is cut away. An inside (concave) corner:
                the tool is added.

It only builds what is certain: both strips the blend lands on must lie on the edge's own
two faces everywhere (so nothing hangs in the air and nothing is cut that the faces do not
cover), the result must be one sound solid and its volume must have changed by the
section's area times the edge's length, no more. Anything else (other curves, other faces,
corners where picked edges meet, a radius that changes along the edge, an end on a curved
face): None, and the caller refuses as before.

build() is called by fillet_robust for a group of touching edges that OpenCASCADE's own
blend could not build.

overhang() builds the round (or bevel) of inside corners that runs off a face next to its
edge, as Fusion does (Luca, 2026-12-15: rounds on the foot of a prism standing on a
cylinder's top, wider than the 2 mm ledge, are cut flush by the cylinder's wall; Fission 180
refused anything above 1.97 mm). The fill is the same swept section, made long enough past
the edge's ends to reach the faces that end it, then

  corners     where two picked inside corners turn round an outside corner of the faces they
              stand on (the foot of a prism, all round), each fill is cut at the plane
              halving that corner: the two rounds meet in a crease there, as in Fusion's
              picture; where they turn round an inside corner (a pocket's), each runs into
              the other's wall;
  the outline (_trim) where a fill runs past an outside edge of a face it stands on (the
              ledge's rim), what lies outside the face beyond that edge, extended (the whole
              cylinder the wall lies on), and not over the face itself nor in the part, is
              cut off (_past): it ends flush with that face.

and fused with the part; the result is kept only when OpenCASCADE's check of booleans finds
nothing wrong with it (_checked). build() leaves to overhang() a fill that would run past
such an edge (a round that lands on its faces in the middle of the edge can still run past
the ledge's rim at the edge's ends: Luca's prism at 3.59 mm hung 0.2 mm3 out in the air).

extension() is the other way to the same blend, tried first by fillet_robust._overhang: the
face the blend runs off is made longer past its rim (a plate under its plane, outside the
face beyond the rim, near the picked edges), OpenCASCADE's one run builds the blend there,
with its own corners (also where an outside edge is picked with the inside corners), and
cut_back() takes the plate and everything past the outline away again. Where both build,
they give the same solid to a millionth (Fission180Tests/headless/fillet_overhang_check.py).

Only inside corners: a round on an outside edge that runs off a face would eat that face
(a box's edge rounded deeper than the box is high), which Fusion refuses too and which
Fission 180 holds at the largest size that fits (Luca's decision, scenario limits_fillet).
"""

import functools
import math

from . import blend, edge_faces, edge_kind, fillet_core, flat_faces
from . import merge_faces
from .i18n import tr

TOL = 1e-6
ANGLE_TOL = math.radians(0.05)
ON_FACE = 1e-5  # a landing point is on its face when it is this near (mm)
ACROSS = (0.02, 0.35, 0.7, 1.0)  # where along the strip's width it is probed
ALONG = 7  # and at how many places along the edge


def _unit(vector):
    length = vector.Length
    if length < 1e-12:
        return None
    return vector * (1.0 / length)


# (flat whatever surface OpenCASCADE gave the face: flat_faces, Luca's tapered prism 2026-12-18)
_plane_of = flat_faces.plane_of
flat = flat_faces.flat


def _axis_of(face):
    """(point, unit direction) of a flat face's normal line / a cylinder's or cone's axis,
    with the kind ("plane", "cylinder", "cone"), or None."""
    surface = face.Surface
    name = surface.__class__.__name__
    try:
        if name == "Cylinder":
            return "cylinder", surface.Center, _unit(surface.Axis)
        if name == "Cone":
            return "cone", surface.Center, _unit(surface.Axis)
        plane = _plane_of(face)
        if plane is not None:
            return "plane", plane.Position, _unit(plane.Axis)
    except Exception:
        return None
    return None


def _about(face, center, axis):
    """True when `face` is turned about the line (center, axis): a plane across it, a
    cylinder or cone around it."""
    found = _axis_of(face)
    if found is None:
        return False
    kind, point, direction = found
    if direction is None or abs(abs(direction.dot(axis)) - 1.0) > 1e-9:
        return False
    if kind == "plane":
        return True
    offset = point - center
    return (offset - axis * offset.dot(axis)).Length < 1e-6


SURFACE_WORDS = {
    "Cylinder": tr("a cylinder", about="a kind of face"),
    "Cone": tr("a cone", about="a kind of face"),
    "Sphere": tr("a sphere", about="a kind of face"),
    "Toroid": tr("a torus", about="a kind of face"),
    "SurfaceOfRevolution": tr("a turned (revolved) surface", about="a kind of face"),
    "SurfaceOfExtrusion": tr("an extruded curve", about="a kind of face"),
    "OffsetSurface": tr("an offset surface", about="a kind of face"),
}
CURVE_WORDS = {
    "Ellipse": tr("it is an ellipse, not a straight line or a circle"),
    "Hyperbola": tr("it is a hyperbola, not a straight line or a circle"),
    "Parabola": tr("it is a parabola, not a straight line or a circle"),
    "OffsetCurve": tr("it is an offset curve, not a straight line or a circle"),
}


def _surface_words(face):
    name = face.Surface.__class__.__name__
    return SURFACE_WORDS.get(name, tr("a freeform (spline) surface", about="a kind of face"))


class Why(str):
    """A reason asymmetric() gives ("shape", "corner", ...), with `detail`: the words that say
    what of these edges stops it (None: no more to say)."""

    detail = None


def _why(kind, detail=None):
    out = Why(kind)
    out.detail = detail
    return out


class _Piece:
    """One edge of the group: what it is swept along and its section. `why`: what keeps it
    from being swept (words for the dialog), None when it can be."""

    def __init__(self, shape, item, edges=None):
        self.index, self.a, self.b = item
        self.edge = (edges if edges is not None else shape.Edges)[self.index - 1]
        self.ok = False
        self.frame = None
        self.why = tr("it does not lie between two faces")
        self.faces = blend.faces_of(shape, self.edge)
        if len(self.faces) != 2:
            return
        self.why = tr("its two faces meet smoothly there, with no corner to round")
        self.frame = blend.frame(shape, self.edge, self.faces)
        if self.frame is None:
            return
        curve = self.edge.Curve
        name = curve.__class__.__name__
        if name != "Line" and edge_kind.is_straight(self.edge):
            name = "Line"  # (a straight B-spline: a tapered extrude's upright edge)
        first, last = self.edge.FirstParameter, self.edge.LastParameter
        self.start, self.end = self.edge.valueAt(first), self.edge.valueAt(last)
        self.closed = False
        if name == "Line":
            bent = [f for f in self.faces if not flat(f)]
            if bent:
                self.why = tr("it is straight but runs along a curved face ({surface})", surface=_surface_words(
                    bent[0]
                ))
                return
            self.kind = "line"
            self.direction = _unit(self.end - self.start)
            self.why = tr("it has no length")
            if self.direction is None:
                return
            self.length = (self.end - self.start).Length
        elif name == "Circle":
            self.center, self.axis = curve.Center, _unit(curve.Axis)
            self.why = tr("it has no axis")
            if self.axis is None:
                return
            off = [f for f in self.faces if not _about(f, self.center, self.axis)]
            if off:
                if flat(off[0]) or _axis_of(off[0]) is not None:
                    self.why = (
                        tr("it is a circle but a face along it is not turned round the circle's "
                        "own axis")
                    )
                else:
                    self.why = tr("it is a circle but runs along {surface}", surface=_surface_words(off[0]))
                return
            self.kind = "circle"
            self.angle = last - first
            self.closed = abs(self.angle - 2.0 * math.pi) < 1e-9
            self.length = self.angle * curve.Radius
            # the edge runs with the parameter: about +axis
            self.out_start = _unit(self.axis.cross(self.start - self.center)) * -1.0
            self.out_end = _unit(self.axis.cross(self.end - self.center))
        else:
            self.why = CURVE_WORDS.get(
                name, tr("it is a freeform (spline) curve, not a straight line or a circle")
            )
            return
        if self.kind == "line":
            self.out_start, self.out_end = self.direction * -1.0, self.direction
        self.ok = True
        self.why = None

    def marks(self, kind):
        """The section's points across the middle of the edge (blend.frame's place):
        {"p1", "p2": where the blend lands on the two faces, "middle" (fillet), "area"},
        or None."""
        frame = self.frame
        u1, u2 = frame["into"]
        point = frame["point"]
        try:
            flat = fillet_core.section(kind, frame["gamma"], self.a, self.b)
        except fillet_core.SetError:
            return None
        # the 2D section has the corner at (0, 0), face 1 along +x, face 2 at gamma
        # (fillet_core.section): 3D = corner + x * u1 + y * (the direction across u1,
        # in the section's plane, on face 2's side)
        across = _unit(u2 - u1 * u2.dot(u1))
        if across is None:
            return None

        def at(xy):
            return point + u1 * xy[0] + across * xy[1]

        found = {"p1": at(flat["p1"]), "p2": at(flat["p2"]), "area": flat["area"]}
        if kind in ("fillet", "conic"):
            found["middle"] = at(flat["middle"])
        if kind == "conic":
            found["weight"] = flat["weight"]
            ellipse = fillet_core.conic_ellipse(frame["gamma"], self.a, self.b)
            mx, my = ellipse["major"]
            found["ellipse"] = (
                at(ellipse["center"]),
                u1 * mx + across * my,
                u1 * -my + across * mx,
                ellipse["a"],
                ellipse["b"],
            )
        return found

    def section(self, kind, hair):
        """(face, area, landing points) of the section across the middle of the edge, or
        None. `hair`: how far the corner point is pushed out of (into) the part."""
        import Part

        marks = self.marks(kind)
        if marks is None:
            return None
        frame = self.frame
        n1, n2 = frame["normals"]
        push = _unit(n1 + n2)
        if push is None:
            return None
        corner = frame["point"] + push * (hair if frame["convex"] else -hair)
        p1, p2 = marks["p1"], marks["p2"]
        try:
            if kind == "fillet":
                edges = [
                    Part.makeLine(corner, p1),
                    Part.Arc(p1, marks["middle"], p2).toShape(),
                    Part.makeLine(p2, corner),
                ]
            elif kind == "conic":
                edges = [
                    Part.makeLine(corner, p1),
                    _conic_edge(p1, marks["middle"], p2, marks["ellipse"]),
                    Part.makeLine(p2, corner),
                ]
            else:
                edges = [
                    Part.makeLine(corner, p1),
                    Part.makeLine(p1, p2),
                    Part.makeLine(p2, corner),
                ]
            face = Part.Face(Part.Wire(edges))
        except Exception:
            return None
        return face, marks["area"], (p1, p2)

    def tool(self, kind, hair, before, after):
        """The swept section, `before` / `after` longer than the edge at its two ends (mm
        for a line, radians for a circle), with the section's area. None when it cannot
        be made."""
        made = self.section(kind, hair)
        if made is None:
            return None
        face, area, _landing = made
        try:
            if self.kind == "line":
                half = self.length / 2.0
                face.translate(self.direction * -(half + before))
                solid = face.extrude(self.direction * (self.length + before + after))
            elif self.closed:
                solid = face.revolve(self.center, self.axis, 360.0)
            else:
                face.rotate(self.center, self.axis, -math.degrees(self.angle / 2.0 + before))
                solid = face.revolve(
                    self.center, self.axis, math.degrees(self.angle + before + after)
                )
        except Exception:
            return None
        if solid is None or solid.isNull() or not solid.Solids:
            return None
        return solid, area

    def tool_at(self, kind, hair, margin, start, angle):
        """tool()'s part round one open end of a circle's arc (`start`, else its end): from `margin` past it to
        `angle` (radians) along the edge. None when it cannot be made."""
        rest = angle - self.angle
        made = self.tool(kind, hair, *((margin, rest) if start else (rest, margin)))
        return made and made[0]

    def covered(self, tool, places=10):
        """True when `tool` holds the edge from one end to the other: a round that leaves out a piece of its edge is a
        sound solid all the same, and nothing else would say so."""
        point = self.frame["point"]
        return all(
            tool.isInside(self._moved(point, (k + 0.5) / places - 0.5), 1e-7, False)
            for k in range(places)
        )

    def landing(self, kind, along=ALONG, across=ACROSS):
        """Points on the two strips the blend lands on, each with its face (0 / 1):
        `along` places along the edge, at the fractions `across` of the strip's width."""
        marks = self.marks(kind)
        if marks is None:
            return None
        corner = self.frame["point"]
        points = []
        for which, far in ((0, marks["p1"]), (1, marks["p2"])):
            for part in across:
                spot = corner + (far - corner) * part
                for k in range(along):
                    fraction = (k + 0.5) / along - 0.5  # -0.5 .. 0.5 along the edge
                    points.append((which, self._moved(spot, fraction)))
        return points

    def _moved(self, point, fraction):
        if self.kind == "line":
            return point + self.direction * (self.length * fraction)
        import FreeCAD as App

        turn = App.Rotation(self.axis, math.degrees(self.angle * fraction))
        return self.center + turn.multVec(point - self.center)


def sweeps(shape, index, edges=None):
    """True when asymmetric() can sweep its section along edge `index` of `shape`: the edge's
    kind and faces (_Piece), not its ends nor its size."""
    try:
        return _Piece(shape, (index, 1.0, 1.0), edges).ok
    except Exception:
        return False


def _conic_edge(p1, middle, p2, ellipse):
    """The Asymmetric round's curve from p1 through `middle` to p2: an arc of the ellipse
    (center, major and minor direction, half axes a >= b) fillet_core.conic_ellipse gives, a
    circle's arc when a = b. (Not the same curve as a B-spline: OpenCASCADE's check of
    booleans gave up on a swept rational Bezier curve, and integrates the volume of a solid
    swept from a rational B-spline only to about 1e-5; an ellipse's it integrates exactly.)"""
    import Part

    center, major, minor, a, b = ellipse
    if a - b <= 1e-9 * max(a, 1.0):
        return Part.Arc(p1, middle, p2).toShape()
    curve = Part.Ellipse(center + major * a, center + minor * b, center)
    t1, tm, t2 = (curve.parameter(p) % (2.0 * math.pi) for p in (p1, middle, p2))
    if (tm - t1) % (2.0 * math.pi) > (t2 - t1) % (2.0 * math.pi):
        t1, t2 = t2, t1  # the other way round passes the middle
    if t2 < t1:
        t2 += 2.0 * math.pi
    return Part.ArcOfEllipse(curve, t1, t2).toShape()


def _joined(pieces):
    """The pieces in the order they run into each other, each with (free start?, free
    end?), or None when they are not one smooth chain. A closed circle is a chain of one."""
    if len(pieces) == 1:
        piece = pieces[0]
        return [(piece, not piece.closed, not piece.closed)]
    ends = []  # (point, outward direction, piece, "start" / "end")
    for piece in pieces:
        if piece.closed:
            return None
        ends.append((piece.start, piece.out_start, piece, "start"))
        ends.append((piece.end, piece.out_end, piece, "end"))
    free = {(id(p), s): True for _pt, _d, p, s in ends}
    for i, (point, out, piece, side) in enumerate(ends):
        partners = [
            other
            for j, other in enumerate(ends)
            if j != i and (other[0] - point).Length < TOL and other[2] is not piece
        ]
        if not partners:
            continue
        if len(partners) > 1:
            return None  # three picked edges at one point: a corner patch, not a sweep
        other = partners[0]
        if out.getAngle(other[1] * -1.0) > ANGLE_TOL:
            return None  # a real corner between two picked edges
        free[(id(piece), side)] = False
    if sum(1 for value in free.values() if value) not in (0, 2):
        return None
    return [(p, free[(id(p), "start")], free[(id(p), "end")]) for p in pieces]


def _same_sections(kind, chain):
    """True when, wherever two pieces of the chain meet, their sections meet the two faces
    in the same two points (the same corner angle, the sizes on the same sides)."""
    if len(chain) < 2:
        return True
    ends = []  # (the piece, the chain point, the two landing points there)
    for piece, _fs, _fe in chain:
        marks = piece.marks(kind)
        if marks is None:
            return False
        landing = (marks["p1"], marks["p2"])
        for point, fraction in ((piece.start, -0.5), (piece.end, 0.5)):
            ends.append((piece, point, [piece._moved(p, fraction) for p in landing]))
    for i, (piece, point, landing) in enumerate(ends):
        for other, other_point, other_landing in ends[i + 1 :]:
            if other is piece or (other_point - point).Length > TOL:
                continue
            for spot in landing:
                if min((spot - o).Length for o in other_landing) > 1e-6:
                    return False
    return True


def _end_faces(shape, point, own):
    """The faces of `shape` that meet at `point`, without the edge's own two."""
    found = []
    for face in shape.Faces:
        if any(face.isSame(o) for o in own):
            continue
        try:
            if any((v.Point - point).Length < TOL for v in face.Vertexes):
                found.append(face)
        except Exception:
            continue
    return found


def _half_space(point, normal, size):
    """A block of side `size` whose one face lies in the plane through `point` across
    `normal`, on the side `normal` points AWAY from."""
    import FreeCAD as App
    import Part

    box = Part.makeBox(size, size, size, App.Vector(-size / 2.0, -size / 2.0, -size))
    box.Placement = App.Placement(point, App.Rotation(App.Vector(0, 0, 1), normal))
    return box


def _comes_back(piece, point, out, normal):
    """The angle (radians) along a circle's arc from its open end `point` (left along `out`) to where the arc comes back
    through the plane there across `normal`, or None when it does not: three quarters round a box's corner run through
    the plane of the wall they end on once more, half way."""
    if piece.kind != "circle":
        return None
    arm = point - piece.center
    angle = 2.0 * math.atan2(-arm.Length * normal.dot(out), normal.dot(arm)) % (2.0 * math.pi)
    return angle if 1e-6 < angle < piece.angle - 1e-6 else None


def _ended(tool, piece, start, normal, size, near):
    """`tool`, swept along `piece`, cut off at the edge's open end (its `start`, else its end) by the plane there across
    `normal`: what `normal` points to is gone. `near(angle)`: the tool's part from that end on, `angle` along the arc.
    """
    point, out = (piece.start, piece.out_start) if start else (piece.end, piece.out_end)
    again = _comes_back(piece, point, out, normal)
    if again is None:
        return tool.common(_half_space(point, normal, size))
    # the plane ends the tool here only: all beyond it was two thirds of the round, which stayed sharp
    beyond = near(again / 2.0).common(_half_space(point, normal * -1.0, size))
    return tool.cut(beyond) if beyond.Solids else tool


def _walls(shape, piece, start):
    """The ways out of the flat faces an open end of the edge runs into (its `start`, else its end), each turned the
    way the edge leaves. None when there is none, or a curved face."""
    point, out = (piece.start, piece.out_start) if start else (piece.end, piece.out_end)
    found = []
    for face in _end_faces(shape, point, piece.faces):
        if not flat(face):
            return None
        try:
            u, v = face.Surface.parameter(point)
            normal = _unit(face.normalAt(u, v))
        except Exception:
            return None
        if normal is None:
            return None
        along = normal.dot(out)
        if abs(along) < math.sin(math.radians(1.0)):
            continue  # the edge runs along this face: it does not end the blend
        found.append(normal if along > 0 else normal * -1.0)
    return found or None


def _far_enough(piece, kind, hair, start, walls, margin, most):
    """`margin` (mm, radians round a circle), or as many times it as the swept section needs to be past the `walls` of
    an open end as a whole; None when `most` does not do. Where a wall slants away from the edge, a tool that ends too
    soon leaves a sliver of the corner standing, and that is a sound solid too."""
    marks, frame = piece.marks(kind), piece.frame
    push = _unit(frame["normals"][0] + frame["normals"][1])
    if marks is None or push is None:
        return None
    point = piece.start if start else piece.end
    corner = frame["point"] + push * (hair if frame["convex"] else -hair)
    steps = 8
    spots = [
        corner + (marks["p1"] - corner) * (i / steps) + (marks["p2"] - corner) * (j / steps)
        for i in range(steps + 1)
        for j in range(steps + 1 - i)
    ]
    whole = piece.angle if piece.kind == "circle" else piece.length
    while margin <= most * (1.0 + 1e-9):
        turn = (0.5 + margin / whole) * (-1.0 if start else 1.0)
        there = [piece._moved(spot, turn) - point for spot in spots]
        if all(any(spot.dot(wall) > -1e-7 for wall in walls) for spot in there):
            return margin
        if margin >= most:
            break
        margin = min(margin * 2.0, most)
    return None


def _clip(tool, piece, start, walls, size, near):
    """`tool` cut off at an open end of the edge (_ended) by its `walls` (_walls), or None."""
    for wall in walls or ():
        try:
            tool = _ended(tool, piece, start, wall, size, near)
        except Exception:
            return None
        if tool.isNull() or not tool.Solids:
            return None
    return tool


def _lands(piece, kind):
    """True when both strips the blend lands on lie on the edge's own two faces."""
    import Part

    points = piece.landing(kind)
    if not points:
        return False
    for which, point in points:
        try:
            if piece.faces[which].distToShape(Part.Vertex(point))[0] > ON_FACE:
                return False
        except Exception:
            return False
    return True


def _clearly_on(piece, which, point):
    """True when `point`, straight across from the middle of the piece's edge into its flat face
    `which`, is on that face for certain: no other edge of the face comes near the way there.
    Only looked at for a face with many edges, where measuring the distance to the face takes
    14 ms (six points for each of 320 holes' edges: 26 s before a chamfer was begun). False:
    not certain, measure it."""
    known = edge_faces.big(piece.faces[which])
    if known is None or known.surface.__class__.__name__ != "Plane":
        return False
    start, into = piece.frame["point"], piece.frame["into"][which]
    way = point - start
    if way.dot(into) <= 0 or way.cross(into).Length > 1e-7 * max(1.0, way.Length):
        return False
    if piece.kind == "circle":
        # out of the circle, the way never meets it again (into a round face it would)
        if (start - piece.center).dot(into) <= 0:
            return False
    elif piece.kind != "line":
        return False
    x0, x1 = min(start.x, point.x), max(start.x, point.x)
    y0, y1 = min(start.y, point.y), max(start.y, point.y)
    z0, z1 = min(start.z, point.z), max(start.z, point.z)
    for edge, box in known.boxes():
        if x1 < box[0] or x0 > box[1] or y1 < box[2] or y0 > box[3] or z1 < box[4] or z0 > box[5]:
            continue
        if not edge.isSame(piece.edge):
            return False
    return True


def misses(kind, shape, item, edges=None):
    """True when it is certain that the blend of `item` ((edge index, size 1, size 2)) has
    nowhere to land: across the middle of the edge, a point of the strip it would cover
    lies off the edge's face, and the face ends there in a sharp edge (the rim of a hole,
    a wall, the face's end). OpenCASCADE builds no such blend, and takes seconds to say so
    (or to hand back a solid that is not one); nor does build(). False whenever that is
    not certain: other curves and faces than build()'s, a face that goes on smoothly."""
    import Part

    if kind == "fillet" and abs(item[1] - item[2]) > 1e-12:
        return False
    try:
        piece = _Piece(shape, item, edges)
        if not piece.ok:
            return False
        points = piece.landing(kind, along=1, across=(0.35, 0.7, 1.0))
        if not points:
            return False
        for which, point in points:
            face = piece.faces[which]
            if _clearly_on(piece, which, point):
                continue
            vertex = Part.Vertex(point)
            if face.distToShape(vertex)[0] <= ON_FACE:
                continue
            nearest = None
            for edge in face.Edges:
                gap = edge.distToShape(vertex)[0]
                if nearest is None or gap < nearest[0]:
                    nearest = (gap, edge)
            if nearest is not None and blend.frame(shape, nearest[1]) is not None:
                return True
    except Exception:
        return False
    return False


def _splits(shape):
    """True when the part has faces an earlier step left split on purpose or not: then
    nothing is merged here either."""
    try:
        from . import merge_faces

        # (on a copy: removeSplitter changes the edges its input shares with its result)
        return len(merge_faces.splitter(shape).Faces) < len(shape.Faces)
    except Exception:
        return True


def build(kind, shape, items):
    """`shape` with the fillet / chamfer of `items` ((edge index, size 1, size 2): one group
    of touching edges) built from its swept section, or None when this is not a case for
    it (see the module's text)."""
    if not items:
        return None
    if kind == "fillet" and any(abs(a - b) > 1e-12 for _i, a, b in items):
        return None
    every = shape.Edges
    pieces = [_Piece(shape, item, every) for item in items]
    if not all(p.ok for p in pieces):
        return None
    if len({p.frame["convex"] for p in pieces}) != 1:
        return None
    chain = _joined(pieces)
    if chain is None or not _same_sections(kind, chain):
        return None
    if not all(_lands(piece, kind) for piece in pieces):
        return None
    convex = pieces[0].frame["convex"]
    size = max(max(p.a, p.b) for p in pieces)
    hair = max(0.01, min(0.05, 0.01 * size))
    reach = 4.0 * (shape.BoundBox.DiagonalLength + size) + 10.0
    tool, expected = None, 0.0
    for piece, free_start, free_end in chain:
        if piece.kind == "line":
            margin, most = size + 1.0, reach
        else:
            # a little further round, never past the other end
            most = (2.0 * math.pi - piece.angle) / 3.0
            margin = min(math.radians(10.0), most)
        margins, walls = [], []
        for start, free in ((True, free_start), (False, free_end)):
            walls.append(_walls(shape, piece, start) if free else [])
            if walls[-1] is None:
                return None
            margins.append(
                _far_enough(piece, kind, hair, start, walls[-1], margin, most) if free else 0.0
            )
            if margins[-1] is None:
                return None
        made = piece.tool(kind, hair, *margins)
        if made is None:
            return None
        solid, area = made
        for start, ending, past in zip((True, False), walls, margins):
            near = functools.partial(piece.tool_at, kind, hair, past, start)
            solid = _clip(solid, piece, start, ending, reach, near)
            if solid is None:
                return None
        if not piece.covered(solid):
            return None
        expected += area * piece.length
        try:
            tool = solid if tool is None else tool.fuse(solid)
        except Exception:
            return None
    if not convex and _past_outline(shape, pieces, tool, reach):
        # its strips lie on the faces where they were probed, but past the rim of a ledge at
        # the edge's ends the fill would hang in the air (Luca's prism at 3.59 mm: 0.2 mm3
        # outside the cylinder): that is overhang()'s, cut flush there
        return None
    try:
        result = shape.cut(tool) if convex else shape.fuse(tool)
    except Exception:
        return None
    if result is None or result.isNull() or not result.Solids:
        return None
    if not convex and not _splits(shape):
        try:
            tidy = merge_faces.refined(result)
            if not tidy.isNull() and tidy.Solids and tidy.isValid():
                result = tidy
        except Exception:
            pass
    try:
        change = result.Volume - shape.Volume
    except Exception:
        return None
    if convex:
        change = -change
    # the section's area times the edge's length (exact for a straight edge; a circle's
    # section sweeps a little more or less than its corner does, and the ends may be cut
    # at a slant): the right sign and never much more
    if change <= 0 or change > expected * 1.5 + 1e-6:
        return None
    return result


# -- a round that runs off a face next to its edge (overhang) -----------------------------------
SLANT = math.sin(math.radians(1.0))  # an end face this near to running along the edge: none
NEAR_RIM = 3.0  # extension(): rims this many sizes (+ 1 mm) from a mixed corner: made longer


def _normal_at(face, point):
    try:
        u, v = face.Surface.parameter(point)
        return _unit(face.normalAt(u, v))
    except Exception:
        return None


def _extent(piece, kind):
    """How far from the corner the section reaches (mm): its farther landing point."""
    marks = piece.marks(kind)
    if marks is None:
        return None
    corner = piece.frame["point"]
    return max((marks["p1"] - corner).Length, (marks["p2"] - corner).Length)


def _side_of(piece, other):
    """(the face `piece` and `other` both stand on, `piece`'s other face), or None."""
    for i, face in enumerate(piece.faces):
        if any(face.isSame(o) for o in other.faces):
            return face, piece.faces[1 - i]
    return None


def _same_at(kind, piece, point, other):
    """True when `piece` and `other` land on the same two points where they meet at `point`
    (a chain that goes on smoothly: the same corner angle, the sizes on the same sides)."""
    found = []
    for one in (piece, other):
        marks = one.marks(kind)
        if marks is None:
            return False
        fraction = -0.5 if (one.start - point).Length < TOL else 0.5
        found.append([one._moved(marks[k], fraction) for k in ("p1", "p2")])
    return all(min((p - q).Length for q in found[1]) <= 1e-6 for p in found[0])


def _size_on(piece, face):
    """The size of `piece`'s section on its face `face` (a: on its first face, b: on the
    other)."""
    return piece.a if piece.faces[0].isSame(face) else piece.b


def _meets_many(piece, point, out, partners):
    """How an Asymmetric round ends where three or more picked edges meet at `point`:
    ("through",) when all are outside edges (a box's corner: each round runs on past the
    corner, and what they take away together makes it, asymmetric()); ("free",) when all are
    inside corners round a pocket's corner (each runs into the others' walls); None otherwise
    (outside edges with inside corners, an edge that goes on smoothly from another, a corner
    round an outside corner of the faces they stand on)."""
    convex = piece.frame["convex"]
    for _point, other_out, other, _side in partners:
        if other.frame["convex"] != convex:
            return None
        if out.getAngle(other_out * -1.0) <= ANGLE_TOL:
            return None
    if convex:
        return ("through",)
    for _point, other_out, other, _side in partners:
        mine = _side_of(piece, other)
        if mine is None:
            return None
        normal = _normal_at(mine[1], point)
        if normal is None or normal.dot(other_out * -1.0) < -1e-9:
            return None  # (the other's face does not stand in this one's way)
    return ("free",)


def _corners(kind, pieces, square=()):
    """How each open end of each piece ends: {(id(piece), "start" / "end"): how}, how being
    ("free",)    cut by the faces that meet there (the side of an unpicked edge, a wall);
    ("joined",)  the next picked edge goes on smoothly from here: not lengthened;
    ("mitre", n) two picked inside corners turn round an outside corner of the faces they
                 stand on (a prism's foot, all round), or (Asymmetric only) two picked
                 outside edges meet (a box's or a triangle's top corner, the inner corner of
                 an L's top): cut at the plane halving that corner (`n`: _half_space's
                 normal), where the two rounds meet;
    ("square",)  an end at one of the points `square` (Tangent Chain off: an unpicked edge
                 goes on smoothly there): cut square to the edge;
    ("through",) (Asymmetric only) picked outside edges meet there in a way a mitre cannot
                 make (three or more at a box's corner, two whose sections are not mirror
                 images there, a curved edge): the round runs on past the corner and the
                 rounds meet where their surfaces cross (asymmetric() checks that nothing
                 past the faces that end it is part of the part);
    and where picked inside corners turn round an inside corner of their faces (a pocket's,
    two or three of them), each is "free": it runs into the others' walls. None when they
    meet another way (an outside edge and an inside corner, three at a point other than
    the ways above, no face in common, rounds of two sizes or on two corner angles at an
    inside mitre, a curved edge there). An Asymmetric round ("conic") may have two sizes at
    a mitre when the two sections are mirror images there (the same size on the face both
    stand on)."""
    conic = kind == "conic"
    ends = []
    for piece in pieces:
        if not piece.closed:
            ends.append((piece.start, piece.out_start, piece, "start"))
            ends.append((piece.end, piece.out_end, piece, "end"))
    plan = {}
    for i, (point, out, piece, side) in enumerate(ends):
        partners = [
            other
            for j, other in enumerate(ends)
            if j != i and other[2] is not piece and (other[0] - point).Length < TOL
        ]
        if not partners:
            if any((point - q).Length < TOL for q in square):
                plan[(id(piece), side)] = ("square",)
            else:
                plan[(id(piece), side)] = ("free",)
            continue
        if len(partners) > 1:
            # three picked edges at one point: a corner patch, not a sweep, but for an
            # Asymmetric round at a box's or a pocket's corner (_meets_many)
            how = _meets_many(piece, point, out, partners) if conic else None
            if how is None:
                return None
            plan[(id(piece), side)] = how
            continue
        _point, other_out, other, _side = partners[0]
        if piece.frame["convex"] != other.frame["convex"]:
            return None  # an outside edge and an inside corner: no sweep makes that corner
        if out.getAngle(other_out * -1.0) <= ANGLE_TOL:
            if not _same_at(kind, piece, point, other):
                return None
            plan[(id(piece), side)] = ("joined",)
            continue
        # two outside edges of an Asymmetric set that a mitre cannot join run on through
        # the corner (the same for both: the tests below read the two the same way)
        through = ("through",) if conic and piece.frame["convex"] else None
        mine, theirs = _side_of(piece, other), _side_of(other, piece)
        if mine is None or theirs is None:
            if through:
                plan[(id(piece), side)] = through
                continue
            return None
        n_mine, n_theirs = _normal_at(mine[1], point), _normal_at(theirs[1], point)
        if n_mine is None or n_theirs is None:
            return None
        if not piece.frame["convex"] and n_mine.dot(other_out * -1.0) >= -1e-9:
            plan[(id(piece), side)] = ("free",)  # the other's face stands in this one's way
            continue
        if (
            piece.kind != "line"
            or other.kind != "line"
            or abs(piece.frame["gamma"] - other.frame["gamma"]) > ANGLE_TOL
        ):
            # (the two rounds would not meet in that plane: a step)
            if through:
                plan[(id(piece), side)] = through
                continue
            return None
        if kind == "conic":
            shared = mine[0]
            if (
                abs(_size_on(piece, shared) - _size_on(other, shared)) > 1e-9
                or abs(_size_on(piece, mine[1]) - _size_on(other, theirs[1])) > 1e-9
            ):
                if through:
                    plan[(id(piece), side)] = through
                    continue
                return None  # (a step where they meet)
            # the plane halving the angle between the two edges, this one's side kept
            # (outside edges round any corner: what each takes away meets there)
            halving = _unit(out - other_out)
            if halving is None:
                return None
            plan[(id(piece), side)] = ("mitre", halving)
            continue
        if len({round(s, 9) for s in (piece.a, piece.b, other.a, other.b)}) != 1:
            return None  # (the two rounds would not meet in that plane: a step)
        # d(mine) >= d(theirs): this one's side of the plane halving the corner
        halving = _unit(n_mine - n_theirs)
        if halving is None:
            return None
        plan[(id(piece), side)] = ("mitre", halving * -1.0)
    return plan


def _margin(shape, piece, point, out, how, extent):
    """How much longer than the edge its fill is made at the end `point` (mm), so that the
    planes that end it there cut it all the way across; None when nothing ends it."""
    if how[0] == "joined":
        return 0.0
    if how[0] == "mitre":
        normals = [how[1]]
    elif how[0] == "square":
        normals = [out]
    else:
        normals = []
        for face in _end_faces(shape, point, piece.faces):
            if not flat(face):
                return None
            normal = _normal_at(face, point)
            if normal is None:
                return None
            normals.append(normal)
    slants = [abs(n.dot(out)) for n in normals if abs(n.dot(out)) >= SLANT]
    if not slants:
        return None
    return extent / min(slants) + 1.0


def _lands_somewhere(piece, kind):
    """True when, across the middle of the edge, the blend lands on at least one of its two
    faces (a round that would stand on neither face is not built: it would hang off both)."""
    import Part

    marks = piece.marks(kind)
    if marks is None:
        return False
    for which, key in ((0, "p1"), (1, "p2")):
        try:
            if piece.faces[which].distToShape(Part.Vertex(marks[key]))[0] <= ON_FACE:
                return True
        except Exception:
            continue
    return False


def _outline(face, reach):
    """(solid, keep) of the part's side of `face`'s surface, extended: the half of space
    under a flat face, the whole cylinder (cone, ball) a wall lies on; `keep` False when the
    part is outside it (a hole's wall). None for other surfaces."""
    import Part

    surface = face.Surface
    name = surface.__class__.__name__
    try:
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        if not face.isPartOfDomain(u, v) and face.Vertexes:
            u, v = surface.parameter(face.Vertexes[0].Point)
        point = face.valueAt(u, v)
        normal = _unit(face.normalAt(u, v))
        if normal is None:
            return None
        if flat(face):
            return _half_space(point, normal, reach), True
        if name == "Sphere":
            center = surface.Center
            return Part.makeSphere(surface.Radius, center), normal.dot(point - center) > 0
        if name in ("Cylinder", "Cone"):
            axis = _unit(surface.Axis)
            if axis is None:
                return None
            base = surface.Center if name == "Cylinder" else surface.Apex
            offset = point - base
            radial = offset - axis * offset.dot(axis)
            keep = normal.dot(radial) > 0
            if name == "Cylinder":
                solid = Part.makeCylinder(surface.Radius, 2.0 * reach, base - axis * reach, axis)
            else:
                semi = float(surface.SemiAngle)
                if semi < 0:
                    axis, semi = axis * -1.0, -semi
                if not 0.0 < semi < math.pi / 2.0 - 1e-6:
                    return None
                solid = Part.makeCone(0.0, reach * math.tan(semi), reach, base, axis)
            return solid, keep
    except Exception:
        return None
    return None


def _inside(solid, point):
    try:
        return bool(solid.isInside(point, 1e-7, True))
    except Exception:
        return None


def _reaches(tool, edge):
    """True when `tool` touches or covers `edge` (an edge wholly inside the fill touches
    none of its faces: the rim of a ledge narrower than the round all round)."""
    try:
        if tool.distToShape(edge)[0] <= 1e-7:
            return True
        middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        return any(_inside(solid, middle) for solid in tool.Solids)
    except Exception:
        return True  # (when in doubt, it is looked at)


def _beyond(shape, pieces, reaches):
    """[(face, rim, other)]: the faces `other` beyond an outside edge `rim` of a face the
    pieces' blends stand on, where `reaches(piece, face, rim)` says the blend gets there (the
    cylinder's wall beyond the rim of the ledge). Not the faces that end a picked edge at
    its end points (the blend is cut by those there already)."""
    own = [face for piece in pieces for face in piece.faces]
    picked = [piece.edge for piece in pieces]
    ends = [p for piece in pieces if not piece.closed for p in (piece.start, piece.end)]
    found = []
    for piece in pieces:
        for face in piece.faces:
            for rim in face.Edges:
                if any(rim.isSame(e) for e in picked):
                    continue
                if not reaches(piece, face, rim):
                    continue
                data = blend.frame(shape, rim)
                if data is None or not data["convex"]:
                    continue  # the face goes on smoothly, or a wall stands there
                for other in data["faces"]:
                    if other.isSame(face) or any(other.isSame(o) for o in own):
                        continue
                    if any(other.isSame(f[2]) for f in found):
                        continue
                    if any((v.Point - p).Length < TOL for v in other.Vertexes for p in ends):
                        continue  # a face that ends a picked edge: cut there already
                    found.append((face, rim, other))
    return found


def _spots(pieces):
    """Points just off the middle of every picked edge, in the corner, inside the blend (the
    air an inside corner's fill takes, the material an outside edge's round takes away)."""
    found = []
    for piece in pieces:
        n1, n2 = piece.frame["normals"]
        into = _unit(n1 + n2) if not piece.frame["convex"] else _unit((n1 + n2) * -1.0)
        if into is None:
            return None
        spot = piece.frame["point"] + into * min(0.25 * max(piece.a, piece.b), 0.5)
        found.extend(piece._moved(spot, fraction) for fraction in (-0.4, 0.0, 0.4))
    return found


def _box_of(box, grow):
    """A box solid over the bounding box `box`, `grow` mm larger on every side."""
    import FreeCAD as App
    import Part

    return Part.makeBox(
        box.XLength + 2.0 * grow,
        box.YLength + 2.0 * grow,
        box.ZLength + 2.0 * grow,
        App.Vector(box.XMin - grow, box.YMin - grow, box.ZMin - grow),
    )


def _box_around(pieces, grow):
    """A box around the picked edges, `grow` mm larger on every side."""
    box = None
    for piece in pieces:
        one = piece.edge.BoundBox
        box = one if box is None else box.united(one)
    return _box_of(box, grow)


def _past(shape, face, other, box, reach, depth):
    """The space past the rim of `face` (a flat face a blend stands on) where `other` is the
    face beyond the rim, within the solid `box`: outside the part's side of `other`, extended
    (_outline: the whole cylinder the ledge's wall lies on), and not over `face` itself (the
    column standing on it, from `depth` under it) nor in the part. What hangs there hangs in
    the air past the part's outline. Only that: the plane of a pocket's wall that is slanted
    seen from above, extended, crosses the spoke the bevel stands on (the Tensegrity Tower's
    arm, 20 mm), and nothing over the spoke is past it. None when it cannot be worked out
    (a curved face, a face beyond that cannot be extended); an empty list when it is empty."""
    if not flat(face) or not face.Vertexes:
        return None
    made = _outline(other, reach)
    normal = _normal_at(face, face.Vertexes[0].Point)
    if made is None or normal is None:
        return None
    solid, keep = made
    try:
        column = face.copy()
        column.translate(normal * -depth)
        column = column.extrude(normal * (reach + depth))
        region = box.cut(solid) if keep else box.common(solid)
        region = region.cut(column).cut(shape)
    except Exception:
        return None
    if region.isNull() or not region.Solids or region.Volume <= 1e-12:
        return []
    return region


def _past_outline(shape, pieces, tool, reach):
    """True when some of `tool` (the fill of inside corners) lies past an outside edge of a
    face its blends stand on, outside the face beyond (_past: _trim would cut it)."""
    box = _box_of(tool.BoundBox, 1.0)
    depth = _depth(pieces)
    for face, _rim, other in _beyond(shape, pieces, lambda _p, _f, rim: _reaches(tool, rim)):
        region = _past(shape, face, other, box, reach, depth)
        if not region:
            continue
        try:
            if tool.common(region).Volume > 1e-9:
                return True
        except Exception:
            continue
    return False


def _depth(pieces):
    """How far under the face a blend stands on its column reaches (_past): more than the
    hair the corner of a fill is pushed into the part by (build, overhang)."""
    size = max(max(p.a, p.b) for p in pieces)
    return 2.0 * max(0.01, min(0.05, 0.01 * size)) + 1e-3


def _trim(shape, pieces, tool, reach):
    """`tool` (the fill of inside corners) cut back to the part's outline where it runs past
    an outside edge of a face its blends stand on (the rim of a ledge): what lies past the
    rim, outside the face beyond it, extended (_past), is cut off, so that it ends flush with
    that face. None when that cannot be worked out, or it would cut the fill along the picked
    edges themselves."""
    box = _box_of(tool.BoundBox, 1.0)
    depth = _depth(pieces)
    spots = _spots(pieces)
    if spots is None:
        return None
    for face, _rim, other in _beyond(shape, pieces, lambda _p, _f, rim: _reaches(tool, rim)):
        region = _past(shape, face, other, box, reach, depth)
        if region is None:
            return None
        if not region:
            continue
        if any(_inside(region, spot) for spot in spots):
            return None  # it would cut the blend where it stands
        try:
            tool = tool.cut(region)
        except Exception:
            return None
        if tool.isNull() or not tool.Solids:
            return None
    return tool


def _slab(point, normal, thickness, size):
    """A plate `thickness` thick and `size` wide whose one face lies in the plane through
    `point` across `normal`, on the side `normal` points AWAY from."""
    import FreeCAD as App
    import Part

    box = Part.makeBox(size, size, thickness, App.Vector(-size / 2.0, -size / 2.0, -thickness))
    box.Placement = App.Placement(point, App.Rotation(App.Vector(0, 0, 1), normal))
    return box


def extension(kind, shape, items):
    """(wider, away) for a group whose inside corners' blend runs past an outside edge of a
    flat face it stands on (the rim of a ledge): `wider` is the part with that face made
    longer past the rim (a plate under its plane, outside the face beyond the rim, near the
    picked edges), on which OpenCASCADE's own one run of the blend has the room it needs,
    corners included (an outside edge picked with them: Luca's prism's vertical edge and
    its foot); `away` is what to cut from that result (everything on the far side of the
    faces beyond the rims, near the picked edges, that is not the part: the plate, and the
    blend where it hangs past the part's outline). None when no inside corner's blend runs
    past such a rim, a face to extend is not flat, a face beyond is of a kind that cannot be
    extended (_outline), an outside edge's blend runs off its own faces (that is refused:
    see the module's text), or the part's faces are split (refined first: its splits
    would go)."""
    if not items:
        return None
    if kind == "fillet" and any(abs(a - b) > 1e-12 for _i, a, b in items):
        return None
    every = shape.Edges
    pieces = [_Piece(shape, item, every) for item in items]
    if not all(p.ok for p in pieces):
        return None
    inside = [p for p in pieces if not p.frame["convex"]]
    if not inside or not all(_lands(p, kind) for p in pieces if p.frame["convex"]):
        return None
    if not all(_lands_somewhere(p, kind) for p in inside):
        return None
    extents = {id(p): _extent(p, kind) for p in inside}
    if any(e is None for e in extents.values()):
        return None
    if _splits(shape):
        return None

    # where a picked outside edge ends on a face an inside corner's blend stands on (the
    # upright edge of Luca's prism on the ledge, beside the rounded foot), the kernel's
    # corner patch reaches further across that face than the strip does
    outside = [p for p in pieces if p.frame["convex"]]
    mixed = []  # (the corner, the face both blends end on)
    for piece in inside:
        for other in outside:
            for point in () if piece.closed else (piece.start, piece.end):
                if other.closed or min((point - q).Length for q in (other.start, other.end)) > TOL:
                    continue
                mixed.extend(
                    (point, face)
                    for face in piece.faces
                    if not any(face.isSame(f) for f in other.faces)
                )

    def reaches(piece, face, rim):
        # (a plate the blend does not reach changes nothing)
        import Part

        try:
            near = extents[id(piece)]
            if piece.edge.distToShape(rim)[0] <= near * 1.05 + 1e-6:
                return True
            return any(
                face.isSame(f) and rim.distToShape(Part.Vertex(point))[0] <= near * NEAR_RIM + 1.0
                for point, f in mixed
            )
        except Exception:
            return True

    found = _beyond(shape, inside, reaches)
    if not found:
        return None
    extent = max(extents.values())
    grow = 4.0 * extent + 2.0
    reach = 4.0 * (shape.BoundBox.DiagonalLength + extent) + 10.0
    near, wider_near = _box_around(inside, grow), _box_around(inside, grow + 1.0)
    spots = _spots(pieces)
    if spots is None:
        return None
    added, away = [], []
    for face, _rim, other in found:
        # what the blend built on the wider part leaves past the rim goes again (the plate
        # with it): _past, the column on the face itself kept
        far = _past(shape, face, other, wider_near, reach, 1e-3)
        if far is None:
            return None
        if not far:
            continue
        if any(_inside(far, spot) for spot in spots):
            return None  # it would cut the blend where it stands
        solid, keep = _outline(other, reach)
        normal = _normal_at(face, face.Vertexes[0].Point)
        try:
            plate = _slab(face.Vertexes[0].Point, normal, max(1.0, extent), reach).common(near)
            plate = plate.cut(solid) if keep else plate.common(solid)
            plate = plate.cut(shape).common(far)
        except Exception:
            return None
        if plate.isNull() or not plate.Solids:
            continue
        added.append(plate)
        away.append(far)
    if not added:
        return None
    try:
        wider = shape
        for plate in added:
            wider = wider.fuse(plate)
        wider = merge_faces.refined(wider)
        if len(wider.Solids) != 1 or not wider.isValid():
            return None
        wider = wider.Solids[0]
        cut = away[0]
        for more in away[1:]:
            cut = cut.fuse(more)
    except Exception:
        return None
    return wider, cut


def cut_back(result, away, shape):
    """`result` (the blend built on extension()'s wider part) with `away` cut off: the
    plate taken away again and the blend cut flush with the part's outline. None when that
    is not one solid."""
    try:
        trimmed = result.cut(away)
        if trimmed.isNull() or len(trimmed.Solids) != 1:
            return None
        if not _splits(shape):
            tidy = merge_faces.refined(trimmed)
            if not tidy.isNull() and len(tidy.Solids) == 1 and tidy.isValid():
                trimmed = tidy
        return _checked(trimmed.Solids[0] if trimmed.ShapeType != "Solid" else trimmed)
    except Exception:
        return None


def overhang(kind, shape, items):
    """`shape` with the fillet / chamfer of `items` ((edge index, size 1, size 2): one group
    of touching edges, all inside corners) built from its swept section where it may run off
    a face next to its edge: cut flush by the face it runs into (see the module's text), as
    Fusion builds it. None when this is not a case for it: an outside edge, a curve other
    than build()'s, edges that meet in a way _corners does not know, a blend that would
    stand on neither of its faces, a face to trim by that cannot be extended, or a result
    that is not one sound solid grown by its fill."""
    if not items:
        return None
    if kind == "fillet" and any(abs(a - b) > 1e-12 for _i, a, b in items):
        return None
    every = shape.Edges
    pieces = [_Piece(shape, item, every) for item in items]
    if not all(p.ok for p in pieces) or any(p.frame["convex"] for p in pieces):
        return None
    plan = _corners(kind, pieces)
    if plan is None or not all(_lands_somewhere(p, kind) for p in pieces):
        return None
    extents = [_extent(p, kind) for p in pieces]
    if any(e is None for e in extents):
        return None
    size = max(max(p.a, p.b) for p in pieces)
    hair = max(0.01, min(0.05, 0.01 * size))
    reach = 4.0 * (shape.BoundBox.DiagonalLength + max(extents)) + 10.0
    tool = None
    for piece, extent in zip(pieces, extents):
        if piece.closed:
            margins = [0.0, 0.0]
            ways = []
        else:
            ways = [
                ("start", piece.start, piece.out_start, plan[(id(piece), "start")]),
                ("end", piece.end, piece.out_end, plan[(id(piece), "end")]),
            ]
            margins = []
            for side, point, out, how in ways:
                margin = _margin(shape, piece, point, out, how, extent)
                if margin is None:
                    return None
                if piece.kind == "circle" and how[0] != "joined":
                    most, start = (2.0 * math.pi - piece.angle) / 3.0, side == "start"
                    walls = {"mitre": [how[-1]], "square": [out]}.get(how[0])
                    if walls is None:
                        walls = _walls(shape, piece, start)
                    margin = min(math.radians(10.0), most)
                    margin = walls and _far_enough(piece, kind, hair, start, walls, margin, most)
                    if not margin:
                        return None
                margins.append(margin)
        made = piece.tool(kind, hair, margins[0], margins[1])
        if made is None:
            return None
        solid = made[0]
        for (side, _point, _out, how), margin in zip(ways, margins):
            near = functools.partial(piece.tool_at, kind, hair, margin, side == "start")
            try:
                if how[0] == "free":
                    ending = _walls(shape, piece, side == "start")
                    if ending is None:
                        return None
                    solid = _clip(solid, piece, side == "start", ending, reach, near)
                elif how[0] == "mitre":
                    solid = _ended(solid, piece, side == "start", how[1], reach, near)
            except Exception:
                return None
            if solid is None or solid.isNull() or not solid.Solids:
                return None
        if not piece.covered(solid):
            return None
        try:
            tool = solid if tool is None else tool.fuse(solid)
        except Exception:
            return None
    tool = _trim(shape, pieces, tool, reach)
    if tool is None:
        return None
    try:
        added = tool.cut(shape).Volume  # what the fill adds, worked out on its own
        result = shape.fuse(tool)
    except Exception:
        return None
    if result is None or result.isNull() or not result.Solids or added <= 1e-9:
        return None
    if not _splits(shape):
        try:
            tidy = merge_faces.refined(result)
            if not tidy.isNull() and tidy.Solids and tidy.isValid():
                result = tidy
        except Exception:
            pass
    if result.ShapeType != "Solid" and len(result.Solids) == 1:
        result = result.Solids[0]
    try:
        change = result.Volume - shape.Volume
    except Exception:
        return None
    # the part grew by exactly what the fill adds (a fuse that lost a piece, or kept one
    # it should not, does not)
    if abs(change - added) > 1e-4 * added + 1e-6:
        return None
    return _checked(result)


CLEAN_TOL = 1e-5  # mm: the least tolerance an edge of overhang()'s result keeps
# ... or, when that makes the two ends of a real, tiny edge overlap, these (CLEAN_TOLS)
CLEAN_TOLS = (CLEAN_TOL, 3e-6, 1e-6, 1e-7)


def _checked(result):
    """`result` when OpenCASCADE's own check of booleans (BOPCheck) finds nothing wrong with
    it, else None. Merging the trimmed fill into the cylinder's wall (removeSplitter) left
    edges whose curve on the face strays from the edge by a little more than their tolerance
    (1e-7 mm): a later boolean on the part may go wrong there. Their tolerance is raised to
    CLEAN_TOL first (OpenCASCADE's own blends leave 1e-4 mm).

    A round that runs only just past the rim of a ledge meets the wall a hair above the
    ledge: h = (overhang)^2 / (2 r) (Luca's prism's foot at 3.59 mm, 0.01 mm past the
    3.58 mm ledge at the edge's ends: a true edge 1.3e-5 mm high on the wall). With every
    tolerance raised to 1e-5 mm its two ends overlapped, BOPCheck called it "too small" and
    3.589-3.595 mm were refused while 3.585 and 3.6 mm built (the independent verifier,
    2026-12-16). So the smaller floors of CLEAN_TOLS are tried next: the first with which
    BOPCheck finds nothing wrong is kept."""
    for floor in CLEAN_TOLS:
        try:
            tried = result.copy()
            tried.limitTolerance(floor)
            from .bop_check import bop_check

            bop_check(tried)  # (minutes on a one-face thread's faces)
        except Exception:
            continue
        return tried
    return None


# -- Asymmetric: a round with its own distance on each face ---------------------------------------
def _end_planes(shape, piece, point, out, how):
    """[(point, n)]: the planes that end `piece` at its end `point` as asymmetric() cuts it
    there (it keeps the points p with (p - point) . n <= 0): the plane halving a corner, the
    plane square to the edge, or the flat faces that meet there (as _clip); [] at a joint;
    None when nothing flat ends it."""
    if how[0] == "joined":
        return []
    if how[0] == "mitre":
        return [(point, how[1])]
    if how[0] == "square":
        return [(point, out)]
    planes = []
    for face in _end_faces(shape, point, piece.faces):
        if not flat(face):
            return None
        normal = _normal_at(face, point)
        if normal is None:
            return None
        along = normal.dot(out)
        if abs(along) < SLANT:
            continue  # the edge runs along this face: it does not end the round
        planes.append((point, normal if along > 0 else normal * -1.0))
    return planes or None


def _end_words(shape, piece, point):
    """Why nothing flat ends `piece` at its end `point` (asymmetric()'s "shape" there), in
    words for the dialog."""
    for face in _end_faces(shape, point, piece.faces):
        if not flat(face):
            return tr("it ends on a curved face ({surface})", surface=_surface_words(face))
    return tr("no face ends it across its end (the faces there run along it)")


def _within(point, planes, tol=1e-7):
    return all((point - at).dot(normal) <= tol for at, normal in planes)


def _fits(piece, kind, planes, others):
    """An outside edge's round has room: across the middle of the edge it meets both faces on
    them, on its own side of the planes that end it (a round wider than the face between two
    mitred corners leaves nothing of the face there); wherever else its strips lie on its
    own side of those planes they lie on its faces (not past a face's end, not over a hole);
    and no point where it lands is taken away by the round of another picked edge (two
    rounds wider together than the face between them). `others`: [(solid, its bounding box
    a little larger, [(point, radius)])]: the other outside edges' rounds, each with the
    corners it shares with this one (a round that runs on through a corner covers the
    other's strip near it: points within `radius` of such a corner are not held against
    it)."""
    import Part

    marks = piece.marks(kind)
    if marks is None:
        return False
    probes = [(0, marks["p1"]), (1, marks["p2"])]
    for _which, point in probes:
        if not _within(point, planes, -1e-7):
            return False
    probes += piece.landing(kind) or []
    for which, point in probes:
        if not _within(point, planes):
            continue
        try:
            if piece.faces[which].distToShape(Part.Vertex(point))[0] > ON_FACE:
                return False
            for tool, box, near in others:
                if not box.isInside(point):
                    continue  # (far from it: isInside takes a while)
                if any((point - at).Length <= radius for at, radius in near):
                    continue
                if tool.isInside(point, 1e-6, False):
                    return False
        except Exception:
            return False
    return True


def _cap_past(piece, kind, hair, fraction, planes):
    """True when the end of the swept section at `fraction` along the edge (-0.5 its start,
    0.5 its end; further out past it) lies wholly on the far side of one of `planes` (the
    section lies inside the triangle of its corner and its two landing points)."""
    marks = piece.marks(kind)
    if marks is None:
        return False
    n1, n2 = piece.frame["normals"]
    push = _unit(n1 + n2)
    if push is None:
        return False
    corner = piece.frame["point"] + push * (hair if piece.frame["convex"] else -hair)
    points = [piece._moved(p, fraction) for p in (corner, marks["p1"], marks["p2"])]
    return any(all((p - at).dot(normal) > 1e-7 for p in points) for at, normal in planes)


TIGHT = 1e-7  # mm3: (+ 1e-7 of the round's own) what a check of booleans may find in "nothing"


def _turn_past(piece, hair, side, planes):
    """How far round past its end `side` a circle's round is made when it runs on through a
    corner (radians): as far as it takes its end to leave `planes` (the faces that end it
    there), a thirtieth of what is left of the circle at a time, a third of it at most."""
    sign = 1.0 if side == "end" else -1.0
    step = (2.0 * math.pi - piece.angle) / 30.0
    turn = step
    while turn < 10.0 * step and not _cap_past(
        piece, "conic", hair, sign * (0.5 + turn / piece.angle), planes
    ):
        turn += step
    return turn


def asymmetric(shape, items, onto=None, square=()):
    """The Asymmetric round (Fusion's Radius Type Asymmetric: a distance on each face) of
    `items` ((edge index of `shape`, distance on the edge's first face, distance on its
    second face): every edge of the sets, picked or in a picked edge's tangent chain) built
    from its cross-section swept along each edge (fillet_core.conic: a quarter ellipse on a
    box edge): cut away along outside edges, added in inside corners. OpenCASCADE builds
    circular rounds only, so this is the one route for two different distances
    (fillet_sets._swept: equal distances are OpenCASCADE's own round); `onto` (default
    `shape`) is what the rounds are cut from / added to (the part with the step's other sets
    built already).

    Where picked edges meet: two outside edges whose sections are mirror images there and
    two inside corners round a prism's foot are cut at the plane halving the corner and meet
    in a crease there; inside corners round a pocket's corner (two or three of them) run into
    each other's walls; outside edges that meet another way, three at a box's corner among
    them, run on past the corner ("through"), so that what their rounds take away together
    makes the corner: each round goes on until it dips under the others, and they meet in
    creases where their surfaces cross, which run together at one point (Fusion makes a
    smooth "setback" patch there instead; this corner is the one the rounds themselves make,
    tangent to the faces along every edge). Nothing of a round that runs on through a corner
    may lie in the part past the faces that end it there (an L's inner corner: it would cut
    a groove along the other arm): such a corner is refused. A free end is cut by the flat
    faces that meet there, or square to the edge where an unpicked edge goes on smoothly
    (`square`: those points, Tangent Chain off); where another set's round has changed the
    corner already (the vertex is gone from `onto`), the round runs on through it instead
    and meets that round as the rounds of one set meet. An inside corner's round that runs
    past the rim of a ledge is cut flush there (overhang's _trim, bug 5). Straight edges
    between flat faces (flat whatever surface OpenCASCADE gave them: _plane_of) and circles on
    flat, cylindrical or conical faces about one axis.

    Returns (solid, None), or (None, why): "shape" (an edge or face of another kind: a Why whose
    detail says what), "corner"
    (an outside edge and an inside corner meet, three picked edges at a point other than a
    box's or a pocket's corner, two rounds that would step where they meet, a round that
    would run on into the part past a corner), "size" (it does not fit on its faces: a
    smaller size can cure it), "failed" (the booleans did not give one sound solid)."""
    if not items:
        return None, "shape"
    every = shape.Edges
    pieces = [_Piece(shape, item, every) for item in items]
    for piece in pieces:
        if not piece.ok:
            return None, _why("shape", piece.why)
    plan = _corners("conic", pieces, square)
    if plan is None:
        return None, "corner"
    target = shape if onto is None else onto
    size = max(max(p.a, p.b) for p in pieces)
    hair = max(0.01, min(0.05, 0.01 * size))
    extents = [_extent(p, "conic") for p in pieces]
    if any(e is None for e in extents):
        return None, "size"
    reach = 4.0 * (shape.BoundBox.DiagonalLength + max(extents)) + 10.0
    corners = [] if target is shape else [v.Point for v in target.Vertexes]

    def changed(point):
        # another set's round took this corner away (the vertex is no longer in `onto`)
        return target is not shape and all((q - point).Length > 1e-6 for q in corners)

    made = []  # (piece, solid, the planes it must stay inside for _fits)
    for piece, extent in zip(pieces, extents):
        planes, fit, margins, through = [], [], [0.0, 0.0], []
        if not piece.closed:
            margins = []
            for side, point, out in (
                ("start", piece.start, piece.out_start),
                ("end", piece.end, piece.out_end),
            ):
                how = plan[(id(piece), side)]
                fallback = None
                if how[0] == "free" and changed(point):
                    how, fallback = ("through",), ("free",)
                if how[0] == "through":
                    found = _end_planes(shape, piece, point, out, ("free",))
                    margin = _margin(shape, piece, point, out, ("free",), extent)
                    if found is None or margin is None:
                        return None, _why("shape", _end_words(shape, piece, point))
                    if piece.kind == "circle":
                        margin = _turn_past(piece, hair, side, found)
                    fit.extend(found)
                    through.append((side, point, found, fallback))
                    margins.append(margin)
                    continue
                found = _end_planes(shape, piece, point, out, how)
                margin = _margin(shape, piece, point, out, how, extent)
                if found is None or margin is None:
                    return None, _why("shape", _end_words(shape, piece, point))
                if piece.kind == "circle" and how[0] != "joined":
                    margin = min(math.radians(10.0), (2.0 * math.pi - piece.angle) / 3.0)
                elif (
                    how[0] in ("free", "square")
                    and len(found) == 1
                    and abs(found[0][1].dot(out)) > 1.0 - 1e-12
                ):
                    # ended by one plane square to the edge (a box's side): the sweep stops in
                    # it, no cut (the face there keeps the section's own curve: exact)
                    margins.append(0.0)
                    fit.extend(found)
                    continue
                planes.extend(found)
                fit.extend(found)
                margins.append(margin)
        tool = piece.tool("conic", hair, margins[0], margins[1])
        if tool is None:
            return None, "size"
        solid = tool[0]
        try:
            for point, normal in planes:
                solid = solid.common(_half_space(point, normal, reach))
            for side, point, found, fallback in through:
                extra = margins[0] if side == "start" else margins[1]
                if piece.kind == "line":
                    extra = extra / piece.length
                else:
                    extra = extra / piece.angle
                cap = (0.5 + extra) if side == "end" else -(0.5 + extra)

                def clipped(solid=solid, found=found):
                    # cut by the faces that end it there, as a free end
                    for at, normal in found:
                        solid = solid.common(_half_space(at, normal, reach))
                    return solid

                if len(found) == 1:
                    at, normal = found[0]
                    beyond = solid.common(_half_space(at, normal * -1.0, reach))
                else:
                    beyond = solid.cut(clipped())
                tight = TIGHT * (1.0 + solid.Volume)
                if not _cap_past(piece, "conic", hair, cap, found):
                    spill = None  # (it does not get past those faces: not "through")
                elif not beyond.Solids:
                    spill = 0.0
                elif piece.frame["convex"]:
                    # past the faces that end it there must be no part to cut
                    spill = 0.0 if _apart(beyond, target) else target.common(beyond).Volume
                else:
                    # an inside corner's fill run on into the walls: all of it in them
                    spill = beyond.cut(target).Volume
                if spill is None or spill > tight:
                    if fallback is None:
                        return None, "corner"
                    solid = clipped()
        except Exception:
            return None, "failed"
        if solid is None or solid.isNull() or not solid.Solids:
            return None, "size"
        made.append((piece, solid, fit))
    outside = [m for m in made if m[0].frame["convex"]]
    inside = [m for m in made if not m[0].frame["convex"]]
    boxes = {}
    for other, solid, _fit in outside:
        box = solid.BoundBox
        box.enlarge(1e-5)
        boxes[id(other)] = box
    for piece, _solid, fit in outside:
        others = []
        for other, solid, _fit in outside:
            if other is piece:
                continue
            near = []
            for p in () if piece.closed else (piece.start, piece.end):
                if not other.closed and min((p - q).Length for q in (other.start, other.end)) < TOL:
                    near.append((p, _corner_reach(piece, other, p)))
            others.append((solid, boxes[id(other)], near))
        if not _fits(piece, "conic", fit, others):
            return None, "size"
    if not all(_lands_somewhere(p, "conic") for p, _s, _pl in inside):
        return None, "size"

    def joined(solids):
        out = None
        for solid in solids:
            out = solid if out is None else out.fuse(solid)
        return out

    try:
        cutter = joined([s for _p, s, _pl in outside])
        filler = joined([s for _p, s, _pl in inside])
        if filler is not None:
            filler = _trim(shape, [p for p, _s, _pl in inside], filler, reach)
            if filler is None:
                return None, "size"
    except Exception:
        return None, "failed"
    # OpenCASCADE's booleans can fail without a word where a round touches another set's
    # round at a point (both tangent to the side face there: a Constant round of a box's
    # upright edges between the two distances of an Asymmetric set on its top edges gave
    # nothing to cut, and 0.9 to 1.9 mm were refused as "too big", the independent verifier,
    # 2026-12-16): the same booleans with a fuzzy value (ASYM_FUZZY) are tried next, and such
    # a result is kept only when the middle of every outside round is taken away (_spots_ok)
    why = None
    for fuzzy in ASYM_FUZZY:
        built, failed = _asym_apply(target, cutter, filler, fuzzy, made if fuzzy else None)
        if built is not None:
            return built, None
        why = why or failed
        if failed != "failed":
            break  # (a size that does not fit: no boolean cures that)
    return None, why


ASYM_FUZZY = (0.0, 1e-6, 1e-5)  # mm: asymmetric()'s booleans, plain first


def _asym_apply(target, cutter, filler, fuzzy, made=None):
    """(solid, None) or (None, "size" / "failed"): `target` with `cutter` (the outside edges'
    rounds) cut away and `filler` (the inside corners') added, its booleans run with the
    fuzzy value `fuzzy`, checked as asymmetric() checks its result; `made` (asymmetric()'s
    (piece, solid, planes)): the middle of each outside edge's round must be cut too."""

    def cut(one, other):
        return one.cut(other, fuzzy) if fuzzy else one.cut(other)

    def common(one, other):
        return one.common(other, fuzzy) if fuzzy else one.common(other)

    def fuse(one, other):
        return one.fuse(other, fuzzy) if fuzzy else one.fuse(other)

    try:
        result, change = target, 0.0
        if cutter is not None:
            change -= common(cutter, result).Volume
            result = cut(result, cutter)
        if filler is not None:
            change += cut(filler, result).Volume
            result = fuse(result, filler)
    except Exception:
        return None, "failed"
    if result is None or result.isNull() or len(result.Solids) != len(target.Solids):
        return None, "size"
    if not _splits(target):
        try:
            tidy = merge_faces.refined(result)
            if not tidy.isNull() and len(tidy.Solids) == len(result.Solids) and tidy.isValid():
                result = tidy
        except Exception:
            pass
    if result.ShapeType != "Solid" and len(result.Solids) == 1:
        result = result.Solids[0]
    try:
        grown = result.Volume - target.Volume
    except Exception:
        return None, "failed"
    # the part changed by exactly what the rounds take and add, worked out on their own (a
    # boolean that lost a piece, or kept one it should not, does not)
    if abs(grown - change) > 1e-4 * max(abs(change), 1e-9) + 1e-6 or abs(change) <= 1e-12:
        return None, "failed"
    if made is not None and not _spots_ok(target, result, made):
        return None, "failed"
    checked = _checked(result)
    if checked is None or not checked.isValid():
        return None, "failed"
    return checked, None


def _spots_ok(target, result, made):
    """True when, in the middle of each outside edge, a point of its round's section (a fifth
    of the way from the corner toward each landing point: inside any conic section tangent
    at both, on the corner's side) that was material is gone from `result`. (An inside
    corner's fill may be trimmed there, at a ledge narrower than it: not asked.)"""
    for piece, _solid, _planes in made:
        if not piece.frame["convex"]:
            continue
        marks = piece.marks("conic")
        if marks is None:
            return False
        corner = piece.frame["point"]
        spot = corner + (marks["p1"] - corner) * 0.2 + (marks["p2"] - corner) * 0.2
        before, after = _inside(target, spot), _inside(result, spot)
        if before is None or after is None:
            return False
        if before and after:
            return False
    return True


def _apart(one, other):
    """True when the bounding boxes of `one` and `other` do not overlap (touching faces
    do not count)."""
    try:
        a, b = one.BoundBox, other.BoundBox
        a.enlarge(-1e-6)
        return not a.isValid() or not a.intersect(b)
    except Exception:
        return False


def _corner_reach(piece, other, point):
    """How far from the corner `point` they share the round of `other` may cover the strips
    of `piece` when it runs on through that corner: its farther landing point's distance
    from its edge, over the sine of the angle between the two edges (as far along `piece`
    as the other's strip reaches), plus this one's own."""
    mine, theirs = _extent(piece, "conic"), _extent(other, "conic")
    if mine is None or theirs is None:
        return 0.0
    a = piece.out_start if (piece.start - point).Length < TOL else piece.out_end
    b = other.out_start if (other.start - point).Length < TOL else other.out_end
    try:
        sine = math.sin(a.getAngle(b))
    except Exception:
        sine = 0.0
    return theirs / max(sine, 0.1) + mine + 1e-6
