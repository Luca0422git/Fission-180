# SPDX-License-Identifier: LGPL-2.1-or-later
"""Can a body be 3D printed as it stands: what needs support, walls thinner than two lines of
plastic, how much of it stands on the bed, and which way up needs the least support. For
check_print ("make it so I can print it without supports" had no tool that saw an overhang: twenty
vague requests, 2026-12-22). Needs FreeCAD; reads shapes, changes nothing.

An overhang is a face that looks down and lies flatter than `angle` degrees from upright; what
lies on the bed is none. A small round hole on its side, a flat ceiling held on two sides close
together (a bridge) and a narrow ledge print by themselves. So do the flanks of a thread standing
upright: 60 degrees from upright (the usual limit is 45), but the ridge comes out only a
millimetre or two (every printed jar lid; check_print said to print one on its edge for its own
thread, 2026-12-22)."""

import math

import FreeCAD as App

WAYS = (
    ("+Z", (0, 0, 1)),
    ("-Z", (0, 0, -1)),
    ("+X", (1, 0, 0)),
    ("-X", (-1, 0, 0)),
    ("+Y", (0, 1, 0)),
    ("-Y", (0, -1, 0)),
)
SMALL_HOLE = 8.0  # mm across: the roof of a hole on its side prints without support to here
LEDGE = 3.0  # mm2: less than this under one face is a rounding, not a ceiling
ON_BED = 0.05  # mm above the lowest point still lies on the bed
FIRST_LAYERS = 1.0  # mm above the bed: a rounding down here is pressed onto it
SPOTS = 40.0  # mm2 hanging free in all: small spots a printer manages
BRIDGE = 15.0  # mm: a flat ceiling held on two sides prints in the air to here
RAYS = 4000  # places a wall is measured at, over the whole body
FLANK = 60.0  # degrees from upright: the flanks of a thread print to here
FLANK_WIDE = 6.0  # mm across: a wider face that winds round is no thread's flank
THIN_AREA = 2.0  # mm2 of wall thinner than asked before it is told
SKIN = 1e-3  # mm under the skin: there a look into the wall starts
TOGETHER = 40000  # so many rays times triangles are looked at in one go (nearest)


class Skin:
    """A body's skin as triangles. A row each: `of` (the number of its face), `corners` (3 x 3), `normals`
    (outwards, 1 long), `areas`. Arrays: a modeled thread has very many of them, and one after the other they
    took seconds (2026-12-29)."""

    def __init__(self, shape):
        import numpy as np

        self.shape, self.faces, self._edges = shape, shape.Faces, None
        self._flanks, self._spans = {}, {}
        fine = max(0.05, min(0.5, shape.BoundBox.DiagonalLength / 500.0))
        of, corners = [np.zeros(0, dtype=int)], [np.zeros((0, 3, 3))]
        for i, face in enumerate(self.faces, start=1):
            points, triangles = face.tessellate(fine)
            if triangles:
                points = np.array([(p.x, p.y, p.z) for p in points])
                corners.append(points[np.array(triangles, dtype=int)])
                of.append(np.full(len(triangles), i))
        of, corners = np.concatenate(of), np.concatenate(corners)
        across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        size = np.sqrt((across * across).sum(1))
        real = size > 1e-9
        self.of, corners, size = of[real], corners[real], size[real]
        normals = across[real] / size[:, None]
        if np.einsum("nc,nc->", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])) < 0:
            corners, normals = corners[:, [0, 2, 1]], -normals
        self.corners, self.normals, self.areas = corners, normals, size / 2

    def _flank(self, i):
        """Is this face the side of a thread's ridge: winding round, and narrow?"""
        if i not in self._flanks:
            from .. import kernel_limit

            face = self.faces[i - 1]
            self._flanks[i] = False
            try:
                if kernel_limit.winds(face):
                    around = max(e.Length for e in face.Edges)
                    whole = max(around, _middle_length(face))
                    self._flanks[i] = face.Area / whole <= FLANK_WIDE
            except Exception:
                pass
        return self._flanks[i]

    def _hole_roof(self, i):
        """A round hole narrow enough to print on its side (a rod is no hole)."""
        face = self.faces[i - 1]
        surface = face.Surface
        if surface.TypeId != "Part::GeomCylinder" or 2 * surface.Radius > SMALL_HOLE:
            return False
        u, v = face.ParameterRange[0], face.ParameterRange[2]
        out = face.valueAt(u, v) - surface.Center
        out -= surface.Axis * out.dot(surface.Axis)
        return face.normalAt(u, v).dot(out) < 0

    def _bridge(self, i, up):
        """The width of a flat ceiling that spans between two sides holding it, at most BRIDGE
        (a slot's or a small bore's roof; not a ledge, which is held on one side), else 0."""
        key = (i,) + tuple(up)
        if key not in self._spans:
            try:
                self._spans[key] = self._span(i, up)
            except Exception:
                self._spans[key] = 0.0
        return self._spans[key]

    def _span(self, i, up):
        """_bridge, worked out. Which sides hold it is asked last, and only of a ceiling that is narrow enough."""
        import numpy as np

        face = self.faces[i - 1]
        if face.Surface.TypeId != "Part::GeomPlane":
            return 0.0
        rim = []  # (point, the way out of the face there, edge, where on it)
        for edge in face.OuterWire.OrderedEdges:
            first, last = edge.ParameterRange
            for k in range(8):
                t = first + (k + 0.5) / 8 * (last - first)
                point, out = edge.valueAt(t), edge.tangentAt(t).cross(up).normalize()
                if edge.Orientation != "Reversed":
                    out = out * -1
                rim.append((point, out, edge, t))
        if not rim:
            return 0.0
        # (the outline runs round the face with the inside on its left, seen from below: told by one place)
        point, out = rim[0][:2]
        if face.isInside(point + out * 0.01, 1e-4, True) and not face.isInside(point - out * 0.01, 1e-4, True):
            rim = [(p, o * -1, e, t) for p, o, e, t in rim]
        points = np.array([tuple(row[0]) for row in rim])
        across = np.array([tuple(row[1]) for row in rim])
        held, seen = {}, set()

        def holds(k):
            if k not in held:
                held[k] = self._held(i, up, *rim[k])
            return held[k]

        for k in range(len(rim)):
            way = across[k].tobytes()
            if way in seen:  # (the same sides as before)
                continue
            seen.add(way)
            along = across @ across[k]
            ends = np.flatnonzero(np.abs(along) > 0.9)
            span = float(np.ptp(points[ends] @ across[k]))
            if span <= BRIDGE and along[ends].min() < 0 and all(holds(m) for m in ends.tolist()):
                return span
        return 0.0

    def _held(self, i, up, point, out, edge, t):
        """Is there material under the edge of a ceiling, just outside it (0.05 mm out and down)? The face on
        the other side of the edge says so by the way it leaves it: more down than out. The kernel takes
        milliseconds for one point, and was asked of every edge of every ceiling, six ways up (seconds for one
        body, 2026-12-29); it is asked only where the edge has no one face there, or that one lies near the
        line between held and not."""
        try:
            ((other, there),) = [row for row in self._sides(edge) if row[0] != i]
            face = self.faces[other - 1]
            at = face.curveOnSurface(there)[0].value(t)
            along = edge.tangentAt(t) * (-1 if there.Orientation == "Reversed" else 1)
            into = face.normalAt(at.x, at.y).cross(along).normalize()
            turn = math.degrees(math.atan2(into.dot(up), into.dot(out)))  # (0: straight on, -90: down)
            if abs(turn + 45.0) > 3.0 and abs(turn) < 177.0:
                return turn < -45.0
        except Exception:
            pass
        return self.shape.isInside(point + out * 0.05 - up * 0.05, 1e-6, True)

    def _sides(self, edge):
        """[(face number, the edge as it lies in that face)]"""
        if self._edges is None:
            self._edges = {}
            for i, face in enumerate(self.faces, start=1):
                for own in face.Edges:
                    self._edges.setdefault(own.hashCode(), []).append((i, own))
        return [row for row in self._edges.get(edge.hashCode(), ()) if row[1].isSame(edge)]

    def supports(self, up, angle):
        """(mm2 on the bed, {face number: [mm2 over nothing, a point of it]})."""
        import numpy as np

        up = App.Vector(*up).normalize()
        self.bridges = {}  # face number -> mm it spans, of the last way up asked for
        self.flanks = set()  # threads' flanks that print although they are flatter than angle
        limit = -math.sin(math.radians(angle + 1.0))  # (a slope made at that angle passes)
        steep = min(limit, -math.sin(math.radians(FLANK + 2.0)))  # (triangles round a helix)
        if not len(self.of):
            return 0.0, {}
        way = np.array(tuple(up))
        down, middles = self.normals @ way, self.corners.mean(axis=1)
        high = middles @ way - (self.corners @ way).min()
        lies = (down < -0.999) & (high < ON_BED)
        # (the rounded edge it stands on)
        first = (high < FIRST_LAYERS) & ((down > -0.97) | (high < 0.1))
        over = (down < limit) & (down <= -0.01) & ~lies & ~first
        under = {}
        for i in np.unique(self.of[over]).tolist():
            rows = np.flatnonzero(over & (self.of == i))
            gentle = down[rows] > steep
            if gentle.any() and self._flank(i):
                self.flanks.add(i)
                rows = rows[~gentle]
                if not len(rows):
                    continue
            area = float(self.areas[rows].sum())
            if area < LEDGE or self._hole_roof(i):
                continue
            span = self._bridge(i, up)
            if span:
                self.bridges[i] = span
            else:
                under[i] = [area, App.Vector(*middles[rows[0]].tolist())]
        return float(self.areas[lies].sum()), under

    def thin(self, least):
        """(mm, a point on it, mm2) of the thinnest wall under `least` mm, or None."""
        import numpy as np

        if not len(self.of):
            return None
        total = float(self.areas.sum()) or 1.0
        rays = max(300, min(RAYS, int(2e7 / len(self.of))))
        due, starts, of, shares = 0.0, [], [], []
        for k, part in enumerate((self.areas * (rays / total)).tolist()):
            due += part  # (small ones share a ray)
            count = min(400, int(due))
            if count:
                due -= count
                points = _spread(*self.corners[k], count)
                starts += points
                of += [k] * len(points)
                shares += [total / rays] * len(points)
        starts, of = np.array(starts).reshape(-1, 3), np.array(of, dtype=int)
        inward = -self.normals[of]
        far, met = nearest(starts + inward * SKIN, inward, self.corners, least)
        wide = far + SKIN
        # (only what lies opposite: the tip of a wedge is no wall)
        thin = (wide < least - 1e-4) & (np.einsum("rc,rc->r", self.normals[met], inward) > 0.9)
        found = {}
        for n in np.flatnonzero(thin).tolist():
            row = found.setdefault(round(float(wide[n]), 1), [0.0, starts[n], float(wide[n])])
            row[0] += shares[n]
        for _key, (area, point, wide) in sorted(found.items(), key=lambda row: row[0]):
            if area >= THIN_AREA:
                return wide, App.Vector(*point.tolist()), area
        return None


def nearest(starts, ways, corners, reach):
    """(mm to it, its number) of the first triangle each ray meets farther than SKIN and no farther than `reach`
    along its way (a unit vector); (inf, 0) where there is none. Rays and triangles are parted into groups whose
    boxes meet, so each ray is tried against a few triangles and not against all of them."""
    import numpy as np

    far, met = np.full(len(starts), np.inf), np.zeros(len(starts), dtype=int)
    ends = starts + ways * reach
    low, high = np.minimum(starts, ends) - 1e-6, np.maximum(starts, ends) + 1e-6
    t_low, t_high = corners.min(1), corners.max(1)
    groups = [(np.arange(len(starts)), np.arange(len(corners)))]
    while groups:
        r, t = groups.pop()
        if len(r) and len(t):
            t = t[((t_low[t] <= high[r].max(0)) & (t_high[t] >= low[r].min(0))).all(1)]
        if len(r) and len(t):
            r = r[((low[r] <= t_high[t].max(0)) & (high[r] >= t_low[t].min(0))).all(1)]
        if not len(r) or not len(t):
            continue
        if len(r) * len(t) > TOGETHER and max(len(r), len(t)) > 8:
            many, lows, highs = (r, low, high) if len(r) > len(t) else (t, t_low, t_high)
            middle = lows[many] + highs[many]
            order = many[middle[:, int(np.ptp(middle, axis=0).argmax())].argsort(kind="stable")]
            half = len(many) // 2
            for some in (order[:half], order[half:]):
                groups.append((some, t) if len(r) > len(t) else (r, some))
            continue
        meet = np.ones((len(r), len(t)), dtype=bool)
        for axis in range(3):
            meet &= low[r][:, None, axis] <= t_high[t][None, :, axis]
            meet &= high[r][:, None, axis] >= t_low[t][None, :, axis]
        i, j = meet.nonzero()
        i, j = r[i], t[j]
        a, way = corners[j, 0], ways[i]
        ab, ac, at = corners[j, 1] - a, corners[j, 2] - a, starts[i] - a
        p, q = np.cross(way, ac), np.cross(at, ab)
        size = np.einsum("nc,nc->n", ab, p)
        with np.errstate(divide="ignore", invalid="ignore"):
            u = np.einsum("nc,nc->n", at, p) / size
            v = np.einsum("nc,nc->n", way, q) / size
            along = np.einsum("nc,nc->n", ac, q) / size
            hit = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (along > SKIN) & (along <= reach)
        i, j, along = i[hit], j[hit], along[hit]
        order = np.lexsort((along, i))  # (the nearest of each ray first)
        i, j, along = i[order], j[order], along[order]
        first = np.ones(len(i), dtype=bool)
        first[1:] = i[1:] != i[:-1]
        i, j, along = i[first], j[first], along[first]
        nearer = along < far[i]
        far[i[nearer]], met[i[nearer]] = along[nearer], j[nearer]
    return far, met


def _middle_length(face):
    """The length of the line that winds round in the middle of a face (a thread's edges are cut
    into turns)."""
    u0, u1, v0, v1 = face.ParameterRange
    lines = []
    for at in (
        lambda t: face.valueAt(u0 + (u1 - u0) * t, (v0 + v1) / 2),
        lambda t: face.valueAt((u0 + u1) / 2, v0 + (v1 - v0) * t),
    ):
        points = [at(k / 240) for k in range(241)]
        lines.append(sum((b - a).Length for a, b in zip(points, points[1:])))
    return max(lines)


def _spread(a, b, c, count):
    """About `count` points spread over a triangle (arrays)."""
    n = max(1, int(math.ceil(math.sqrt(count))))
    return [
        a + (b - a) * ((i + 1 / 3) / n) + (c - a) * ((j + 1 / 3) / n) for i in range(n) for j in range(n - i)
    ]


def best_way(skin, angle):
    """(name of the way up, mm2 needing support, mm2 on the bed) with the least support; one
    that stands on next to nothing only when all do."""
    rows = []
    for name, up in WAYS:
        bed, under = skin.supports(up, angle)
        need = sum(area for area, _p in under.values())
        rows.append((bed < 20.0, round(need), -round(bed, 3), name))
    _shaky, need, bed, name = min(rows)
    return name, need, -bed
