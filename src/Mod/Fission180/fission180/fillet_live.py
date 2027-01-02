# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillet's and Chamfer's live picture: the round (or bevel) of every picked edge following
the radius / distance arrow on every mouse move, in a few milliseconds, while the exact solid
is built only when the mouse rests or is let go (fillet_ui.BlendPanel), as Draft does
(draft_live.py). Before, nothing moved on a big part until the mouse rested.

Picture(info, spec, groups, ...) prepares the picked edges once per set of picks and options
(which edges each selection set rounds, sample points along each edge with the two faces'
normals there: fillet_live_core.py); points(spec) works out the band of every edge for the
sizes in `spec` (numpy: one multiply-add per point for a round). Overlay draws them over the
see-through part before the step, in the part's colour with the lines where the round meets
the faces, never pickable: Coin nodes the dialog owns, so nothing stays behind.

The picture is the rolling ball's band (a round) or the flat band (a chamfer) in the plane
square to the edge at each sample, cut where two picked edges meet: exact for flat faces and
for a flat face meeting a cylinder, a cone or an extruded wall (the usual cases), close
elsewhere (a round's corner patch where three rounded edges meet is not drawn); the exact
solid replaces it as soon as the mouse rests.

A size past what the part can take (Luca, 2026-12-17: 19.64 mm on the top edges of a 20 mm
square prism drew the bands crossing each other in a pyramid poking out of the top): the
picture stops at the largest size it can still show (Picture.trouble: a band cut at both its
corners into less than nothing, a band whose far line turns back on itself, two bands on one
face running into each other, a band leaving the part; live_stop.Stop) while the size goes on
to the exact limit (value_limits).
"""

import math

from . import blend, edge_kind, fillet_core, fillet_section, fillet_sets, live_stop
from . import fillet_live_core as core

try:  # FreeCAD ships numpy
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None

ARC_STEPS = 8  # segments across a round
MAX_SAMPLES = 96  # along one curved edge


def _t(v):
    return (float(v.x), float(v.y), float(v.z))


def plan(info, spec, groups, refs2=(), features=(), features2=()):
    """[(edge name, how its size is found)] of the edges the step rounds or bevels, each once,
    as fillet_sets builds them (an edge picked on its own beats a face that has it; a set with
    Tangent Chain off rounds only its picked edges). The size is a dict:
      {"kind": "ball", "row": i, "type": "constant" | "chord" | "variable" | "rule",
       "chain": (reversed, start, end), "run": k, "layout": fillet_sets.Layout}
                         (Variable: where the edge lies along run k of its set)
      {"kind": "bevel", "row": i, "ref": 0 | 1}   (the face Distance 1 is measured on)
      {"kind": "conic", "row": i, "d1": face}   (Asymmetric: the face Distance 1 is on)
    Full Round has no arrow to drag: nothing (an empty list)."""
    out = []
    rows = spec.get("sets", [])
    if spec.get("kind") == "chamfer":
        owner, taken = {}, set()
        for i, refs in enumerate(groups):
            picked = [r for r in refs if r.startswith("Edge")]
            for name in blend.blended_edges(info, picked):
                owner.setdefault(name, i)
        for i, (row, refs) in enumerate(zip(rows, groups)):
            if not refs:
                continue
            flip = bool(row.get("flip"))
            for name in fillet_sets._expand(info, refs):
                if name in taken or owner.get(name, i) != i:
                    continue
                taken.add(name)
                ref = blend.reference_face(info, name, flip)
                out.append((name, {"kind": "bevel", "row": i, "ref": ref}))
        return out
    mode = spec.get("mode", "fillet")
    if mode == "full_round":
        return []
    if mode == "rule":
        names = fillet_sets.rule_edges(
            info, spec, groups[0] if groups else [], features, refs2, features2
        )
        return [(n, {"kind": "ball", "row": None, "type": "rule"}) for n in names]
    taken = set()
    for i, (row, refs) in enumerate(zip(rows, groups)):
        if not refs or row.get("radius_type") != "variable":
            continue
        chain = bool(row.get("tangent_chain", True))
        try:
            layout = fillet_sets.Layout(info, refs, chain)
        except Exception:
            layout = None
        for name, rev, s0, s1, run in fillet_sets.chain_points(info, refs, chain):
            size = {"kind": "ball", "row": i, "type": "variable", "chain": (rev, s0, s1)}
            size.update(run=run, layout=layout)
            out.append((name, size))
        for name in blend.blended_edges(info, refs):
            taken.update(info.chain(name))
    for i, (row, refs) in enumerate(zip(rows, groups)):
        if not refs or row.get("radius_type") != "asymmetric":
            continue
        chain = bool(row.get("tangent_chain", True))
        sides = fillet_sets.asymmetric_faces(info, refs, chain, bool(row.get("flip")))
        every = info.shape.Edges
        for name, face in sides.items():
            if not fillet_section.sweeps(info.shape, int(name[4:]), every):
                # an edge the exact solid refuses at every size: no picture of a round that
                # never comes (Luca, 2026-12-18: a picture over his tapered prism, refused)
                raise ValueError("an Asymmetric round cannot be swept along %s" % name)  # no-tr
            out.append((name, {"kind": "conic", "row": i, "d1": face}))
        taken.update(sides)
    for name, i, wanted in fillet_sets._claims(info, rows, groups, taken):
        if wanted:
            rtype = rows[i].get("radius_type", "constant")
            out.append((name, {"kind": "ball", "row": i, "type": rtype}))
    return out


ROOM_AT = (0.0, 0.25, 0.5, 0.75, 1.0)  # where along an inside corner its room is measured


def _rims(info, face):
    """[(rim, its bounding box)]: the outside edges of `face`, asked once per face of a part
    (kept on `info`)."""
    known = info.__dict__.setdefault("_fission180_rims", [])
    for other, rims in known:
        if other.isSame(face):
            return rims
    rims = []
    for boundary in face.Edges:
        try:
            name = info.edge_name(boundary)
            data = info.frame(name) if name else None
        except Exception:
            continue
        if data is not None and data["convex"]:
            box = boundary.BoundBox
            box.enlarge(1e-5)
            rims.append((boundary, box))
    known.append((face, rims))
    return rims


def _room(info, edge, faces, orientations):
    """(room on face 0, room on face 1) of an inside corner: how far each flat face goes
    across from the edge (square to it) before the line across crosses an outside edge of
    that face (a rim: the ledge's), the least of ROOM_AT places along the edge; infinite on
    a face without rims, or not flat. A band wider than that runs past the rim (the round
    on the foot of Luca's prism standing 2 mm inside the cylinder's rim: the exact solid is
    cut flush by the wall; the picture was not). A rim that passes through the place itself
    (the side of a plate where a wall's foot ends) does not count. Only the rims are tried,
    one short distance each (a boolean of each line with the face took 2.5 s for the feet of
    36 bosses on one plate)."""
    import Part

    room = [float("inf"), float("inf")]
    t0, t1 = edge.FirstParameter, edge.LastParameter
    for k, (face, orientation) in enumerate(zip(faces, orientations)):
        if face.Surface.__class__.__name__ != "Plane":
            continue
        rims = _rims(info, face)
        if not rims:
            continue
        far = face.BoundBox.DiagonalLength * 2.0 + 1.0
        for fraction in ROOM_AT:
            t = t0 + (t1 - t0) * fraction
            try:
                point = edge.valueAt(t)
                tangent = edge.tangentAt(t)
                if tangent.Length < 1e-12:
                    continue
                tangent.normalize()
                u, v = face.Surface.parameter(point)
                normal = face.normalAt(u, v)
                normal.normalize()
                into = blend._into_face(face, point, tangent, normal, orientation)
                if into is None:
                    continue
                ray = Part.makeLine(point, point + into * far)
                here = Part.Vertex(point)
            except Exception:
                continue
            for rim, box in rims:
                try:
                    if not box.intersect(point, into):
                        continue  # (the line across misses it: a quick test first)
                    if rim.distToShape(here)[0] < 1e-6:
                        continue  # (it passes through this place)
                    gap, pairs, _info = ray.distToShape(rim)
                except Exception:
                    continue
                if gap < 1e-6:
                    for on_ray, _on_rim in pairs:
                        room[k] = min(room[k], (on_ray - point).Length)
    return tuple(room)


class _Edge:
    """One edge's samples: points, tangents, the faces' normals and the directions across
    them, and (a round) the ball directions V of fillet_live_core.ball_dirs."""

    def __init__(self, info, name, size, deflection):
        edge = blend.element(info.shape, name)
        faces = info.faces_of(name)
        if edge is None or len(faces) != 2:
            raise ValueError("%s has no two faces" % name)  # no-tr
        self.name, self.size = name, size
        orientations = [blend.orientation_in(f, edge) for f in faces]
        t0, t1 = edge.FirstParameter, edge.LastParameter
        length = edge.Length
        curved = not edge_kind.is_line(edge)  # (an edge FreeCAD cannot name: sampled as curved)
        if curved:
            try:
                count = len(edge.discretize(Deflection=deflection))
            except Exception:
                count = 16
            count = max(8, min(MAX_SAMPLES, count))
        else:
            variable = size.get("type") in ("variable", "chord")
            count = 9 if variable else 2
        params = []
        for k in range(count):
            f = k / float(count - 1)
            try:
                params.append((f, edge.getParameterByLength(f * length)))
            except Exception:
                params.append((f, t0 + (t1 - t0) * f))
        steps = ARC_STEPS if size["kind"] in ("ball", "conic") else 1
        kinds = set()  # inside (False) / outside (True) corner along the edge
        self.points, self.tangents, self.n0, self.n1 = [], [], [], []
        self.into0, self.into1, self.fractions, self.dirs = [], [], [], []
        for f, t in params:
            point = edge.valueAt(t)
            tangent = edge.tangentAt(t)
            if tangent.Length < 1e-12:
                continue
            tangent.normalize()
            normals, into = [], []
            for face, orientation in zip(faces, orientations):
                try:
                    u, v = face.Surface.parameter(point)
                    normal = face.normalAt(u, v)
                except Exception:
                    normal = None
                if normal is None or normal.Length < 1e-12:
                    break
                normal.normalize()
                direction = blend._into_face(face, point, tangent, normal, orientation)
                if direction is None:
                    break
                normals.append(normal)
                into.append(direction)
            if len(normals) != 2:
                continue
            n0, n1 = _t(normals[0]), _t(normals[1])
            convex = normals[1].dot(into[0]) < 0
            kinds.add(bool(convex))
            try:
                if size["kind"] == "conic":
                    dirs = core.conic_dirs(n0, n1, _t(into[0]), _t(into[1]), steps)
                else:
                    dirs = core.ball_dirs(n0, n1, convex, steps) if steps > 1 else None
            except ValueError:
                continue  # tangent faces here (a smooth end): nothing to round
            if steps == 1 and core.turn(n0, n1) < 1e-6:
                continue
            self.points.append(_t(point))
            self.tangents.append(_t(tangent))
            self.n0.append(n0)
            self.n1.append(n1)
            self.into0.append(_t(into[0]))
            self.into1.append(_t(into[1]))
            self.fractions.append(f)
            self.dirs.append(dirs)
        if len(self.points) < 2:
            raise ValueError("%s: no corner to round" % name)  # no-tr
        self.faces = faces  # (info.faces_of's order: face 0, face 1)
        self.cols = steps + 1
        self.convex = kinds.pop() if len(kinds) == 1 else None
        self.planes = []  # (plane, rows it cuts)
        self._end_faces(info, edge, faces)
        # Asymmetric: which of the two faces (info.faces_of's order) has Distance 1
        self.d1_index = 0
        if size["kind"] == "conic" and size.get("d1") is not None:
            self.d1_index = 1 if faces[1].isSame(size["d1"]) else 0
        # an inside corner: how far each face goes across from the edge before a rim (an
        # outside edge: the ledge's rim) cuts it; past that the band would hang in the air
        # (the exact solid is cut flush there: no picture of it)
        self.room = None
        if self.convex is False:
            self.room = _room(info, edge, faces, orientations)
        if _np is not None:
            self.P = _np.array(self.points, dtype=float)
            self.T = _np.array(self.tangents, dtype=float)
            self.I0 = _np.array(self.into0, dtype=float)
            self.I1 = _np.array(self.into1, dtype=float)
            cos = _np.clip(_np.einsum("ij,ij->i", _np.array(self.n0), _np.array(self.n1)), -1, 1)
            self.turn = _np.arccos(cos)
            if steps > 1 and size["kind"] == "conic":
                self.A = _np.array([d[0] for d in self.dirs], dtype=float)  # (rows, cols, 3)
                self.B = _np.array([d[1] for d in self.dirs], dtype=float)
            elif steps > 1:
                self.V = _np.array(self.dirs, dtype=float)  # (rows, cols, 3)
            rev, s0, s1 = size.get("chain", (False, 0.0, 1.0))
            f = _np.array(self.fractions, dtype=float)
            self.position = s0 + (s1 - s0) * ((1.0 - f) if rev else f)

    def _end_faces(self, info, edge, faces):
        """The band ends on a flat face at each end of the edge (the side face a round stops
        on, when it is not square to the edge: the end of a spline wall's top edge): the
        points past that face are slid back onto it."""
        for point, away, rows in self.ends():
            try:
                vertex = min(
                    edge.Vertexes,
                    key=lambda v: (v.Point - __import__("FreeCAD").Vector(*point)).Length,
                )
                around = info.faces_at(vertex)  # (kept with the shape: asked once per vertex)
            except Exception:
                continue
            for face in around:
                if any(face.isSame(f) for f in faces):
                    continue
                if face.Surface.__class__.__name__ != "Plane":
                    continue
                try:
                    u, v = face.Surface.parameter(vertex.Point)
                    normal = _t(face.normalAt(u, v))
                except Exception:
                    continue
                if abs(core.dot(normal, away)) < 0.05:
                    continue  # along the edge: it does not end the band
                # keep the material side of that face (its outward normal points away)
                self.planes.append(((_t(vertex.Point), core.scale(normal, -1.0)), list(rows)))

    def ends(self):
        """[(end point, direction leaving it along the edge, rows near it)] of both ends."""
        n = len(self.points)
        half = max(1, (n + 1) // 2)
        first = (self.points[0], self.tangents[0], range(0, half))
        last = (self.points[-1], core.scale(self.tangents[-1], -1.0), range(n - half, n))
        return [first, last]


class Picture:
    """The bands of one step's picked edges for one set of picks and options (not sizes)."""

    def __init__(self, info, spec, groups, refs2=(), features=(), features2=(), placement=None):
        if _np is None:
            raise ValueError("numpy is not available")  # no-tr
        self.kind = spec.get("kind", "fillet")
        self.placement = placement
        diag = self.diag = max(info.shape.BoundBox.DiagonalLength, 1e-3)
        self.deflection = max(0.002 * diag, 0.01)
        self.tol = max(1e-5, 1e-6 * diag)
        self.edges = []
        for name, size in plan(info, spec, groups, refs2, features, features2):
            try:
                self.edges.append(_Edge(info, name, size, self.deflection))
            except ValueError:
                continue
        if not self.edges:
            raise ValueError("nothing to draw")  # no-tr
        self._mitres()
        self._index()
        # what no solid can have (trouble): the part's box (live_stop.part_box), the bands'
        # rails along their edges, where each band's line across a flat face meets another's
        self.box, self.margin = live_stop.part_box(info.shape, 2e-4 * diag + 10.0 * self.tol)
        self._memo = None
        self._prepare_checks()
        self._hits = self._crossings()

    def _mitres(self):
        """Where two drawn edges meet, each band is cut at the plane halving the corner.
        Where an inside corner and an outside edge meet, no picture: the kernel blends that
        corner in one run (or does not fit it at that size), and two bands cut flat there
        looked like a round that fits (Luca, 2026-12-15: a prism's edge and its foot on a
        cylinder, drawn at 3.59 mm where only 1.97 mm fits together). The dialog then shows
        the exact solid each time the value rests."""
        ends = [(e, end) for e in self.edges for end in e.ends()]
        for edge, (point, away, rows) in ends:
            for other, (opoint, oaway, _r) in ends:
                if other is edge:
                    continue
                if core.norm(core.sub(point, opoint)) > self.tol * 10.0:
                    continue
                if None not in (edge.convex, other.convex) and edge.convex != other.convex:
                    raise ValueError("an inside corner and an outside edge meet: no picture")  # no-tr
                plane = core.mitre(point, away, oaway)
                if plane is not None:
                    edge.planes.append((plane, list(rows)))

    def _index(self):
        """The triangles and outline polylines (indices into points()), set once."""
        self.triangles, self.lines = [], []
        base = 0
        for e in self.edges:
            rows, cols = len(e.points), e.cols

            def at(i, j, base=base, cols=cols):
                return base + i * cols + j

            for i in range(rows - 1):
                for j in range(cols - 1):
                    self.triangles.append((at(i, j), at(i + 1, j), at(i + 1, j + 1)))
                    self.triangles.append((at(i, j), at(i + 1, j + 1), at(i, j + 1)))
            self.lines.append([at(i, 0) for i in range(rows)])  # where it meets face 0
            self.lines.append([at(i, cols - 1) for i in range(rows)])  # ... face 1
            self.lines.append([at(0, j) for j in range(cols)])  # the ends
            self.lines.append([at(rows - 1, j) for j in range(cols)])
            base += rows * cols
        self.count = base

    # -- the sizes --------------------------------------------------------------------------
    @staticmethod
    def _row(spec, size):
        row = size.get("row")
        if row is None:
            return spec
        sets = spec.get("sets", [])
        if row >= len(sets):
            raise ValueError("the selection set is gone")  # no-tr
        return sets[row]

    def _radii(self, spec, e):
        data = self._row(spec, e.size)
        kind = e.size.get("type")
        n = len(e.points)
        if kind == "rule":
            r = _np.full(n, float(spec.get("radius", 1.0)))
        elif kind == "chord":
            half = _np.sin(e.turn / 2.0)
            if (half < 1e-6).any():
                raise ValueError("tangent faces")  # no-tr
            r = float(data.get("chord", 1.0)) / (2.0 * half)
        elif kind == "variable":
            layout = e.size.get("layout")
            if layout is None:
                raise ValueError("the edges of this set cannot be laid out")  # no-tr
            laws = fillet_core.run_laws(
                data.get("start", 1.0),
                data.get("end", 1.0),
                [list(p) for p in data.get("points", [])],
                layout.runs,
                layout.smooth,
            )
            law = laws[e.size.get("run", 0)]
            positions, radii = [p for p, _r in law], [x for _p, x in law]
            r = _np.array([core.smooth(positions, radii, x) for x in e.position])
        else:
            r = _np.full(n, float(data.get("radius", 1.0)))
        if (r <= 0).any() or not _np.isfinite(r).all():
            raise ValueError("a radius must be more than 0")  # no-tr
        return r

    def _distances(self, spec, e):
        """(distance on face 0, distance on face 1) per sample."""
        data = self._row(spec, e.size)
        ctype = data.get("chamfer_type", "equal")
        n = len(e.points)
        d1 = float(data.get("distance", 1.0))
        if d1 <= 0:
            raise ValueError("a distance must be more than 0")  # no-tr
        first = _np.full(n, d1)
        if ctype == "two":
            d2 = float(data.get("distance2", d1))
            if d2 <= 0:
                raise ValueError("a distance must be more than 0")  # no-tr
            second = _np.full(n, d2)
        elif ctype == "angle":
            a = math.radians(float(data.get("angle", 45.0)))
            gamma = math.pi - e.turn
            far = _np.sin(gamma + a)
            if not 0.0 < a < math.pi or (a + gamma >= math.pi - 1e-9).any() or (far <= 1e-9).any():
                raise ValueError("the bevel never reaches the other face")  # no-tr
            second = d1 * math.sin(a) / far
        else:
            second = first
        if e.size.get("ref", 0) == 0:
            return first, second
        return second, first

    def _conic(self, spec, e):
        """(distance on face 0, distance on face 1) of an Asymmetric band."""
        data = self._row(spec, e.size)
        d1 = float(data.get("distance", 1.0))
        d2 = float(data.get("distance2", d1))
        if d1 <= 0 or d2 <= 0:
            raise ValueError("a distance must be more than 0")  # no-tr
        return (d1, d2) if e.d1_index == 0 else (d2, d1)

    @staticmethod
    def _cut(e, pts):
        """The band's points past the planes that end it slid back onto them, along the edge
        (in place); returns which points moved (rows, cols)."""
        moved = _np.zeros(pts.shape[:2], dtype=bool)
        for (origin, normal), rows in e.planes:
            o = _np.array(origin)
            m = _np.array(normal)
            sub = pts[rows]
            d = (sub - o) @ m
            along = e.T[rows] @ m
            ok = _np.abs(along) > 1e-9
            safe = _np.where(ok, along, 1.0)[:, None]
            past = (d < 0) & ok[:, None]
            shift = _np.where(past, d / safe, 0.0)
            pts[rows] = sub - shift[:, :, None] * e.T[rows][:, None, :]
            moved[rows] |= past
        return moved

    def _bands(self, spec):
        """[(points (rows, cols, 3), which were slid back by a plane, (reach on face 0, on
        face 1) per row)] of every edge for the sizes in `spec`, not placed; the last ones are
        kept (trouble() looks at the points the draw then takes). ValueError as points()."""
        shape, numbers = live_stop.flatten(spec)
        key = (shape, tuple(numbers))
        if self._memo is not None and self._memo[0] == key:
            return self._memo[1]
        bands = []
        for e in self.edges:
            if e.size["kind"] == "ball":
                r = self._radii(spec, e)
                pts = e.P[:, None, :] + r[:, None, None] * e.V
                reach = r * _np.tan(e.turn / 2.0)  # where it meets each face
                reach = (reach, reach)
            elif e.size["kind"] == "conic":
                a, b = self._conic(spec, e)
                pts = e.P[:, None, :] + a * e.A + b * e.B
                n = len(e.points)
                reach = (_np.full(n, float(a)), _np.full(n, float(b)))
            else:
                a, b = self._distances(spec, e)
                pts = _np.stack([e.P + a[:, None] * e.I0, e.P + b[:, None] * e.I1], axis=1)
                reach = (a, b)
            if e.room is not None:
                for k in (0, 1):
                    if _np.max(reach[k]) > e.room[k] * (1.0 + 1e-6) + 1e-9:
                        raise ValueError("an inside corner's band runs past a rim")  # no-tr
            moved = self._cut(e, pts)
            bands.append((pts, moved, reach))
        self._memo = (key, bands)
        return bands

    def points(self, spec):
        """(rows*cols) x 3 numpy array of every band's points for the sizes in `spec`, in
        global coordinates; ValueError when a size cannot make a band (0 or less), or an
        inside corner's band would run past the rim of a face it stands on (the exact solid
        is cut flush there, the picture would hang in the air: bug 5)."""
        out = _np.concatenate([pts.reshape(-1, 3) for pts, _m, _r in self._bands(spec)], axis=0)
        return self._place(out)

    # -- what no solid can have ------------------------------------------------------------------
    def _prepare_checks(self):
        """Once per picture: each band at a tiny size (its shape without the size), the
        points of each band on the kept side of the planes cutting its other end there, and
        its rails along the edge (live_stop.Outline over the band at size 0)."""
        tiny = max(1e-4 * self.diag, self.tol * 10.0)
        where, origins, normals = [], [], []  # (each kept point and its plane, flat)
        for e, start in zip(self.edges, self._starts()):
            if e.size["kind"] == "ball":
                ref = e.P[:, None, :] + tiny * e.V
            elif e.size["kind"] == "conic":
                ref = e.P[:, None, :] + tiny * (e.A + e.B)
            else:
                ref = _np.stack([e.P + tiny * e.I0, e.P + tiny * e.I1], axis=1)
            self._cut(e, ref)
            for (origin, normal), rows in e.planes:
                o, m = _np.array(origin), _np.array(normal)
                kept = ((ref - o) @ m) >= -self.tol
                kept[rows] = False  # (the rows it cuts lie on it)
                index = _np.nonzero(kept.reshape(-1))[0]
                if len(index):
                    where.append(start + index)
                    origins.append(_np.repeat(o[None, :], len(index), axis=0))
                    normals.append(_np.repeat(m[None, :], len(index), axis=0))
        self._keeps = None
        if where:
            self._keeps = (
                _np.concatenate(where),
                _np.concatenate(origins),
                _np.concatenate(normals),
            )
        flat = _np.concatenate(
            [_np.repeat(e.P[:, None, :], e.cols, axis=1).reshape(-1, 3) for e in self.edges],
            axis=0,
        )
        pairs = []
        for e, start in zip(self.edges, self._starts()):
            rows, cols = len(e.points), e.cols
            pairs += [
                (start + i * cols + j, start + (i + 1) * cols + j)
                for i in range(rows - 1)
                for j in range(cols)
            ]
        self._rails = live_stop.Outline(flat, pairs, self.tol)

    def _starts(self):
        out, base = [], 0
        for e in self.edges:
            out.append(base)
            base += len(e.points) * e.cols
        return out

    CROSSING_BUDGET = 5000000  # line-segment pairs looked at once per picture (~50 ms)

    def _reach_at(self):
        """Where each band's reach on each face lies in trouble()'s flat array: edge i, face
        k, row r at start[i] + k * rows + r."""
        out, base = [], 0
        for e in self.edges:
            out.append(base)
            base += 2 * len(e.points)
        return out

    def _crossings(self):
        """Where the line across a flat face from each sample of an outside edge first meets
        another picked outside edge whose band lies on that face too (or its own, across a
        round face): arrays (mine, theirs at the segment's start, at its end, fraction along
        it, distance) into trouble()'s flat reaches. Two rounds that take away more together
        than that run into each other (a bar's two top edges rounded by more than half its
        width: refused); nothing else shows it (their lines do not turn back, nothing leaves
        the part). Not for inside corners: rounds that add material may overlap (two bosses'
        feet on a plate, 10 mm apart, rounded by 9 mm: the step builds it, and the picture lay
        on it). Worked out face by face, all its bands' segments at once."""
        empty = (_np.zeros(0, dtype=int),) * 3 + (_np.zeros(0), _np.zeros(0))
        at = self._reach_at()
        groups = {}  # a flat face's hashCode -> [(edge index, its face k, the face)]
        for ie, e in enumerate(self.edges):
            if e.convex is not True:
                continue
            for k in (0, 1):
                face = e.faces[k]
                try:
                    if face.Surface.__class__.__name__ != "Plane":
                        continue
                    key = face.hashCode()
                except Exception:
                    continue
                groups.setdefault(key, []).append((ie, k, face))
        near = max(self.tol * 100.0, 1e-6)
        budget = self.CROSSING_BUDGET
        found = []
        for members in groups.values():
            first = members[0][2]
            members = [m for m in members if m[2].isSame(first)]
            try:
                normal = _np.array(_t(first.Surface.Axis), dtype=float)
            except Exception:
                continue
            normal = normal / max(_np.linalg.norm(normal), 1e-12)
            u = _np.cross(normal, [1.0, 0.0, 0.0])
            if _np.linalg.norm(u) < 0.1:
                u = _np.cross(normal, [0.0, 1.0, 0.0])
            u = u / _np.linalg.norm(u)
            basis = _np.stack([u, _np.cross(normal, u)], axis=1)  # 3 x 2
            # every segment of every band on this face: start, way along, where its band
            # goes (into the face), and its reaches' places
            starts, ways, backs, lo, hi = [], [], [], [], []
            for io, ko, _f in members:
                o = self.edges[io]
                if len(o.points) < 2:
                    continue
                into = (o.I0 if ko == 0 else o.I1) @ basis
                starts.append(o.P[:-1] @ basis)
                ways.append((o.P[1:] - o.P[:-1]) @ basis)
                backs.append(0.5 * (into[:-1] + into[1:]))
                rows = _np.arange(len(o.points) - 1)
                lo.append(at[io] + ko * len(o.points) + rows)
                hi.append(at[io] + ko * len(o.points) + rows + 1)
            if not starts:
                continue
            a, seg, back = _np.concatenate(starts), _np.concatenate(ways), _np.concatenate(backs)
            lo, hi = _np.concatenate(lo), _np.concatenate(hi)
            for ie, k, _f in members:
                e = self.edges[ie]
                origin = e.P @ basis
                way = (e.I0 if k == 0 else e.I1) @ basis
                n = len(origin)
                budget -= n * len(a)
                if budget < 0:
                    break
                den = way[:, None, 0] * seg[None, :, 1] - way[:, None, 1] * seg[None, :, 0]
                w = a[None, :, :] - origin[:, None, :]
                ok = _np.abs(den) > 1e-12
                den = _np.where(ok, den, 1.0)
                dist = (w[..., 0] * seg[None, :, 1] - w[..., 1] * seg[None, :, 0]) / den
                frac = (w[..., 0] * way[:, None, 1] - w[..., 1] * way[:, None, 0]) / den
                facing = (way @ back.T) < 0.0  # (its band comes this way: the line leaves)
                ok &= (dist > near) & (frac >= -1e-9) & (frac <= 1.0 + 1e-9) & facing
                dist = _np.where(ok, dist, _np.inf)
                j = _np.argmin(dist, axis=1)
                rows = _np.arange(n)
                hit = dist[rows, j]
                keep = _np.isfinite(hit)
                if keep.any():
                    found.append(
                        (
                            at[ie] + k * n + rows[keep],
                            lo[j[keep]],
                            hi[j[keep]],
                            _np.clip(frac[rows[keep], j[keep]], 0.0, 1.0),
                            hit[keep],
                        )
                    )
            if budget < 0:
                break
        if not found:
            return empty
        return tuple(_np.concatenate([f[i] for f in found]) for i in range(5))

    def trouble(self, spec):
        """Why no solid can look like the picture at the sizes in `spec` (None: one can): a
        band cut at its corners into less than nothing (each corner's plane past the other
        end: the prism's four top edges rounded by more than half its width), a rail that
        turns back (a round on a circle's edge wider than the circle), two rounds of outside
        edges on one face running into each other, or a point outside the part. ValueError
        as points()."""
        bands = self._bands(spec)
        flat = _np.concatenate([pts.reshape(-1, 3) for pts, _m, _r in bands], axis=0)
        if self._keeps is not None:
            where, origins, normals = self._keeps
            side = _np.einsum("ij,ij->i", flat[where] - origins, normals)
            if (side < -self.tol * 10.0).any():
                return "a band is cut into less than nothing at its corners"  # no-tr
        moved = _np.concatenate([mv.reshape(-1) for _p, mv, _r in bands], axis=0)
        if self._rails.turned(flat, skip=moved):
            return "a band's line turns back on itself"  # no-tr
        mine, lo, hi, frac, dist = self._hits
        if len(mine):
            reach = _np.concatenate([r[k] for _p, _m, r in bands for k in (0, 1)])
            theirs = reach[lo] * (1.0 - frac) + reach[hi] * frac
            if (reach[mine] + theirs > dist * (1.0 + 1e-6) + self.tol * 10.0).any():
                return "two bands run into each other"  # no-tr
        if live_stop.outside_box(flat, self.box, self.margin):
            return "a band leaves the part"  # no-tr
        return None

    def _place(self, pts):
        if self.placement is None:
            return pts
        m = self.placement.toMatrix()
        a = _np.array(
            [
                (m.A11, m.A12, m.A13, m.A14),
                (m.A21, m.A22, m.A23, m.A24),
                (m.A31, m.A32, m.A33, m.A34),
            ],
            dtype=float,
        )
        return pts @ a[:, :3].T + a[:, 3]


def picture_of(feature):
    """(Picture in the feature's own coordinates, base shape) of an existing Fillet / Chamfer
    (FreeCAD's or Fission 180's) at its sizes: the golden checks compare it with the result."""
    if fillet_sets.is_sets(feature):
        base, spec, flat, refs2, features, features2 = fillet_sets.read(feature)
        groups = fillet_core.split_refs(spec, flat)
    else:
        kind = blend.kind_of(feature)
        base, flat = blend.refs_of(feature)
        spec = fillet_core.default_spec(kind)
        spec["sets"][0].update(blend.read(feature))
        groups, refs2, features, features2 = [list(flat)], [], [], []
    info = blend.ShapeInfo(base.Shape)
    return Picture(info, spec, groups, refs2, features, features2), spec


class Overlay:
    """The live picture in the 3D view: the bands in the part's colour, the lines where they
    meet the faces dark, never picked. show() moves the points only (the triangles are set
    once per picture)."""

    NAME = "Fission180BlendLive"

    def __init__(self, view, color=(0.8, 0.8, 0.8), line_color=(0.1, 0.1, 0.1)):
        from pivy import coin

        self.view = view
        self.picture = None
        self.root = coin.SoSeparator()
        self.root.setName(self.NAME)
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        offset = coin.SoPolygonOffset()  # in front of the see-through faces it touches
        offset.factor = -1.0
        offset.units = -1.0
        self.root.addChild(offset)
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE  # lit from both sides
        hints.creaseAngle = 0.8  # a round shades smoothly
        self.root.addChild(hints)
        material = coin.SoMaterial()
        material.diffuseColor.setValue(*color)
        material.specularColor.setValue(0.2, 0.2, 0.2)
        material.shininess = 0.3
        self.root.addChild(material)
        self.coords = coin.SoCoordinate3()
        self.root.addChild(self.coords)
        self.faces = coin.SoIndexedFaceSet()
        self.root.addChild(self.faces)
        lines = coin.SoSeparator()  # takes the coordinates above
        style = coin.SoDrawStyle()
        style.lineWidth = 2.0
        lines.addChild(style)
        line_material = coin.SoMaterial()
        line_material.diffuseColor.setValue(*line_color)
        line_material.emissiveColor.setValue(*line_color)
        lines.addChild(line_material)
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        lines.addChild(light)
        self.line_set = coin.SoIndexedLineSet()
        lines.addChild(self.line_set)
        self.root.addChild(lines)
        self.shown = False
        self.spec = None  # the sizes drawn (held where the picture stops: live_stop.Stop)
        self.stop = live_stop.Stop()

    def set_picture(self, picture):
        self.picture = picture
        self.stop = live_stop.Stop()
        index = []
        for a, b, c in picture.triangles:
            index += [a, b, c, -1]
        self.faces.coordIndex.setNum(0)
        if index:
            self.faces.coordIndex.setValues(0, len(index), index)
        lines = []
        for line in picture.lines:
            lines += list(line) + [-1]
        self.line_set.coordIndex.setNum(0)
        if lines:
            self.line_set.coordIndex.setValues(0, len(lines), lines)
        self.spec = None

    def _possible(self, spec):
        return self.picture.trouble(spec) is None

    def show(self, spec, start=None):
        """Draw the bands for the sizes in `spec` (adds the node to the view the first time).
        Past what the part can take they stop at the largest sizes on the way there that they
        can show (live_stop.Stop: from the sizes drawn last, or from `start`, the sizes of the
        last preview that worked); `spec` then says what is drawn. ValueError when a size
        makes no band, or nothing on the way can be drawn (the caller hides the picture)."""
        drawn = self.stop.at(spec, self._possible, start)
        if drawn is None:
            raise ValueError("no size on the way can be drawn")  # no-tr
        if self.shown and self.spec is not None and drawn is not spec and drawn == self.spec:
            return  # (held where the picture stops: it is drawn already)
        spec = drawn
        pts = self.picture.points(spec).tolist()
        self.coords.point.setNum(len(pts))
        if pts:
            self.coords.point.setValues(0, len(pts), pts)
        if not self.shown:
            self.view.getSceneGraph().addChild(self.root)
            self.shown = True
        self.spec = spec

    def hide(self):
        if not self.shown:
            return
        self.shown = False
        self.spec = None
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass  # the view went with its document
