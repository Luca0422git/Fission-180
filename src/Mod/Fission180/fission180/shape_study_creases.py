# SPDX-License-Identifier: LGPL-2.1-or-later
"""The stress where two flat facets of a grown body's skin meet in an inside crease (no Qt).

The body that Shape Optimization makes is a smooth form drawn with flat facets. In the crease between two of them the calculated
stress has no highest value: every finer mesh finds a higher one, and the part, which is as round there as the form, does not have
it. So the skin round a point on the crease counts with its mean: each facet as far as REACH times its own width. The highest such mean
along the creases is the number. It was found on arcs of 5 mm radius, drawn with facets that turn 5 to 60 degrees, and tried on
others (2 and 10 mm, unequal facets): 1.8 % too low to 25 % too high against the true arc, whatever the mesh
(docs/fission180/parity/shape-optimization.md). A crease that touches a face of the original or of a kept body is a real corner: its
stress stays as it is.

- `Skin(shape, original, mesh)`: `highest(stress, used)` -> the place and the number that count.

The caller works on the main thread (Part shapes); NumPy and SciPy only."""

import math

import FreeCAD as App

REACH = 0.2  # of a facet's width, away from the crease: the skin that counts with its mean
FINE = 0.3  # of the narrower facet's width: longer elements at a crease do not see its stress
STEEP = 60.0  # degrees a crease turns at most; more is a notch
JOINT = 30.0  # degrees: where the new skin meets a flat face that stays in a sharper corner than this, no node has a final value either
SMALL = 10.0  # degrees: a crease that turns no more than this does not ask how thick the part is
WIDE = 0.5  # of the thickness there: a facet wider than this may be another shape than the round one it stands for
FLAT = 1.0  # degrees: less is no crease
NEAR = 1e-3  # mm: on a face
MEANS = True  # the mean counts in the creases of the new skin (False: every node counts, and a peak there may never settle)
BOUND = 2.0  # times the mean: what a crease counts with when nobody has shown that its mean is right (OPEN)
BOUND_STEEP = 1.5  # the same for a crease that turns more than STEEP, up to 90 degrees (measured: the mean is up to 32 % too low there)
BOUND_WIDE = 1.25  # the same for facets wider than WIDE, up to the whole thickness (measured: the mean is up to 16.6 % too low there)
OPEN = {
    "steep": "two faces of the new skin meet there in an inside corner of %.0f degrees",
    "joint": "the new skin meets a face that stays there in an inside corner of %.0f degrees",
    "long": "the faces of the new skin are wide there against the thickness of the part",
    "narrow": "a face of the new skin there is only %.2g mm wide",
}


class Crease:
    """An inside edge between two flat faces: where, how much it turns, how wide the faces are away from it."""

    def __init__(self, a, b, faces, normals, widths, turn):
        self.a, self.b, self.faces, self.normals, self.widths, self.turn = a, b, faces, normals, widths, turn
        self.joint = None  # True: the free skin's and one that stays, and sharp (Skin._joint)
        self.skin = None  # True: both faces are the free skin's
        self.found = None  # mean(): once


class Skin:
    def __init__(self, shape, original, mesh):
        import numpy as np
        from scipy.spatial import cKDTree

        self.shape, self.faces = shape, shape.Faces
        self.original = [(f, f.BoundBox) for f in (original.Faces if original is not None else ())]
        self.free = {}  # {face number: True: of the free skin}
        self._mesh(mesh)
        self._creases()
        self.tree = cKDTree(self.points[self.tri[:, :3]].mean(1))
        self.long = np.linalg.norm(self.points[self.tri[:, 0]] - self.points[self.tri[:, 1]], axis=1)
        self.thick = {}

    # -- once ---------------------------------------------------------------

    def _mesh(self, mesh):
        """The mesh's outside: triangles with their six nodes."""
        import numpy as np

        where = mesh.Nodes
        self.ids = np.array(sorted(where), int)
        self.points = np.array([tuple(where[n]) for n in self.ids.tolist()], float)
        around = np.searchsorted(self.ids, np.array([mesh.getElementNodes(e) for e in mesh.Volumes], int))
        sides = ((0, 1, 2, 4, 5, 6), (0, 1, 3, 4, 8, 7), (1, 2, 3, 5, 9, 8), (0, 2, 3, 6, 9, 7))
        if around.shape[1] < 10:
            sides = [(a, b, c, a, b, c) for a, b, c, *_mid in sides]
        rows = np.concatenate([around[:, s] for s in sides])
        _keys, first, times = np.unique(np.sort(rows[:, :3], axis=1), axis=0, return_index=True, return_counts=True)
        self.tri = rows[first[times == 1]]
        self.linear = around.shape[1] < 10

    def _creases(self):
        import numpy as np

        seen, flat, into, self.round = {}, {}, {}, []  # (round: edges beside a face that is not flat: never the skin's)
        for n, face in enumerate(self.faces):
            if face.Surface.TypeId != "Part::GeomPlane":
                normal = None
            else:
                u, v = face.Surface.parameter(face.CenterOfMass)
                normal = np.array(tuple(face.normalAt(u, v)))
            flat[n] = normal
            for edge in face.Edges:
                if edge.Degenerated or len(edge.Vertexes) < 2:
                    continue
                if normal is not None:  # (a face lies to the left of its edges, seen from outside)
                    first, last = (edge.valueAt(q) for q in (edge.FirstParameter, edge.LastParameter))
                    along = np.array(tuple(last - first if edge.Orientation == "Forward" else first - last))
                    into.setdefault(n, []).append((edge, np.cross(normal, along)))
                kin = seen.setdefault(edge.hashCode(), [])
                for row in kin:
                    if row[0].isSame(edge):
                        row[1].append(n)
                        break
                else:
                    kin.append((edge, [n]))
        self.normals = flat
        self.corners, self.narrow = {}, {}
        self.flat_faces = [n for n in flat if flat[n] is not None]
        self.planes = np.array([[*flat[n], float(flat[n] @ self._corners(n)[0])] for n in self.flat_faces]).reshape(-1, 4)
        self.boxes = np.array([[*self._corners(n).min(0), *self._corners(n).max(0)] for n in self.flat_faces]).reshape(-1, 6)
        self.creases = []
        for kin in seen.values():
            for edge, at in kin:
                if len(at) != 2 or flat[at[0]] is None or flat[at[1]] is None:
                    if len(at) == 2:
                        line = np.array([tuple(p) for p in edge.discretize(9)], float)
                        self.round.append({"edge": edge, "faces": at, "line": line, "box": (line.min(0), line.max(0)), "corner": None})
                    continue
                n1, n2 = flat[at[0]], flat[at[1]]
                turn = math.degrees(math.acos(max(-1.0, min(1.0, float(n1 @ n2)))))
                if turn < FLAT:
                    continue
                a, b = (np.array(tuple(v.Point)) for v in (edge.Vertexes[0], edge.Vertexes[-1]))
                along = b - a
                along /= max(np.linalg.norm(along), 1e-12)
                widths = []
                for n in at:
                    away = self._corners(n) - a
                    widths.append(float(np.linalg.norm(away - np.outer(away @ along, along), axis=1).max()))
                if next(way for e, way in into[at[0]] if e.isSame(edge)) @ n2 <= 0.0:
                    continue  # (an outside edge)
                self.creases.append(Crease(a, b, tuple(at), (n1, n2), tuple(widths), turn))
        self.start = np.array([c.a for c in self.creases]).reshape(-1, 3)
        self.way = np.array([c.b - c.a for c in self.creases]).reshape(-1, 3)
        self.widest = np.array([max(c.widths) for c in self.creases])

    def _free(self, n):
        """True when a face is the skin's own: flat, and not on a face of the original or of a kept body."""
        if n not in self.free:
            import Part

            face, free = self.faces[n], self.normals[n] is not None
            if free:
                middle = face.CenterOfMass
                spots = [middle] + [middle + (v.Point - middle) * 0.6 for v in face.Vertexes[:3]]
                for other, box in self.original:
                    if all(self._in(box, p) and other.distToShape(Part.Vertex(p))[0] < NEAR for p in spots):
                        free = False
                        break
            self.free[n] = free
        return self.free[n]

    @staticmethod
    def _in(box, p):
        return (box.XMin - NEAR <= p.x <= box.XMax + NEAR and box.YMin - NEAR <= p.y <= box.YMax + NEAR
                and box.ZMin - NEAR <= p.z <= box.ZMax + NEAR)

    # -- asked ---------------------------------------------------------------

    def _far(self, p, which=None):
        """How far a point is from the creases (numbers)."""
        import numpy as np

        start, way = (self.start, self.way) if which is None else (self.start[which], self.way[which])
        t = np.clip(((p - start) * way).sum(1) / np.maximum((way * way).sum(1), 1e-18), 0.0, 1.0)
        return np.linalg.norm(p - start - t[:, None] * way, axis=1)

    def _zone(self, crease, points):
        """Which points lie in the skin that a crease's mean stands for."""
        import numpy as np

        way = crease.b - crease.a
        t = np.clip((points - crease.a) @ way / max(way @ way, 1e-18), 0.0, 1.0)
        far = np.linalg.norm(points - crease.a - t[:, None] * way, axis=1)
        out = far <= REACH * min(crease.widths)
        for normal, width in zip(crease.normals, crease.widths):
            out |= (far <= REACH * width) & (np.abs((points - crease.a) @ normal) < NEAR)
        return out

    def _joint(self, crease):
        """True for an inside corner between the new skin and a flat face that stays (JOINT). It is a real one, and its stress has no final
        value: it counts like a crease nobody can judge, with the skin round it as far as the new face there says."""
        if crease.joint is None:
            free = [w for n, w in zip(crease.faces, crease.widths) if self._free(n)]
            crease.joint = len(free) == 1 and crease.turn > JOINT
            if crease.joint:
                crease.widths = (free[0], free[0])
        return crease.joint

    def _is_skin(self, crease):
        if crease.skin is None:
            crease.skin = all(self._free(n) for n in crease.faces)
        return crease.skin

    def _real(self, p, reach):
        """True when a point is within `reach` of an inside corner with a round face: a real one."""
        import numpy as np

        for row in self.round:
            low, high = row["box"]
            if (p < low - reach).any() or (p > high + reach).any():
                continue
            a, way = row["line"][:-1], np.diff(row["line"], axis=0)
            t = np.clip(((p - a) * way).sum(1) / np.maximum((way * way).sum(1), 1e-18), 0.0, 1.0)
            if np.linalg.norm(p - a - t[:, None] * way, axis=1).min() > reach:
                continue
            if row["corner"] is None:
                row["corner"] = self._inside_corner(row["edge"], row["faces"])
            if row["corner"]:
                return True
        return False

    def _inside_corner(self, edge, faces):
        middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        normals = []
        for n in faces:
            face = self.faces[n]
            normals.append(face.normalAt(*face.Surface.parameter(middle)))
        across = normals[0] - normals[1]
        if across.Length < 2.0 * math.sin(math.radians(0.5 * FLAT)):
            return False
        return bool(self.shape.isInside(middle + across * (0.02 / across.Length), 1e-7, False))  # (material on the other side of a face)

    def thickness(self, crease):
        """How much material is behind a crease, mm: the shortest of nine rays into the part, across it."""
        import numpy as np

        into = -(crease.normals[0] + crease.normals[1])
        into /= np.linalg.norm(into)
        one = crease.b - crease.a
        one = one / np.linalg.norm(one)
        two = np.cross(into, one)
        corner = self.points[self.tri[:, :3]]
        e1, e2 = corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]
        best = math.inf
        for along, side in ((a, b) for a in (0.5,) for b in (-0.4, 0.0, 0.4)):
            ray = into + side * two
            ray /= np.linalg.norm(ray)
            h = np.cross(ray, e2)
            det = (e1 * h).sum(1)
            ok = np.abs(det) > 1e-12
            s = crease.a + along * (crease.b - crease.a) - corner[:, 0]
            with np.errstate(all="ignore"):
                u = (s * h).sum(1) / det
                q = np.cross(s, e1)
                v, t = (q @ ray) / det, (e2 * q).sum(1) / det
            hit = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 1e-2)
            if hit.any():
                best = min(best, float(t[hit].min()))
        return best

    def mean(self, crease, stress):
        """(the highest mean along a crease, where, how long the elements are there)."""
        import numpy as np

        r = [REACH * w for w in crease.widths]
        length = np.linalg.norm(crease.b - crease.a)
        steps = int(min(max(math.ceil(2.0 * length / min(r)), 2), 60))
        centres = crease.a + np.linspace(0.0, 1.0, steps + 1)[:, None] * (crease.b - crease.a)
        near = set()
        for part in self.tree.query_ball_point(centres, max(r) + 1.5 * float(self.long[self.tree.query(centres)[1]].max())):
            near.update(part)
        spots, area, value, side = self._pieces(self.tri[sorted(near)], crease, stress, 0.15 * min(r), max(r))
        best, at = -math.inf, None
        for centre in centres:
            inside = np.linalg.norm(spots - centre, axis=1) <= side
            if inside.any():
                now = float((value[inside] * area[inside]).sum() / area[inside].sum())
                if now > best:
                    best, at = now, centre
        return best, at, float(self.long[self.tree.query(at)[1]]) if at is not None else 0.0

    def _pieces(self, tri, crease, stress, size, reach):
        """The skin within `reach` of a crease in small pieces: (middles, areas, stresses, how far from the crease's point a piece may lie
        to count: 0 on the original)."""
        import numpy as np

        way = crease.b - crease.a

        def far(points):
            t = np.clip((points - crease.a) @ way / max(way @ way, 1e-18), 0.0, 1.0)
            return np.linalg.norm(points - crease.a - t[:, None] * way, axis=1)

        p, v = self.points[tri], stress[tri]
        if self.linear:
            p, v = p[:, :3], v[:, :3]
        else:
            four = [(0, 3, 5), (3, 1, 4), (5, 4, 2), (3, 4, 5)]
            p, v = np.concatenate([p[:, q] for q in four]), np.concatenate([v[:, q] for q in four])
        done = []
        for _n in range(12):
            side = np.linalg.norm(p - np.roll(p, 1, axis=1), axis=2).max(1)
            close = far(p.mean(1)) <= reach + side
            p, v, side = p[close], v[close], side[close]
            big = side > size
            done.append((p[~big], v[~big]))
            p, v = p[big], v[big]
            if not len(p):
                break
            mp, mv = 0.5 * (p + np.roll(p, -1, axis=1)), 0.5 * (v + np.roll(v, -1, axis=1))
            p = np.concatenate([np.stack([p[:, 0], mp[:, 0], mp[:, 2]], 1), np.stack([mp[:, 0], p[:, 1], mp[:, 1]], 1),
                                np.stack([mp[:, 2], mp[:, 1], p[:, 2]], 1), mp])
            v = np.concatenate([np.stack([v[:, 0], mv[:, 0], mv[:, 2]], 1), np.stack([mv[:, 0], v[:, 1], mv[:, 1]], 1),
                                np.stack([mv[:, 2], mv[:, 1], v[:, 2]], 1), mv])
        p, v = np.concatenate([q for q, _w in done]), np.concatenate([w for _q, w in done])
        cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        area = np.linalg.norm(cross, axis=1)
        middle, normal_ = p.mean(1), cross / np.maximum(area, 1e-18)[:, None]
        side, left = np.full(len(p), REACH * min(crease.widths)), np.ones(len(p), bool)
        for normal, width in zip(crease.normals, crease.widths):
            on = np.abs((p - crease.a) @ normal).max(1) < NEAR
            side[on], left[on] = REACH * width, False
        # (what lies on the original or on a kept body is no skin: one look for each plane)
        if left.any():
            keys = np.round(np.column_stack([normal_[left], (middle[left] * normal_[left]).sum(1)]), 2)
            _planes, first, which = np.unique(keys, axis=0, return_index=True, return_inverse=True)
            skin = np.array([self._skin_at(q) for q in middle[left][first]])
            side[np.flatnonzero(left)[~skin[which.reshape(-1)]]] = 0.0
        return middle, area, v.mean(1), side

    def _skin_at(self, point):
        """True when a point of the surface is on the free skin."""
        import Part

        p = App.Vector(*point)
        if not self.original:
            return True
        corner = Part.Vertex(p)
        return not any(self._in(box, p) and other.distToShape(corner)[0] < NEAR for other, box in self.original)

    def _at(self, p):
        """The creases whose mean stands for a point: it lies in the skin round them, or a crease reaches into the skin round it."""
        import numpy as np

        if not len(self.creases):
            return []
        far = self._far(p)
        own = REACH * min((self._width(n) for n in self._faces_at(p) if self._free(n)), default=0.0)
        return [self.creases[k] for k in np.flatnonzero(far <= max(REACH * self.widest.max(), own) + NEAR)
                if far[k] <= own + NEAR or self._zone(self.creases[k], p[None])[0]]

    def _faces_at(self, p):
        """The flat faces a point lies on (numbers)."""
        import numpy as np

        on = (np.abs(self.planes[:, :3] @ p - self.planes[:, 3]) < NEAR) & (self.boxes[:, :3] <= p + NEAR).all(1) & (self.boxes[:, 3:] >= p - NEAR).all(1)
        return [self.flat_faces[k] for k in np.flatnonzero(on)]

    def _width(self, n):
        """How wide a flat face is where it is narrowest: the least it reaches away from one of its edges."""
        import numpy as np

        if n not in self.narrow:
            points = self._corners(n)
            widths = []
            for a, b in ((np.array(tuple(e.Vertexes[0].Point)), np.array(tuple(e.Vertexes[-1].Point))) for e in self.faces[n].Edges):
                along = b - a
                if np.linalg.norm(along) > NEAR:
                    along = along / np.linalg.norm(along)
                    away = points - a
                    widths.append(float(np.linalg.norm(away - np.outer(away @ along, along), axis=1).max()))
            self.narrow[n] = min(widths, default=0.0)
        return self.narrow[n]

    def _corners(self, n):
        import numpy as np

        if n not in self.corners:
            self.corners[n] = np.array([tuple(v.Point) for v in self.faces[n].Vertexes], float)
        return self.corners[n]

    def highest(self, stress, used, within=1.0):
        """The places whose stress counts, the highest first, down to 1 / `within` of it, among the nodes `used`: [{"stress", "low", "at",
        "node" (row; of a crease None: it is a mean), "peak" (the highest node's), "edge", "crease", "open": why the number is not
        settled, or ""}]. low: the same number, but at a crease that is open its mean, where "stress" is a careful bound (BOUND). The nodes are
        gone through from the highest down: a crease that was not looked at has only lower ones in its skin, so its mean cannot be higher."""
        import numpy as np

        values = np.where(used, stress, -math.inf)
        done, found, top = np.zeros(len(values), bool), [], -math.inf
        for n in np.argsort(-values):
            if values[n] == -math.inf or values[n] < top / within or (within == 1.0 and values[n] <= top):
                break
            if done[n]:
                continue
            p = self.points[n]
            mine = self._at(p) if MEANS else []
            if any(not any(self._free(n) for n in c.faces) for c in mine):
                mine = []  # (a corner of the part itself)
            mine = [c for c in mine if self._is_skin(c) or self._joint(c)]
            if mine and not self._real(p, REACH * min(min(c.widths) for c in mine)):
                for c in mine:
                    if c.found is None:
                        self._judge(c, stress)
                        mean, (why, bound) = c.found[0], self._open(c)
                        found.append({"stress": mean * bound, "low": mean, "at": [round(float(x), 4) for x in c.found[1]], "node": None,
                                      "peak": float(values[n]), "edge": c.found[2], "crease": c, "open": why})
                        top = max(top, mean)
                if len(mine) == 1:  # (the nodes that only this crease stands for)
                    rest = np.flatnonzero(self._zone(mine[0], self.points) & used & ~done & (values >= top / within))
                    done[[k for k in rest if len(self._at(self.points[k])) == 1]] = True
                continue
            value = float(values[n])
            found.append({"stress": value, "low": value, "at": [round(float(x), 4) for x in p], "node": int(n), "peak": value, "edge": None, "crease": None, "open": ""})
            top = max(top, value)
            done[n] = True
            if within > 1.0:  # (its neighbours say the same)
                done[np.linalg.norm(self.points - p, axis=1) < 2.0 * float(self.long[self.tree.query(p)[1]])] = True
        for c in self.creases:
            c.found = None
        return sorted((f for f in found if f["stress"] >= top / within), key=lambda f: -f["stress"])

    def unseen(self, stress, used):
        """[{"stress", "at", "edge"}]: the inside corners of the part itself between two flat faces (JOINT) with elements too long to see
        their stress: longer than FINE of the narrower face, or of the thickness there. The stress is the highest node's on it."""
        import numpy as np

        out = []
        for k in np.flatnonzero([c.turn > JOINT and not any(self._free(n) for n in c.faces) for c in self.creases]):
            crease, way = self.creases[k], self.way[k]
            t = (self.points - crease.a) @ way / max(way @ way, 1e-18)
            on = used & (t > -1e-6) & (t < 1.0 + 1e-6)
            on[on] = np.linalg.norm(self.points[on] - crease.a - t[on][:, None] * way, axis=1) < NEAR
            if not on.any():
                continue
            top = np.flatnonzero(on)[np.argmax(stress[on])]
            edge = float(self.long[self.tree.query(self.points[top])[1]])
            if edge > FINE * min(*crease.widths, self.thickness(crease)):
                out.append({"stress": float(stress[top]), "at": [round(float(x), 4) for x in self.points[top]], "edge": edge})
        return out

    def spots(self, found):
        """[(place, how long the elements are there)] for a finer mesh around a row of highest(): all along a crease, and no longer than its
        mean needs."""
        import numpy as np

        crease = found["crease"]
        if crease is None:
            edge = found["edge"] or float(self.long[self.tree.query(found["at"])[1]])
            return [(found["at"], edge)]
        narrow = min(crease.widths)
        steps = int(min(max(math.ceil(np.linalg.norm(crease.b - crease.a) / narrow), 1), 8))
        edge = min(found["edge"], FINE / 0.4 * 0.9 * narrow)  # (a finer mesh asks for 0.4 of it: shape_study_check.FINER_TO)
        return [([round(float(x), 4) for x in crease.a + (crease.b - crease.a) * n / steps], edge) for n in range(steps + 1)]

    def rough(self, found):
        """True when the elements at a row of highest() are too long for the crease it is at, or that is right beside it."""
        import numpy as np

        crease, edge = found["crease"], self.spots(found)[0][1] if found["crease"] is None else found["edge"]
        if crease is None and len(self.creases):
            far = self._far(np.array(found["at"]))
            near = [self.creases[k] for k in np.flatnonzero(far <= edge) if self._is_skin(self.creases[k])]
            crease = min(near, key=lambda c: min(c.widths), default=None)
        return crease is not None and edge > FINE * min(crease.widths)

    def _judge(self, crease, stress):
        if crease.found is None:
            crease.found = self.mean(crease, stress)

    def _wide(self, crease):
        """How wide the wider facet at a crease is against the thickness of the part there."""
        if crease.turn <= SMALL:
            return 0.0
        key = id(crease)
        if key not in self.thick:
            self.thick[key] = self.thickness(crease)
        return max(crease.widths) / self.thick[key]

    def _open(self, crease):
        """(why the mean of a crease does not settle its stress, or "", how many times the mean it counts)."""
        if self._joint(crease):
            return OPEN["joint"] % (180.0 - crease.turn), BOUND_STEEP if crease.turn <= 90.0 else BOUND
        if crease.turn > STEEP:
            return OPEN["steep"] % (180.0 - crease.turn), BOUND_STEEP if crease.turn <= 90.0 and self._wide(crease) <= WIDE else BOUND
        narrow = min(crease.widths)
        if FINE * narrow < 0.05:
            return OPEN["narrow"] % narrow, BOUND
        wide = self._wide(crease)
        return ("", 1.0) if wide <= WIDE else (OPEN["long"], BOUND_WIDE if wide <= 1.0 else BOUND)
