# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: how low a tool's tip may go over a place before the tool touches the part.
No FreeCAD, no Qt (numpy; unit tested).

The part is given as triangles. A tool from above rests on a facet, on an edge or on a corner,
and for an end mill (flat, bull or ball: a round of `flat` mm with a corner radius) each of the
three has an exact answer: no grid, no error but the triangles' own. FreeCAD's OpenCAMLib does
the same, but not every build has it."""

import math

try:
    import numpy as np
except Exception:  # pragma: no cover (FreeCAD ships numpy)
    np = None

NONE = -1.0e9  # a height where there is nothing
SHARP = math.cos(math.radians(20.0))  # facets that meet at more than this make an edge
TURNS = 26  # halvings, for a bull nose on an edge
PAIRS = 1500000  # places x facets looked at in one go
LISTED = 4000000  # entries of the lists that say which facets matter where


def shape_of(tool, radial=0.0, axial=0.0):
    """(flat radius, corner radius, how much higher its tip stays) of an end mill that leaves
    `radial` mm on the walls and `axial` mm on the floors: it is grown by what both have in
    common, and wider by what the walls get more."""
    radius = float(tool["diameter"]) / 2.0
    corner = {"ball": radius, "bull": min(float(tool.get("corner_radius") or 0.0), radius)}.get(
        tool.get("type"), 0.0
    )
    both = min(radial, axial)
    return radius - corner + radial - both, corner + both, axial


def _unit(v):
    size = np.sqrt((v * v).sum(axis=1))
    return v / np.where(size > 0, size, 1.0)[:, None]


class Part:
    """A part's triangles, as facets and edges a tool from above can rest on."""

    def __init__(self, points, triangles):
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        triangles = np.asarray(triangles, dtype=int).reshape(-1, 3)
        # (the same corner twice: the faces of a shape may each bring their own)
        _some, first, same = np.unique(
            np.round(points, 6), axis=0, return_index=True, return_inverse=True
        )
        points, triangles = points[first], same.reshape(-1)[triangles]
        a, b, c = (points[triangles[:, i]] for i in range(3))
        normal = np.cross(b - a, c - a)
        real = np.sqrt((normal * normal).sum(axis=1)) > 1e-12
        triangles, normal = triangles[real], _unit(normal[real])
        normal[normal[:, 2] < 0] *= -1.0
        self.points = points
        self.low, self.high = points.min(axis=0), points.max(axis=0)
        flat = normal[:, 2] > 1e-6  # (an upright facet: only its edges count)
        self.facets, self.normals = points[triangles[flat]], normal[flat]
        self._edges(points, triangles, normal, flat)

    def _edges(self, points, triangles, normal, flat):
        """The edges a tool can rest on: not those in a flat face, nor in the bottom of a
        valley (there it touches the facets beside)."""
        n = len(triangles)
        ends = np.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
        across = np.concatenate([triangles[:, 2], triangles[:, 0], triangles[:, 1]])
        owner = np.tile(np.arange(n), 3)
        ends = np.sort(ends, axis=1)
        order = np.lexsort((ends[:, 1], ends[:, 0]))
        ends, across, owner = ends[order], across[order], owner[order]
        new = np.ones(len(ends), dtype=bool)
        new[1:] = (ends[1:] != ends[:-1]).any(axis=1)
        start = np.flatnonzero(new)
        count = np.diff(np.append(start, len(ends)))
        keep = np.ones(len(start), dtype=bool)
        sharp = np.ones(len(start), dtype=bool)
        two = np.flatnonzero(count == 2)
        f, g = owner[start[two]], owner[start[two] + 1]
        o, q = points[across[start[two]]], points[across[start[two] + 1]]
        a, b = points[ends[start[two], 0]], points[ends[start[two], 1]]
        way = (b - a)[:, :2]

        def side(p):
            r = (p - a)[:, :2]
            return way[:, 0] * r[:, 1] - way[:, 1] * r[:, 0]

        level = flat[f] & flat[g]
        apart = side(o) * side(q) < 0
        over = ((q - a) * normal[f]).sum(axis=1)  # how far the other facet rises over this one
        keep[two] = ~(level & apart & (over > -1e-7))
        sharp[two] = ~(level & apart & ((normal[f] * normal[g]).sum(axis=1) > SHARP))
        self._corners(points, triangles, normal, flat, ends[start], sharp)
        self.edge_ends = ends[start][keep]
        a, b = points[self.edge_ends[:, 0]], points[self.edge_ends[:, 1]]
        size = np.hypot(*(b - a)[:, :2].T)
        upright = size < 1e-7
        along = (b - a)[:, :2] / np.where(upright, 1.0, size)[:, None]
        along[upright] = (1.0, 0.0)
        self.edge_at = a[:, :2]
        self.edge_way, self.edge_size = along, np.where(upright, 0.0, size)
        self.edge_z = np.where(upright, np.maximum(a[:, 2], b[:, 2]), a[:, 2])
        self.edge_rise = np.where(upright, 0.0, (b - a)[:, 2] / np.where(upright, 1.0, size))
        self.edge_high = np.maximum(a[:, 2], b[:, 2])
        self.edge_sharp = sharp[keep]

    def _corners(self, points, triangles, normal, flat, ends, sharp):
        """The facets round each corner, and which corners lie inside a smooth face: there the
        tool's middle is where the facets round them have it, or very near."""
        self.corner_facet = np.column_stack(
            [triangles.reshape(-1), np.repeat(np.arange(len(triangles)), 3)]
        )
        self.all_normals = normal
        self.smooth = np.ones(len(points), dtype=bool)
        self.smooth[ends[sharp].reshape(-1)] = False
        self.smooth[triangles[~flat].reshape(-1)] = False


class Drop:
    """One tool over one part: over(places) says how low its tip may go."""

    def __init__(self, part, flat, corner, lift=0.0):
        self.part = part
        self.flat, self.corner = float(flat), float(corner)
        self.radius = self.flat + self.corner
        self.lift = float(lift)
        n, t = part.normals, part.facets
        away = self._away(n)  # the tool's middle, from where it touches the facet
        self._sides = _three_sides(t[:, :, :2] + away[:, None, :])
        slope = -n[:, :2] / n[:, 2:3]
        first = t[:, 0, :2] + away
        rest = t[:, 0, 2] - (slope * first).sum(axis=1) - self.corner * (1.0 - n[:, 2])
        self._plane = np.column_stack([slope, rest])
        around = t[:, :, :2] + away[:, None, :]
        self._facets_in = _Lists(around.min(axis=1), around.max(axis=1))
        self._edges_in = _Lists(*self._edge_boxes())
        self._own = None

    def _away(self, normals):
        level = np.hypot(normals[:, 0], normals[:, 1])
        some = level > 1e-9
        wide = np.where(some, self.flat / np.where(some, level, 1.0), 0.0)
        return normals[:, :2] * (wide + self.corner)[:, None]

    def _edge_boxes(self):
        """Where the tool's middle can be when it rests on each edge: all round it on a sharp
        one, near where the facets beside have it on one inside a smooth face."""
        part = self.part
        many = len(part.points)
        low, high = np.full((many, 2), np.inf), np.full((many, 2), -np.inf)
        corner, facet = part.corner_facet.T
        away = self._away(part.all_normals)[facet]
        for box, pick in ((low, np.minimum), (high, np.maximum)):
            pick.at(box, corner, away)
        # (between two facets it moves on a round, not straight; a flat end mill's middle may
        # turn all the way when the face is nearly level)
        steep = np.full(many, np.inf)
        level = np.hypot(*part.all_normals[:, :2].T)[facet]
        np.minimum.at(steep, corner, level)
        spread = np.zeros((many, 2))
        for i in range(2):
            a, b = np.full(many, np.inf), np.full(many, -np.inf)
            np.minimum.at(a, corner, part.all_normals[facet, i])
            np.maximum.at(b, corner, part.all_normals[facet, i])
            spread[:, i] = b - a
        some = np.isfinite(spread).all(axis=1)  # (a corner of upright facets only has none)
        turn = np.hypot(*np.where(some[:, None], spread, 0.0).T)
        round_ = some & part.smooth & ((self.flat <= 1e-9) | (steep > 2.0 * turn))
        more = self.corner * turn * turn + 1e-6
        if self.flat > 1e-9:
            more = more + self.flat * np.minimum((turn / np.maximum(steep, 1e-9)) ** 2, 1.0)
        low[~round_], high[~round_] = -self.radius, self.radius
        low[round_] -= more[round_][:, None]
        high[round_] += more[round_][:, None]
        a, b = part.edge_ends.T
        pa, pb = part.points[a][:, :2], part.points[b][:, :2]
        return np.minimum(pa + low[a], pb + low[b]), np.maximum(pa + high[a], pb + high[b])

    # -- the answer -------------------------------------------------------------------------

    def over(self, places, more=False):
        """How low the tip may go over each (x, y): NONE where the tool touches nothing. more:
        (heights, slopes (n, 2) of the way over the part there, is it a face it rests on, not a
        sharp edge)."""
        p = np.asarray(places, dtype=float).reshape(-1, 2)
        z = np.full(len(p), NONE)
        slope = np.zeros((len(p), 2)) if more else None
        face = np.zeros(len(p), dtype=bool)
        for some, places_of, facets in self._facets_in.pairs(p):
            q = p[places_of]
            sides = self._sides[facets]
            inside = np.ones(len(q), dtype=bool)
            for i in range(3):
                w = sides[:, i]
                inside &= w[:, 0] * q[:, 0] + w[:, 1] * q[:, 1] + w[:, 2] >= -1e-9
            q, facets, places_of = q[inside], facets[inside], places_of[inside]
            plane = self._plane[facets]
            heights = plane[:, 0] * q[:, 0] + plane[:, 1] * q[:, 1] + plane[:, 2]
            at, best = _highest(places_of, heights)
            z[at] = heights[best]
            if more:
                slope[at] = plane[best, :2]
                face[at] = True
        for some, places_of, edges in self._edges_in.pairs(p):
            self._on_edges(p, places_of, edges, z, slope, face)
        z = np.where(z > NONE / 2, z + self.lift, NONE)
        return (z, slope, face) if more else z

    def above(self, places):
        """Is each place over the part (the tool's middle, not its rim)?"""
        p = np.asarray(places, dtype=float).reshape(-1, 2)
        if self._own is None:
            t = self.part.facets[:, :, :2]
            self._own = _three_sides(t), _Lists(t.min(axis=1), t.max(axis=1))
        out = np.zeros(len(p), dtype=bool)
        for some, places_of, facets in self._own[1].pairs(p):
            q, sides = p[places_of], self._own[0][facets]
            inside = np.ones(len(q), dtype=bool)
            for i in range(3):
                w = sides[:, i]
                inside &= w[:, 0] * q[:, 0] + w[:, 1] * q[:, 1] + w[:, 2] >= -1e-9
            out[places_of[inside]] = True
        return out

    def profile(self, far):
        """How far over its tip the tool is at a distance from its middle (within it)."""
        out = np.maximum(far - self.flat, 0.0)
        return self.corner - np.sqrt(np.maximum(self.corner * self.corner - out * out, 0.0))

    def _on_edges(self, p, places_of, edges, z, slope, face):
        part = self.part
        rel = p[places_of] - part.edge_at[edges]
        way = part.edge_way[edges]
        beside = way[:, 0] * rel[:, 1] - way[:, 1] * rel[:, 0]
        square = beside * beside
        room = self.radius * self.radius - square
        near = room >= 0
        places_of, edges, rel, way = places_of[near], edges[near], rel[near], way[near]
        square, room = square[near], np.sqrt(room[near])
        along = rel[:, 0] * way[:, 0] + rel[:, 1] * way[:, 1]
        size, rise = part.edge_size[edges], part.edge_rise[edges]
        if self.corner <= 1e-9:
            u = np.sign(rise) * room
        elif self.flat <= 1e-9:
            u = room * (rise / np.sqrt(1.0 + rise * rise))
        else:
            u = self._bull(square, room, rise)
        t = np.clip(along + u, 0.0, size)
        u = t - along
        far = np.sqrt(square + u * u)
        heights = np.where(
            far <= self.radius + 1e-9,
            part.edge_z[edges] + rise * t - self.profile(np.minimum(far, self.radius)),
            NONE,
        )
        at, best = _highest(places_of, heights)
        better = heights[best] > z[at]
        at, best = at[better], best[better]
        z[at] = heights[best]
        if slope is None:
            return
        far, u, k, t, edges = far[best], u[best], rise[best], t[best], edges[best]
        inner = (t > 1e-9) & (t < size[best] - 1e-9)
        out = np.clip(far - self.flat, 0.0, self.corner)
        steep = out / np.sqrt(np.maximum(self.corner * self.corner - out * out, 1e-12))
        steep = np.where(far > 1e-9, steep / np.maximum(far, 1e-9), 0.0)
        # (on an edge between its ends the edge's own slope says it, a flat end mill's too)
        on = inner & (np.abs(u) > 1e-9) & (np.abs(k) > 1e-9)
        steep = np.where(on, k / np.where(on, u, 1.0), steep)
        slope[at] = (way[best] * t[:, None] - rel[best]) * steep[:, None]
        face[at] = ~part.edge_sharp[edges]

    def _bull(self, square, room, rise):
        """Where along an edge a bull nose rests: from beside the tool, in mm."""
        steep = np.abs(rise)
        low = np.sqrt(np.maximum(self.flat * self.flat - square, 0.0))
        high = room.copy()
        for _turn in range(TURNS):
            u = (low + high) / 2.0
            far = np.sqrt(square + u * u)
            out = np.clip(far - self.flat, 0.0, self.corner)
            pull = out * u
            hold = np.sqrt(np.maximum(self.corner * self.corner - out * out, 0.0)) * far
            more = pull < steep * hold
            low, high = np.where(more, u, low), np.where(more, high, u)
        return np.sign(rise) * low


def _three_sides(triangles):
    """w (n, 3, 3) of flat triangles: inside is where w @ (x, y, 1) >= 0 for all three."""
    a = triangles.copy()
    b, c = a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]
    turned = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0] < 0
    a[turned] = a[turned][:, [0, 2, 1]]
    way = np.roll(a, -1, axis=1) - a
    size = np.maximum(np.hypot(way[:, :, 0], way[:, :, 1]), 1e-12)
    off = way[:, :, 1] * a[:, :, 0] - way[:, :, 0] * a[:, :, 1]
    return np.stack([-way[:, :, 1] / size, way[:, :, 0] / size, off / size], axis=2)


def _highest(groups, heights):
    """(each group, which of its rows is highest) for rows sorted by group."""
    if not len(groups):
        return groups, groups
    start = np.flatnonzero(np.concatenate([[True], groups[1:] != groups[:-1]]))
    many = np.diff(np.append(start, len(groups)))
    top = np.repeat(np.maximum.reduceat(heights, start), many)
    rows = np.flatnonzero(heights >= top)
    _g, first = np.unique(groups[rows], return_index=True)
    return groups[start], rows[first]


class _Lists:
    """Boxes sorted into square bins: which of them may hold a place."""

    def __init__(self, low, high):
        self.count = len(low)
        if not self.count:
            return
        self.x0, self.y0 = low.min(axis=0) - 1e-6
        wide, deep = high.max(axis=0) + 1e-6 - (self.x0, self.y0)
        self.size = max(math.sqrt(max(wide * deep, 1e-9) / 250000.0), max(wide, deep) / 4000.0)
        for _try in range(12):  # (long slanted boxes lie in many bins: coarser ones, then)
            self.nx, self.ny = int(wide / self.size) + 1, int(deep / self.size) + 1
            x0 = ((low[:, 0] - self.x0) / self.size).astype(int)
            x1 = ((high[:, 0] - self.x0) / self.size).astype(int)
            y0 = ((low[:, 1] - self.y0) / self.size).astype(int)
            y1 = ((high[:, 1] - self.y0) / self.size).astype(int)
            wides = x1 - x0 + 1
            many = wides * (y1 - y0 + 1)
            if many.sum() <= LISTED:
                break
            self.size *= 1.5
        which = np.repeat(np.arange(self.count), many)
        k = np.arange(len(which)) - np.repeat(np.cumsum(many) - many, many)
        w = wides[which]
        bins = (y0[which] + k // w) * self.nx + x0[which] + k % w
        order = np.argsort(bins, kind="stable")
        self.order = which[order]
        self.start = np.searchsorted(bins[order], np.arange(self.nx * self.ny + 1))

    def pairs(self, p):
        """(places looked at, a place's number for each pair, the box's number), a few places
        at a time; the pairs of a place stand together."""
        if not self.count or not len(p):
            return
        ix = np.floor((p[:, 0] - self.x0) / self.size).astype(int)
        iy = np.floor((p[:, 1] - self.y0) / self.size).astype(int)
        ok = (ix >= 0) & (ix < self.nx) & (iy >= 0) & (iy < self.ny)
        bins = np.where(ok, iy * self.nx + ix, 0)
        many = np.where(ok, self.start[bins + 1] - self.start[bins], 0)
        total = np.cumsum(many)
        at = 0
        while at < len(p):
            before = total[at - 1] if at else 0
            end = max(at + 1, int(np.searchsorted(total, before + PAIRS, side="right")))
            some = np.arange(at, end)
            counts = many[at:end]
            places = np.repeat(some, counts)
            k = np.arange(len(places)) - np.repeat(np.cumsum(counts) - counts, counts)
            if len(places):
                yield some, places, self.order[self.start[bins[places]] + k]
            at = end
