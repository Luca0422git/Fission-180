# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft's live picture: the drafted faces following the angle handle on every mouse move,
in a few milliseconds, while the exact solid is built only when the mouse rests or is let go
(draft_ui.DraftPanel; Luca, 2026-10-22: "The whole point of being able to drag the angle of
a draft is to see it update in real time").

Picture(shape, names, spec) prepares the picked faces once per set of picks (their triangles
and edges, the height of every point above the hinge, how the shifts of the faces it lies on
move it: draft_live_core.py); points(angle, angle2) moves them for an angle (numpy when it is
there). Overlay draws them over the see-through part before the step, in the part's own
colour with its edges, never pickable: Coin nodes the dialog owns, so nothing stays behind.

The picture is the faces turned about their hinges, with their tops and bottoms kept at their
heights: what the exact draft makes of side walls between flat tops and bottoms (OpenCASCADE's
draft for flat and round faces, draft_walls.py for the others). Where the exact draft does
something else (a wall ending on a slanted face) the picture is close, and the exact solid
replaces it as soon as the mouse rests.

An angle steeper than the part can take (a boss's top drawn in to less than nothing): the
picture stops at the steepest angle it can still show (Picture.trouble, live_stop.py) while
the angle goes on to the exact limit. Overlay does that for every picture it draws, Press
Pull's, Shell's and Extrude's too (live_shapes.py).
"""

import math

from . import draft_live_core as core
from . import drawn_look, edge_kind, live_stop

try:  # FreeCAD ships numpy; the plain loop is the fallback
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None


def _tuple(v):
    return (float(v.x), float(v.y), float(v.z))


class Picture:
    """The drafted faces of one body for one set of picks and options (not the angles)."""

    def __init__(self, shape, names, spec, placement=None, deflection=None):
        import Part

        self.pull = core.unit(_tuple(spec["pull"]))
        self.sides = spec.get("sides", "one")
        self.kind = spec.get("type", "fixed")
        self.relative = bool(spec.get("relative"))
        self.bends = core.splits(self.sides, self.kind)
        self.placement = placement
        diag = max(shape.BoundBox.DiagonalLength, 1e-3)
        self.deflection = deflection or max(0.0015 * diag, 0.01)
        self.tol = max(1e-5, 1e-7 * diag)
        self._plane = None
        self._curves = None
        if spec.get("plane") is not None:
            origin, normal = spec["plane"]
            normal = core.unit(_tuple(normal))
            denom = core.dot(normal, self.pull)
            if abs(denom) < 1e-9:
                raise ValueError("the hinge plane runs along the pull direction")  # no-tr
            self._plane = (_tuple(origin), normal, denom)
        elif spec.get("curves") is not None:
            self._curves = spec["curves"]
            self._vertex = Part.Vertex
        else:
            raise ValueError("no hinge")  # no-tr
        faces = []
        for name in names:
            faces.append(shape.getElement(name))
        self.drafted = faces
        # every face sharing an edge with a drafted face: (face, drafted?)
        self._edge_faces = {}
        # the points: position, height, terms [(weight (3), tb, drafted)]
        self.points, self.heights, self.terms = [], [], []
        self.triangles = []
        self.line_points, self.line_heights, self.line_terms = [], [], []
        self.lines = []  # point counts per polyline
        # points on a slanted face that is not drafted (draft_live_core.slide):
        # [(index, cap normal, [(row vector, tb, drafted)])], for the faces and the lines
        self.slants, self.line_slants = [], []
        self._prepare(shape)
        self._compile()
        # what no draft can look like (trouble): the edges' pieces, the walls facing each
        # other, the part's box (a wall drawn into the part stays inside it); once per picture
        self.box, self.margin = live_stop.part_box(shape, 2e-4 * diag + 10.0 * self.tol)
        self._outline = self._walls = None
        if self._arrays is not None:
            self._outline = live_stop.Outline(
                self.line_points, live_stop.pairs_of(self.lines), self.tol
            )
            self._walls = self._prepare_walls()

    # -- heights and normals ------------------------------------------------------------------
    def height(self, p):
        if self._plane is not None:
            origin, normal, denom = self._plane
            return core.dot(core.sub(p, origin), normal) / denom
        import FreeCAD as App

        _d, pairs, _info = self._curves.distToShape(self._vertex(App.Vector(*p)))
        near = _tuple(pairs[0][0])
        return core.dot(core.sub(p, near), self.pull)

    @staticmethod
    def _normal(face, point, plane_normal=None):
        if plane_normal is not None:
            return plane_normal
        import FreeCAD as App

        try:
            u, v = face.Surface.parameter(App.Vector(*point))
            return _tuple(face.normalAt(u, v))
        except Exception:
            return None

    def _flat_normal(self, face):
        """The outward normal of a flat face (one for all its points), else None; kept per
        face (asked for every point of the face and of the faces beside it)."""
        try:
            key = (face.hashCode(), str(face.Orientation))
        except Exception:
            key = None
        cache = self.__dict__.setdefault("_flat", {})
        if key is not None and key in cache:
            return cache[key][1]
        normal = None
        if face.Surface.__class__.__name__ == "Plane":
            try:
                u0, u1, v0, v1 = face.ParameterRange
                normal = _tuple(face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1)))
            except Exception:
                normal = None
        if key is not None:
            cache[key] = (face, normal)  # (the face kept: its number stays its own)
        return normal

    def _is_drafted(self, face):
        return any(face.isSame(f) for f in self.drafted)

    def _neighbours(self, shape, face):
        """[(edge, [other faces on it])] of a face."""
        from . import edge_faces

        found = []
        sides = edge_faces.of(shape)
        for edge in face.Edges:
            others = []
            try:
                for other in sides.faces(edge):
                    if not other.isSame(face):
                        others.append(other)
            except Exception:
                pass
            found.append((edge, others))
        return found

    def _terms(self, p, own, normals_faces):
        """(terms, slant) of a point on `own` (drafted) and the faces of `normals_faces`
        [(face, normal)] it also lies on: the weighted terms of its move square to the pull
        direction, and (cap normal, rows) when it also lies on a slanted face that is not
        drafted (it slides back onto it: draft_live_core.slide), else None."""
        entries = [(own, self._normal(own, p, self._flat_normal(own)))]
        entries += normals_faces
        entries = [(f, n, f is own or self._is_drafted(f)) for f, n in entries if n is not None]
        flats = [core.flat(n, self.pull) for _f, n, drafted in entries if drafted]
        caps, kept = [], []
        for face, normal, drafted in entries:
            if not drafted and core.slanted_cap(normal, self.pull, flats):
                caps.append(core.unit(normal))
            else:
                kept.append((face, normal, drafted))
        weights = core.solve([n for _f, n, _d in kept], self.pull)
        out = []
        for (face, normal, drafted), w in zip(kept, weights):
            if abs(w[0]) + abs(w[1]) + abs(w[2]) < 1e-15:
                continue
            out.append((w, core.lean_tan(normal, self.pull) if drafted else 0.0, drafted))
        slant = None
        if caps:
            rows = []
            for _face, normal, drafted in kept:
                if drafted:
                    rows.append(
                        (core.flat(normal, self.pull), core.lean_tan(normal, self.pull), True)
                    )
                else:
                    rows.append((core.unit(normal), 0.0, False))
            slant = (caps[0], rows)
        return out, slant

    def _beside(self, p, sides, others):
        """[(face, its outward normal at p)] of the faces beside the drafted one that point p
        also lies on: `others` (the faces of the edge it is on) and the faces across the
        upright edges it touches (a corner of the face: the top corner of a box's side lies on
        the next side too)."""
        found = list(others)
        for a, direction, length, faces in sides:
            rel = core.sub(p, a)
            t = core.dot(rel, direction)
            if t < -self.tol or t > length + self.tol:
                continue
            off = core.sub(rel, core.scale(direction, t))
            if core.dot(off, off) > self.tol * self.tol * 100.0:
                continue
            for other in faces:
                if not any(other.isSame(f) for f in found):
                    found.append(other)
        return [(o, self._normal(o, p, self._flat_normal(o))) for o in found]

    def _cap_edges(self, face, neighbours):
        """[(edge, its box, [faces])] of the edges of a drafted face where it meets a face
        that is not drafted and leans (neither upright nor square to the pull direction)."""
        found = []
        for edge, others in neighbours:
            leaning = []
            for other in others:
                if self._is_drafted(other):
                    continue
                try:
                    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
                    n = self._normal(other, _tuple(mid), self._flat_normal(other))
                except Exception:
                    n = None
                if n is None:
                    continue
                up = abs(core.dot(core.unit(n), self.pull))
                if 1e-3 <= up <= 1.0 - 1e-9:
                    leaning.append(other)
            if leaning:
                box = edge.BoundBox
                box.enlarge(self.tol * 10.0)
                found.append((edge, box, leaning))
        return found

    def _on_caps(self, p, caps):
        """The leaning faces of `caps` (_cap_edges) whose edge point p lies on."""
        if not caps:
            return []
        import FreeCAD as App
        import Part

        out = []
        vertex = None
        for edge, box, faces in caps:
            if not box.isInside(App.Vector(*p)):
                continue
            if vertex is None:
                vertex = Part.Vertex(App.Vector(*p))
            try:
                if edge.distToShape(vertex)[0] > self.tol * 10.0:
                    continue
            except Exception:
                continue
            out += [f for f in faces if not any(f.isSame(o) for o in out)]
        return out

    def _prepare(self, shape):
        done_edges = []
        # each drafted face's points and triangles, its outward normal when flat, and the
        # faces beside it that are not drafted (its caps): _prepare_walls
        self._faces_at = []
        for face in self.drafted:
            neighbours = self._neighbours(shape, face)
            # edges where the face meets a slanted face that is not drafted (its points slide
            # back onto that face: the face's own points there too, not only the edge's)
            caps = self._cap_edges(face, neighbours)
            # straight edges that run up the face (the corners with the faces beside it)
            sides = []
            for edge, others in neighbours:
                if not edge_kind.is_line(edge) or not others:
                    continue
                a = _tuple(edge.Vertexes[0].Point)
                b = _tuple(edge.Vertexes[-1].Point)
                d = core.sub(b, a)
                length = math.sqrt(core.dot(d, d))
                if length < 1e-9 or abs(core.dot(core.scale(d, 1.0 / length), self.pull)) < 1e-6:
                    continue  # a top / bottom edge: nothing beside it moves across
                sides.append((a, core.scale(d, 1.0 / length), length, others))
            points, triangles = drawn_look.triangles(face, self.deflection)
            base = len(self.points)
            heights = []
            for q in points:
                p = _tuple(q)
                beside = self._beside(p, sides, self._on_caps(p, caps))
                h = self.height(p)
                heights.append(h)
                terms, slant = self._terms(p, face, beside)
                if slant is not None:
                    self.slants.append((len(self.points), slant[0], slant[1]))
                self.points.append(p)
                self.heights.append(h)
                self.terms.append(terms)
            tris = [tuple(t) for t in triangles]
            if self.bends:
                made, tris = core.split_triangles(heights, tris)
                for i, j, t in made:
                    self.points.append(core.lerp(self.points[base + i], self.points[base + j], t))
                    self.heights.append(0.0)  # on the hinge: it does not move
                    self.terms.append([])
            first_triangle = len(self.triangles)
            self.triangles += [(a + base, b + base, c + base) for a, b, c in tris]
            beside = [o for _e, others in neighbours for o in others if not self._is_drafted(o)]
            self._faces_at.append(
                (
                    base,
                    len(self.points),
                    first_triangle,
                    len(self.triangles),
                    self._flat_normal(face),
                    beside,
                )
            )
            # the face's edges (each once)
            for edge, others in neighbours:
                if any(edge.isSame(e) for e in done_edges):
                    continue
                done_edges.append(edge)
                try:
                    line = [_tuple(q) for q in edge.discretize(Deflection=self.deflection)]
                except Exception:
                    continue
                if len(line) < 2:
                    continue
                hs = [self.height(p) for p in line]
                recipe = (
                    core.split_line(hs) if self.bends else [(k, k, 0.0) for k in range(len(line))]
                )
                count = 0
                for i, j, t in recipe:
                    if i == j:
                        p = line[i]
                        # the end of an upright edge can lie on a slanted top too
                        on = list(others)
                        on += [
                            f for f in self._on_caps(p, caps) if not any(f.isSame(o) for o in on)
                        ]
                        beside = self._beside(p, sides, on)
                        terms, slant = self._terms(p, face, beside)
                        if slant is not None:
                            self.line_slants.append((len(self.line_points), slant[0], slant[1]))
                        self.line_points.append(p)
                        self.line_heights.append(hs[i])
                        self.line_terms.append(terms)
                    else:
                        self.line_points.append(core.lerp(line[i], line[j], t))
                        self.line_heights.append(0.0)
                        self.line_terms.append([])
                    count += 1
                self.lines.append(count)

    # -- moving the points ------------------------------------------------------------------------
    def _compile(self):
        """numpy arrays of the points and their terms (when numpy is there)."""
        self._arrays = None
        if _np is None:
            return
        self._arrays = [
            self._pack(self.points, self.heights, self.terms),
            self._pack(self.line_points, self.line_heights, self.line_terms),
        ]

    @staticmethod
    def _pack(points, heights, terms):
        idx, w, tb, dr = [], [], [], []
        for i, items in enumerate(terms):
            for weight, lean, drafted in items:
                idx.append(i)
                w.append(weight)
                tb.append(lean)
                dr.append(1.0 if drafted else 0.0)
        return {
            "p": _np.array(points, dtype=float).reshape(-1, 3),
            "h": _np.array(heights, dtype=float),
            "idx": _np.array(idx, dtype=int),
            "w": _np.array(w, dtype=float).reshape(-1, 3),
            "tb": _np.array(tb, dtype=float),
            "dr": _np.array(dr, dtype=float),
        }

    def _k(self, tb, below, angle, angle2):
        return core.k_factor(angle, tb, self.sides, self.kind, below, angle2, self.relative)

    def _move_np(self, pack, angle, angle2):
        p, h = pack["p"], pack["h"]
        out = p.copy()
        if len(pack["idx"]) == 0:
            return out
        idx = pack["idx"]
        hi = h[idx]
        tb = pack["tb"]
        lean = _np.arctan(tb) if self.relative else 0.0
        k_above = _np.tan(math.radians(angle) + lean) - tb
        if self.sides == "one" and self.kind == "fixed":
            k_below = k_above
        elif self.sides == "one":
            k_below = _np.zeros_like(tb)
        else:
            other = angle if self.sides == "symmetric" or angle2 is None else angle2
            k_below = -(_np.tan(math.radians(other) - lean) + tb)
        k = _np.where(hi < 0.0, k_below, k_above) * pack["dr"]
        moves = pack["w"] * (-hi * k)[:, None]
        _np.add.at(out, idx, moves)
        return out

    def _move_py(self, points, heights, terms, angle, angle2):
        out = []
        for p, h, items in zip(points, heights, terms):
            dx = dy = dz = 0.0
            for w, tb, drafted in items:
                if not drafted:
                    continue
                s = -h * self._k(tb, h < 0.0, angle, angle2)
                dx += w[0] * s
                dy += w[1] * s
                dz += w[2] * s
            out.append((p[0] + dx, p[1] + dy, p[2] + dz))
        return out

    def _moved(self, angle, angle2):
        """(face points, line points) at the angles, numpy, not placed; the last ones are kept
        (trouble() looks at the points the draw then takes)."""
        key = (float(angle), None if angle2 is None else float(angle2))
        memo = getattr(self, "_moved_memo", None)
        if memo is not None and memo[0] == key:
            return memo[1]
        faces = self._move_np(self._arrays[0], angle, angle2)
        lines = self._move_np(self._arrays[1], angle, angle2)
        self._slide(faces, self.points, self.heights, self.slants, angle, angle2)
        self._slide(lines, self.line_points, self.line_heights, self.line_slants, angle, angle2)
        self._moved_memo = (key, (faces, lines))
        return faces, lines

    def _prepare_walls(self):
        """[(three points spanning flat face A on one side of the hinge, its outward normal,
        the points of face B on that side)] for each two flat drafted faces that face each
        other across a face beside both that is not drafted (a block's front and back under
        its top): B's points that lie inside the part behind A when nothing is drafted. Drawn
        in past each other, the top between them would be less than nothing."""
        walls = []
        pts = _np.array(self.points, dtype=float).reshape(-1, 3)
        heights = _np.array(self.heights, dtype=float)
        flat = []  # (points, outward normal, [best triangle above, below], its caps' hashes)
        for a0, a1, t0, t1, normal, beside in getattr(self, "_faces_at", []):
            if normal is None or not beside or t1 <= t0:
                continue
            tris = _np.array(self.triangles[t0:t1], dtype=int).reshape(-1, 3)
            h = heights[tris]
            area = _np.linalg.norm(
                _np.cross(pts[tris[:, 1]] - pts[tris[:, 0]], pts[tris[:, 2]] - pts[tris[:, 0]]),
                axis=1,
            )
            best = []
            for side in ((h >= -self.tol).all(axis=1), (h <= self.tol).all(axis=1)):
                best.append(tris[_np.argmax(_np.where(side, area, -1.0))] if side.any() else None)
            hashes = {f.hashCode() for f in beside}
            flat.append(((a0, a1), _np.array(core.unit(normal)), best, hashes, beside))
        for ia, (span_a, na, best_a, hashes_a, beside_a) in enumerate(flat):
            for ib, (span_b, nb, _best_b, hashes_b, beside_b) in enumerate(flat):
                if ib == ia or float(na @ nb) > -0.5 or not hashes_a & hashes_b:
                    continue
                if not any(c.isSame(d) for c in beside_a for d in beside_b):
                    continue
                b0, b1 = span_b
                behind = ((pts[b0:b1] - pts[span_a[0]]) @ na) < -self.tol * 10.0
                for best, side in zip(best_a, (heights[b0:b1] >= 0.0, heights[b0:b1] < 0.0)):
                    chosen = _np.nonzero(behind & side)[0] + b0
                    if best is not None and len(chosen):
                        walls.append((best, na, chosen))
        return walls

    def trouble(self, angle, angle2=None):
        """Why no draft can look like the picture at these angles (None: one can): an edge of
        a drafted face that turned back on itself (the top of a boss, or of four walls, drawn
        in to less than nothing), two walls facing each other drawn in past each other, or a
        wall drawn into the part past the face across (live_stop.py)."""
        if self._arrays is None or self._outline is None:
            return None
        faces, lines = self._moved(angle, angle2)
        if len(lines) and self._outline.turned(lines):
            return "an edge turns back on itself"  # no-tr
        for anchors, normal, others in self._walls or ():
            a, b, c = faces[anchors]
            n = _np.cross(b - a, c - a)
            size = _np.linalg.norm(n)
            if size < 1e-15:
                continue
            n = n / size if float(n @ normal) > 0.0 else -n / size
            if (((faces[others] - a) @ n) > self.tol * 10.0).any():
                return "two walls pass through each other"  # no-tr
        if self.box is not None:
            # (a flat wall's points that move into the part: the material taken away lies
            # in the part; past the face across, they come out on the other side)
            for a0, a1, _t0, _t1, normal, _beside in getattr(self, "_faces_at", []):
                if normal is None or a1 <= a0:
                    continue
                into = ((faces[a0:a1] - self._arrays[0]["p"][a0:a1]) @ _np.array(normal)) < 0.0
                if into.any() and live_stop.outside_box(faces[a0:a1][into], self.box, self.margin):
                    return "a wall leaves the part"  # no-tr
        return None

    def points_at(self, angle, angle2=None):
        """(face points, line points) at the angles, in global coordinates, as lists of
        (x, y, z)."""
        if self._arrays is not None:
            faces, lines = self._moved(angle, angle2)
            faces, lines = self._place_np(faces), self._place_np(lines)
            return faces.tolist(), lines.tolist()
        faces = self._move_py(self.points, self.heights, self.terms, angle, angle2)
        lines = self._move_py(self.line_points, self.line_heights, self.line_terms, angle, angle2)
        self._slide(faces, self.points, self.heights, self.slants, angle, angle2)
        self._slide(lines, self.line_points, self.line_heights, self.line_slants, angle, angle2)
        return self._place_py(faces), self._place_py(lines)

    def _slide(self, moved, points, heights, slants, angle, angle2):
        """The points on a slanted face that is not drafted slid back onto it (in place)."""
        for i, cap, rows in slants:
            p, h = points[i], heights[i]
            q = moved[i]
            move = (float(q[0]) - p[0], float(q[1]) - p[1], float(q[2]) - p[2])
            turned = []
            for vector, tb, drafted in rows:
                if drafted:
                    ta = self._k(tb, h < 0.0, angle, angle2) + tb  # the lean it ends with
                    turned.append(core.turned_row(vector, ta, self.pull))
                else:
                    turned.append(vector)
            d = core.slide(move, cap, turned, self.pull)
            moved[i] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])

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


class Overlay:
    """The live picture in the 3D view: the faces of one or more Pictures, in the part's colour
    with dark edges, over the see-through part, never picked. show() moves the points only
    (the triangles are set once per set of pictures)."""

    NAME = "Fission180DraftLive"

    def __init__(self, view, color=(0.8, 0.8, 0.8), line_color=(0.1, 0.1, 0.1)):
        from pivy import coin

        self.view = view
        self.pictures = []
        self.root = coin.SoSeparator()
        self.root.setName(self.NAME)
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        offset = coin.SoPolygonOffset()  # in front of the see-through faces it lies on
        offset.factor = -1.0
        offset.units = -1.0
        self.root.addChild(offset)
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE  # lit from both sides
        hints.creaseAngle = 0.6  # round walls shade smoothly, corners stay sharp
        self.root.addChild(hints)
        material = coin.SoMaterial()
        material.diffuseColor.setValue(*color)
        material.specularColor.setValue(0.2, 0.2, 0.2)
        material.shininess = 0.3
        self.root.addChild(material)
        self.material = material  # (live_shapes.cut_look: a cut's see-through red)
        self.coords = coin.SoCoordinate3()
        self.root.addChild(self.coords)
        self.faces = coin.SoIndexedFaceSet()
        self.root.addChild(self.faces)
        lines = coin.SoSeparator()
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
        self.line_coords = coin.SoCoordinate3()
        lines.addChild(self.line_coords)
        self.line_set = coin.SoLineSet()
        lines.addChild(self.line_set)
        self.root.addChild(lines)
        self.lines = lines
        self.shown = False
        self.angles = None  # what is drawn (held where the picture stops: live_stop.Stop)
        self.stop = live_stop.Stop()

    def set_pictures(self, pictures):
        """The pictures to draw (their triangles and lines; the points come with show())."""
        self.stop = live_stop.Stop()
        self.pictures = list(pictures)
        index, counts, base = [], [], 0
        for pic in self.pictures:
            for a, b, c in pic.triangles:
                index += [a + base, b + base, c + base, -1]
            base += len(pic.points)
            counts += list(pic.lines)
        self.faces.coordIndex.setNum(0)
        if index:
            self.faces.coordIndex.setValues(0, len(index), index)
        self.line_set.numVertices.setNum(0)
        if counts:
            self.line_set.numVertices.setValues(0, len(counts), counts)
        self.angles = None

    def _possible(self, values):
        """No picture is past what it can show: its trouble() (what no solid can look like)
        finds nothing, and a Live Shape's fits() (live_shapes.Mesh) holds."""
        angle, angle2 = values
        for pic in self.pictures:
            fits = getattr(pic, "fits", None)
            if fits is not None and angle2 is None and not fits(angle):
                return False
            trouble = getattr(pic, "trouble", None)
            if trouble is not None and trouble(angle, angle2) is not None:
                return False
        return True

    def show(self, angle, angle2=None):
        """Draw the pictures at the angles (adds the node to the view the first time). Live
        Shapes give the values dict as `angle`. Past what the part can take the pictures stop
        at the furthest values they can show (live_stop.Stop); `angles` says what is drawn."""
        shape, numbers = live_stop.flatten((angle, angle2))
        start = live_stop.rebuild(shape, [0.0] * len(numbers))  # (no change: always possible)
        drawn = self.stop.at((angle, angle2), self._possible, start)
        if drawn is not None:
            angle, angle2 = drawn
        if self.shown and self.angles == (angle, angle2):
            return  # (held where the picture stops: it is drawn already)
        faces, lines = [], []
        for pic in self.pictures:
            f, l = pic.points_at(angle, angle2)
            faces += f
            lines += l
        self.coords.point.setNum(len(faces))
        if faces:
            self.coords.point.setValues(0, len(faces), faces)
        self.line_coords.point.setNum(len(lines))
        if lines:
            self.line_coords.point.setValues(0, len(lines), lines)
        if not self.shown:
            self.view.getSceneGraph().addChild(self.root)
            self.shown = True
        self.angles = (angle, angle2)

    def hide(self):
        if not self.shown:
            return
        self.shown = False
        self.angles = None
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass  # the view went with its document
