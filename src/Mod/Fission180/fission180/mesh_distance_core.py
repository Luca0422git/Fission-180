# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far one mesh strays from another, up to a tolerance (MESH > Reduce's Tolerance).

No FreeCAD, no Qt: numpy only (unit tested, test_mesh_distance_core.py). FreeCAD's mesh
decimation takes a tolerance but on big meshes stops on its reduction factor alone (a
179,400-face sphere reduced "within 0.01 mm" lost 2.1 mm and a fifth of its volume), so
Reduce checks what it made: every point of one mesh (corners, and the centres of the faces
for the reduced one) must lie within the tolerance of the other mesh's surface. Only
triangles near a point are looked at (a grid of cells about the tolerance big, or the
triangles' size when that is bigger), so a point farther than that is simply "too far"."""

import numpy as np


AT_ONCE = 200000  # triangles put on the grid in one go (Surface)


def strays(points, tri_points, tolerance):
    """Whether any of `points` (n, 3) lies farther than `tolerance` from the surface of the
    triangles `tri_points` (m, 3, 3)."""
    return Surface(tri_points, tolerance).strays(points)


def nearest(points, tri_points, reach):
    """For each point the nearest point of the triangles within `reach`, or the point itself
    when none is that near. Looked for close by first, then farther out for the points still
    without one: a reach of many triangles' size (Remesh of a million faces: half of the new,
    big faces) looked at thousands of triangles for every point, 94 s."""
    return Nearest(tri_points)(points, reach)


class Nearest:
    """`nearest` of the same triangles, asked many times: each grid of cells is made once."""

    def __init__(self, tri_points):
        self.tris = np.asarray(tri_points, dtype=float).reshape(-1, 3, 3)
        self.grids = {}

    def __call__(self, points, reach):
        points, tris = np.asarray(points, dtype=float).reshape(-1, 3), self.tris
        out = points.copy()
        if not len(points) or not len(tris):
            return out
        left = np.arange(len(points))
        near = 0.5 * float(np.median((tris.max(axis=1) - tris.min(axis=1)).max(axis=1)))
        near = max(near, 1e-3 * reach)
        while len(left):
            near = reach if near >= 0.5 * reach else near
            found, ok = self._grid(points[left], near)._closest_of(points[left])
            out[left[ok]] = found[ok]
            left = left[~ok]
            if near >= reach:
                break
            near *= 4.0
        return out

    def _grid(self, points, near):
        """The grid for these points: of all the triangles (kept), or only of those near them when
        they are few (a grid of a million triangles takes gigabytes, for the last few points)."""
        if near in self.grids:
            return self.grids[near]
        lo, hi = self.tris.min(axis=1), self.tris.max(axis=1)
        extent = (hi - lo).max(axis=1)
        usual = float(np.median(extent))
        cell = max(near + usual, 1e-12)
        origin = np.minimum(points.min(axis=0), lo.min(axis=0)) - 2.0 * cell
        dims = np.floor((np.maximum(points.max(axis=0), hi.max(axis=0)) - origin) / cell).astype(
            np.int64) + 3
        if float(dims[0]) * float(dims[1]) * float(dims[2]) < 4e18:
            step = np.array([1, dims[0], dims[0] * dims[1]])
            here = np.unique(np.floor((points - origin) / cell).astype(np.int64) @ step)
            around = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1)
                               for z in (-1, 0, 1)]) @ step
            wanted = np.unique((here[:, None] + around[None, :]).reshape(-1))
            keys = np.floor((0.5 * (lo + hi) - origin) / cell).astype(np.int64) @ step
            at = np.minimum(np.searchsorted(wanted, keys), len(wanted) - 1)
            # (a triangle's middle is in a cell beside the point's, unless it is a big one)
            close = (wanted[at] == keys) | (extent > 2.0 * usual)
            if 2 * int(close.sum()) < len(close):
                return Surface(self.tris[close], near)
        self.grids[near] = Surface(self.tris, near)
        return self.grids[near]


class Surface:
    """Triangles on a grid of cells, asked whether points lie within the tolerance (the
    grid is made once, for many questions)."""

    def __init__(self, tri_points, tolerance):
        tris = np.asarray(tri_points, dtype=float).reshape(-1, 3, 3)
        self.tris = tris
        self.tol = tol = float(tolerance)
        if not len(tris):
            return
        lo, hi = tris.min(axis=1), tris.max(axis=1)
        self.lo, self.hi = lo - tol, hi + tol
        self.size = size = max(tol, float(np.median((hi - lo).max(axis=1))), 1e-12)
        self.origin = lo.min(axis=0) - tol - size
        self.dims = np.floor((hi.max(axis=0) + tol - self.origin) / size).astype(np.int64) + 2
        # (a part of the triangles at a time, in small numbers where they fit: a grid of four
        # million triangles at once took 6 GB)
        cells = float(self.dims[0]) * float(self.dims[1]) * float(self.dims[2])
        small = np.int32 if cells < 2**31 else np.int64
        keys, owners = [], []
        for start in range(0, len(tris), AT_ONCE):
            part = slice(start, start + AT_ONCE)
            c0 = np.floor((lo[part] - tol - self.origin) / size).astype(np.int64)
            c1 = np.floor((hi[part] + tol - self.origin) / size).astype(np.int64)
            span = c1 - c0 + 1
            count = span.prod(axis=1)
            owner = np.repeat(np.arange(len(span)), count)
            local = np.arange(int(count.sum())) - np.repeat(np.cumsum(count) - count, count)
            sx, sy = span[owner, 0], span[owner, 1]
            cx = c0[owner, 0] + local % sx
            cy = c0[owner, 1] + (local // sx) % sy
            cz = c0[owner, 2] + local // (sx * sy)
            keys.append((cx + self.dims[0] * (cy + self.dims[1] * cz)).astype(small))
            owners.append((start + owner).astype(np.int32))
        keys, owners = np.concatenate(keys), np.concatenate(owners)
        order = np.argsort(keys, kind="stable")
        self.keys, self.owner = keys[order], owners[order]

    def closest(self, points, chunk=100000):
        """For each point the nearest point of the triangles within the tolerance (the
        grid's reach), or the point itself when none is that near."""
        return self._closest_of(points, chunk)[0]

    def _closest_of(self, points, chunk=100000):
        """(closest's points, which of them were found)."""
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        out = points.copy()
        if not len(points) or not len(self.tris):
            return out, np.zeros(len(points), dtype=bool)
        cell = np.floor((points - self.origin) / self.size).astype(np.int64)
        inside = np.all((cell >= 0) & (cell < self.dims), axis=1)
        pkey = cell[:, 0] + self.dims[0] * (cell[:, 1] + self.dims[1] * cell[:, 2])
        pkey = pkey.astype(self.keys.dtype)  # (points outside the grid are not asked)
        first = np.searchsorted(self.keys, pkey, side="left")
        last = np.searchsorted(self.keys, pkey, side="right")
        many = np.where(inside, last - first, 0)
        best = np.full(len(points), np.inf)
        ends = np.cumsum(many)
        start = 0
        while start < len(points):
            base = ends[start - 1] if start else 0
            stop = max(start + 1, int(np.searchsorted(ends, base + chunk, side="right")))
            m = many[start:stop]
            if m.sum():
                who = np.repeat(np.arange(start, stop), m)
                at = np.repeat(first[start:stop], m) + (
                    np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)
                )
                tri = self.owner[at]
                near = _closest(points[who], self.tris[tri])
                d2 = np.einsum("ij,ij->i", near - points[who], near - points[who])
                order = np.lexsort((d2, who))  # per point, nearest first
                who, near, d2 = who[order], near[order], d2[order]
                first_of = np.ones(len(who), dtype=bool)
                first_of[1:] = who[1:] != who[:-1]
                who, near, d2 = who[first_of], near[first_of], d2[first_of]
                ok = (d2 <= self.tol * self.tol) & (d2 < best[who])
                out[who[ok]] = near[ok]
                best[who[ok]] = d2[ok]
            start = stop
        return out, np.isfinite(best)

    def strays(self, points, chunk=100000):
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        if not len(points):
            return False
        if not len(self.tris):
            return True
        cell = np.floor((points - self.origin) / self.size).astype(np.int64)
        if np.any(cell < 0) or np.any(cell >= self.dims):
            return True  # outside the grid: farther than the tolerance from every triangle
        pkey = cell[:, 0] + self.dims[0] * (cell[:, 1] + self.dims[1] * cell[:, 2])
        pkey = pkey.astype(self.keys.dtype)  # (points outside the grid are not asked)
        first = np.searchsorted(self.keys, pkey, side="left")
        last = np.searchsorted(self.keys, pkey, side="right")
        many = last - first
        if np.any(many == 0):
            return True  # no triangle within the tolerance's reach at all
        # most points are near the first few triangles looked at: only the others need all
        for few in (4, 32):
            m = np.minimum(many, few)
            who = np.repeat(np.arange(len(points)), m)
            turn = np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)
            tri = self.owner[first[who] + turn * many[who] // m[who]]
            near = np.zeros(len(points), dtype=bool)
            for k in range(0, len(who), chunk):
                w = who[k : k + chunk]
                d2 = _distance2(points[w], self.tris[tri[k : k + chunk]])
                near[w[d2 <= self.tol * self.tol]] = True
            far = ~near
            if not far.any():
                return False
            points, first, many = points[far], first[far], many[far]
        ends = np.cumsum(many)
        start = 0
        while start < len(points):
            # whole points per chunk, so each point's candidates are all in one chunk
            base = ends[start - 1] if start else 0
            stop = max(start + 1, int(np.searchsorted(ends, base + chunk, side="right")))
            m = many[start:stop]
            who = np.repeat(np.arange(start, stop), m)
            at = np.repeat(first[start:stop], m) + (
                np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)
            )
            tri = self.owner[at]
            p = points[who]
            # (a triangle whose box, grown by the tolerance, misses the point is too far)
            box = np.all((p >= self.lo[tri]) & (p <= self.hi[tri]), axis=1)
            who, tri, p = who[box], tri[box], p[box]
            d2 = _distance2(p, self.tris[tri])
            near = np.zeros(stop - start, dtype=bool)
            near[who[d2 <= self.tol * self.tol] - start] = True
            if not np.all(near):
                return True  # (one point too far is enough)
            start = stop
        return False


def _distance2(p, t):
    """Squared distance from points p (k, 3) to triangles t (k, 3, 3), row by row."""
    closest = _closest(p, t)
    diff = p - closest
    return np.einsum("ij,ij->i", diff, diff)


def _closest(p, t):
    """The closest point on each triangle t (k, 3, 3) to each point p (k, 3), row by row
    (Ericson's regions)."""
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    d1 = np.einsum("ij,ij->i", ab, ap)
    d2 = np.einsum("ij,ij->i", ac, ap)
    bp = p - b
    d3 = np.einsum("ij,ij->i", ab, bp)
    d4 = np.einsum("ij,ij->i", ac, bp)
    cp = p - c
    d5 = np.einsum("ij,ij->i", ab, cp)
    d6 = np.einsum("ij,ij->i", ac, cp)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    with np.errstate(divide="ignore", invalid="ignore"):
        denom = va + vb + vc
        v = np.where(denom != 0, vb / denom, 0.0)
        w = np.where(denom != 0, vc / denom, 0.0)
        closest = a + ab * v[:, None] + ac * w[:, None]  # inside the face
        # corners
        closest = np.where(((d1 <= 0) & (d2 <= 0))[:, None], a, closest)
        closest = np.where(((d3 >= 0) & (d4 <= d3))[:, None], b, closest)
        closest = np.where(((d6 >= 0) & (d5 <= d6))[:, None], c, closest)
        # edges
        t_ab = np.where(d1 - d3 != 0, d1 / (d1 - d3), 0.0)
        e_ab = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
        closest = np.where(e_ab[:, None], a + ab * t_ab[:, None], closest)
        t_ac = np.where(d2 - d6 != 0, d2 / (d2 - d6), 0.0)
        e_ac = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
        closest = np.where(e_ac[:, None], a + ac * t_ac[:, None], closest)
        bc = c - b
        t_bc = np.where((d4 - d3) + (d5 - d6) != 0, (d4 - d3) / ((d4 - d3) + (d5 - d6)), 0.0)
        e_bc = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
        closest = np.where(e_bc[:, None], b + bc * t_bc[:, None], closest)
    return closest
