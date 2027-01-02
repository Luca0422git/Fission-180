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

from .shape_study_core import times
from .i18n import tr

REACH = 0.2  # of a facet's width, away from the crease: the skin that counts with its mean
LEAST = 0.1  # of a cube: no mean reaches less far, and a face narrower than that is no face of the form but a splinter: _over()
MOST = 200000  # pieces of skin for one crease's mean: more, and it cannot be judged
PIECE, PIECE_END = 0.15, 0.075  # of the reach of a mean: how big its pieces are along a crease, and at one of its ends (few, and in a small circle)
FINE = 0.2  # of the narrower facet's width: elements longer than the reach of the mean there do not see its stress
BLIND = 0.3  # of that width: with longer elements the mean itself is far too low (score.SEEN)
JOINT = 30.0  # degrees: where the new skin meets a flat face that stays in a sharper corner than this, no node has a final value either
MET = 15.0  # degrees: the same where neither face is flat and not both are drawn; no other rule sees it (a new cone at 28 degrees on a round pin: 2.05, then 1.52, 2026-12-24)
SMALL = 10.0  # degrees: a crease that turns no more than this does not ask how thick the part is
FLAT = 1.0  # degrees: less is no crease
NEAR = 1e-3  # mm: on a face
MEANS = True  # the mean counts in the creases of the new skin (False: every node counts, and a peak there may never settle)
ALONG = 15.0  # degrees: an inside crease that turns so much, within two facets, and the crease is one of a row and not alone (alone())
CLOSE = 1.1  # times: a place that much below the highest is watched too, whatever is asked for
SURE = 1.1  # up to so many times the mean settles the stress; more is a careful number that nobody can confirm (OPEN)
BOUND_JOINT = 1.5  # between the skin and a face that stays: a real corner, that asks for as much to spare as one a person drew (ROUGH)
BOUND = 2.0  # where nothing was measured
END = 2.0  # times the mean of a crease that runs into a round face: what a node there counts with at most
OPEN = {
    "steep": tr("two faces of the new skin meet there in an inside corner of {degrees} degrees"),
    "cut": tr("a body to be kept free, or the edge of the space, cut an inside corner of {degrees} degrees into the part there; a fillet on that body helps"),
    "joint": tr("the new skin meets a face that stays there in an inside corner of {degrees} degrees"),
    "long": tr("the faces of the new skin are wide there against the thickness of the part"),
    "round": tr("the new skin meets a round face there in an inside corner of {degrees} degrees"),
    "end": tr("an edge of the new skin runs into a round face there"),
    "narrow": tr("a face of the new skin there is only {width} mm wide"),
}


def _why(name, inside):
    return tr(OPEN[name], degrees="%.0f" % inside)  # no-tr (marked above)


def finish(steps):
    """What a function that works in steps returns, without a stop."""
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


def _away(line, points):
    """How far points are from a line of straight pieces (or from its one point), mm."""
    import numpy as np

    if len(line) == 1:
        return np.linalg.norm(points - line[0], axis=1)
    best = np.full(len(points), np.inf)
    for a, b in zip(line[:-1], line[1:]):
        way = b - a
        t = np.clip((points - a) @ way / max(way @ way, 1e-18), 0.0, 1.0)
        best = np.minimum(best, np.linalg.norm(points - a - t[:, None] * way, axis=1))
    return best


class Crease:
    """An inside edge between two flat faces, or between a flat and a round one: where, how much it turns, how wide the faces are away
    from it."""

    def __init__(self, a, b, faces, normals, widths, turn, line=None):
        import numpy as np

        self.a, self.b, self.faces, self.normals, self.widths, self.turn = a, b, faces, normals, widths, turn
        self.line = np.array([a, b]) if line is None else line  # (the edge beside a round face is no straight one)
        self.sharp = turn  # as it is; turn: over the splinters beside it, never less (Skin._over)
        self.over = []  # [(a point, the normal)]: the faces beyond a splinter
        self.round = False  # True: one of its faces is round (faces[1])
        self.joint = None  # True: the free skin's and one that stays, and sharp (Skin._joint)
        self.skin = None  # True: both faces are the free skin's
        self.ends = None  # Skin._ends(): once
        self.lost = False  # True: a part of it takes too many pieces, and Skin.mean() is that of the rest

    def far(self, points):
        """How far points are from the edge, mm."""
        return _away(self.line, points)

    @property
    def length(self):
        import numpy as np

        return float(np.linalg.norm(np.diff(self.line, axis=0), axis=1).sum())

    def along(self, count):
        """`count` + 1 points on the edge, evenly."""
        import numpy as np

        run = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(self.line, axis=0), axis=1))])
        at = np.linspace(0.0, run[-1], count + 1)
        return np.stack([np.interp(at, run, self.line[:, k]) for k in range(3)], 1)


class Skin:
    def __init__(self, shape, original, mesh, limits=None, cube=0.0, later=False):
        """later: the caller finishes it with `yield from skin.making` (a form of 250 faces takes a second or two)."""
        self.shape, self.faces = shape, shape.Faces
        self.least = LEAST * (cube or 0.0)  # mm, the shortest reach of a mean
        self.original = [(f, f.BoundBox) for f in (original.Faces if original is not None else ())]
        self.limits = [(f, f.BoundBox) for f in (limits.Faces if limits is not None else ())]  # (of all the room there is)
        self.free, self.cuts = {}, {}  # {face number: True: of the free skin; True: a limit cut it off}
        self.round_ = None  # _near(): mm round its middle that each triangle takes
        self.thick, self.sizes, self.lies, self.is_skin, self.on_round = {}, {}, {}, {}, {}
        self.at_corner = self.lines = self.beside = None  # (made when they are asked for)
        self.unjudged = []  # highest(): places that nobody can judge, and the most they can count with
        self.making = self._made(mesh)
        if not later:
            finish(self.making)

    def _made(self, mesh):
        """In steps, as highest_steps()."""
        import numpy as np
        from scipy.spatial import cKDTree

        yield from self._creases()
        if mesh is None:  # (the faces alone: a test needs no more)
            return
        self._mesh(mesh)
        yield
        self.tree = cKDTree(self.points[self.tri[:, :3]].mean(1))
        self.long = np.linalg.norm(self.points[self.tri[:, 0]] - self.points[self.tri[:, 1]], axis=1)
        self.bent = []
        for n, face in enumerate(self.faces):
            if self.normals[n] is None:
                self.bent.append((n, face.BoundBox))
                yield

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
            if n % 10 == 9:
                yield
            if face.Surface.TypeId != "Part::GeomPlane" and (len(face.Vertexes) < 3 or face.findPlane(1e-5) is None):  # (a flat loft is no plane by its name)
                normal = None
            else:
                u, v = face.Surface.parameter(face.CenterOfMass)
                normal = np.array(tuple(face.normalAt(u, v)))
            flat[n] = normal
            for edge in face.Edges:
                if edge.Degenerated:
                    continue
                if normal is not None and len(edge.Vertexes) > 1:  # (a face lies to the left of its edges, seen from outside)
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
        yield
        self.creases, self.beyond = [], {}  # (beyond: {flat face: [(an edge's ends, the face on its other side)]})
        for kin in seen.values():
            for edge, at in kin:
                if len(at) == 2 and len(edge.Vertexes) > 1:
                    ends = [np.array(tuple(v.Point)) for v in (edge.Vertexes[0], edge.Vertexes[-1])]
                    for one, other in (at, at[::-1]):
                        self.beyond.setdefault(one, []).append((*ends, other))
        for k, kin in enumerate(seen.values()):
            if k % 50 == 49:
                yield
            for edge, at in kin:
                if len(at) != 2 or flat[at[0]] is None or flat[at[1]] is None:
                    if len(at) == 2 and at[0] != at[1]:  # (a round face meets itself where it closes)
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
                self.creases.append(self._over(Crease(a, b, tuple(at), (n1, n2), tuple(widths), turn)))
        self.start = np.array([c.a for c in self.creases]).reshape(-1, 3)
        self.way = np.array([c.b - c.a for c in self.creases]).reshape(-1, 3)
        self.widest = np.array([max(c.widths) for c in self.creases])
        self.rounds = None  # _beside_round(): once
        self.meets = None  # _met_lines(): once

    def _over(self, crease):
        """The crease with the splinters beside it taken for what they are. A facet narrower than the shortest reach stands for nothing
        in the form: the two creases beside it are one, that turns as much as both and has the faces beyond for its own."""
        import numpy as np

        if self.least <= 0.0:
            return crease
        ends, widths = [], []
        for n, width in zip(crease.faces, crease.widths):
            end = n
            if self.normals[n] is not None and width < self.least:
                for at in crease.along(4)[1:4]:
                    found = self._across(n, at, crease)
                    if found != n and (end == n or self._turn(found, crease, n) > self._turn(end, crease, n)):
                        end = found
            ends.append(end)
            widths.append(self._reaches(end, crease) if end != n else width)
        for n, end in zip(crease.faces, ends):
            if end != n:
                crease.over.append((self._corners(end)[0], self.normals[end]))
        if ends != list(crease.faces) and all(self.normals[n] is not None for n in ends):
            crease.turn = max(crease.turn, math.degrees(math.acos(max(-1.0, min(1.0, float(self.normals[ends[0]] @ self.normals[ends[1]]))))))
        elif crease.round and ends[0] != crease.faces[0]:
            crease.turn = max(crease.turn, math.degrees(math.acos(max(-1.0, min(1.0, float(self.normals[ends[0]] @ crease.normals[1]))))))
        crease.widths = tuple(max(w, self.least / REACH) for w in widths)
        return crease

    def _turn(self, end, crease, n):
        """How far the skin has turned from the other face of a crease to `end`, on the side of its face `n`: 1 - the cosine."""
        other = crease.normals[1] if n == crease.faces[0] else crease.normals[0]
        return 1.0 - float(self.normals[end] @ other)

    def _reaches(self, n, crease):
        """How wide a flat face is away from a crease that it does not touch."""
        far = crease.far(self._corners(n))
        return float(far.max() - far.min())

    def _across(self, n, at, crease):
        """The flat face as far from a point of a crease as the shortest reach, straight across the splinter `n` and those after it."""
        import numpy as np

        way = np.cross(self.normals[n], crease.b - crease.a)
        way /= max(np.linalg.norm(way), 1e-12)
        if (self._corners(n).mean(0) - at) @ way < 0.0:
            way = -way
        gone, came = 0.0, None
        for _k in range(12):
            best = None
            for a, b, other in self.beyond.get(n, ()):
                if other == came or other in crease.faces and gone == 0.0:
                    continue
                side = np.cross(self.normals[n], b - a)  # (where the way crosses the edge)
                fall = way @ side
                if abs(fall) < 1e-9 * max(np.linalg.norm(side), 1e-12):
                    continue
                t = ((a - at) @ side) / fall
                on = (at + way * t - a) @ (b - a) / max((b - a) @ (b - a), 1e-18)
                if t > -1e-6 and -1e-6 <= on <= 1.0 + 1e-6 and (best is None or t < best[0]):
                    best = (t, other)
            if best is None or gone + best[0] >= self.least or self.normals[best[1]] is None:
                return n
            gone, at, came, n = gone + best[0], at + way * best[0], n, best[1]
            way = way - (way @ self.normals[n]) * self.normals[n]
            if np.linalg.norm(way) < 1e-6:
                return n
            way /= np.linalg.norm(way)
        return n

    def _beside_round(self):
        """The inside corners between a flat face and a round one, where not both are what a person drew: a real corner, or a facet that
        meets a hole. Nobody knows the stress at a point of it either: a mean, as in the other creases."""
        finish(self._rounds_made())
        return self.rounds

    def _rounds_made(self):
        """In steps, as highest_steps()."""
        import numpy as np

        if self.rounds is None:
            rounds = []
            for k, row in enumerate(self.round):
                if k % 10 == 9:
                    yield
                flat = [n for n in row["faces"] if self.normals[n] is not None]
                if row["corner"] is None:
                    row["corner"] = self._inside_corner(row["edge"], row["faces"])
                if len(flat) != 1 or row["corner"] < FLAT or all(self._drawn(n) for n in row["faces"]):
                    continue
                edge, n = row["edge"], flat[0]
                other = next(q for q in row["faces"] if q != n)
                line = np.array([tuple(p) for p in edge.discretize(int(min(max(9, 9 * edge.Length / max(self._size(other), 1e-6)), 60)))], float)
                away = self._corners(n)
                width = min(float(Crease(line[0], line[-1], (), (), (), 0.0, line).far(away).max()), self._size(other))
                middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
                normal = np.array(tuple(self.faces[other].normalAt(*self.faces[other].Surface.parameter(middle))))
                crease = Crease(line[0], line[-1], (n, other), (self.normals[n], normal), (width, width), row["corner"], line)
                crease.round, crease.joint, crease.skin = True, False, False
                self._over(crease)
                crease.widths = (crease.widths[0],) * 2  # (as far on the face that stays: as in a corner with a flat one)
                rounds.append(crease)
            self.rounds = rounds

    def _free(self, n):
        """True when a face is the skin's own: flat, and not on a face of the original or of a kept body."""
        if n not in self.free:
            self.free[n] = self.normals[n] is not None and not self._lies_on(n, self.original)
        return self.free[n]

    def _lies_on(self, n, others):
        """True when a flat face lies on one of the `others`: [(face, its box)]."""
        import Part

        face = self.faces[n]
        middle = face.CenterOfMass
        spots = [middle] + [middle + (v.Point - middle) * 0.6 for v in face.Vertexes[:3]]
        if len(face.Wires) > 1 or len(face.Vertexes) < 3 or not all(face.isInside(p, NEAR, True) for p in spots):
            # (a ring round a bolt hole, an L: its middle is not on it. In the hole nothing lies on the original, so a person's own face
            # was taken for the new skin's, 2026-12-24)
            points, facets = face.tessellate(max(0.05 * face.BoundBox.DiagonalLength, 0.01))
            size = {row: (points[row[1]] - points[row[0]]).cross(points[row[2]] - points[row[0]]).Length for row in facets}
            spots = []
            for row in sorted(size, key=size.get)[-3:]:
                middle = (points[row[0]] + points[row[1]] + points[row[2]]) / 3.0
                spots += [middle] + [middle + (points[k] - middle) * 0.6 for k in row]
        return any(all(self._in(box, p) and other.distToShape(Part.Vertex(p))[0] < NEAR for p in spots) for other, box in others)

    def _drawn(self, n):
        """True when a face lies on one that a person drew: of the original, a kept body or a limit."""
        import Part

        if self.normals[n] is not None:
            return not self._free(n) or self._cut(n)
        if n not in self.cuts:
            face = self.faces[n]
            points = face.tessellate(max(0.05 * face.BoundBox.DiagonalLength, 0.01))[0]
            spots = [e.valueAt(0.5 * (e.FirstParameter + e.LastParameter)) for e in face.Edges if not e.Degenerated] + [points[k * len(points) // 4] for k in (1, 2, 3)]
            self.cuts[n] = any(all(self._in(box, p) and other.distToShape(Part.Vertex(p))[0] < NEAR for p in spots) for other, box in self.original + self.limits)
        return self.cuts[n]

    def _cut(self, n):
        """True when a flat face of the skin is where a body to be kept free, or the edge of the space, cut it off."""
        if n not in self.cuts:
            self.cuts[n] = bool(self.limits) and self._free(n) and self._lies_on(n, self.limits)
        return self.cuts[n]

    def is_cut(self, crease):
        """True for a corner that a body to be kept free, or the edge of the space, cut into the part: it is a person's, not the skin's."""
        return not crease.round and all(self._cut(n) for n in crease.faces)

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

        far = crease.far(points)
        out = far <= REACH * min(crease.widths)
        for at, normal, width in self._planes(crease):
            out |= (far <= REACH * width) & (np.abs((points - at) @ normal) < NEAR)
        return out

    @staticmethod
    def _planes(crease):
        """[(a point, the normal, how wide)] the flat faces that a crease's mean is taken from."""
        flat = [(crease.a, normal, width) for normal, width in list(zip(crease.normals, crease.widths))[:1 if crease.round else 2]]
        return flat + [(at, normal, max(crease.widths)) for at, normal in crease.over]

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
        """The inside corner with a round face that a person drew within `reach` of a point (a row of self.round), or None: a real one."""
        import numpy as np

        for row in self.round:
            low, high = row["box"]
            if (p < low - reach).any() or (p > high + reach).any():
                continue
            a, way = row["line"][:-1], np.diff(row["line"], axis=0)
            t = np.clip(((p - a) * way).sum(1) / np.maximum((way * way).sum(1), 1e-18), 0.0, 1.0)
            if np.linalg.norm(p - a - t[:, None] * way, axis=1).min() > reach or not all(self._drawn(n) for n in row["faces"]):
                continue
            if row["corner"] is None:
                row["corner"] = self._inside_corner(row["edge"], row["faces"])
            if row["corner"]:
                return row
        return None

    def _turns(self, edge, faces):
        """How many degrees an inside corner between two round faces turns at eight places along it; 0 where it is an outside edge. By where the
        edge runs in each face and which way round it goes: to ask the body whether a point is inside it takes 0.2 s in a grown form."""
        import numpy as np

        normals, places = [], [(k + 0.5) / 8 for k in range(8)]
        for n in faces:
            line, first, last = self.faces[n].curveOnSurface(edge)[:3]
            spots = [line.value(first + part * (last - first)) for part in places]
            normals.append([np.array(tuple(self.faces[n].normalAt(p.x, p.y))) for p in spots])
        ahead = next(e for e in self.faces[faces[0]].Edges if e.isSame(edge)).Orientation == "Forward"  # (a face lies to the left of its edges)
        out = []
        for one, two, part in zip(*normals, places):
            along = np.array(tuple(edge.tangentAt(edge.FirstParameter + part * (edge.LastParameter - edge.FirstParameter))))
            into = np.cross(one, along if ahead else -along)
            out.append(2.0 * math.degrees(math.asin(min(0.5 * float(np.linalg.norm(one - two)), 1.0))) if into @ two > 0.0 else 0.0)
        return out

    def _inside_corner(self, edge, faces):
        """How many degrees an inside corner beside a round face turns; 0 for an outside edge and a smooth one."""
        middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        normals = []
        for n in faces:
            face = self.faces[n]
            normals.append(face.normalAt(*face.Surface.parameter(middle)))
        across = normals[0] - normals[1]
        turn = 2.0 * math.degrees(math.asin(min(0.5 * across.Length, 1.0)))
        if turn < FLAT:
            return 0.0
        # (which side of it the material is on, by the way the edge goes round its face, as in _turns: to ask the body whether a point beside
        # the edge is inside it took 0.1 s in a form of 250 faces, for each of its 620 edges, with the window waiting: 45 s)
        ahead = next(e for e in self.faces[faces[0]].Edges if e.isSame(edge)).Orientation == "Forward"
        along = edge.tangentAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        side = normals[0].cross(along if ahead else -along).dot(normals[1])
        if abs(side) < 0.5 * math.sin(math.radians(turn)) + 1e-3:  # (the two normals and the edge do not go together: a point of no surface)
            return turn if self.shape.isInside(middle + across * (0.02 / across.Length), 1e-7, False) else 0.0
        return turn if side > 0.0 else 0.0

    def thickness(self, crease):
        """How much material is behind a crease, mm: the shortest of fifteen rays into the part, across it, from five places along it."""
        import numpy as np

        into = -(crease.normals[0] + crease.normals[1])
        into /= np.linalg.norm(into)
        one = crease.b - crease.a
        one = one / np.linalg.norm(one)
        two = np.cross(into, one)
        corner = self.points[self.tri[:, :3]]
        e1, e2 = corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]
        best = math.inf
        for along, side in ((a, b) for a in (0.05, 0.25, 0.5, 0.75, 0.95) for b in (-0.4, 0.0, 0.4)):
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
        """(the highest mean along a crease, where, how long the elements are there); crease.lost: single points of it take
        too many pieces, nobody can judge those (a mean of None: any). A long one is looked at in sections, each of its ends by itself: with the
        size of the narrowest end for all of it an ordinary edge of 7.18 mm took more than MOST (2026-12-24)."""
        import numpy as np

        r = [REACH * w for w in crease.widths]
        length = crease.length
        steps = int(min(max(math.ceil(2.0 * length / min(r)), 2), 60))
        centres = crease.along(steps)
        best, at = -math.inf, None
        ends = [(end, small) for end, small in ((end, REACH * self._size(n)) for end, n in self._ends(crease)) if small < max(r)]

        def allowed(centre):
            """How far the skin counts: near an end on a small face only as far as REACH times that face, more further away."""
            return min((small + np.linalg.norm(centre - end) for end, small in ends), default=math.inf)

        def look(centres, spots, area, value, side):
            nonlocal best, at
            if not len(centres) or not len(spots):
                return
            points, heavy = spots - crease.a, value * area
            square = (points * points).sum(1)
            for some in np.array_split(np.array(centres), math.ceil(len(centres) / 16.0)):
                c = some - crease.a  # (all at once: each centre by itself took most of a minute for a body)
                reach = np.minimum(side, np.array([allowed(centre) for centre in some])[:, None])
                inside = (square - 2.0 * (c @ points.T) + (c * c).sum(1)[:, None] <= reach * reach).astype(float)
                total = inside @ area
                now = np.where(total > 0.0, (inside @ heavy) / np.maximum(total, 1e-300), -math.inf)
                k = int(np.argmax(now))
                if now[k] > best:
                    best, at = float(now[k]), some[k]

        def section(centres, size, reach):
            """look() at some neighbours on the crease, or at halves of them; one alone may have too many pieces."""
            line = np.array(centres)
            found = self._pieces(self.tri[self._near(line, line, reach)], crease, stress, size, reach, line)
            if found is not None:
                look(centres, *found)
            elif len(centres) > 1:
                for some in (centres[:len(centres) // 2], centres[len(centres) // 2:]):
                    section(some, size, reach)
            else:
                crease.lost = True

        crease.lost = False
        inner = [c for c in centres if allowed(c) >= min(r)]
        if inner:
            section(inner, PIECE * min(r), max(r))
        for end, small in ends:
            small = max(small, 0.02)
            way = (crease.b - crease.a) * (1.0 if np.allclose(end, crease.a) else -1.0) / max(length, 1e-9)
            for d in (small * (2.0**k - 1.0) for k in range(12)):
                wide = min(small + d, max(r))  # (as far as the skin counts there: allowed())
                if d <= min(max(r), length):
                    section([end + way * d], PIECE_END * min(wide, min(r)), wide)
        if crease.lost and at is None:
            return None, None, 0.0
        return best, at, float(self.long[self.tree.query(at)[1]]) if at is not None else 0.0

    def _near(self, line, centres, reach):
        """The triangles (rows of self.tri) that come within `reach` of a line. centres: points all along it. A triangle is found by its middle, so by how far its corners are from that: a long
        one beside short ones was missed, and one mean in thirty was up to 16 % off (2026-12-24)."""
        import numpy as np

        if self.round_ is None:
            corners = self.points[self.tri]
            self.round_ = np.linalg.norm(corners - corners[:, :3].mean(1)[:, None], axis=2).max(1)
        apart = 0.5 * float(np.linalg.norm(np.diff(centres, axis=0), axis=1).max(initial=0.0))
        near = np.array(sorted(set().union(*self.tree.query_ball_point(centres, math.hypot(reach, apart) + float(self.round_.max())))), int)
        return near[_away(line, self.points[self.tri[near][:, :3]].mean(1)) <= reach + self.round_[near]] if len(near) else near

    def _pieces(self, tri, crease, stress, size, reach, line):
        """The skin within `reach` of a part of a crease (points on it: line) in small pieces: (middles, areas, stresses, how far from the crease's point a piece may lie
        to count: 0 on the original), or None when they would be too many. A piece may be the bigger the further it lies from the crease."""
        import numpy as np

        far = crease.far
        p, v = self.points[tri], stress[tri]
        bent = self._on_round(tri[:, :3], crease.faces[1]) if crease.round else np.zeros(len(tri), bool)
        rows = np.sort(tri[:, :3], axis=1) @ np.array([len(self.points) ** 2, len(self.points), 1])  # (which triangle a piece is of)
        if self.linear:
            p, v = p[:, :3], v[:, :3]
        else:
            four = [(0, 3, 5), (3, 1, 4), (5, 4, 2), (3, 4, 5)]
            p, v, bent, rows = np.concatenate([p[:, q] for q in four]), np.concatenate([v[:, q] for q in four]), np.tile(bent, 4), np.tile(rows, 4)
        done, count = [], 0
        for _n in range(40):
            edges = np.linalg.norm(p - np.roll(p, -1, axis=1), axis=2)
            longest, side = edges.argmax(1), edges.max(1)
            off = _away(line, p.mean(1))
            close = off <= reach + side
            off = far(p.mean(1))
            p, v, side, off, bent, rows, longest = p[close], v[close], side[close], off[close], bent[close], rows[close], longest[close]
            big = side > np.maximum(size, 0.15 * (off - side))
            done.append((p[~big], v[~big], bent[~big], rows[~big]))
            count += int((~big).sum())
            if not big.any():
                break
            if count + 2 * int(big.sum()) > MOST:
                return None
            # (cut in two across the longest edge: in four, splinters stayed splinters, and one circle of 2 mm took 170,000 pieces)
            turn = (longest[big][:, None] + np.arange(3)) % 3
            p, v, bent, rows = np.take_along_axis(p[big], turn[:, :, None], 1), np.take_along_axis(v[big], turn, 1), np.tile(bent[big], 2), np.tile(rows[big], 2)
            mp, mv = 0.5 * (p[:, 0] + p[:, 1]), 0.5 * (v[:, 0] + v[:, 1])
            p = np.concatenate([np.stack([p[:, 0], mp, p[:, 2]], 1), np.stack([mp, p[:, 1], p[:, 2]], 1)])
            v = np.concatenate([np.stack([v[:, 0], mv, v[:, 2]], 1), np.stack([mv, v[:, 1], v[:, 2]], 1)])
        p, v, bent, rows = (np.concatenate([row[k] for row in done]) for k in range(4))
        cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        area = np.linalg.norm(cross, axis=1)
        middle, normal_ = p.mean(1), cross / np.maximum(area, 1e-18)[:, None]
        side, left = np.full(len(p), REACH * min(crease.widths)), np.ones(len(p), bool)
        for at, normal, width in self._planes(crease):
            on = np.abs((p - at) @ normal).max(1) < NEAR
            side[on], left[on] = REACH * width, False
        left &= ~bent  # (the round face of the corner counts as far as the flat one)
        # (what lies on the original or on a kept body is no skin: one look for each plane)
        if left.any():
            keys = np.round(np.column_stack([normal_[left], (middle[left] * normal_[left]).sum(1)]), 2)
            planes, first, which = np.unique(keys, axis=0, return_index=True, return_inverse=True)
            skin = []
            for plane, row, q in zip(planes.tolist(), rows[left][first].tolist(), middle[left][first]):
                key = (row, *plane)  # (the sections of a crease ask for the same ones)
                if key not in self.is_skin:
                    self.is_skin[key] = self._skin_at(q)
                skin.append(self.is_skin[key])
            side[np.flatnonzero(left)[~np.array(skin)[which.reshape(-1)]]] = 0.0
        return middle, area, v.mean(1), side

    def _on_round(self, tri, n):
        """Which triangles lie on a round face: all three corners do."""
        import numpy as np

        surface, nodes, known = self.faces[n].Surface, np.unique(tri), self.on_round.setdefault(n, {})
        on = np.zeros(len(self.points), bool)
        for node in nodes.tolist():
            if node not in known:
                p = App.Vector(*self.points[node])
                known[node] = surface.value(*surface.parameter(p)).distanceToPoint(p) < NEAR
            on[node] = known[node]
        return on[tri].all(1)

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

    def highest(self, stress, used, within=1.0, floor=0.0):
        """What highest_steps() returns, at once."""
        return finish(self.highest_steps(stress, used, within, floor))

    def highest_steps(self, stress, used, within=1.0, floor=0.0):
        """[{"stress", "low", "at", "node" (a row of self.ids, or None), "peak", "edge", "crease", "open"}] the places that count, highest
        first, those within `within` times of the highest; with a floor (MPa) only those above it or within CLOSE of the highest. stress: MPa
        for each node; used: which count.

        Each crease between two faces of the skin, and each sharp corner between the skin and a flat face that stays, counts with the mean
        of the skin round it, times a bound (_open()) while nobody has shown that its mean is right ("open": why, or ""). low: the same
        number, but at a crease that is open its mean. A node that lies in the skin of a crease does not count besides, unless it lies on
        another face than the skin's: _besides().

        What cannot be judged at all is not in the list but in self.unjudged: [(place, the most it can count with, MPa)].

        In steps of a tenth of a second at most: with thousands of creases all of it takes long, and the window has to stay alive."""
        import numpy as np

        values = np.where(used, stress, -math.inf)
        only = np.where(used, stress, 0.0)
        found, top, means, self.unjudged = [], -math.inf, {}, []

        def least():
            return top / within if within <= CLOSE else min(max(top / within, floor), top / CLOSE)

        yield from self._rounds_made()
        mine = [c for c in self.creases if self._is_skin(c) or self._joint(c)] + self._beside_round() if MEANS else []
        # (every crease, not only those with a high node: its bound can make it the one that counts)
        peaks = [self._peak(c, values) for c in mine]
        most = [peak * self._most(c) for peak, c in zip(peaks, mine)]
        peak_of = {id(c): peak for c, peak in zip(mine, peaks)}
        for k in sorted(range(len(mine)), key=lambda k: -most[k]):
            c = mine[k]
            if most[k] <= 0.0 or most[k] < least():
                break
            why, bound = self._open(c)
            if peaks[k] * bound < least():
                continue  # (its own factor is lower than the highest there is)
            mean, at, edge = self.mean(c, only)
            yield
            if c.lost:  # (too many pieces: nobody knows, but no mean is higher than the highest node there)
                self.unjudged.append(([round(float(x), 4) for x in 0.5 * (c.a + c.b)], peaks[k] * max(bound, BOUND)))
            if mean is None:
                continue
            if at is None:
                continue
            means[id(c)] = mean
            found.append({"stress": mean * bound, "low": mean if why else mean * bound, "at": [round(float(x), 4) for x in at], "node": None,
                          "peak": peaks[k], "edge": edge, "crease": c, "open": why})
            top = max(top, found[-1]["low"])
        done, ended = np.zeros(len(values), bool), set()
        for n in np.argsort(-values):
            # (points far below the highest decide nothing on any mesh; only a crease with too long elements does)
            if values[n] == -math.inf or values[n] < max(least(), top / CLOSE if within > CLOSE else 0.0) or (within == 1.0 and values[n] <= top):
                break
            if done[n]:
                continue
            yield
            p, value = self.points[n], float(values[n])
            here = self._at(p) if MEANS else []
            if any(not any(self._free(n) for n in c.faces) for c in here):
                here = []  # (a corner of the part itself)
            # (a crease stands for no node that is higher than all it looked at: on a wide face one 2.5 mm away did, whose mean reached 0.4 mm)
            here = [c for c in here if (self._is_skin(c) or self._joint(c)) and value <= peak_of.get(id(c), 0.0)]
            bent = [c for c in self._beside_round() if value <= peak_of.get(id(c), 0.0) and self._zone(c, p[None])[0]] if MEANS else []
            if bent and not self._real(p, NEAR) and not [n for n in self._on(p) if not self._free(n) and not any(n in c.faces for c in bent)]:
                if not self._outside(p):
                    continue  # (the mean of the corner beside the round face stands for it)
                here = []
                c = bent[0]
                if id(c) in ended:
                    continue
                ended.add(id(c))
                mean = (means[id(c)] if id(c) in means else self.mean(c, only)[0]) or 0.0
                mean = value if mean <= 0.0 else mean
                found.append({"stress": min(value, END * mean), "low": min(value, mean), "at": [round(float(x), 4) for x in p], "node": None,
                              "peak": value, "edge": float(self.long[self.tree.query(p)[1]]), "crease": c, "open": OPEN["end"]})
                top = max(top, found[-1]["low"])
                continue
            if here and not self._real(p, REACH * min(min(c.widths) for c in here)):
                says = self._besides(p, here)
                if says is None:
                    continue
                if says[0] == "end":  # (as high as it is, but no higher than END times the mean of the crease that ends there)
                    _end, c, face = says
                    if (id(c), face) in ended:
                        continue
                    ended.add((id(c), face))
                    mean = (means[id(c)] if id(c) in means else self.mean(c, only)[0]) or 0.0
                    mean = value if mean <= 0.0 else mean
                    found.append({"stress": min(value, END * mean), "low": min(value, mean), "at": [round(float(x), 4) for x in p], "node": None,
                                  "peak": value, "edge": float(self.long[self.tree.query(p)[1]]), "crease": c, "open": OPEN["end"]})
                    top = max(top, found[-1]["low"])
                    continue
            row = {"stress": value, "low": value, "at": [round(float(x), 4) for x in p], "node": int(n), "peak": value, "edge": None, "crease": None, "open": ""}
            found.append(row)
            top = max(top, value)
            done[n] = True
            if within > 1.0:  # (its neighbours say the same)
                done[np.linalg.norm(self.points - p, axis=1) < 2.0 * float(self.long[self.tree.query(p)[1]])] = True
        return sorted((f for f in found if f["stress"] >= top / within), key=lambda f: -f["stress"])

    def _outside(self, p):
        """True when a point lies on an outside edge beside a round face: where a hole comes out of the skin, say."""
        import numpy as np

        for row in self.round:
            low, high = row["box"]
            if row["corner"] == 0.0 and (p >= low - NEAR).all() and (p <= high + NEAR).all():
                a, way = row["line"][:-1], np.diff(row["line"], axis=0)
                t = np.clip(((p - a) * way).sum(1) / np.maximum((way * way).sum(1), 1e-18), 0.0, 1.0)
                if np.linalg.norm(p - a - t[:, None] * way, axis=1).min() < 0.02 * np.linalg.norm(way, axis=1).max() + NEAR:
                    return True
        return False

    def _most(self, crease):
        """How many times its mean a crease can count with at most (_open() without a look at the thickness)."""
        if self._joint(crease):
            return BOUND_JOINT
        return max(times(crease.turn, math.inf), BOUND if 0.3 * min(crease.widths) < 0.05 else 1.0)

    def _peak(self, crease, values):
        """The highest node in the skin a crease's mean is taken from, or a little beyond: no mean of it is higher."""
        import numpy as np

        reach, length = REACH * max(crease.widths), crease.length
        steps = min(max(int(math.ceil(length / reach)), 1), 200)
        near = self._near(crease.line, crease.along(steps), reach)
        return max(float(values[self.tri[near]].max()), 0.0) if len(near) else 0.0

    def _size(self, n):
        """How big a face is that a crease runs into, mm: a round one's radius, or its height when that is less; how wide a flat one is."""
        if n not in self.sizes:
            face = self.faces[n]
            wide = 2.0 * face.Area / max(sum(e.Length for e in face.Edges if not e.Degenerated), 1e-9)
            if self.normals[n] is not None:
                self.sizes[n] = max(self._width(n), wide) if len(face.Vertexes) > 2 else wide
            else:
                round_ = getattr(face.Surface, "MinorRadius", None) or getattr(face.Surface, "Radius", None)
                self.sizes[n] = min(wide, float(round_)) if round_ else wide
        return self.sizes[n]

    def _ends(self, crease):
        """[(which end, face number)]: the faces that are not the skin's where a crease ends."""
        if crease.ends is None:
            if self.at_corner is None:
                self.at_corner = {}
                for n, face in enumerate(self.faces):
                    for v in face.Vertexes:
                        self.at_corner.setdefault(tuple(round(q, 3) for q in v.Point), set()).add(n)
            crease.ends = [(end, n) for end in (crease.a, crease.b) for n in sorted(self.at_corner.get(tuple(round(float(q), 3) for q in end), ()))
                           if n not in crease.faces and not self._free(n)]
        return crease.ends

    def _besides(self, p, here):
        """None when the creases `here` stand for the stress at a point, ("own",) when it counts itself, or ("end", crease, face number): the
        crease runs into a round face there. The mean of the skin says nothing about another face the point lies on: a hole's edge works
        harder than the skin round it (2026-12-24: 6 mm in a web of 4 mm, 1.52 where the mean said 2.51). It does so only right at the end
        of a crease on a flat face (measured: the ends of the arcs), as far as REACH times the size of that face."""
        import numpy as np

        others = [n for n in self._on(p) if not self._free(n) and not any(self._joint(c) and n in c.faces for c in here)]
        says = None
        for n in others:
            ends = [c for c in here for end, face in self._ends(c) if face == n and np.linalg.norm(p - end) <= REACH * self._size(n) + NEAR]
            if not ends:
                return ("own",)
            if self.normals[n] is None:
                says = ("end", ends[0], n)
        return says

    def _on(self, p):
        """The faces a point lies on (numbers)."""
        import Part

        key = tuple(round(float(q), 6) for q in p)
        if key not in self.lies:
            spot = App.Vector(*(float(q) for q in p))
            corner = Part.Vertex(spot)
            flat = [n for n in self._faces_at(p) if self._free(n) or self.faces[n].distToShape(corner)[0] < NEAR]
            self.lies[key] = flat + [n for n, box in self.bent if self._in(box, spot) and self.faces[n].distToShape(corner)[0] < NEAR]
        return self.lies[key]

    def own(self, stress, used):
        """[{"stress", "at", "edge"}]: the highest node on each sharp inside corner that a person drew (JOINT), of the part itself or of a
        body to keep. Every finer mesh finds more there."""
        return self._highest_on(self._own_lines(), stress, used)

    def met(self, stress, used):
        """[{"stress", "at", "edge"}]: the same for the inside corners where the new skin meets a round face, and neither is flat
        (_met_lines()): a form's skin on the side of a round boss that stays."""
        return self._highest_on(self._met_lines(), stress, used)

    def beside_met(self, p, near):
        """True when a point lies within `near` mm of a corner of met()."""
        return self._beside(self._met_lines(), p, near)

    def beside_own(self, p, near):
        """True when a point lies within `near` mm of a corner of own()."""
        return self._beside(self._own_lines(), p, near)

    @staticmethod
    def _beside(lines, p, near):
        import numpy as np

        return any(np.linalg.norm(p - a - min(max((p - a) @ (b - a) / max((b - a) @ (b - a), 1e-18), 0.0), 1.0) * (b - a)) <= near for a, b, _beside in lines)

    def _met_lines(self):
        """[(from, to, how far beside it a node of it may lie, mm)] of the inside corners over MET between two faces that are not flat, not
        both drawn by a person. No other rule sees them: a crease needs a flat face, _own_lines() a person's (a new cone on a round pin that
        stays: 1.54 on one mesh, then 1.19, 1.05, 2026-12-24). The corner changes along its edge: each piece of it is asked."""
        if self.meets is None:
            self.meets = []
            for row in self.round:
                if any(self.normals[n] is not None for n in row["faces"]):
                    continue
                edge = row["edge"]
                sharp = [k for k, turn in enumerate(self._turns(edge, row["faces"])) if turn > MET]
                if not sharp or all(self._drawn(n) for n in row["faces"]):
                    continue
                self.meets += self._bits(edge, sharp)
        return self.meets

    def _own_lines(self):
        """[(from, to, how far beside it a node of it may lie, mm)]"""
        if self.lines is None:
            self.lines = [(c.a, c.b, NEAR) for c in self.creases if c.sharp > JOINT and not any(self._free(n) for n in c.faces)]
            for row in self.round:
                if row["corner"] is None:
                    row["corner"] = self._inside_corner(row["edge"], row["faces"])
                if row["corner"] > JOINT and all(self._drawn(n) for n in row["faces"]):  # (drawn with straight pieces: a node lies a little beside them)
                    self.lines += self._bits(row["edge"])
        return self.lines

    @staticmethod
    def _bits(edge, eighths=range(8)):
        """[(from, to, how far beside it a node of it may lie, mm)] of an edge, each eighth of it in four straight pieces: on a whole circle a
        node lies 0.005 of its radius beside such a piece and is looked for within 0.01. (With eight pieces for all of it: 0.08 and 0.04.
        Half of the nodes round a drawn boss were missed, and their stress read up to 17 % too low, 2026-12-24.)"""
        import numpy as np

        first, long = edge.FirstParameter, edge.LastParameter - edge.FirstParameter
        lines = [[np.array(tuple(edge.valueAt(first + (k + q / 4) / 8 * long))) for q in range(5)] for k in eighths]
        return [(a, b, 0.05 * float(np.linalg.norm(b - a))) for line in lines for a, b in zip(line[:-1], line[1:])]

    def cut(self, stress, used):
        """[{"stress", "at", "edge"}]: the same for the inside corners that a body to be kept free, or the edge of the space, cut into
        the skin (JOINT): as sharp as those of the part itself, and no facet of something round. All of them, whatever the elements."""
        return self._highest_on([(c.a, c.b, NEAR) for c in self.creases if c.sharp > JOINT and all(self._cut(n) for n in c.faces)], stress, used)

    def _highest_on(self, lines, stress, used):
        """[{"stress": the highest node's on it, "at", "edge"}] for each of the lines [(from, to, mm beside it)] that has one."""
        import numpy as np

        out = []
        for a, b, beside in lines:
            way = b - a
            t = (self.points - a) @ way / max(way @ way, 1e-18)
            on = used & (t > -1e-6) & (t < 1.0 + 1e-6)
            on[on] = np.linalg.norm(self.points[on] - a - t[on][:, None] * way, axis=1) < max(beside, NEAR)
            if on.any():
                top = np.flatnonzero(on)[np.argmax(stress[on])]
                out.append({"stress": float(stress[top]), "at": [round(float(x), 4) for x in self.points[top]],
                            "edge": float(self.long[self.tree.query(self.points[top])[1]])})
        return out

    def spots(self, found, part=FINE):
        """[(place, how long the elements are there)] for a finer mesh around a row of highest(): all along a crease, and no longer than
        `part` of its narrower face, as its mean needs."""
        import numpy as np

        crease = found["crease"]
        if crease is None:
            edge = found["edge"] or float(self.long[self.tree.query(found["at"])[1]])
            return [(found["at"], edge)]
        narrow = min(crease.widths)
        steps = int(min(max(math.ceil(crease.length / narrow), 1), 8))
        edge = min(found["edge"], part / 0.4 * 0.9 * narrow)  # (a finer mesh asks for 0.4 of it: shape_study_check.FINER_TO)
        return [([round(float(x), 4) for x in at], edge) for at in crease.along(steps)]

    def rough(self, found, part=FINE):
        """True when the elements at a row of highest() are too long for the crease it is at, or that is right beside it: longer than `part`
        of its narrower face."""
        import numpy as np

        crease, edge = found["crease"], self.spots(found)[0][1] if found["crease"] is None else found["edge"]
        if crease is None and len(self.creases):
            far = self._far(np.array(found["at"]))
            near = [self.creases[k] for k in np.flatnonzero(far <= edge) if self._is_skin(self.creases[k])]
            crease = min(near, key=lambda c: min(c.widths), default=None)
        return crease is not None and edge > part * min(crease.widths)

    def _wide(self, crease):
        """How wide the wider facet at a crease is against the thickness of the part there."""
        if crease.turn <= SMALL:
            return 0.0
        key = id(crease)
        if key not in self.thick:
            self.thick[key] = self.thickness(crease)
        return max(crease.widths) / self.thick[key]

    def alone(self, crease):
        """True when the skin on both sides of a crease goes on for a facet's width beyond its two facets without another inside crease of
        ALONG degrees. (One of a row stands for something rounder, which may work hardest between two of them.) In doubt it is one of a row."""
        import numpy as np

        if self.beside is None:
            some = [c for c in self.creases if c.turn >= ALONG]
            self.beside = (some, np.array([c.a + (c.b - c.a) * k / 8.0 for c in some for k in range(9)]).reshape(-1, 9, 3))
        some, points = self.beside
        way = crease.b - crease.a
        t = np.clip((points - crease.a) @ way / max(way @ way, 1e-18), 0.0, 1.0)
        near = (np.linalg.norm(points - crease.a - t[..., None] * way, axis=2) <= 2.0 * max(crease.widths) + NEAR).any(1)
        for k in np.flatnonzero(near):
            off = points[k] - crease.a
            aside = np.linalg.norm(off - np.outer(off @ way, way) / max(way @ way, 1e-18), axis=1).max()
            if some[k] is not crease and aside > 0.3 * min(crease.widths):  # (else it is how this corner goes on)
                return False
        return True

    def _open(self, crease):
        """(why the mean of a crease does not settle its stress, or "", how many times the mean it counts)."""
        inside = 180.0 - crease.turn
        if self._joint(crease):
            return _why("joint", inside), BOUND_JOINT
        if crease.round:
            bound = times(crease.turn)
            return "" if bound <= SURE else _why("round", inside), bound
        narrow = min(crease.widths)
        if 0.3 * narrow < 0.05:
            return tr(OPEN["narrow"], width="%.2g" % narrow), max(times(crease.turn), BOUND)  # no-tr
        alone = self.alone(crease)
        turned, both = times(crease.turn, 0.0, alone), times(crease.turn, self._wide(crease), alone)
        if both <= SURE:
            return "", both
        if self.is_cut(crease):
            return _why("cut", inside), both
        return _why("steep", inside) if turned - 1.0 >= both - turned else OPEN["long"], both
