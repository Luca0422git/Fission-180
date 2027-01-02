# SPDX-License-Identifier: LGPL-2.1-or-later
"""Live pictures for Press Pull / Offset Face, Shell and Extrude: while their handle is
dragged, the faces that move follow every mouse move as a picture (a fraction of a
millisecond per move), and the exact solid is built only when the mouse rests or is let go
(taskui.Panel.schedule(settle=True)), as Draft does since 2026-10-22 (draft_live.py).

    OffsetPicture   Press Pull / Offset Face: the picked faces moved along their normals
                    (flat faces slide, cylinders and spheres change radius), their points on
                    the faces beside them sliding along those faces, and side quads between
                    the old and the new outline where material is added.
    ShellPicture    Shell: the kept faces offset inward (and / or outward) by the wall, the
                    opened faces' rims drawn as the ring between the outlines.
    ExtrudePicture  Extrude (distances, taper, thin wall, both sides / symmetric): the
                    profile's triangles at both ends and quads along its outline.

Each point moves along a straight line as the value changes (live_core.py): its start and
one or two directions are worked out once per set of picks, a mouse move only scales them.
Every picture is drawn by draft_live.Overlay (the part's colour with dark edges, never
picked, nodes the dialog owns). Live (below) keeps one per dialog: it hides the preview solid
while the picture shows, shows the part before the step see-through, and puts everything
back when the exact solid comes, at OK / Cancel / Undo, or when the value is refused.

A value past what the part can take (a face pushed through the opposite one, a wall thicker
than half the part, a taper wider than the profile): the picture stops at the furthest value
it can still show (Mesh.trouble, live_stop.py) while the value goes on to the exact limit.
"""

import bisect
import math

from . import edge_faces
from . import live_core as core
from . import live_stop, log, warn
from .neon_scene_core import Live as LiveColour

try:  # FreeCAD ships numpy; the plain loop is the fallback
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None


def _tuple(v):
    return (float(v.x), float(v.y), float(v.z))


class Mesh:
    """Points that move with the values (start + a * A + b * B, a and b per group), their
    triangles and their polylines. Subclasses give coefficients(values) -> {group: (a, b)}."""

    def __init__(self, shape_size, placement=None):
        diag = max(float(shape_size), 1e-3)
        self.deflection = max(0.0015 * diag, 0.01)
        self.tol = max(1e-5, 1e-7 * diag)
        self.placement = placement
        self.points, self.pa, self.pb, self.pg = [], [], [], []
        self.line_points, self.la, self.lb, self.lg = [], [], [], []
        self.triangles = []
        self.lines = []  # point counts per polyline
        self._arrays = None
        self._moves = {}  # (_offset_move) rows -> core.offset_move(rows), while building
        self._shares = {}  # (_rows) id(face) -> (face, its normal if it is flat, its share), while building
        # what no solid can have (trouble): the part's box (unplaced; None: the picture may
        # leave it) and how far a point may lie outside it (live_stop.part_box), the outlines'
        # pieces
        self.size = diag
        self.box = None
        self.margin = self.tol
        self._outline = None
        self._raw_memo = None  # (coefficient table, unplaced points): trouble() then the draw

    def _rows(self, p, faces, share):
        """[(normal at p, share(face))] of `faces`. What does not depend on the point is asked once per face object
        (kept with it: an id taken again by another object never matches)."""
        rows = []
        for f in faces:
            known = self._shares.get(id(f))
            if known is None or known[0] is not f:
                known = self._shares[id(f)] = (f, self.info.flat_normal(f), share(f))
            n = known[1] if known[1] is not None else self.info.normal(f, p)
            if n is not None:
                rows.append((n, known[2]))
        return rows

    def _built(self):
        """What was only kept for the build is let go."""
        self._moves, self._shares, self.info._keys, self.info._beside = {}, {}, {}, {}

    def _offset_move(self, rows):
        """core.offset_move(rows), worked out once per set of rows while the picture is built
        (a pure function; most points of a face share their rows: 2,306 different sets for
        the 40,356 points of a Shell of an 80-hole plate)."""
        key = tuple((tuple(n), r) for n, r in rows)
        found = self._moves.get(key)
        if found is None:
            found = self._moves[key] = core.offset_move(rows)
        return found

    # -- building -------------------------------------------------------------------------------
    def add_point(self, p, a, b=(0.0, 0.0, 0.0), group=0):
        self.points.append(p)
        self.pa.append(a)
        self.pb.append(b)
        self.pg.append(group)
        return len(self.points) - 1

    def add_line(self, items):
        """items: [(point, A, B, group)]."""
        if len(items) < 2:
            return
        for p, a, b, g in items:
            self.line_points.append(p)
            self.la.append(a)
            self.lb.append(b)
            self.lg.append(g)
        self.lines.append(len(items))

    def compile(self):
        if _np is None:
            return
        # (the outlines' pieces, for trouble(): once per picture)
        self._outline = live_stop.Outline(
            self.line_points, live_stop.pairs_of(self.lines), self.tol
        )
        self._arrays = [
            (
                _np.array(self.points, dtype=float).reshape(-1, 3),
                _np.array(self.pa, dtype=float).reshape(-1, 3),
                _np.array(self.pb, dtype=float).reshape(-1, 3),
                _np.array(self.pg, dtype=int),
            ),
            (
                _np.array(self.line_points, dtype=float).reshape(-1, 3),
                _np.array(self.la, dtype=float).reshape(-1, 3),
                _np.array(self.lb, dtype=float).reshape(-1, 3),
                _np.array(self.lg, dtype=int),
            ),
        ]

    # -- moving ---------------------------------------------------------------------------------
    def coefficients(self, values):
        raise NotImplementedError

    def fits(self, values):
        """False for values this picture cannot show exactly (the overlay then stops it at the
        furthest values on the way that it can: live_stop.Stop)."""
        return True

    def shows(self, values):
        """False when the picture cannot show values of this kind at all, whatever their size
        (Live.show then shows none and the dialog's exact preview follows on pauses); values
        it can show only up to a point are fits()'s."""
        return True

    def _table(self, values):
        coef = self.coefficients(values)
        size = max([0] + list(coef.keys())) + 1
        ta, tb = [0.0] * size, [0.0] * size
        for g, (a, b) in coef.items():
            ta[g], tb[g] = float(a), float(b)
        return ta, tb

    def _raw(self, ta, tb):
        """[face points, line points] (numpy, unplaced) for a coefficient table; the last one
        is kept (trouble() looks at the points the draw then takes)."""
        key = (tuple(ta), tuple(tb))
        if self._raw_memo is not None and self._raw_memo[0] == key:
            return self._raw_memo[1]
        out = []
        ca, cb = _np.array(ta), _np.array(tb)
        for p, a, b, g in self._arrays:
            if len(p) == 0:
                out.append(p)
                continue
            out.append(p + ca[g][:, None] * a + cb[g][:, None] * b)
        self._raw_memo = (key, out)
        return out

    def inside(self, values):
        """The groups whose points must stay inside the part at these values (box)."""
        return ()

    def trouble(self, values, _unused=None):
        """Why no solid can look like the picture at these values (None: it can): an outline
        that turned back on itself (a face shrank through nothing), or a point that left the
        part where the picture must stay inside it (live_stop.py)."""
        if self._arrays is None or self._outline is None:
            return None
        faces, lines = self._raw(*self._table(values))
        if len(lines) and self._outline.turned(lines):
            return "an outline turns back on itself"  # no-tr
        groups = self.inside(values)
        if self.box is not None and groups and len(faces):
            mask = _np.isin(self._arrays[0][3], list(groups))
            if mask.any() and live_stop.outside_box(faces[mask], self.box, self.margin):
                return "it leaves the part"  # no-tr
        return None

    def points_at(self, values, _unused=None):
        """(face points, line points) for the values, in global coordinates (lists)."""
        ta, tb = self._table(values)
        if self._arrays is not None:
            return tuple(self._place_np(q).tolist() if len(q) else [] for q in self._raw(ta, tb))
        faces = self._move_py(self.points, self.pa, self.pb, self.pg, ta, tb)
        lines = self._move_py(self.line_points, self.la, self.lb, self.lg, ta, tb)
        return self._place_py(faces), self._place_py(lines)

    @staticmethod
    def _move_py(points, pa, pb, pg, ta, tb):
        out = []
        for p, a, b, g in zip(points, pa, pb, pg):
            s, t = ta[g], tb[g]
            out.append(
                (p[0] + s * a[0] + t * b[0], p[1] + s * a[1] + t * b[1], p[2] + s * a[2] + t * b[2])
            )
        return out

    def _matrix(self):
        if self.placement is None:
            return None
        m = self.placement.toMatrix()
        return (
            (m.A11, m.A12, m.A13, m.A14),
            (m.A21, m.A22, m.A23, m.A24),
            (m.A31, m.A32, m.A33, m.A34),
        )

    def _place_np(self, pts):
        m = self._matrix()
        if m is None or len(pts) == 0:
            return pts
        a = _np.array(m, dtype=float)
        return pts @ a[:, :3].T + a[:, 3]

    def _place_py(self, pts):
        m = self._matrix()
        if m is None:
            return pts
        return [
            (
                m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
                m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
                m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
            )
            for x, y, z in pts
        ]


# -- faces of a solid: normals, edges, what each point lies on -----------------------------------
class _Bounds(list):
    """Faces.boundary's list, which knows the edges whose boxes reach a given x: on a face with
    hundreds of holes each of its thousands of points looked at every edge (a quarter of a
    minute for Shell's picture of a plate with 280 holes)."""

    MANY = 32

    def near(self, x):
        """The entries whose box holds `x` (and maybe others), in the list's order."""
        if len(self) < self.MANY:
            return self
        index = getattr(self, "_index", None)
        if index is None:
            if any(entry[2] is None for entry in self):
                return self  # (on() says so)
            order = sorted(range(len(self)), key=lambda i: self[i][2][0])
            starts = [self[i][2][0] for i in order]
            widest = max(entry[2][3] - entry[2][0] for entry in self)
            index = self._index = (order, starts, widest)
        order, starts, widest = index
        slack = 1e-9 * (1.0 + abs(x) + widest)
        first = bisect.bisect_left(starts, x - widest - slack)
        found = sorted(order[first : bisect.bisect_right(starts, x)])
        return [self[i] for i in found if self[i][2][3] >= x]


class Faces:
    """Questions about the faces of one shape, answered once per face / edge / vertex."""

    def __init__(self, shape, deflection, tol):
        import Part

        self.shape = shape
        self.deflection = deflection
        self.tol = tol
        self._Face = Part.Face
        self._flat = {}
        self._edge_faces = {}
        self._vertex_faces = {}
        self._polylines = {}
        self._known = {}  # id(face) -> (face, its number): _number(), once per face object
        self._same = {}  # hash -> [(face, its number)]
        self._count = 0
        self._feet = {}  # a face's number -> where points lie on it (near_faces.Foot)
        self._keys = {}  # id(shape) -> (shape, key): key() of each face object, once
        self._beside = {}  # id(edge or vertex) -> (it, [(number, face)] around it), for on()

    def key(self, shape):
        # asked for every point of a build: kept per face object, with the object itself so
        # that an id taken again by another object never matches
        kept = self._keys.get(id(shape))
        if kept is None or kept[0] is not shape:
            kept = self._keys[id(shape)] = (shape, (shape.hashCode(), str(shape.Orientation)))
        return kept[1]

    def _number(self, face):
        """A number of its own for each face of the shape, the same for every Python object
        FreeCAD hands out for it (isSame), asked for every point of a build."""
        kept = self._known.get(id(face))
        if kept is None:
            same = self._same.setdefault(face.hashCode(), [])
            number = next((n for f, n in same if f.isSame(face)), None)
            if number is None:
                number = self._count = self._count + 1
                same.append((face, number))
            kept = self._known[id(face)] = (face, number)
        return kept[1]

    def index(self, face):
        for i, f in enumerate(self.shape.Faces):
            if f.isSame(face):
                return i
        return None

    def flat_normal(self, face):
        """The outward normal of a flat face (one for all its points), else None."""
        k = self.key(face)
        if k in self._flat:
            return self._flat[k]
        normal = None
        if face.Surface.__class__.__name__ == "Plane":
            try:
                u0, u1, v0, v1 = face.ParameterRange
                normal = core.unit(_tuple(face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))))
            except Exception:
                normal = None
        self._flat[k] = normal
        return normal

    def normal(self, face, p):
        flat = self.flat_normal(face)
        if flat is not None:
            return flat
        import FreeCAD as App

        from . import near_faces

        try:
            number = self._number(face)
            foot = self._feet.get(number)
            if foot is None:
                foot = self._feet[number] = near_faces.Foot(face)
            u, v = foot.parameter(App.Vector(*p), 2.0 * self.deflection + self.tol)
            return core.unit(_tuple(face.normalAt(u, v)))
        except Exception:
            return None

    def faces_of_edge(self, edge):
        k = edge.hashCode()
        if k not in self._edge_faces:
            try:
                self._edge_faces[k] = edge_faces.around(self.shape, edge, "Face")
            except Exception:
                self._edge_faces[k] = []
        return self._edge_faces[k]

    def faces_of_vertex(self, vertex):
        k = vertex.hashCode()
        if k not in self._vertex_faces:
            try:
                self._vertex_faces[k] = edge_faces.around(self.shape, vertex, "Face")
            except Exception:
                self._vertex_faces[k] = []
        return self._vertex_faces[k]

    def polyline(self, edge):
        k = edge.hashCode()
        if k not in self._polylines:
            try:
                pts = [_tuple(q) for q in edge.discretize(Deflection=self.deflection)]
            except Exception:
                pts = []
            box = edge.BoundBox
            box.enlarge(self.deflection * 2.0 + self.tol * 10.0)
            self._polylines[k] = (pts, box)
        return self._polylines[k]

    def boundary(self, face):
        """[(edge, polyline, box, [vertex (point, faces)])] of a face. The box is the edge's
        (grown) bounding box as (xmin, ymin, zmin, xmax, ymax, zmax), tested in Python by
        on() for every point (a call into FreeCAD per point and edge took most of a Shell's
        time); None for a box that is not valid (on() then fails as BoundBox.isInside did)."""
        out = _Bounds()
        for edge in face.Edges:
            pts, box = self.polyline(edge)
            if box.isValid():
                box = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
            else:
                box = None
            ends = [(_tuple(v.Point), v) for v in edge.Vertexes]
            out.append((edge, pts, box, ends))
        return out

    def _around(self, element, faces):
        """[(number, face)] of the faces around an edge or a vertex, once per object (kept with it); faces:
        faces_of_edge or faces_of_vertex."""
        known = self._beside.get(id(element))
        if known is None or known[0] is not element:
            known = self._beside[id(element)] = (element, [(self._number(f), f) for f in faces(element)])
        return known[1]

    def on(self, p, face, bounds):
        """The faces point p (on `face`) lies on: itself, the faces across the edges it lies
        on, and every face of a vertex it sits at."""
        found = [face]
        seen = {self._number(face)}
        reach = self.deflection * 1.5 + self.tol * 10.0
        corner = self.tol * 100.0
        x, y, z = p

        def take(faces):
            for number, f in faces:
                if number not in seen:
                    seen.add(number)
                    found.append(f)

        for edge, pts, box, ends in bounds.near(x) if isinstance(bounds, _Bounds) else bounds:
            if box is None:
                raise FloatingPointError("Invalid bounding box")  # no-tr (BoundBox.isInside's)
            # inside the box, its sides included (BoundBox.isInside)
            if not (box[0] <= x <= box[3] and box[1] <= y <= box[4] and box[2] <= z <= box[5]):
                continue
            at_vertex = False
            for q, vertex in ends:
                if abs(x - q[0]) <= corner and core.norm(core.sub(p, q)) <= corner:
                    take(self._around(vertex, self.faces_of_vertex))
                    at_vertex = True
            if at_vertex or core.near_polyline(p, pts, reach):
                take(self._around(edge, self.faces_of_edge))
        return found


# -- Press Pull / Offset Face --------------------------------------------------------------------
def _offset_not_shown(shape, moved):
    """Why OffsetPicture cannot show this Press Pull exactly, or None. Its points move in step
    with the distance; the exact result does not, in three cases (each was off by up to the
    whole distance against the exact solid, live check of the press-pull-complex fix):
    - a face that stays runs smoothly into a moved one (a dome on its cylinder, a slot's
      round end): the neighbour goes on along its own surface by sqrt((r+d)^2 - r^2);
    - every picked face is a round: Press Pull changes their radius, it does not move them;
    - a moved face is freeform: its edge slides along the faces beside it on a curve."""
    try:
        from . import presspull_blends, presspull_core

        if all(presspull_blends.is_blend(f) for f in moved):
            return "rounds: their radius changes"  # no-tr
        analytic = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")
        if any(type(f.Surface).__name__ not in analytic for f in moved):
            return "a freeform face"  # no-tr
        smooth = presspull_core._tangent_neighbours(shape, moved)
        # (rounds along the faces are taken off and made again, which the picture follows)
        if any(not presspull_blends.is_blend(n) for _f, n in smooth):
            return "a face beside it runs smoothly into it"  # no-tr
    except Exception:
        return None
    return None


class OffsetPicture(Mesh):
    """Faces `names` of `shape` moved by the value along their outward normals; the faces beside
    them stay (the moved points slide along them). Side quads join the old and the new outline
    where no other moved face continues it; they show only while the value adds material
    (`grows`: values > 0)."""

    # the old outline of a side quad: where the value adds material (POS) or takes it away
    # (NEG) the quad lies on the new solid's face beside it; otherwise it is folded flat onto
    # the moved face (NEVER: a face that continues the moved one)
    MOVE, POS, NEG, NEVER = 0, 1, 2, 3

    def __init__(self, shape, names, placement=None, slab=False):
        super().__init__(shape.BoundBox.DiagonalLength, placement)
        self.info = Faces(shape, self.deflection, self.tol)
        # slab: every side quad shown: the picture is the slab between the old and the new
        # face (Press Pull pushing in shows the material taken away so, in red)
        self.slab = slab
        self.moved = [shape.getElement(n) for n in names]
        if not self.moved:
            raise ValueError("no faces")  # no-tr
        self._why_not = _offset_not_shown(shape, self.moved)
        # (a face that isSame one of them has the same hashCode: the set answers most asks)
        self._moved_hashes = {f.hashCode() for f in self.moved}
        self._build()
        self._built()
        self.compile()
        self.box, self.margin = live_stop.part_box(shape, 2e-4 * self.size + 10.0 * self.tol)

    def shows(self, values):
        """Not for moves a picture whose points move in step with the distance cannot show
        (_offset_not_shown): no picture then, the exact preview follows on pauses."""
        return self._why_not is None

    def inside(self, values):
        """Pushed in, the faces move into the part: they stay inside it (pushed further than
        the face across, they would come out on the other side)."""
        if float(values["distance"]) < 0.0:
            return (self.MOVE, self.POS, self.NEG, self.NEVER)
        return ()

    def _is_moved(self, face):
        return face.hashCode() in self._moved_hashes and any(face.isSame(f) for f in self.moved)

    def _move_of(self, p, faces):
        return self._offset_move(self._rows(p, faces, lambda f: 1.0 if self._is_moved(f) else 0.0))

    def _build(self):
        done = {}  # hashCode -> the edges done with it (isSame only among those)
        for face in self.moved:
            bounds = self.info.boundary(face)
            pts, tris = face.tessellate(self.deflection)
            base = len(self.points)
            for q in pts:
                p = _tuple(q)
                self.add_point(p, self._move_of(p, self.info.on(p, face, bounds)), group=self.MOVE)
            self.triangles += [(a + base, b + base, c + base) for a, b, c in tris]
            for edge, line, _box, _ends in bounds:
                same = done.setdefault(edge.hashCode(), [])
                if any(edge.isSame(e) for e in same) or len(line) < 2:
                    continue
                same.append(edge)
                moves = [self._move_of(p, self.info.on(p, face, bounds)) for p in line]
                self.add_line([(p, w, (0.0, 0.0, 0.0), self.MOVE) for p, w in zip(line, moves)])
                others = [f for f in self.info.faces_of_edge(edge) if not f.isSame(face)]
                if any(self._is_moved(f) for f in others):
                    continue  # two moved faces meet here: no side
                group = self._side(face, edge, line, others)
                first_old = len(self.points)
                for p, w in zip(line, moves):
                    self.add_point(p, w, group=group)
                first_new = len(self.points)
                for p, w in zip(line, moves):
                    self.add_point(p, w, group=self.MOVE)
                self.triangles += core.strip(len(line), first_old, first_new)

    def _side(self, face, edge, line, others):
        """Which values the side quad along `edge` shows for (POS, NEG or NEVER): the slab
        between the old and the new face lies on the inner side of the face beside it (its
        quad is then a piece of that face) when the face runs on away from the edge against
        that face's outward normal (a box's top pulled up, beside its sides; a hole's wall
        pushed out, beside its floor)."""
        import FreeCAD as App

        if not others or len(line) < 2:
            return self.NEVER
        mid = line[len(line) // 2]
        k = len(line) // 2
        a, b = line[max(0, k - 1)], line[min(len(line) - 1, k + 1)]
        tangent = core.unit(core.sub(b, a))
        own = self.info.normal(face, mid)
        beside = self.info.normal(others[0], mid)
        if own is None or beside is None or core.norm(tangent) < 0.5:
            return self.NEVER
        into = core.unit(core.cross(own, tangent))
        step = max(self.deflection * 2.0, self.tol * 100.0)
        try:
            probe = App.Vector(*core.add(mid, core.scale(into, step)))
            if not face.isInside(probe, step * 0.5, True):
                into = core.scale(into, -1.0)
        except Exception:
            return self.NEVER
        c = core.dot(into, beside)
        if c < -1e-6:
            return self.POS
        if c > 1e-6:
            return self.NEG
        return self.NEVER

    def coefficients(self, values):
        d = float(values["distance"])
        if self.slab:
            return {
                self.MOVE: (d, 0.0),
                self.POS: (0.0, 0.0),
                self.NEG: (0.0, 0.0),
                self.NEVER: (0.0, 0.0),
            }
        return {
            self.MOVE: (d, 0.0),
            self.POS: (0.0 if d > 0 else d, 0.0),
            self.NEG: (0.0 if d < 0 else d, 0.0),
            self.NEVER: (d, 0.0),
        }


# -- Shell ------------------------------------------------------------------------------------------
class ShellPicture(Mesh):
    """The walls of a Shell: every face of `shape` but the opened ones (`names`) offset by the
    inside wall inward and / or by the outside wall outward (`direction`). The rim of each
    opened face is the ring between the two outlines. Curved faces are offset point by point
    along their normals (exact for cylinders and spheres)."""

    INNER, OUTER, ZERO = 0, 1, 2

    def __init__(self, shape, names, direction="inside", placement=None):
        super().__init__(shape.BoundBox.DiagonalLength, placement)
        self.info = Faces(shape, self.deflection, self.tol)
        self.direction = direction
        self.opened = [shape.getElement(n.lstrip("?")) for n in names]
        # (a face that isSame an opened one has the same hashCode: the set answers most asks)
        self._opened_hashes = {f.hashCode() for f in self.opened}
        self.kept = [f for f in shape.Faces if not any(f.isSame(o) for o in self.opened)]
        self.walls = []
        if direction in ("inside", "both"):
            self.walls.append(self.INNER)
        if direction in ("outside", "both"):
            self.walls.append(self.OUTER)
        if not self.walls:
            raise ValueError("no wall")  # no-tr
        self._build()
        self._built()
        self.compile()
        self.box, self.margin = live_stop.part_box(shape, 2e-4 * self.size + 10.0 * self.tol)

    def inside(self, values):
        """The inside wall lies within the part."""
        return (self.INNER,)

    def _is_opened(self, face):
        return face.hashCode() in self._opened_hashes and any(face.isSame(f) for f in self.opened)

    def _move_of(self, p, faces):
        return self._offset_move(self._rows(p, faces, lambda f: 0.0 if self._is_opened(f) else 1.0))

    def _build(self):
        done = {}  # hashCode -> the edges done with it (isSame only among those)
        for face in self.kept:
            bounds = self.info.boundary(face)
            pts, tris = face.tessellate(self.deflection)
            moves = [self._move_of(_tuple(q), self.info.on(_tuple(q), face, bounds)) for q in pts]
            for wall in self.walls:
                base = len(self.points)
                for q, w in zip(pts, moves):
                    self.add_point(_tuple(q), w, group=wall)
                self.triangles += [(a + base, b + base, c + base) for a, b, c in tris]
            for edge, line, _box, _ends in bounds:
                same = done.setdefault(edge.hashCode(), [])
                if any(edge.isSame(e) for e in same) or len(line) < 2:
                    continue
                same.append(edge)
                lmoves = [self._move_of(p, self.info.on(p, face, bounds)) for p in line]
                for wall in self.walls:
                    self.add_line([(p, w, (0.0, 0.0, 0.0), wall) for p, w in zip(line, lmoves)])
                others = self.info.faces_of_edge(edge)
                if not any(self._is_opened(f) for f in others):
                    continue
                # the rim: between the inner and the outer outline (the part's own edge when
                # the wall is on one side only)
                low = self.INNER if self.INNER in self.walls else self.ZERO
                high = self.OUTER if self.OUTER in self.walls else self.ZERO
                first_a = len(self.points)
                for p, w in zip(line, lmoves):
                    self.add_point(p, w, group=low)
                first_b = len(self.points)
                for p, w in zip(line, lmoves):
                    self.add_point(p, w, group=high)
                self.triangles += core.strip(len(line), first_a, first_b)

    def coefficients(self, values):
        return {
            self.INNER: (-float(values.get("inside", 0.0)), 0.0),
            self.OUTER: (float(values.get("outside", 0.0)), 0.0),
            self.ZERO: (0.0, 0.0),
        }


# -- Extrude ------------------------------------------------------------------------------------------
class ExtrudePicture(Mesh):
    """The extrusion of flat profile faces (global coordinates) along `normal`: each face's
    triangles at both ends, quads along its outline from each end to the profile's plane, and
    the outline's corners as lines. A taper moves each loop of the outline in the profile's
    plane as extrude_prism builds it (`holes`, its HOLES): "fusion" every wall leans away
    from the material (a positive taper moves the outline out and the holes in: they narrow;
    a thin wall's band moves with the loop it follows, `bands`: per face None, or True for the
    band of a hole's loop), "outer" every loop with the outline (FreeCAD's Pad: an extrude
    made before 2026-12-17), "legacy" each loop as OpenCASCADE's offset goes (raw_sign).

    What it cannot draw exactly it does not draw. No picture at all (shows() False: the
    dialog's exact preview follows on pauses) for a taper on an outline with a sharp corner at
    a curved edge, or with curves other than lines and arcs (OpenCASCADE meets the moved curves
    where they cross, which is not where the corner's straight move goes, and its ruled side
    faces then lean differently). The overlay stops the picture (live_stop.Stop) where an
    offset passes the point where a piece of the outline shrinks to nothing (fits(), `reach`:
    a hole that closes, a side that vanishes), or where far-apart parts of one face's outline
    grow into each other (trouble(): a mouth that shuts, two holes that meet)."""

    END0, END1, MID, MIDLINE = 0, 1, 2, 3
    TANGENT = 1e-6  # |sin| of the angle between two edges that meet smoothly

    def __init__(self, faces, normal, holes="fusion", bands=None):
        import Part

        size = Part.makeCompound(faces).BoundBox.DiagonalLength if faces else 1.0
        super().__init__(size, None)
        if not faces:
            raise ValueError("no profile")  # no-tr
        self.normal = core.unit(_tuple(normal))
        self.holes = holes
        self.taper_exact = True  # (_face: False for an outline a taper is not drawn exactly on)
        self._segments = []  # (segment, change per unit offset) of every outline polyline
        self._rims = []  # (end, first line point, count, face) of the ends' outline polylines
        self._face_lines = []  # (first, end) polyline numbers of each face
        bands = list(bands) if bands is not None else [None] * len(faces)
        for index, face in enumerate(faces):
            first = len(self.lines)
            self._face(face, bands[index] if index < len(bands) else None, index)
            self._face_lines.append((first, len(self.lines)))
        self.reach = core.turn_over_range(self._segments)
        self._segments = None
        self.compile()
        try:
            self.crossing = self._walls_cross()
        except Exception as exc:  # (on any doubt no picture of a taper: never a wrong one)
            warn("extrude picture: walls not compared: %s" % exc)
            self.crossing = {1: len(faces) > 1, -1: len(faces) > 1}

    def _outward(self, face, edge, hole=False):
        """A function p -> the in-plane normal at p on this edge pointing away from what its
        loop encloses: out of the face on its outer loop, into the face on a hole's loop."""
        import FreeCAD as App

        n = self.normal

        def raw(p):
            try:
                u = edge.Curve.parameter(App.Vector(*p))
                t = _tuple(edge.tangentAt(u))
            except Exception:
                a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
                t = _tuple(b - a)
            return core.unit(core.cross(t, n))

        mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        m = raw(_tuple(mid))
        step = max(self.tol * 100.0, self.deflection)
        probe = App.Vector(*core.add(_tuple(mid), core.scale(m, step)))
        sign = 1.0
        try:
            if face.isInside(probe, self.tol, True):
                sign = -1.0
        except Exception:
            pass
        if hole:
            sign = -sign
        return lambda p: core.scale(raw(p), sign)

    def _check_corners(self, edges):
        """taper_exact False when an edge is neither a line nor an arc, or two edges meet in
        a sharp corner where one of them is curved."""
        from . import edge_kind

        ends = []  # (point, unit tangent, straight)
        for edge in edges:
            straight = edge_kind.is_line(edge)
            if not straight and not edge_kind.is_circle(edge):
                self.taper_exact = False
                return
            try:
                for u in (edge.FirstParameter, edge.LastParameter):
                    ends.append(
                        (_tuple(edge.valueAt(u)), core.unit(_tuple(edge.tangentAt(u))), straight)
                    )
            except Exception:
                self.taper_exact = False
                return
        near = max(self.tol * 100.0, 1e-6)
        cells = {}  # the ends by a grid of cells `near` wide (each end against its neighbours)
        for p, t, straight in ends:
            cell = tuple(int(math.floor(c / near)) for c in p)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for q, u, other in cells.get(
                            (cell[0] + dx, cell[1] + dy, cell[2] + dz), ()
                        ):
                            if straight and other:
                                continue
                            if core.norm(core.sub(p, q)) > near:
                                continue
                            if core.norm(core.cross(t, u)) > self.TANGENT:
                                self.taper_exact = False
                                return
            cells.setdefault(cell, []).append((p, t, straight))

    def _loop_sign(self, wire, hole, band):
        """+1 / -1: which way a positive taper moves this loop (away from / towards what it
        encloses), as extrude_prism.tapered does with `holes`."""
        from . import extrude_prism

        if self.holes == "legacy":
            sign = extrude_prism.raw_sign(wire)
            if sign == 0:
                self.taper_exact = False  # (cannot be told: no taper drawn)
                return 1
            return sign
        if self.holes == "fusion":
            return extrude_prism.loop_sign(hole, band)
        return 1

    def _face(self, face, band=None, index=0):
        n = self.normal
        try:
            outer = face.OuterWire
            wires = list(face.Wires)
        except Exception:
            outer, wires = None, []
        edges = []
        for wire in wires:
            hole = not wire.isSame(outer)
            sign = self._loop_sign(wire, hole, band)
            for edge in wire.Edges:
                try:
                    line = [_tuple(q) for q in edge.discretize(Deflection=self.deflection)]
                except Exception:
                    continue
                if len(line) < 2:
                    continue
                box = edge.BoundBox
                box.enlarge(self.deflection * 2.0 + self.tol * 10.0)
                ends = [_tuple(v.Point) for v in edge.Vertexes]
                away = self._outward(face, edge, hole)
                outward = (lambda f, k: lambda p: core.scale(f(p), k))(away, float(sign))
                edges.append((edge, line, box, ends, outward))
        self._check_corners([e[0] for e in edges])
        reach = self.deflection * 1.5 + self.tol * 10.0

        def move(p):
            import FreeCAD as App

            ms = []
            vec = App.Vector(*p)
            for edge, line, box, ends, outward in edges:
                if not box.isInside(vec):
                    continue
                at_end = any(core.norm(core.sub(p, q)) <= self.tol * 100.0 for q in ends)
                if at_end or core.near_polyline(p, line, reach):
                    ms.append(outward(p))
            if not ms:
                return (0.0, 0.0, 0.0)
            return core.in_plane_move(ms, n)

        pts, tris = face.tessellate(self.deflection)
        pts = [_tuple(q) for q in pts]
        moves = [move(p) for p in pts]
        # the ends: the second one's triangles turned (both face outward)
        for group, flip in ((self.END0, True), (self.END1, False)):
            base = len(self.points)
            for p, w in zip(pts, moves):
                self.add_point(p, n, w, group)
            for a, b, c in tris:
                self.triangles.append(
                    (a + base, c + base, b + base) if flip else (a + base, b + base, c + base)
                )
        corners, last = [], []

        def side_line(p, w):
            """The line along the side at a corner of the outline, once per corner."""
            if any(core.norm(core.sub(p, q)) <= self.tol * 100.0 for q in corners):
                return
            corners.append(p)
            self.add_line([(p, n, w, g) for g in (self.END0, self.MID, self.END1)])

        for edge, line, _box, _ends, _outward in edges:
            moves = [move(p) for p in line]
            for (p, w), (q, v) in zip(zip(line, moves), zip(line[1:], moves[1:])):
                self._segments.append((core.sub(q, p), core.sub(v, w)))
            rows = []
            for group in (self.END0, self.MID, self.END1):
                rows.append(len(self.points))
                for p, w in zip(line, moves):
                    self.add_point(p, n, w, group)
            self.triangles += core.strip(len(line), rows[0], rows[1])
            self.triangles += core.strip(len(line), rows[1], rows[2])
            for group in (self.END0, self.END1, self.MIDLINE):
                if group != self.MIDLINE:
                    self._rims.append((group, len(self.line_points), len(line), index))
                self.add_line([(p, n, w, group) for p, w in zip(line, moves)])
            side_line(line[0], moves[0])
            last.append((line[-1], moves[-1]))
        # An edge that runs against its loop (FreeCAD's sketch areas have them) starts where
        # the edge before it starts: until 2026-12-17 that corner had two lines and the
        # corner at its other end none (an area of one sketch against the same area drawn in
        # a sketch of its own, extrude_taper_picture_check). Every corner gets its line.
        for p, w in last:
            side_line(p, w)

    @staticmethod
    def _ends(values):
        (a0, o0), (a1, o1) = values["ends"]
        return (float(a0), float(o0)), (float(a1), float(o1)), float(values.get("start", a0))

    def coefficients(self, values):
        """values: {"ends": [(position, offset), (position, offset)], "start": position}
        (extrude_values): each end's position along the normal and how far its outline moves
        away from what each loop encloses (taper_offset), and the profile's plane, where the
        outline is as drawn. Its line shows only where the sides turn (a taper on both
        sides); elsewhere it lies on the first end's."""
        (a0, o0), (a1, o1), start = self._ends(values)
        mid = (start, 0.0)
        if "start" not in values:
            mid = (a0, o0)  # (the first end is the profile's plane: one side)
        kink = "start" in values and core.kinked([(a0, o0), (a1, o1)], start)
        return {
            self.END0: (a0, o0),
            self.END1: (a1, o1),
            self.MID: mid,
            self.MIDLINE: mid if kink else (a0, o0),
        }

    def trouble(self, values, _unused=None):
        """Mesh.trouble, and two pieces of one face's outline at an end meeting: far-apart
        parts of the profile grown into each other (a U's arms, a waist, a hole widened into
        the outline or into another hole), where the solid is no longer the moved outline."""
        found = super().trouble(values, _unused)
        if found is not None or self._arrays is None:
            return found
        try:
            (_a0, o0), (_a1, o1), _start = self._ends(values)
        except Exception:
            return None
        _faces, lines = self._raw(*self._table(values))
        for group, offset in ((self.END0, o0), (self.END1, o1)):
            if abs(offset) < 1e-12:
                continue  # (the outline as drawn: nothing grew into anything)
            rim = self._rim(group)
            if rim is None:
                continue
            index, pairs, faces, ref = rim
            flat = lines[index] @ self._plane
            if live_stop.meeting(flat, ref, pairs, faces, self.tol * 10.0):
                return "parts of the outline grow into each other"  # no-tr
        return None

    def _rim(self, group):
        """(line point indices, pieces by position in them, their face, those points as drawn
        in the plane) of an end's outline polylines, made once."""
        kept = self.__dict__.setdefault("_rim_arrays", {})
        if group in kept:
            return kept[group]
        found = None
        rims = [(start, count, face) for g, start, count, face in self._rims if g == group]
        if rims:
            index, pairs, faces = [], [], []
            for start, count, face in rims:
                base = len(index)
                index += range(start, start + count)
                pairs += [(base + k, base + k + 1) for k in range(count - 1)]
                faces += [face] * (count - 1)
            n = self.normal
            u = core.unit(core.cross(n, (1.0, 0.0, 0.0)))
            if core.norm(u) < 0.5:
                u = core.unit(core.cross(n, (0.0, 1.0, 0.0)))
            v = core.cross(n, u)
            self._plane = _np.array([u, v], dtype=float).T
            index = _np.array(index, dtype=int)
            ref = self._arrays[1][0][index] @ self._plane  # (the outline as drawn)
            found = (index, _np.array(pairs, dtype=int), _np.array(faces), ref)
        kept[group] = found
        return found

    def fits(self, values):
        """True when the picture shows these values exactly (see the class text)."""
        try:
            (_a0, o0), (_a1, o1), _start = self._ends(values)
        except Exception:
            return False
        if abs(o0) < 1e-12 and abs(o1) < 1e-12:
            return True
        if not self.taper_exact or self._crosses((o0, o1)):
            return False
        lo, hi = self.reach
        return all(lo < o < hi for o in (o0, o1))

    def shows(self, values):
        """False for a taper on an outline it is not drawn exactly on (taper_exact), or one
        that leans two faces' walls into each other (crossing): no picture. An offset past
        `reach` (a piece of the outline shrinks to nothing: past what the profile can take) is
        shown stopped at it (fits, live_stop.Stop)."""
        try:
            (_a0, o0), (_a1, o1), _start = self._ends(values)
        except Exception:
            return False
        if abs(o0) < 1e-12 and abs(o1) < 1e-12:
            return True
        return self.taper_exact and not self._crosses((o0, o1))

    def _crosses(self, offsets):
        crossing = getattr(self, "crossing", None) or {}
        return any(abs(o) > 1e-12 and crossing.get(1 if o > 0 else -1) for o in offsets)

    def _walls_cross(self):
        """{1: crossing, -1: crossing}: True when a taper of that sign leans the walls of two
        faces into each other, so that a line of one face's outline lies inside the other face
        (two touching areas of a thin extrude: inside +, centre +/-, outside -). The joined
        solid has no line there and its corner lines run through the other wall (until
        2026-12-17 such a picture drew them: extrude_taper_picture_check). Tried with a small
        offset of each sign at the far end; the faces are moved apart, never through each
        other, by the other sign or not at all."""
        found = {1: False, -1: False}
        if len(self._face_lines) < 2:
            return found
        n = self.normal
        u = core.unit(core.cross(n, (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0)))
        v = core.cross(n, u)
        eps = max(1e-3 * self.size, 1e-3)
        margin = 0.1 * eps
        for sign in (1, -1):
            _faces, lines = self.points_at({"ends": [(0.0, 0.0), (1.0, sign * eps)], "start": 0.0})
            outlines = []  # per face: its far end's segments in the plane, and their box
            for first, end in self._face_lines:
                segs, at = [], sum(self.lines[:first])
                for k in range(first, end):
                    count = self.lines[k]
                    if all(g == self.END1 for g in self.lg[at : at + count]):
                        flat = [(core.dot(q, u), core.dot(q, v)) for q in lines[at : at + count]]
                        segs += list(zip(flat, flat[1:]))
                    at += count
                xs = [c[0] for s in segs for c in s] or [0.0]
                ys = [c[1] for s in segs for c in s] or [0.0]
                outlines.append((segs, (min(xs), max(xs), min(ys), max(ys))))
            for i, (segs_i, box_i) in enumerate(outlines):
                for j, (segs_j, box_j) in enumerate(outlines):
                    if i == j or not segs_i or not segs_j or not _boxes_meet(box_i, box_j, margin):
                        continue
                    points = [p for s in segs_i for p in (s[0], _mid(s))]
                    if any(_strictly_inside(p, segs_j, margin) for p in points):
                        found[sign] = True
                        break
                if found[sign]:
                    break
        return found


def _boxes_meet(a, b, margin):
    return (
        a[0] <= b[1] + margin
        and b[0] <= a[1] + margin
        and a[2] <= b[3] + margin
        and b[2] <= a[3] + margin
    )


def _mid(segment):
    (x0, y0), (x1, y1) = segment
    return (0.5 * (x0 + x1), 0.5 * (y0 + y1))


def _strictly_inside(p, segments, margin):
    """True when the point lies inside the region the segments bound (even-odd, holes count)
    and further than `margin` from every one of them."""
    x, y = p
    inside = False
    for (x0, y0), (x1, y1) in segments:
        dx, dy = x1 - x0, y1 - y0
        length = dx * dx + dy * dy
        t = 0.0 if length < 1e-30 else max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length))
        if (x - x0 - t * dx) ** 2 + (y - y0 - t * dy) ** 2 <= margin * margin:
            return False
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * dx / dy:
            inside = not inside
    return inside


def extrude_ends(options, start=0.0):
    """[(position, offset)] of the two ends of an extrude with these (built) options, along the
    profile's normal times sign (see ExtrudePanel.live_make): offset is how far the outline
    moves away from what each of its loops encloses there (live_core.taper_offset: positive
    tapers widen)."""
    direction = options["direction"]
    ends = core.extrude_ends(
        direction,
        options["distance"],
        options.get("distance2", 0.0),
        options.get("measurement", "whole"),
        0.0,
    )
    (p0, l0), (p1, l1) = ends
    if direction == "symmetric":
        t0 = t1 = float(options.get("taper", 0.0))
    elif direction == "two_sides":
        t0, t1 = float(options.get("taper2", 0.0)), float(options.get("taper", 0.0))
    else:
        t0, t1 = 0.0, float(options.get("taper", 0.0))
    if direction != "symmetric":
        # the side is measured from the profile whichever way it goes (the sign is in the
        # picture's normal)
        p1 = abs(p1)
        p0 = -abs(p0)
    return [(start + p0, core.taper_offset(l0, t0)), (start + p1, core.taper_offset(l1, t1))]


def extrude_values(options, start=0.0):
    """The values of ExtrudePicture for an extrude with these (built) options starting at
    `start` along the profile's normal times sign."""
    return {"ends": extrude_ends(options, start), "start": float(start)}


def extrude_picture(profiles, options, merged=False):
    """(ExtrudePicture, its values) of an extrude of `profiles` with these (built, complete)
    options, as ExtrudePanel shows it; `merged`: profiles that touch as one outline (a taper,
    no thin wall: extrude.tapers_as_one)."""
    from . import extrude

    profiles = extrude.normalize(profiles)
    sign = extrude._sign1(profiles, options)
    sections = extrude.section_walls(profiles, options)
    faces = [face for face, _band in sections]
    bands = [band for _face, band in sections]
    if merged and len(faces) > 1:
        from . import extrude_prism

        faces = extrude_prism.merged_faces(faces)
        bands = [None] * len(faces)
    holes = extrude.hole_mode(dict(options, merge_profiles=bool(merged)))
    picture = ExtrudePicture(faces, extrude.profile_normal(profiles) * sign, holes, bands)
    return picture, extrude_picture_values(profiles, options)


def extrude_picture_values(profiles, options):
    """The values of extrude_picture's picture for these options."""
    from . import extrude

    profiles = extrude.normalize(profiles)
    sign = extrude._sign1(profiles, options)
    return extrude_values(options, extrude.start_offset_of(profiles, options) * sign)


# -- in the 3D view ------------------------------------------------------------------------------------
class Live:
    """One dialog's live picture: made once per set of picks (key), shown for values, hidden
    with everything put back. `looks`: a pickpanel.Looks to ghost the part with (the dialog's
    own, kept by it), else one of its own (restored on hide)."""

    def __init__(self, name, looks=None):
        self.name = name
        self.overlay = None
        self.key = None
        self.failed = None
        self.values = None
        self._own_looks = looks is None
        if looks is None:
            from . import pickpanel

            looks = pickpanel.Looks()
        self.looks = looks
        self._visible = []  # (view object, shown before) changed while the picture shows
        self.hid = False

    @property
    def shown(self):
        return self.overlay is not None and self.overlay.shown

    def ready(self, key):
        return self.overlay is not None and self.key == key

    def prepare(self, key, make, color=(0.8, 0.8, 0.8), line=(0.1, 0.1, 0.1)):
        """The Overlay with the pictures for `key` (made by make() once), or None."""
        if key is None or key == self.failed:
            return None
        if self.overlay is not None and getattr(self, "_colors", None) != (color, line):
            self.overlay.hide()  # another colour (an extrude turned into a cut): a new one
            self.overlay = None
            self.key = None
        if self.overlay is not None and self.key == key:
            return self.overlay
        try:
            pictures = make()
            if not pictures:
                raise ValueError("nothing to show")  # no-tr
            if self.overlay is None:
                import FreeCADGui as Gui

                from . import draft_live

                class _Overlay(draft_live.Overlay):
                    NAME = "Fission180LiveShape"

                self.overlay = _Overlay(Gui.ActiveDocument.ActiveView, color, line)
                self._colors = (color, line)
                if color == CUT_COLOR:
                    cut_look(self.overlay)
            self.overlay.hide()
            self.overlay.set_pictures(pictures)
            self.key = key
            return self.overlay
        except Exception as exc:
            self.failed = key
            self.key = None
            if self.overlay is not None:
                self.overlay.hide()
            log("%s: no live picture here (%s); the preview follows on pauses" % (self.name, exc))
            return None

    def show(self, key, make, values, hide=(), ghost=(), color=None, line=None, solid=()):
        """Show the picture of `key` at `values`; the objects of `hide` out of sight, those of
        `ghost` shown see-through, those of `solid` shown as they are. False when there is no
        picture (nothing changed)."""
        kwargs = {}
        if color is not None:
            kwargs["color"] = color
        if line is not None:
            kwargs["line"] = line
        overlay = self.prepare(key, make, **kwargs)
        if overlay is None or not all(_fits(p, values) for p in overlay.pictures):
            self.hide()
            return False
        overlay.show(values)
        # (what is drawn: past what the part can take, the furthest values the picture can
        # show, draft_live.Overlay)
        self.values = overlay.angles[0] if overlay.angles else values
        self._out_of_the_way(hide, ghost, solid)
        return True

    def _out_of_the_way(self, hide, ghost, solid=()):
        from . import pickpanel

        wanted = tuple(tuple(_name(o) for o in group) for group in (hide, ghost, solid))
        if self.hid:
            if wanted == getattr(self, "_arranged", wanted):
                return
            self._put_back()  # (an extrude turned into a cut while dragged: the part solid again)
        self._arranged = wanted
        self.hid = True
        for obj in solid:
            vobj = getattr(obj, "ViewObject", None) if pickpanel.alive(obj) else None
            if vobj is None:
                continue
            self._visible.append((vobj, shown(vobj)))
            vobj.makeTemporaryVisible(True)
        for obj in hide:
            vobj = getattr(obj, "ViewObject", None) if pickpanel.alive(obj) else None
            if vobj is None:
                continue
            self._visible.append((vobj, shown(vobj)))
            vobj.makeTemporaryVisible(False)
        for obj in ghost:
            vobj = getattr(obj, "ViewObject", None) if pickpanel.alive(obj) else None
            if vobj is None:
                continue
            self._visible.append((vobj, shown(vobj)))
            vobj.makeTemporaryVisible(True)
            if not self.looks.done("ghost:" + obj.Name):
                for node in pickpanel.nodes(vobj.RootNode, "SoMaterial"):
                    if node.getName().getString() == "ShapeMaterial":
                        self.looks.set(node, "transparency", pickpanel.GHOST / 100.0)

    def hide(self):
        """The picture away and the view as it was before it showed."""
        if self.overlay is not None:
            try:
                self.overlay.hide()
            except Exception:
                pass
        self.values = None
        self._put_back()

    def _put_back(self):
        """The objects the picture hid or showed see-through as they were."""
        if not self.hid:
            return
        self.hid = False
        visible, self._visible = self._visible, []
        for vobj, before in reversed(visible):
            try:
                vobj.makeTemporaryVisible(before)
            except Exception:
                pass  # the object went (its document closed)
        if self._own_looks:
            try:
                self.looks.restore()
            except Exception as exc:
                warn("%s live picture: %s" % (self.name, exc))

    def drop(self):
        self.hide()
        self.overlay = None
        self.key = None


def _fits(picture, values):
    """picture.shows(values) (Mesh.shows: a picture that cannot show values of this kind at
    all), else picture.fits(values); True for a picture without them. (Values it can show only
    up to a point are stopped there by the overlay: draft_live.Overlay, live_stop.Stop.)"""
    shows = getattr(picture, "shows", None) or getattr(picture, "fits", None)
    return True if shows is None else bool(shows(values))


def _name(obj):
    try:
        return obj.Name
    except Exception:  # (deleted)
        return ""


def shown(vobj):
    """True when a view object is drawn now (its temporary visibility counted)."""
    try:
        return bool(vobj.isVisible())
    except Exception:
        try:
            return bool(vobj.Visibility)
        except Exception:
            return False


def colors(obj):
    """(face colour, edge colour) of a part, for its live picture."""
    face, line = (0.8, 0.8, 0.8), (0.1, 0.1, 0.1)
    try:
        vobj = obj.ViewObject
        try:
            face = tuple(vobj.ShapeAppearance[0].DiffuseColor[:3])
        except Exception:
            face = tuple(vobj.ShapeColor[:3])
        line = tuple(vobj.LineColor[:3])
    except Exception:
        pass
    from . import theme

    return face, theme.neon3d(line, "outline")  # Neon Lights: the bodies' neon outline


CUT_COLOR = LiveColour((0.95, 0.20, 0.20), "cut")  # a cut's picture: the material taken away (cut_preview.RED)
CUT_LINE = LiveColour((0.85, 0.08, 0.08), "cut_edge")  # its edges (cut_preview.EDGE)
LIVE_XRAY_NAME = "Fission180LiveShapeXRay"


def cut_look(overlay):
    """A cut's live picture as its still picture looks (cut_preview.CutPreview): see-through
    red over the part, and fainter red where the part's walls hide it (the same points drawn
    again with no depth test). While the arrow was dragged the cut went the part's own colour
    with the part see-through, then red once the mouse rested (Luca, 2026-11-10: "when i drag
    it, the live view looks bad. It shouldnt be changing colors")."""
    try:
        from pivy import coin

        from . import cut_preview

        m = overlay.material
        m.diffuseColor.setValue(*cut_preview.RED)
        m.emissiveColor.setValue(*cut_preview.GLOW)
        m.specularColor.setValue(0.0, 0.0, 0.0)
        m.transparency.setValue(cut_preview.TRANSPARENCY)
        xray = coin.SoAnnotation()
        xray.setName(LIVE_XRAY_NAME)
        see = coin.SoMaterial()
        see.diffuseColor.setValue(*cut_preview.RED)
        see.emissiveColor.setValue(*cut_preview.GLOW)
        see.transparency.setValue(cut_preview.XRAY_TRANSPARENCY)
        xray.addChild(see)
        xray.addChild(overlay.coords)  # (the same nodes: moved once per drag step)
        xray.addChild(overlay.faces)
        xray.addChild(overlay.lines)
        overlay.root.addChild(xray)
    except Exception as exc:
        warn("cut picture: %s" % exc)


class LivePanel:
    """What a task dialog adds to show a live picture while its handle is dragged. The
    dialog gives live_key() (what the picture depends on besides the values; None: no
    picture), live_make() (the pictures), live_values(), and the objects to hide / show
    see-through while the picture shows; it calls live_show() on every drag step (then
    schedule(settle=True)), live_hide() once the exact solid is built, live_drop() in
    cleanup(). Nothing here lets an exception out."""

    LIVE_NAME = "Live picture"  # no-tr

    # -- what the dialog gives ------------------------------------------------------------------
    def live_key(self):
        return None

    def live_make(self):
        return []

    def live_values(self):
        return {}

    def live_hide_objects(self):
        return []

    def live_ghost_objects(self):
        return []

    def live_solid_objects(self):
        """Objects shown as they are while the picture shows (a cut's part: its red is drawn
        over it, as in the still picture)."""
        return []

    def live_colors(self):
        return None, None

    def live_looks(self):
        return None

    def live_shown(self, values):
        """Called each time the picture shows new values (tests check it)."""

    # -- the picture ----------------------------------------------------------------------------
    def live_view(self):
        live = self.__dict__.get("_live_view")
        if live is None:
            live = Live(self.LIVE_NAME, self.live_looks())
            self._live_view = live
        return live

    def live_show(self):
        """The picture at the dialog's values now; False when there is none (the exact
        solid then follows as before)."""
        if getattr(self, "_closed", False):
            return False
        try:
            key = self.live_key()
            live = self.live_view()
            if key is None:
                live.hide()
                return False
            color, line = self.live_colors()
            values = self.live_values()
            if not live.show(
                key,
                self.live_make,
                values,
                self.live_hide_objects(),
                self.live_ghost_objects(),
                color,
                line,
                self.live_solid_objects(),
            ):
                return False
            self.live_shown(live.values)  # (held where the picture stops, if past it)
            return True
        except Exception as exc:
            self.live_drop()
            warn("%s: %s" % (self.LIVE_NAME, exc))
            return False

    def live_hide(self):
        live = self.__dict__.get("_live_view")
        if live is None:
            return
        try:
            live.hide()
        except Exception as exc:
            warn("%s: %s" % (self.LIVE_NAME, exc))

    def live_drop(self):
        live = self.__dict__.pop("_live_view", None)
        if live is None:
            return
        try:
            live.drop()
        except Exception as exc:
            warn("%s: %s" % (self.LIVE_NAME, exc))

    def live_soon(self):
        """Make the picture of the picks now while nothing happens, so the first move of the
        handle does not wait for it."""
        try:
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, self._live_prepare)
        except Exception:
            pass

    def _live_prepare(self):
        try:
            if getattr(self, "_closed", False) or getattr(self.doc, "Recomputing", False):
                return
            key = self.live_key()
            live = self.live_view()
            if key is not None and not live.ready(key):
                color, line = self.live_colors()
                kwargs = {}
                if color is not None:
                    kwargs["color"] = color
                if line is not None:
                    kwargs["line"] = line
                live.prepare(key, self.live_make, **kwargs)
        except Exception as exc:
            warn("%s: %s" % (self.LIVE_NAME, exc))
