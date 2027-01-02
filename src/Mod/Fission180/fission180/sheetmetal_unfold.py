# SPDX-License-Identifier: LGPL-2.1-or-later
"""The unfolder: lays a sheet metal solid flat (FreeCAD Part only: no document, no Qt).

A sheet metal solid is made of flat walls and cylindrical bends of one thickness T. Fusion's
flat pattern, Unfold and Refold all rest on the same idea, implemented here:

1. Start from a *stationary* planar face (a top or bottom face of a wall, never an edge face).
   T is the distance to the opposite face (a ray through the solid).
2. Walk the faces on the stationary face's side of the sheet: from a face to its neighbour
   only across a *tangent* (G1) edge (wall <-> bend, bend <-> bend), never across the sharp
   edges of the thickness. Those faces are the sheet's "skin" on that side.
3. Give every skin face a map into the result: a wall gets a rigid move; a bend that is
   unfolded is *developed*: a point at angle phi from the bend's entry line goes to the entry
   line + phi * Rn along the sheet, Rn = R_inner + K * T (the neutral layer keeps its length);
   the wall after it is turned back about the bend axis by the bend angle, then moved by the
   developed length. A bend that is kept (Unfold of some bends only) moves rigidly with its
   parent, and so does everything beyond it.
4. Every skin face becomes a *slab* (the face pushed through the thickness), mapped into the
   result; the slabs are fused into one solid. Holes and cuts come through as the faces'
   inner wires; a cut that crosses a bend is developed point by point.

Checks (each a refusal with a reason, never a wrong flat): the stationary face is planar;
the slabs fill the solid (uniform thickness, every part reached through bends: a sharp
corner between two walls is no bend); a closed loop (a tube) needs a Rip; the result must
not overlap itself.

The maps can also be run backwards (Refold): a region cut out of the flat state is cut out
of the folded solid, rigidly for walls, through the development for bends.
"""

import math

import FreeCAD as App
import Part
from . import kernel_offset
from . import merge_faces

from . import sheetmetal_core as sm_core, sheetmetal_pockets as pockets
from .i18n import tr, trn

LIN_TOL = 1e-4  # mm
COS_TANGENT = 1.0 - 1e-6
SHARP_THICKNESS_TOL = 0.25  # share of T a face across a sharp fold may be off (sharp_fold)
TWO_PI = 2.0 * math.pi


class UnfoldError(ValueError):
    """A shape that cannot be unfolded; the text says why and what to try."""


# -- small geometry helpers ---------------------------------------------------------------------
def face_index(name):
    """'Face7' -> 6."""
    name = str(name)
    if not name.startswith("Face"):
        raise UnfoldError(tr("{name} is not a face", name=name))
    return int(name[4:]) - 1


def is_planar(face):
    return isinstance(face.Surface, Part.Plane)


def is_cylinder(face):
    return isinstance(face.Surface, Part.Cylinder)


def inner_point(face):
    """A point inside the face (not in a hole), as far from its boundary as a 9 x 9 grid of
    its parameters tells (no distance computations: this runs for every face)."""
    u0, u1, v0, v1 = face.ParameterRange
    steps = 10
    inside = {}
    for i in range(1, steps):
        for j in range(1, steps):
            u = u0 + (u1 - u0) * i / float(steps)
            v = v0 + (v1 - v0) * j / float(steps)
            try:
                inside[(i, j)] = face.isPartOfDomain(u, v)
            except Exception:
                inside[(i, j)] = False
    best = None
    outside = [k for k, ok in inside.items() if not ok]
    for (i, j), ok in inside.items():
        if not ok:
            continue
        reach = min(i, steps - i, j, steps - j)
        for oi, oj in outside:
            reach = min(reach, max(abs(oi - i), abs(oj - j)))
        if best is None or reach > best[0]:
            best = (reach, i, j)
    if best is None:  # (a plate full of holes: each of the 81 points is in one)
        for i in range(1, 400):
            u, v = u0 + (u1 - u0) * (i * 0.7548777 % 1.0), v0 + (v1 - v0) * (i * 0.5698403 % 1.0)
            if face.isPartOfDomain(u, v):
                return face.Surface.value(u, v)
        return face.CenterOfMass
    _r, i, j = best
    return face.Surface.value(u0 + (u1 - u0) * i / float(steps), v0 + (v1 - v0) * j / float(steps))


def normal_at(face, point):
    """The outward normal of a face of a solid at a point on it."""
    u, v = face.Surface.parameter(point)
    n = face.normalAt(u, v)
    return n.normalize() if n.Length > 0 else n


def plane_normal(face):
    """The outward normal of a flat face: the same everywhere, so no point is looked for."""
    n = face.normalAt(0.0, 0.0)
    return n.normalize() if n.Length > 0 else n


def facing(face, n):
    """The flat face, looking along n (faces that look opposite ways do not merge)."""
    face = face.copy()
    if plane_normal(face).dot(n) < 0:
        face.reverse()
    return face


def thickness_at(solid, face, point=None):
    """Distance from a point of the face, straight into the material, to the far side."""
    p = point if point is not None else inner_point(face)
    n = normal_at(face, p)
    span = solid.BoundBox.DiagonalLength + 1.0
    ray = Part.makeLine(p, p - n * span)
    try:
        cut = solid.section(ray)
    except Exception as exc:
        raise UnfoldError(tr("the thickness could not be measured: {error}", error=str(exc)))
    found = [(v.Point - p).Length for v in cut.Vertexes]
    found = [d for d in found if d > 10 * LIN_TOL]
    if not found:
        raise UnfoldError(tr("the thickness could not be measured at that face"))
    return min(found)


def sheet_thickness(solid, face):
    """The sheet's thickness at a wall's face: what most of a few points of it say, so that a
    pocket worked into the other side under its middle is not taken for it; where the wall is
    thicker near its longest edge (one big pocket behind it), that."""
    first = thickness_at(solid, face)
    u0, u1, v0, v1 = face.ParameterRange
    found = [first]
    for i, j in ((0.13, 0.17), (0.87, 0.15), (0.12, 0.84), (0.86, 0.88)):
        u, v = u0 + (u1 - u0) * i, v0 + (v1 - v0) * j
        try:
            if face.isPartOfDomain(u, v):
                found.append(thickness_at(solid, face, face.Surface.value(u, v)))
        except Exception:
            continue
    votes = {d: sum(1 for other in found if abs(other - d) < 1e-3) for d in found}
    best = max(votes.values())
    voted = first if votes[first] == best else max(d for d, n in votes.items() if n == best)
    return max(voted, _rim_thickness(solid, face, voted))


def _rim_thickness(solid, face, inside):
    """The thickness near the wall's longest edge where two points of it agree, else 0."""
    try:
        edge = max(face.OuterWire.Edges, key=lambda e: e.Length)
        n = plane_normal(face)
        found = []
        for share in (0.3, 0.7):
            at = edge.FirstParameter + share * (edge.LastParameter - edge.FirstParameter)
            side = n.cross(edge.tangentAt(at)).normalize()
            for step in (1.5 * inside, -1.5 * inside):
                point = edge.valueAt(at) + side * step
                if face.isInside(point, LIN_TOL, False):
                    found.append(thickness_at(solid, face, point))
                    break
        if len(found) == 2 and abs(found[0] - found[1]) <= 10 * LIN_TOL:
            return found[0]
    except Exception:
        pass
    return 0.0


def _edge_key(edge):
    return edge.hashCode()


def _radial(point, center, axis):
    d = point - center
    return d - axis * d.dot(axis)


def _signed_angle(ref, vec, axis):
    return math.atan2(axis.dot(ref.cross(vec)), ref.dot(vec))


def _rotation_about(center, axis, angle_rad):
    return App.Placement(App.Vector(), App.Rotation(axis, math.degrees(angle_rad)), center)


def _matrix(placement):
    return placement.toMatrix()


def _same_line(p1, d1, p2, d2, tol=1e-3):
    if abs(abs(d1.dot(d2)) - 1.0) > 1e-6:
        return False
    w = p2 - p1
    off = w - d1 * w.dot(d1)
    return off.Length < tol


# -- the face maps --------------------------------------------------------------------------------
class FaceMap:
    """How one skin face goes into the result.

    kind "wall": rigid (App.Matrix). kind "kept": a bend moved rigidly. kind "bend": developed
    from its entry line: parent (App.Matrix, the rigid map of the tangent plane at the entry
    line), center/axis/radius, rho0 (unit radial at entry), sign (the way the face turns),
    tangent (unit, in the entry tangent plane, away from the parent), rn (neutral radius).
    """

    def __init__(self, index, face, kind):
        self.index = index
        self.face = face
        self.kind = kind
        self.rigid = App.Matrix()
        self.parent = App.Matrix()
        self.center = None
        self.axis = None
        self.radius = 0.0
        self.inner_radius = 0.0
        self.rho0 = None
        self.sign = 1.0
        self.tangent = None
        self.rn = 0.0
        self.angle = 0.0
        self.concave = False
        self.normal_in = None  # into the material at the entry line (bends)
        self.pockets = None  # a wall's sheetmetal_pockets.Pockets
        self.came_from = None  # the face it was reached from
        self.leads_on = False  # another face of the sheet follows it (a bend: its wall)
        self._normal = None

    def normal(self):
        """The outward normal of a wall."""
        if self._normal is None:
            self._normal = plane_normal(self.face)
        return App.Vector(self._normal)

    # angle of a point of the bend from its entry line, >= 0 along the face
    def phi(self, point):
        rho = _radial(point, self.center, self.axis)
        if rho.Length < 1e-12:
            return 0.0
        a = self.sign * _signed_angle(self.rho0, rho, self.axis)
        if a < 0.0:
            a = 0.0 if a > -1e-7 else a + TWO_PI
        return a

    def develop_local(self, point):
        """A point of the bend into the tangent plane at its entry line (parent not applied)."""
        phi = self.phi(point)
        back = _rotation_about(self.center, self.axis, -self.sign * phi)
        return back.multVec(point) + self.tangent * (phi * self.rn)

    def map_point(self, point):
        if self.kind == "bend":
            return self.parent.multiply(self.develop_local(point))
        return self.rigid.multiply(point)

    def exit_rigid(self, edge):
        """The rigid map of a neighbour reached across edge (a line of this face)."""
        if self.kind != "bend":
            return App.Matrix(self.rigid)
        mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        phi = self.phi(mid)
        turn = _rotation_about(self.center, self.axis, -self.sign * phi)
        move = App.Placement(self.tangent * (phi * self.rn), App.Rotation())
        local = move.multiply(turn).toMatrix()
        return self.parent.multiply(local)

    # backwards (Refold): a point of the developed bend's local tangent space -> folded
    def fold_local(self, point):
        base = self.center + self.rho0 * self.radius
        w = point - base
        along = w.dot(self.axis)
        dist = w.dot(self.tangent)
        height = w.dot(self.rho0)
        phi = dist / self.rn if self.rn > 0 else 0.0
        radial = self.radius + height
        turn = _rotation_about(self.center, self.axis, self.sign * phi)
        p = self.center + self.rho0 * radial + self.axis * along
        return turn.multVec(p)


class Bend:
    """One unfolded bend, for the flat pattern's bend lines and the DXF."""

    def __init__(self, fmap, lines, width):
        self.face_index = fmap.index
        self.angle = math.degrees(fmap.angle)
        self.inner_radius = fmap.inner_radius
        self.up = fmap.concave
        self.allowance = fmap.angle * fmap.rn
        self.width = width
        self.start, self.centre, self.end = lines  # (p1, p2) pairs in the result

    def as_dict(self):
        def pt(v):
            return [round(v.x, 6), round(v.y, 6), round(v.z, 6)]

        return {
            "face": self.face_index + 1,
            "angle": round(self.angle, 6),
            "radius": round(self.inner_radius, 6),
            "up": bool(self.up),
            "allowance": round(self.allowance, 6),
            "start": [pt(p) for p in self.start],
            "centre": [pt(p) for p in self.centre],
            "end": [pt(p) for p in self.end],
        }


# -- mapping edges and faces ------------------------------------------------------------------
def _samples(edge, count):
    a, b = edge.FirstParameter, edge.LastParameter
    return [edge.valueAt(a + (b - a) * i / float(count)) for i in range(count + 1)]


def _collinear(points, tol=1e-6):
    p0, p1 = points[0], points[-1]
    d = p1 - p0
    if d.Length < tol:
        return False
    d = App.Vector(d).normalize()
    for p in points[1:-1]:
        w = p - p0
        if (w - d * w.dot(d)).Length > tol:
            return False
    return True


def _map_edge(edge, fn, lines_stay=True):
    """The edge with every point sent through fn, as a line when it stays straight, else a
    B-spline through samples. lines_stay: fn keeps straight edges straight (developing a
    bend: only its axial lines are straight); folding onto a bend does not."""
    curve = edge.Curve
    if isinstance(curve, (Part.Line, Part.LineSegment)) and lines_stay:
        count = 2
    elif isinstance(curve, (Part.Line, Part.LineSegment)):
        count = max(12, min(96, int(edge.Length / 0.2) + 4))
    else:
        span = abs(edge.LastParameter - edge.FirstParameter)
        count = max(12, min(96, int(edge.Length / 0.5) + 4, int(span * 24) + 12))
    raw = _samples(edge, count)
    # the curve's ends can lie a vertex tolerance away from the vertices a boolean left: start
    # and end at the vertices themselves, so neighbouring edges still meet once mapped
    corners = [v.Point for v in edge.Vertexes]
    for k in (0, -1):
        near = min(corners, key=lambda p: (p - raw[k]).Length) if corners else None
        if near is not None and (near - raw[k]).Length < 1e-3:
            raw[k] = near
    if edge.Length < 1e-3 and not edge.isClosed():
        # a sliver edge (a boolean's leftover, far below a micron): a straight piece, or
        # nothing when its ends meet (a B-spline through points that close together has no
        # plane and spoils the face built on the wire)
        a, b = fn(raw[0]), fn(raw[-1])
        return Part.makeLine(a, b) if (a - b).Length > 1e-7 else None
    pts = [fn(p) for p in raw]
    closed = (pts[0] - pts[-1]).Length < 1e-7
    if not closed and _collinear(pts):
        return Part.makeLine(pts[0], pts[-1])
    bs = Part.BSplineCurve()
    if closed:
        bs.interpolate(pts[:-1], PeriodicFlag=True)
    elif not lines_stay:
        # the same parameters on the inner and the outer copy: a ruled face between them
        # then joins each point to its own copy (straight through the thickness)
        bs.interpolate(pts, Parameters=[i / float(len(pts) - 1) for i in range(len(pts))])
    else:
        bs.interpolate(pts)
    return bs.toShape()


def _map_wire(wire, fn):
    edges = [m for m in (_map_edge(e, fn) for e in wire.OrderedEdges) if m is not None]
    try:
        return Part.Wire(edges)
    except Exception:
        return Part.Wire(Part.__sortEdges__(edges))


def develop_face(fmap):
    """The bend face developed into its entry tangent plane (parent not applied)."""
    n = App.Vector(fmap.rho0).normalize()
    plane_point = fmap.center + n * fmap.radius

    def fn(point):
        # onto the plane exactly: a boolean's edges can lie a tolerance off the cylinder, and
        # a wire a hair out of plane makes no face ("Wires are not coplanar")
        q = fmap.develop_local(point)
        return q - n * (q - plane_point).dot(n)

    # an open wire is a slit left inside the face by a boolean (sm-more's Corner Closure with
    # a Tangent relief leaves one, and OpenCASCADE may even call it the outer wire): it bounds
    # no area, so it is left out
    closed = [w for w in fmap.face.Wires if w.isClosed()]
    border = fmap.face.OuterWire
    if not border.isClosed() and closed:
        border = max(closed, key=lambda w: w.BoundBox.DiagonalLength)
    outer = _map_wire(border, fn)
    inner = [_map_wire(w, fn) for w in closed if not w.isSame(border)]
    face = Part.makeFace([outer] + inner, "Part::FaceMakerBullseye")
    if face.isNull() or face.Area < 1e-9:
        raise UnfoldError(tr("the bend at Face{number} could not be developed", number=fmap.index + 1))
    return face


def folded_slab_volume(fmap, thickness):
    """The material under a skin face in the folded solid (exact for walls and bends)."""
    area = fmap.face.Area
    if fmap.kind == "wall":
        return area * thickness
    r = fmap.radius
    if r <= 0:
        return 0.0
    if fmap.concave:
        return area * thickness * (r + thickness / 2.0) / r
    return area * thickness * (r - thickness / 2.0) / r


def _bend_slab_folded(fmap, thickness):
    """The material under a bend face, in the folded solid (for kept bends)."""
    face = fmap.face
    try:
        slab = kernel_offset.offset(face, -thickness, 1e-6, fill=True)
        if slab.Volume < 0:
            slab.reverse()
        if slab.isValid() and abs(slab.Volume) > 1e-9:
            return slab
    except Exception:
        pass
    raise UnfoldError(tr("the bend at Face{number} could not be kept folded", number=fmap.index + 1))


# -- the unfolder -----------------------------------------------------------------------------
class Result:
    """What an unfold gives: the result solid, its bends, the face maps and the thickness."""

    def __init__(self):
        self.shape = None
        self.thickness = 0.0
        self.k_factor = 0.44
        self.maps = []
        self.bends = []
        self.slabs = []  # (FaceMap, slab solid in the result)
        self.stationary = None  # Face of the input
        self.normal = None  # outward normal of the stationary face
        self.flat = False  # every bend unfolded
        self.clash = ""  # why it may not fold back into the part ("": it does)


def _adjacency(shape):
    """edge key -> [face indices]."""
    table = {}
    for i, face in enumerate(shape.Faces):
        for edge in face.Edges:
            key = _edge_key(edge)
            lst = table.setdefault(key, [])
            if i not in lst:
                lst.append(i)
    return table


def _tangent(face_a, face_b, edge):
    try:
        mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        na = normal_at(face_a, mid)
        nb = normal_at(face_b, mid)
    except Exception:
        return False
    return na.dot(nb) > COS_TANGENT


def _bend_matches(fmap, picks):
    """picks: list of (center, axis) of the bends the user picked (any face of the bend)."""
    for center, axis in picks:
        if _same_line(fmap.center, fmap.axis, center, axis):
            return True
    return False


def bend_key(face):
    """(center, axis) of a bend face (inner or outer cylinder): what Unfold remembers."""
    cyl = face.Surface
    return (App.Vector(cyl.Center), App.Vector(cyl.Axis).normalize())


def unfold(
    shape,
    face_name,
    k_factor,
    bends=None,
    thickness=None,
    check=True,
    lay_flat=True,
    sharp_radius=None,
    square=False,
):
    """Unfold the solid shape. face_name: the stationary face ('FaceN' of shape). bends: None
    for every bend, else a list of bend_key(face) of the bends to unfold. lay_flat=False only
    finds and checks the sheet (no result shape: Convert to Sheet Metal). sharp_radius: None
    refuses a sharp fold between two walls (a corner no sheet can be bent into); a number
    unfolds each sharp fold as a bend of that inside radius (a press brake's punch: sm-more's
    Brake Form lofted flange, whose facets meet in sharp folds; sharp_fold()). square: the piece
    to be cut out (the flat pattern): flanges that meet end where both sides of the sheet have
    material, so that it folds back into the part (sheetmetal_foldback). Returns a Result.
    Raises UnfoldError with the reason."""
    if shape is None or shape.isNull():
        raise UnfoldError(tr("there is no solid to unfold"))
    solids = shape.Solids
    if len(solids) != 1:
        if solids:
            raise UnfoldError(
                trn(
                    "the body is in {n} separate piece (a cut left loose ones, like the middle of a letter O): join them or remove the loose ones first",
                    "the body is in {n} separate pieces (a cut left loose ones, like the middle of a letter O): join them or remove the loose ones first",
                    len(solids),
                )
            )
        raise UnfoldError(tr("the body must be one solid (it has none)"))
    solid = solids[0]
    index = face_index(face_name)
    if index >= len(shape.Faces):
        raise UnfoldError(tr("{face} does not exist any more", face=face_name))
    # face indices of shape and of its single solid are the same for a one-solid shape
    faces = solid.Faces
    start = faces[index]
    if not is_planar(start):
        raise UnfoldError(
            tr("the stationary face must be a flat face of a wall (a top or bottom face)")
        )
    T = thickness if thickness else sheet_thickness(solid, start)
    if T <= LIN_TOL:
        raise UnfoldError(tr("the sheet has no thickness at that face"))
    # a top/bottom face is wider than the thickness; an edge face is as wide as it
    if start.Area / max(e.Length for e in start.Edges) <= T * 1.01:
        raise UnfoldError(
            tr("that is an edge face of the sheet: pick a wide top or bottom face of a wall")
        )
    k = float(k_factor)
    result = Result()
    result.thickness = T
    result.k_factor = k
    result.stationary = start
    result.normal = plane_normal(start)
    adj = _adjacency(solid)

    first = FaceMap(index, start, "wall")
    maps = {index: first}
    order = [first]
    queue = [first]
    all_bends = bends is None
    picks = [] if bends is None else list(bends)
    joined = set()  # {two faces with a bend's line between them}
    sharp = []  # SharpBend of every sharp fold unfolded (sharp_radius)
    while queue:
        cur = queue.pop(0)
        for edge in cur.face.Edges:
            for other in adj.get(_edge_key(edge), []):
                if other == cur.index:
                    continue
                face = faces[other]
                if not _tangent(cur.face, face, edge):
                    if sharp_radius is None or cur.kind != "wall":
                        continue
                    fold = sharp_fold(solid, cur, other, face, edge, T, k, sharp_radius)
                    if fold is None:
                        continue
                    fmap, line = fold
                    if other in maps:
                        _check_sharp_loop(maps[other], fmap, edge, T)
                        continue
                    maps[other] = fmap
                    order.append(fmap)
                    queue.append(fmap)
                    sharp.append(line)
                    continue
                joined.add(frozenset((cur.index, other)))
                if other in maps:
                    _check_loop(cur, maps[other], edge, T)
                    if other != cur.came_from:
                        cur.leads_on = True
                    continue
                fmap = _new_map(other, face, cur, edge, T, k, all_bends, picks)
                cur.leads_on = True
                fmap.came_from = cur.index
                maps[other] = fmap
                order.append(fmap)
                queue.append(fmap)
    result.maps = order
    walked = set(maps)
    for fmap in order:  # (pockets, countersinks: what is not cut straight through)
        if fmap.kind != "wall":
            continue
        try:
            n = fmap.normal()
            fmap.pockets = pockets.wall_pockets(
                solid, faces, adj, fmap.index, n, T, walked
            )
        except Exception as exc:
            raise UnfoldError(
                tr("the pockets in Face{number} could not be read ({error})", number=fmap.index + 1, error=str(exc))
            )
    if check and sharp:
        _check_fill_sharp(solid, order, T)
    elif check:
        _check_fill(solid, order, T)
    if not lay_flat:
        return result
    slabs = []
    for fmap in order:
        try:
            slabs.append((fmap, _slab(fmap, T)))
        except UnfoldError:
            raise
        except Exception as exc:  # an OpenCASCADE failure: said as a reason, never raw
            raise UnfoldError(
                tr("Face{number} could not be laid flat ({error}): the faces next to it may be cut in a way "
                "the unfolder cannot follow", number=fmap.index + 1, error=str(exc))
            )
    result.slabs = slabs
    if square and not sharp:
        from . import sheetmetal_foldback

        try:
            slabs = sheetmetal_foldback.square_ends(solid, faces, adj, result, T)
            result.slabs = slabs
        except Exception as exc:
            result.clash = sheetmetal_foldback.unsure(exc)
    shapes = [s for _m, s in slabs]
    # a sharp fold's bend allowance: the strip between its two walls laid flat
    shapes.extend(line.strip for line in sharp if line.strip is not None)
    if len(shapes) == 1:
        fused = shapes[0]
    else:
        try:
            fused = shapes[0].fuse(shapes[1:])
        except Exception as exc:
            raise UnfoldError(tr("the laid-flat pieces could not be joined ({error})", error=str(exc)))
    try:
        fused = merge_faces.refined(fused)
    except Exception:
        pass
    total = sum(s.Volume for s in shapes)
    if sharp:
        # the facets of a fan (a corner of a square fanned out to a circle) meet at one point:
        # their fold strips cross there, and a fold measured on its outside overlaps its walls
        # by design; what may overlap is that much
        total = max(fused.Volume, total - sum(line.overlap for line in sharp))
    if check and fused.Volume < total - max(1e-3, total * 1e-4):
        raise UnfoldError(
            tr("the flat shape overlaps itself ({volume} mm3 counted twice): add a Rip or "
            "change the stationary face", volume="%.3f" % ((total - fused.Volume)))
        )
    if len(fused.Solids) != 1:
        raise UnfoldError(tr("the unfolded shape falls apart into {count} pieces", count=len(fused.Solids)))
    result.shape = fused.Solids[0]
    if not sharp:
        result.shape = _cut_apart(result.shape, slabs, joined, T)
    result.flat = all(m.kind != "kept" for m in order)
    developed = [m for m in order if m.kind == "bend"]
    result.bends = [_bend_lines(m, T) for m in developed if not _scrap(m, developed)] + sharp
    return result


class SharpBend:
    """A sharp fold unfolded as a bend (sharp_fold): the same fields as Bend."""

    def __init__(self, index, angle, radius, up, allowance, width, lines, strip, overlap):
        self.face_index = index
        self.angle = math.degrees(angle)
        self.inner_radius = radius
        self.up = up
        self.allowance = allowance
        self.width = width
        self.start, self.centre, self.end = lines
        self.strip = strip  # the solid filling the fold's allowance on the flat, or None
        self.overlap = overlap  # mm3 the two walls overlap on the flat (measured outside)

    def as_dict(self):
        return Bend.as_dict(self)


def sharp_fold(solid, cur, index, face, edge, T, k, radius):
    """(FaceMap, SharpBend) of a flat face of the sheet reached from the wall `cur` across a
    sharp fold `edge`, or None when `face` is not a face of the sheet (a thickness face)."""
    if not is_planar(face) or not isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
        return None
    if not _sheet_wide(face, T):
        return None
    try:
        # a lofted flange's facets are about T thick (each corner also stays in its
        # profile's plane); a thickness face of the sheet measures its whole width
        if abs(thickness_at(solid, face) - T) > SHARP_THICKNESS_TOL * T:
            return None
    except UnfoldError:
        return None
    a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
    if (b - a).Length < 10 * LIN_TOL:
        return None
    axis = App.Vector(b - a).normalize()
    mid = (a + b) * 0.5
    nc = normal_at(cur.face, mid)
    no = normal_at(face, mid)
    angle = math.acos(max(-1.0, min(1.0, nc.dot(no))))
    if angle < 1e-6 or angle > math.pi - 1e-3:
        return None
    turn = None
    for sign in (1.0, -1.0):
        rot = _rotation_about(mid, axis, sign * angle)
        if (rot.Rotation.multVec(no) - nc).Length < 1e-6:
            turn = rot
            break
    if turn is None:
        return None
    probe = inner_point(face)
    inside = (probe - mid).dot(nc) > 0  # the face rises on cur's side: cur is the fold's inside
    flat_probe = turn.multVec(probe)
    across = flat_probe - mid
    across = across - axis * across.dot(axis)
    if across.Length < 1e-9:
        return None
    across.normalize()
    shift = sm_core.sharp_fold_allowance(angle, radius, T, k, inside)
    local = App.Placement(across * shift, App.Rotation()).multiply(turn).toMatrix()
    fmap = FaceMap(index, face, "wall")
    fmap.rigid = cur.rigid.multiply(local)
    # the lines on the flat: the fold seen from cur (start), from the face (end)
    s0, s1 = cur.rigid.multiply(a), cur.rigid.multiply(b)
    e0, e1 = fmap.rigid.multiply(a), fmap.rigid.multiply(b)
    centre = ((s0 + e0) * 0.5, (s1 + e1) * 0.5)
    strip = None
    overlap = 0.0
    length = (b - a).Length
    if shift > 10 * LIN_TOL:
        try:
            n_flat = cur.rigid.multiply(mid + nc) - cur.rigid.multiply(mid)
            n_flat.normalize()
            outline = Part.Face(Part.makePolygon([s0, s1, e1, e0, s0]))
            strip = outline.extrude(n_flat * (-T))
        except Exception:
            strip = None
    elif shift < 0:
        overlap = -shift * length * T
    line = SharpBend(
        index,
        angle,
        radius,
        inside,
        angle * (radius + k * T),
        length,
        ((s0, s1), centre, (e0, e1)),
        strip,
        overlap,
    )
    return fmap, line


def _sheet_wide(face, T):
    """A face wider than the sheet is thick (a top or bottom face, not a thickness face that
    is T wide: its area over its longest edge is at most about T)."""
    longest = max((e.Length for e in face.Edges), default=0.0)
    return longest > 0 and face.Area / longest > 1.5 * T


def _check_sharp_loop(existing, fmap, edge, T):
    """A face reached again across a sharp fold must land where it already lies on the flat,
    else the sheet closes on itself (a closed lofted flange) and needs a Rip."""
    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    if (existing.map_point(mid) - fmap.map_point(mid)).Length > max(1e-3, T * 1e-3):
        raise UnfoldError(
            tr("the sheet closes on itself (a closed loop, like a tube or a box): add a Rip "
            "to open it, then unfold")
        )


def _check_fill_sharp(solid, maps, T):
    """The walls found across sharp folds must hold the whole solid: the sheet's volume is
    T x the mean of its two sides' areas (each fold's wedge too, the sides' faces meeting
    on the fold's two lines), the far side being every other face of the sheet's thickness."""
    walked = set(m.index for m in maps)
    near = sum(m.face.Area for m in maps)
    far = 0.0
    for i, face in enumerate(solid.Faces):
        if i in walked or not is_planar(face) or not _sheet_wide(face, T):
            continue
        try:
            if abs(thickness_at(solid, face) - T) <= SHARP_THICKNESS_TOL * T:
                far += face.Area
        except UnfoldError:
            continue
    want = solid.Volume
    mean = T * (near + far) / 2.0
    # (a lofted flange's facets are only about T thick: a looser check than _check_fill's)
    if abs(mean - want) > max(1e-2, want * 0.05):
        raise UnfoldError(
            tr("the body is not one sheet of even thickness {thickness} mm (the walls found from that "
            "face hold {found} of its {volume} mm3)", thickness="%.3f" % T, found="%.1f" % mean, volume="%.1f" % want)
        )


def _new_map(index, face, parent, edge, T, k, all_bends, picks):
    rigid = parent.exit_rigid(edge)
    if is_planar(face):
        fmap = FaceMap(index, face, "wall")
        fmap.rigid = rigid
        return fmap
    if not is_cylinder(face):
        raise UnfoldError(
            tr("face {number} is curved in two directions (not a bend): sheet metal is made of flat "
            "walls and round bends only", number=index + 1)
        )
    cyl = face.Surface
    axis = App.Vector(cyl.Axis).normalize()
    center = App.Vector(cyl.Center)
    fmap = FaceMap(index, face, "bend")
    fmap.center = center
    fmap.axis = axis
    fmap.radius = cyl.Radius
    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    rho0 = _radial(mid, center, axis)
    if rho0.Length < 1e-9:
        raise UnfoldError(tr("the bend at Face{number} has no radius", number=index + 1))
    fmap.rho0 = App.Vector(rho0).normalize()
    n = normal_at(face, mid)
    fmap.concave = n.dot(fmap.rho0) < 0  # normal toward the axis: the inside of the bend
    fmap.normal_in = -n
    fmap.inner_radius = fmap.radius if fmap.concave else fmap.radius - T
    if fmap.inner_radius < -LIN_TOL:
        raise UnfoldError(
            tr("Face{number} is a round of radius {radius} mm on a sheet {thickness} mm thick: a rounded edge of "
            "the sheet, or a bend too tight for it. Take the rounding off, or give the outside "
            "of the bend its inside radius + the thickness", number=index + 1, radius="%.3f" % fmap.radius, thickness="%.3f" % T)
        )
    fmap.inner_radius = max(0.0, fmap.inner_radius)
    fmap.rn = fmap.inner_radius + k * T
    probe = inner_point(face)
    turn = _signed_angle(fmap.rho0, _radial(probe, center, axis), axis)
    fmap.sign = 1.0 if turn >= 0 else -1.0
    fmap.tangent = axis.cross(fmap.rho0) * fmap.sign
    fmap.angle = max(fmap.phi(v.Point) for v in face.Vertexes) if face.Vertexes else 0.0
    if all_bends or _bend_matches(fmap, picks):
        if fmap.rn <= LIN_TOL:
            raise UnfoldError(
                tr("the bend at Face{number} has no length laid flat, because its bend radius and the "
                "K factor are both 0: give the sheet metal rule a K factor above 0 (0.44 is "
                "usual)", number=index + 1)
            )
        fmap.parent = rigid
    else:
        fmap.kind = "kept"
        fmap.rigid = rigid
    return fmap


def _check_loop(cur, other, edge, T):
    """Two walked faces meet again: their maps must agree on the shared edge, else the
    sheet closes on itself (a tube, a box) and needs a Rip."""
    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    if cur.kind == "kept" and other.kind == "kept":
        return
    a = cur.map_point(mid)
    b = other.map_point(mid)
    if (a - b).Length > max(1e-3, T * 1e-3):
        raise UnfoldError(
            tr("the sheet closes on itself (a closed loop, like a tube or a box): add a Rip "
            "to open it, then unfold")
        )


SLIT = sm_core.TEAR_SLIT


def _cut_apart(flat, slabs, joined, T):
    """The flat part with a slit where two pieces that no bend joins lie against each other (a
    flange laid flat beside the arm of an L-shaped plate). Without one they were a single piece
    there: nothing on the flat pattern or in its DXF said where to cut."""
    def room(shape):
        box = shape.BoundBox
        box.enlarge(LIN_TOL)
        return box

    sides = [(fmap.index, room(slab), slab) for fmap, slab in slabs]
    slits = []
    kept = {}

    def around(k):
        if k not in kept:
            kept[k] = [(f, room(f)) for f in sides[k][2].Faces if is_planar(f)]
        return kept[k]

    for i in range(len(sides)):
        for j in range(i + 1, len(sides)):
            if frozenset((sides[i][0], sides[j][0])) in joined:
                continue
            if not sides[i][1].intersect(sides[j][1]):
                continue
            for one, box in around(i):
                n = plane_normal(one)
                for two, other in around(j):
                    if not box.intersect(other) or plane_normal(two).dot(n) > -1.0 + 1e-9:
                        continue
                    if abs((two.Vertexes[0].Point - one.Vertexes[0].Point).dot(n)) > LIN_TOL:
                        continue
                    shared = one.common(two)
                    if shared.Area > LIN_TOL * T:  # (all of it: a crumb left over is a bridge)
                        slits.extend(
                            f.translated(n * (-SLIT / 2.0)).extrude(n * SLIT) for f in shared.Faces
                        )
    if not slits:
        return flat
    cut = flat.cut(slits)
    if len(cut.Solids) != 1:
        return flat  # (they hold together nowhere else: left as one piece)
    return cut.Solids[0]


def _opposite_area(solid, start, T, adj):
    """Area of the sheet's far side: the faces walked (across tangent edges) from the face a
    ray from the stationary face hits through the thickness. None when not found."""
    p = inner_point(start)
    n = normal_at(start, p)
    far = p - n * T
    found = None
    for i, face in enumerate(solid.Faces):
        if face.isSame(start):
            continue
        try:
            if face.distToShape(Part.Vertex(far))[0] < 10 * LIN_TOL:
                found = i
                break
        except Exception:
            continue
    if found is None:
        return None
    faces = solid.Faces
    seen = {found}
    queue = [found]
    while queue:
        cur = queue.pop(0)
        for edge in faces[cur].Edges:
            for other in adj.get(_edge_key(edge), []):
                if other in seen or not _tangent(faces[cur], faces[other], edge):
                    continue
                seen.add(other)
                queue.append(other)
    return sum(faces[i].Area for i in seen)


def _check_fill(solid, maps, T):
    """The walls and bends found must hold the whole solid: an even sheet. Its volume is T x
    the mean of its two sides' areas (exact for walls, bends, and side faces cut at an angle
    through the thickness, like a mitre); without the far side, the slabs under the
    stationary side. (Until 2026-12-22 a difference of 0.2 % of the part passed: a boss 6 mm
    wide on a plate of 300 x 200 mm was gone from the flat pattern without a word.)"""
    for m in maps:
        if m.pockets is not None and m.pockets.standing:
            raise UnfoldError(
                tr("something stands on the sheet at Face{number} (a boss, a rib): a sheet has the "
                "same thickness everywhere. Suppress that step, or make it a body of its own", number=m.index + 1)
            )
    carried = [m.pockets for m in maps if m.pockets is not None]
    # (the sheet as if its pockets were not there)
    want = solid.Volume + sum(p.void_volume for p in carried)
    near = sum(p.near_area for p in carried)
    have = sum(folded_slab_volume(m, T) for m in maps) + near * T
    # (three walls meeting in a mitred corner: T^3 / 3 off, by the areas)
    tol = max(1e-2, want * 2e-4) + 0.5 * T**3 * sum(m.kind == "bend" for m in maps)
    if abs(have - want) > tol:
        try:
            far = _opposite_area(solid, maps[0].face, T, _adjacency(solid))
        except Exception:
            far = None
        if far is not None:
            far += near + sum(p.far_area for p in carried)
            mean = T * (sum(m.face.Area for m in maps) + far) / 2.0
            if abs(mean - want) <= tol:
                return
        other = _other_thickness(solid, maps, T)
        if other:
            raise UnfoldError(
                tr("the body is not one sheet of even thickness: the wall at {face} is {thickness} mm thick, "
                "the picked one {picked} mm", face=other[0], thickness="%.3f" % other[1], picked="%.3f" % T)
            )
        sharp = _sharp_corner(solid, maps, T)
        if sharp:
            raise UnfoldError(
                tr("edge {edge} is a sharp corner between two walls, not a bend: fillet it (inside "
                "with the bend radius, outside with radius + thickness) or Rip it", edge=sharp)
            )
        raise UnfoldError(
            tr("the body is not one sheet of even thickness {thickness} mm (the walls and bends found "
            "from that face hold {found} of its {volume} mm3)", thickness="%.3f" % T, found="%.2f" % have, volume="%.2f" % want)
        )


def _other_thickness(solid, maps, T):
    """(face name, its thickness) of a wall found that is not as thick as the sheet."""
    for m in maps[1:]:
        if m.kind != "wall":
            continue
        try:
            thick = sheet_thickness(solid, m.face)
        except Exception:
            continue
        if abs(thick - T) > max(1e-3, 1e-3 * T):
            return "Face%d" % (m.index + 1), thick
    return None


def _sharp_corner(solid, maps, T):
    """The name of an edge where a walked face meets a wide face at a sharp angle."""
    walked = set(m.index for m in maps)
    adj = _adjacency(solid)
    faces = solid.Faces
    edges = solid.Edges
    keys = {_edge_key(e): i for i, e in enumerate(edges)}
    for m in maps:
        for edge in m.face.Edges:
            for other in adj.get(_edge_key(edge), []):
                if other in walked or other == m.index:
                    continue
                face = faces[other]
                if not is_planar(face):
                    continue
                # an edge face of the sheet is about T wide; a wall is wider
                if face.Area > 2.5 * T * edge.Length:
                    i = keys.get(_edge_key(edge))
                    if i is not None:
                        return "Edge%d" % (i + 1)
    return None


def _slab(fmap, T):
    if fmap.kind == "wall":
        n = fmap.normal()
        slab = pockets.slab(fmap.face, n, T, fmap.pockets)
        out = slab.copy()
        out.transformShape(fmap.rigid)
        return out
    if fmap.kind == "kept":
        slab = _bend_slab_folded(fmap, T)
        out = slab.copy()
        out.transformShape(fmap.rigid)
        return out
    flat = develop_face(fmap)
    slab = flat.extrude(fmap.normal_in * T)
    out = slab.copy()
    out.transformShape(fmap.parent)
    return out


def _scrap(fmap, bends):
    """fmap is a scrap of another bend that a cut left standing: a corner relief (Round,
    Tangent) or a hole through part of a bend leaves a small piece of the bend's round face on
    the wall, curved a few degrees. It lies flat with its bend but is no bend of its own: it
    had its own bend lines (10 degrees) beside the real ones on the flat pattern, in its DXF
    and in the drawing's bend table. A scrap is on the same axis and radius as a bend that
    turns further and covers it, and ends nowhere (no wall after it). One that starts where
    that bend starts is a scrap only when it runs out in a cut; when it ends in a straight
    edge along the axis it is a short bend beside a longer one (two rolled hems)."""
    if fmap.leads_on:
        return False
    for other in bends:
        if other is fmap or other.angle <= fmap.angle + 1e-6:
            continue
        if abs(other.radius - fmap.radius) > LIN_TOL or other.concave != fmap.concave:
            continue
        if not _same_line(fmap.center, fmap.axis, other.center, other.axis):
            continue
        spots = [v.Point for v in fmap.face.Vertexes]
        if any(other.phi(p) > other.angle + 1e-6 for p in spots):
            continue  # (outside that bend's turn)
        starts_with_it = other.phi(fmap.center + fmap.rho0 * fmap.radius) < 1e-6
        if starts_with_it and any(
            len(e.Vertexes) == 2
            and all(abs(fmap.phi(v.Point) - fmap.angle) < 1e-6 for v in e.Vertexes)
            for e in fmap.face.Edges
        ):
            continue
        return True
    return False


def _bend_lines(fmap, T):
    """Start (entry), centre and end lines of a bend on the stationary side, in the result."""
    lo = hi = None
    for v in fmap.face.Vertexes:
        s = (v.Point - fmap.center).dot(fmap.axis)
        lo = s if lo is None else min(lo, s)
        hi = s if hi is None else max(hi, s)
    for e in fmap.face.Edges:
        for p in _samples(e, 8):
            s = (p - fmap.center).dot(fmap.axis)
            lo, hi = min(lo, s), max(hi, s)
    base = fmap.center + fmap.rho0 * fmap.radius
    base = base - fmap.axis * (base - fmap.center).dot(fmap.axis)

    def line(phi):
        turn = _rotation_about(fmap.center, fmap.axis, fmap.sign * phi)
        p1 = turn.multVec(base + fmap.axis * lo)
        p2 = turn.multVec(base + fmap.axis * hi)
        return (fmap.map_point(p1), fmap.map_point(p2))

    lines = (line(0.0), line(fmap.angle / 2.0), line(fmap.angle))
    return Bend(fmap, lines, hi - lo)


# -- flat pattern frame -------------------------------------------------------------------------
def bends_text(count):
    """"1 bend", "3 bends", "no bends"."""
    return trn("{n} bend", "{n} bends", count) if count else tr("no bends")


def longest_fold(bends):
    """The direction of the longest fold line, or None: a fold that cut-outs interrupt is one
    line, as long as its pieces together."""
    lines = []
    for bend in bends:
        a, b = bend.centre
        length = (b - a).Length
        if length < 1e-6:
            continue
        way = (b - a) * (1.0 / length)
        for line in lines:
            if line[1].cross(way).Length < 1e-6 and line[1].cross(a - line[2]).Length < 1e-3:
                line[0] += length
                break
        else:
            lines.append([length, way, a])
    return max(lines, key=lambda line: line[0])[1] if lines else None


def flat_frame(result, square=True):
    """A placement that lays the result on XY: the stationary face at z = 0 facing +Z, its
    longest straight edge along +X, the outline's lower-left corner at the origin. `square`:
    the longest edge that runs along or across the longest fold, so the blank is no bigger than
    it has to be (a triangular web lay on its slanted edge); False: flat patterns made before."""
    face = result.stationary
    n = App.Vector(result.normal).normalize()
    fold = longest_fold(result.bends) if square else None
    best = None
    for e in face.Edges:
        if not isinstance(e.Curve, (Part.Line, Part.LineSegment)):
            continue
        if fold is not None:
            way = e.tangentAt(e.FirstParameter)
            if min(abs(way.dot(fold)), way.cross(fold).Length) > 1e-6:
                continue
        if best is None or e.Length > best.Length:
            best = e
    if best is not None:
        x = best.Vertexes[-1].Point - best.Vertexes[0].Point
    elif fold is not None:
        x = fold
    else:
        x = App.Vector(1, 0, 0) if abs(n.x) < 0.9 else App.Vector(0, 1, 0)
    x = x - n * x.dot(n)
    x.normalize()
    y = n.cross(x)
    origin = face.Vertexes[0].Point
    m = App.Matrix(
        x.x, y.x, n.x, origin.x, x.y, y.y, n.y, origin.y, x.z, y.z, n.z, origin.z, 0, 0, 0, 1
    )
    to_flat = m.inverse()
    moved = result.shape.copy()
    moved.transformShape(to_flat)
    bb = moved.BoundBox
    shift = App.Matrix()
    shift.move(App.Vector(-bb.XMin, -bb.YMin, 0))
    return shift.multiply(to_flat)


def flat_top_face(flat_shape):
    """The face of a laid-out flat solid at z = 0 facing +Z (the stationary side)."""
    best = None
    for f in flat_shape.Faces:
        if not is_planar(f):
            continue
        box = f.BoundBox
        if abs(box.ZMax) > 1e-4 or abs(box.ZMin) > 1e-4:
            continue
        if plane_normal(f).z > 1 - 1e-6:
            if best is None or f.Area > best.Area:
                best = f
    return best


# -- refold: the flat state's cuts back onto the folded solid ---------------------------------
def refold(folded, result, flat_after, gap=0.02):
    """The folded solid with the material removed from result.shape in flat_after removed
    from it too (walls rigidly, bends through the development). Material added in the flat
    state is added back on walls; added across a bend it is refused."""
    before = result.shape
    removed = before.cut(flat_after)
    added = flat_after.cut(before)
    tools = []
    for fmap, slab in result.slabs:
        if removed.Volume > 1e-6:
            piece = removed.common(slab)
            if piece.Volume > 1e-6:
                tools.extend(_fold_piece(fmap, piece, result.thickness, gap))
    out = folded
    if tools:
        out = out.cut(tools)
        taken = abs(folded.Volume - out.Volume)
        reach = sum(abs(t.Volume) for t in tools)
        if taken < max(1e-9, 0.01 * reach) and _holds_material(tools, folded):
            # the cut tools reach into the part but nothing was taken: a failed boolean,
            # never a silent no-op
            raise UnfoldError(
                tr("the cut could not be folded back onto the part (the boolean failed)")
            )
    adds = []
    if added.Volume > 1e-6:
        for fmap, slab in result.slabs:
            part = added.common(_column(fmap, slab, result))
            if part.Volume <= 1e-6:
                continue
            if fmap.kind == "bend":
                raise UnfoldError(
                    tr("material added across the bend at Face{number} in the unfolded state cannot be "
                    "folded back: add it after the Refold", number=fmap.index + 1)
                )
            back = part.copy()
            back.transformShape(fmap.rigid.inverse())
            adds.append(back)
    if adds:
        out = out.fuse(adds)
    try:
        out = merge_faces.refined(out)
    except Exception:
        pass
    return out


def _holds_material(tools, solid, samples=500):
    """True when some point well inside a tool is inside the solid (sampled; no boolean)."""
    import random

    rnd = random.Random(1)
    for tool in tools:
        bb = tool.BoundBox
        for _k in range(samples):
            p = App.Vector(
                rnd.uniform(bb.XMin, bb.XMax), rnd.uniform(bb.YMin, bb.YMax), rnd.uniform(bb.ZMin, bb.ZMax)
            )
            try:
                if tool.isInside(p, 1e-6, False) and solid.isInside(p, 1e-6, False):
                    return True
            except Exception:
                continue
    return False


def _column(fmap, slab, result):
    """Everything above and below a face's region of the flat (what was added on it)."""
    reach = result.shape.BoundBox.DiagonalLength + 10.0
    if fmap.kind == "wall":
        face = fmap.face.copy()
        face.transformShape(fmap.rigid)
    elif fmap.kind == "bend":
        face = develop_face(fmap)
        face.transformShape(fmap.parent)
    else:
        return _grown(slab, result.thickness)
    n = normal_at(face, inner_point(face))
    return face.translated(n * -reach).extrude(n * (2 * reach))


def _grown(slab, T):
    bb = slab.BoundBox
    return Part.makeBox(
        bb.XLength + 2 * T,
        bb.YLength + 2 * T,
        bb.ZLength + 2 * T,
        App.Vector(bb.XMin - T, bb.YMin - T, bb.ZMin - T),
    )


def _fold_piece(fmap, piece, T, gap):
    if fmap.kind != "bend":
        back = piece.copy()
        back.transformShape(fmap.rigid.inverse())
        return [back]
    local = piece.copy()
    local.transformShape(fmap.parent.inverse())
    # the cut's outline at the stationary-side plane of the bend (h = 0 .. -T); cuts through
    # the sheet are straight in the flat, so one section half way through is the outline
    base = fmap.center + fmap.rho0 * fmap.radius
    mid_h = -T / 2.0 if fmap.normal_in.dot(fmap.rho0) < 0 else T / 2.0
    plane_pt = base + fmap.rho0 * mid_h
    wires = local.slice(fmap.rho0, plane_pt.dot(fmap.rho0))
    tools = []
    lo_r = fmap.inner_radius - gap
    hi_r = fmap.inner_radius + T + gap
    for wire in wires:
        try:
            tool = _boolean_ready(_fold_wire(fmap, wire, base, lo_r, hi_r))
            if tool is not None:
                tools.append(tool)
                continue
        except Exception:
            pass  # a polygon through dense points below is always possible
        try:
            tool = _boolean_ready(_fold_polygon(fmap, wire, base, lo_r, hi_r))
        except Exception as exc:
            raise UnfoldError(
                tr("the cut across the bend at Face{number} could not be folded: {error}", number=fmap.index + 1, error=str(exc))
            )
        if tool is None:
            raise UnfoldError(
                tr("the cut across the bend at Face{number} could not be folded into a clean solid", number=fmap.index + 1)
            )
        tools.append(tool)
    return tools


def _bop_ok(shape):
    try:
        from .bop_check import bop_check

        bop_check(shape)  # (minutes on a one-face thread's faces)
        return True
    except Exception:
        return False


def _boolean_ready(tool):
    """The folded tool as a boolean can use it, or None. A curve folded onto the bend lies a
    hair off the cylinders it bounds ("InvalidCurveOnSurface"); OpenCASCADE's booleans then
    silently do nothing with the tool (a cut laid flat from a bend's inside face was not
    folded back at all, the part left unchanged without a word): its tolerance is raised
    until the boolean checker accepts it."""
    if tool is None or tool.isNull():
        return None
    # one check (about 66 ms); a tool that fails it gets a ten-thousandth of a millimetre of
    # tolerance, which is what the checker wants (a tool that passes is left alone: raising
    # its tolerance can make it fail). refold() still refuses a cut that takes nothing.
    if _bop_ok(tool):
        return tool
    for tol in (1e-4, 1e-3):
        fixed = tool.copy()
        try:
            fixed.fixTolerance(tol)
        except Exception:
            continue
        if _bop_ok(fixed):
            return fixed
    return None


def _to_radius(fmap, base, radius):
    h = radius - fmap.radius

    def fn(p):
        return fmap.fold_local(p + fmap.rho0 * (h - (p - base).dot(fmap.rho0)))

    return fn


def _fold_wire(fmap, wire, base, lo_r, hi_r):
    """The cut's outline folded edge by edge onto the inner and outer radius (a straight
    edge across the bend becomes a smooth curve), joined by ruled faces through the
    thickness: a few clean faces on the folded part."""
    rings = []
    caps = []
    source = []
    for e in wire.OrderedEdges:
        if e.isClosed():  # a hole: four open pieces, so both rings start at the same place
            a, b = e.FirstParameter, e.LastParameter
            source += [
                e.Curve.toShape(a + (b - a) * i / 4, a + (b - a) * (i + 1) / 4) for i in range(4)
            ]
        else:
            source.append(e)
    for radius in (lo_r, hi_r):
        fn = _to_radius(fmap, base, radius)
        edges = [m for m in (_map_edge(e, fn, False) for e in source) if m is not None]
        rings.append(edges)
        cylinder = Part.Cylinder()
        cylinder.Center = fmap.center
        cylinder.Axis = fmap.axis
        cylinder.Radius = radius
        cap = Part.Face(cylinder, Part.Wire(edges))
        cap.validate()
        caps.append(cap)
    sides = [Part.makeRuledSurface(a, b) for a, b in zip(rings[0], rings[1])]
    shell = Part.Shell(sides + caps)
    shell.fix(1e-7, 1e-7, 1e-7)
    from .shell_solid import solid_of

    tool = solid_of(shell)
    if not tool.isValid() or tool.Volume < 1e-9:
        raise UnfoldError("ruled tool not valid")  # no-tr
    return tool


def _fold_polygon(fmap, wire, base, lo_r, hi_r):
    # dense steps: a straight edge of the flat across the bend folds into an arc
    step = max(0.01, min(0.2, fmap.rn * 0.03))
    pts = wire.discretize(Distance=step)
    if len(pts) > 1 and (pts[0] - pts[-1]).Length < 1e-7:
        pts = pts[:-1]
    if len(pts) < 3:
        raise UnfoldError(tr("the cut's outline is too small"))
    rings = []
    for radius in (lo_r, hi_r):
        fn = _to_radius(fmap, base, radius)
        ring = [fn(p) for p in pts]
        ring.append(ring[0])
        rings.append(Part.makePolygon(ring))
    tool = Part.makeLoft(rings, True, True)
    if tool.Volume < 0:
        tool.reverse()
    return tool
