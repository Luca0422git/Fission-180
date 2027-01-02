# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: the 3D finishing strategies FreeCAD's CAM has not: Radial, Spiral, Scallop and
Pencil. No FreeCAD, no Qt (numpy; unit tested). manufacture_engine runs it in its own process.

Every place of a path is where the tool just touches the part (manufacture_drop: exact), so
nothing here can cut into it: between two places the way is straight, and more places are put in
until it is as near as the Tolerance.

- Radial: straight ways from a middle outwards, an angle apart.
- Spiral: one way round and round a middle, the Stepover further out with each turn.
- Scallop: passes as far apart as the Stepover measured ALONG the surface: each is where the
  distance from the border, over the surface the tool's tip moves on, is a whole number of
  Stepovers (_Net). On a slope and on a wall they stay as close as on the flat.
- Pencil: along the inner corners, where the tool touches the part on two sides at once."""

import math
from .i18n import tr

try:
    import numpy as np
except Exception:  # pragma: no cover (FreeCAD ships numpy)
    np = None

from .manufacture_drop import NONE, Drop, Part, _highest, shape_of
from .manufacture_limits import Boundary

FAR = 1.0e30
NODES = 220000  # of the net Scallop and Pencil work on
MOST = 4000000  # places of one path: more is a Stepover typed too small
HALVES = 9  # how often the way over a rim is halved to find the wall
ALONE = 0.8  # of the Stepover: further than this from the next pass a strip gets one of its own
SMOOTH = 0.12  # of the Stepover: how far a pass may move to run without little steps
CORNER = 20.0  # degrees: Scallop runs along inner corners sharper than this
MANY = tr("This path has too many passes: use a bigger Stepover.")
MANY_ANGLES = tr("This path has too many passes: use a bigger Angular Step.")


class SurfaceError(ValueError):
    """A sentence for the person."""


class Ground:
    """Where the tool's tip runs over the part: how high, and whether the path goes there."""

    def __init__(self, part, spec):
        self.drop = Drop(
            part, *shape_of(spec["tool"], spec.get("radial") or 0.0, spec.get("axial") or 0.0)
        )
        self.bottom, self.top = float(spec["bottom"]), float(spec["top"])
        loops = spec.get("loops")
        self.boundary = Boundary(loops, spec.get("off") or 0.0) if loops else None

    def at(self, places, more=False):
        """(heights, is each one wanted[, slopes])."""
        places = np.asarray(places, dtype=float).reshape(-1, 2)
        z, slope, face = self.drop.over(places, True)
        ok = (z >= self.bottom - 1e-6) & (z <= self.top + 1e-6)
        if self.boundary is not None:
            some = np.flatnonzero(ok)
            if len(some):
                ok[some] = self.boundary.keeps(places[some])
        else:
            # (no boundary: over the part, and as far beside it as a face of it holds the tool;
            # not round its outer edges)
            some = np.flatnonzero(ok & ~face)
            ok[some] = self.drop.above(places[some])
        return (z, ok, slope) if more else (z, ok)

    def box(self):
        low, high = self.drop.part.low[:2], self.drop.part.high[:2]
        low, high = low - self.drop.radius, high + self.drop.radius
        if self.boundary is not None:
            grow = max(0.0, -self.boundary.off)
            low = np.maximum(low, self.boundary.starts.min(axis=0) - grow)
            high = np.minimum(high, self.boundary.starts.max(axis=0) + grow)
        return low, high


# -- ways that are given from above ----------------------------------------------------------


def _off_line(p, a, b):
    """How far each p is from the straight way a-b."""
    way = b - a
    size = np.maximum((way * way).sum(axis=1), 1e-24)
    f = np.clip(((p - a) * way).sum(axis=1) / size, 0.0, 1.0)
    gap = p - a - way * f[:, None]
    return np.sqrt((gap * gap).sum(axis=1))


def followed(ground, place, which, t, tolerance):
    """The ways place(which, t) -> (x, y) laid on the part. `which`, `t`: places along them, in
    order. [(way's number, points (n, 3))]: a way that leaves the part comes in pieces."""

    def look(some, at):
        xy = place(some, at)
        z, ok = ground.at(xy)
        return np.column_stack([xy, z]), ok

    p, ok = look(which, t)
    open_ = np.ones(len(t), dtype=bool)  # is the way from here to the next one still unknown?
    for _turn in range(24):
        i = np.flatnonzero((which[1:] == which[:-1]) & open_[:-1] & (ok[1:] | ok[:-1]))
        if not len(i):
            break
        middle = (t[i] + t[i + 1]) / 2.0
        q, fine = look(which[i], middle)
        # (where the path begins and ends: halved until that is known to a hair)
        bent = np.where(ok[i] & ok[i + 1] & fine, _off_line(q, p[i], p[i + 1]), FAR)
        put = (bent > tolerance) & (np.hypot(*(p[i + 1, :2] - p[i, :2]).T) > 1e-3)
        open_[i[~put]] = False
        i, middle, q, fine = i[put], middle[put], q[put], fine[put]
        order = np.argsort(np.concatenate([np.arange(len(t)), i + 0.5]), kind="stable")
        which = np.concatenate([which, which[i]])[order]
        t = np.concatenate([t, middle])[order]
        p = np.concatenate([p, q])[order]
        ok = np.concatenate([ok, fine])[order]
        open_ = np.concatenate([open_, np.ones(len(i), dtype=bool)])[order]
        if len(t) > MOST:
            raise SurfaceError(MANY)
    cut = np.flatnonzero((which[1:] != which[:-1]) | (ok[1:] != ok[:-1])) + 1
    out = []
    for some in np.split(np.arange(len(t)), cut):
        if len(some) > 1 and ok[some[0]]:
            out.append((int(which[some[0]]), p[some]))
    return out


def thinned(runs, tolerance):
    """The runs without the places a straight way passes within `tolerance`."""
    if not runs:
        return []
    p = np.concatenate(runs)
    ends = np.cumsum([len(r) for r in runs])
    keep = np.zeros(len(p), dtype=bool)
    keep[ends - 1] = True
    keep[ends[:-1]] = True
    keep[::64] = True  # (a spiral is one long run: halved from its ends alone it takes for ever)
    busy = np.ones(len(p), dtype=bool)
    while True:
        marks = np.flatnonzero(keep)
        piece = np.searchsorted(marks, np.arange(len(p)), side="right") - 1
        rows = np.flatnonzero(~keep & busy)
        if not len(rows):
            break
        off = _off_line(p[rows], p[marks[piece[rows]]], p[marks[piece[rows] + 1]])
        which, best = _highest(piece[rows], off)
        far = off[best] > tolerance
        calm = np.zeros(len(marks), dtype=bool)
        calm[which[~far]] = True
        busy[rows[calm[piece[rows]]]] = False
        keep[rows[best[far]]] = True
    starts = np.append(0, ends[:-1])
    return [p[a:b][keep[a:b]] for a, b in zip(starts, ends)]


def _radii(ground, spec):
    """(middle, from, to) of Radial and Spiral."""
    low, high = ground.box()
    middle = np.array(spec.get("center") or (low + high) / 2.0, dtype=float)
    corners = np.array([[x, y] for x in (low[0], high[0]) for y in (low[1], high[1])])
    reach = float(np.hypot(*(corners - middle).T).max())
    inner, outer = float(spec.get("inner") or 0.0), float(spec.get("outer") or 0.0)
    if 0.0 < outer <= inner:
        raise SurfaceError(tr("The Outer Limit is no bigger than the Inner Limit (Passes tab)."))
    return middle, min(inner, reach), min(outer, reach) if outer > 0 else reach


def radial(ground, spec):
    middle, inner, outer = _radii(ground, spec)
    # (the last pass as far from the first as all the others)
    count = max(1, int(math.ceil(360.0 / max(0.01, float(spec["angle"])) - 1e-6)))
    n = max(2, int(math.ceil((outer - inner) / spec["sample"])) + 1)
    if n * count > MOST:
        raise SurfaceError(MANY_ANGLES)
    turn = np.radians(np.arange(count) * 360.0 / count) * (1.0 if spec["left"] else -1.0)
    ways = np.column_stack([np.cos(turn), np.sin(turn)])
    found = followed(
        ground,
        lambda which, at: middle + ways[which] * at[:, None],
        np.repeat(np.arange(count), n),
        np.tile(np.linspace(inner, outer, n), count),
        spec["fine"],
    )
    runs, rays = [], {}
    for which, points in found:
        rays.setdefault(which, []).append(points)
    inward = spec["order"] == "outside_in"
    for number, which in enumerate(sorted(rays)):
        back = inward != (bool(spec["both_ways"]) and number % 2 == 1)
        pieces = rays[which]
        runs += [r[::-1] for r in reversed(pieces)] if back else pieces
    return runs


def spiral(ground, spec):
    middle, inner, outer = _radii(ground, spec)
    over = float(spec["stepover"])
    if math.pi * (outer**2 - inner**2) / over / spec["sample"] > MOST:
        raise SurfaceError(MANY)
    # places as far apart as `sample`, nearer round the middle: how far along -> which turn
    turns = (outer - inner) / over
    t = np.linspace(0.0, turns, max(16, int(turns * 24)) + 1)
    r = inner + over * t
    size = np.minimum(spec["sample"], np.sqrt(8.0 * np.maximum(r, 0.05) * spec["fine"]) * 2.0)
    per = np.hypot(2.0 * math.pi * r, over) / size
    far = np.concatenate([[0.0], np.cumsum((per[1:] + per[:-1]) / 2.0 * np.diff(t))])
    t = np.interp(np.linspace(0.0, far[-1], int(far[-1]) + 2), far, t)
    inward = spec["order"] == "outside_in"
    sign = 1.0 if bool(spec["left"]) != inward else -1.0

    def place(_which, at):
        r, a = inner + over * at, sign * 2.0 * math.pi * at
        return middle + np.column_stack([r * np.cos(a), r * np.sin(a)])

    runs = [r for _n, r in followed(ground, place, np.zeros(len(t), int), t, spec["fine"])]
    return [r[::-1] for r in reversed(runs)] if inward else runs


# -- ways that are found on the surface --------------------------------------------------------


class _Net:
    """The surface the tool's tip moves on, as a net of places: how far it is from one to the
    next over the surface, down a wall too, and from there how far each is from the border."""

    def __init__(self, ground, cell):
        low, high = ground.box()
        size = np.maximum(high - low, 1e-6)
        self.cell = cell = max(cell, math.sqrt(size[0] * size[1] / NODES))
        self.ground = ground
        self.nx, self.ny = (int(v) for v in np.ceil(size / cell) + 5)
        # (two rows of nothing all round: no way leaves the net)
        self.x0, self.y0 = low - 2.0 * cell - (np.ceil(size / cell) * cell - size) / 2.0
        n = self.nx * self.ny
        self.xy = np.column_stack(
            [
                self.x0 + (np.arange(n) % self.nx) * cell,
                self.y0 + (np.arange(n) // self.nx) * cell,
            ]
        )
        self.z, self.ok, self.slope = ground.at(self.xy, True)
        rim = np.zeros((self.ny, self.nx), dtype=bool)
        rim[:2], rim[-2:], rim[:, :2], rim[:, -2:] = True, True, True, True
        self.ok &= ~rim.ravel()
        # the edges to the right, up, right-up and left-up of each node: length, and the
        # places between on a wall
        self.steps = (1, self.nx, self.nx + 1, self.nx - 1)
        self.length = [np.full(n, FAR) for _k in range(4)]
        self.walls = [None] * 4
        self.dense = np.ones(n)
        self._to = None

    def measure(self):
        """The lengths of the edges."""
        for k, step in enumerate(self.steps):
            a = np.flatnonzero(self.ok[: len(self.ok) - step] & self.ok[step:])
            b = a + step
            flat = self.cell * (1.0 if k < 2 else math.sqrt(2.0))
            rise = np.abs(self.z[b] - self.z[a])
            self.length[k][a] = np.hypot(flat, rise)
            steep = rise > self.cell
            self._wall(k, a[steep], b[steep], flat)

    def _wall(self, k, a, b, flat):
        """What the tip does between two places far apart in height: halved where it rises
        most, till a wall's place is known to a hair."""
        if not len(a):
            return
        za, zb = self.z[a], self.z[b]
        way = self.xy[b] - self.xy[a]
        zm, ok = self.ground.at(self.xy[a] + way * 0.5)
        self.length[k][a[~ok]] = FAR
        bent = ok & (np.abs(zm - (za + zb) / 2.0) > 0.1 * np.abs(zb - za))
        a, za, zb, zm, way = a[bent], za[bent], zb[bent], zm[bent], way[bent]
        if not len(a):
            return
        t0, t1 = np.zeros(len(a)), np.ones(len(a))
        z0, z1 = za.copy(), zb.copy()
        ts, zs = [t0.copy(), t1.copy()], [za, zb]
        at = np.full(len(a), 0.5)
        for turn in range(HALVES):
            if turn:
                at = (t0 + t1) / 2.0
                zm = self.ground.drop.over(self.xy[a] + way * at[:, None])
                zm = np.where(zm > NONE / 2, zm, np.minimum(z0, z1))
            ts.append(at.copy())
            zs.append(zm)
            left = np.abs(zm - z0) > np.abs(z1 - zm)
            t0, z0, t1, z1 = (
                np.where(left, t0, at),
                np.where(left, z0, zm),
                np.where(left, at, t1),
                np.where(left, zm, z1),
            )
        ts, zs = np.column_stack(ts), np.column_stack(zs)
        order = np.argsort(ts, axis=1, kind="stable")
        ts, zs = np.take_along_axis(ts, order, axis=1), np.take_along_axis(zs, order, axis=1)
        far = np.hypot(np.diff(ts, axis=1) * flat, np.diff(zs, axis=1))
        far = np.column_stack([np.zeros(len(a)), np.cumsum(far, axis=1)])
        self.length[k][a] = far[:, -1]
        row = np.full(len(self.ok), -1)
        row[a] = np.arange(len(a))
        self.walls[k] = (row, ts, zs, far)

    def hollows(self, corner):
        """In a hollow face a tool leaves higher ridges for the same distance between its
        passes: its ways count as longer there, so that they come closer."""
        z = np.where(self.ok, self.z, np.nan).reshape(self.ny, self.nx)
        # (over two nodes to each side: next door the triangles' own edges look like hollows)
        g = 2.0 * self.cell
        xx, yy, xy = (np.full(z.shape, np.nan) for _k in range(3))
        xx[:, 2:-2] = (z[:, 4:] - 2 * z[:, 2:-2] + z[:, :-4]) / g**2
        yy[2:-2] = (z[4:] - 2 * z[2:-2] + z[:-4]) / g**2
        xy[2:-2, 2:-2] = (z[4:, 4:] - z[4:, :-4] - z[:-4, 4:] + z[:-4, :-4]) / (4 * g**2)
        zx, zy = (self.slope[:, i].reshape(z.shape) for i in (0, 1))
        w = 1.0 + zx**2 + zy**2
        mean = ((1 + zy**2) * xx - 2 * zx * zy * xy + (1 + zx**2) * yy) / (2 * w**1.5)
        gauss = (xx * yy - xy * xy) / w**2
        most = mean + np.sqrt(np.maximum(mean * mean - gauss, 0.0))
        most = np.nan_to_num(most, nan=0.0, posinf=0.0, neginf=0.0)
        most = _calmed(np.clip(most, 0.0, 4.0 / g))
        self.dense = np.sqrt(1.0 + corner * most.ravel())
        for k, step in enumerate(self.steps):
            a = np.flatnonzero(self.length[k] < FAR)
            more = (self.dense[a] + self.dense[a + step]) / 2.0
            if self.walls[k] is None:
                self.length[k][a] *= more
                continue
            rows, ts, _zs, fars = self.walls[k]
            bent = rows[a] >= 0
            self.length[k][a[~bent]] *= more[~bent]
            # (of a way that goes over a rim or a wall's foot only what is not the wall itself)
            w = rows[a[bent]]
            size = np.diff(fars[w], axis=1)
            size = size * np.where(_upright(ts[w]), 1.0, more[bent][:, None])
            fars[w, 1:] = np.cumsum(size, axis=1)
            self.length[k][a[bent]] = fars[w, -1]

    def borders(self):
        """Where the path's area ends on each edge between a node in it and one out of it."""
        self.border = []
        for step in self.steps[:2]:
            a = np.flatnonzero(self.ok[:-step] != self.ok[step:])
            inner = np.where(self.ok[a], a, a + step)
            outer = np.where(self.ok[a], a + step, a)
            way = self.xy[outer] - self.xy[inner]
            t0, t1, z0 = np.zeros(len(a)), np.ones(len(a)), self.z[inner].copy()
            for _turn in range(12):
                t = (t0 + t1) / 2.0
                z, ok = self.ground.at(self.xy[inner] + way * t[:, None])
                t0, z0, t1 = np.where(ok, t, t0), np.where(ok, z, z0), np.where(ok, t1, t)
            row = np.full(len(self.ok), -1)
            row[a] = np.arange(len(a))
            place = np.column_stack([self.xy[inner] + way * t0[:, None], z0])
            far = np.hypot(t0 * self.cell, z0 - self.z[inner])
            self.border.append((row, inner, far, place))

    def from_border(self):
        """The distance of every node from the border, over the surface."""
        first = []
        for _row, inner, far, _place in self.border:
            d = np.full(len(self.ok), FAR)
            np.minimum.at(d, inner, far * self.dense[inner])
            first.append(d)
        a, b = first
        both = (a < FAR) & (b < FAR)
        size = np.hypot(np.where(both, a, 1.0), np.where(both, b, 1.0))
        d = np.where(both, a / np.maximum(size, 1e-12) * b, np.minimum(a, b))
        return self.spread(np.where(self.ok, d, FAR))

    def sides(self):
        """The eight neighbours of a node, a side and a corner in turn: how many nodes on,
        the length to each, and from each to the next one round."""
        if self._to is not None:
            return self._by, self._to, self._next
        n, up = len(self.ok), self.nx

        def moved(values, by):
            """The edge that begins `by` nodes before."""
            out = np.full(n, FAR)
            if by > 0:
                out[by:] = values[:-by]
            else:
                out[:by] = values[-by:]
            return out

        right, above, slant, back = self.length
        self._by = [1, up + 1, up, up - 1, -1, -up - 1, -up, 1 - up]
        self._to = [right, slant, above, back]
        self._to += [moved(right, 1), moved(slant, up + 1), moved(above, up), moved(back, up - 1)]
        self._next = [moved(above, -1), moved(right, -up), moved(right, 1 - up), moved(above, 1)]
        self._next += [
            moved(above, up + 1),
            moved(right, up + 1),
            moved(right, up),
            moved(above, up - 1),
        ]
        return self._by, self._to, self._next

    def spread(self, d, limit=FAR, band=None):
        """Distances spread from the nodes that have one, over the surface, to every node:
        straight across the triangles of the net, not only along its edges. band: only between
        nodes with the same number."""
        by = np.array(self.sides()[0])
        d = d.copy()
        busy = np.flatnonzero(d < FAR)
        level = -FAR
        while len(busy):
            now = d[busy] <= level
            if not now.any():
                level = float(d[busy].min())
                if level > limit:
                    break
                level += 2.0 * self.cell
                continue
            near = np.unique((busy[now][:, None] + by).ravel())
            near = near[self.ok[near]]
            new = self._nearer(d, near, band)
            better = new < d[near] - 1e-6
            near = near[better]
            d[near] = new[better]
            busy = np.union1d(busy[~now], near)
        return d

    def _nearer(self, d, some, band):
        known, to = [], []
        for by, length in zip(self._by, self._to):
            v = d[some + by]
            if band is not None:
                v = np.where(band[some + by] == band[some], v, FAR)
            known.append(v)
            to.append(length[some])
        best = np.full(len(some), FAR)
        for v, a in zip(known, to):
            np.minimum(best, v + a, out=best)
        for k in range(8):
            j = (k + 1) % 8
            u, v, a, b, e = known[k], known[j], to[k], to[j], self._next[k][some]
            ok = (u < FAR) & (v < FAR) & (a < FAR) & (b < FAR) & (e < FAR)
            if not ok.any():
                continue
            u, v, a, b, e = u[ok], v[ok], a[ok], b[ok], e[ok]
            q = (v - u) / e
            x = (a * a + e * e - b * b) / (2.0 * e)
            y = np.sqrt(np.maximum(a * a - x * x, 0.0))
            slant = np.sqrt(np.maximum(1.0 - q * q, 1e-12))
            at = x - y * q / slant
            fine = (np.abs(q) < 1.0) & (at >= 0) & (at <= e)
            best[ok] = np.minimum(best[ok], np.where(fine, u + q * x + y * slant, FAR))
        return best

    def places(self, k, a, d, level, first):
        """Where the way at `level` crosses the edges k that begin at the nodes a: (places,
        are they on a wall)."""
        out = np.empty((len(a), 3))
        wall = np.zeros(len(a), dtype=bool)
        row, inner, far, place = self.border[k]
        rim = row[a] >= 0
        if rim.any():
            r = row[a[rim]]
            i = inner[r]
            f = np.ones(len(r))
            if not first:
                f = np.clip((d[i] - level) / np.maximum(far[r] * self.dense[i], 1e-12), 0.0, 1.0)
            start = np.column_stack([self.xy[i], self.z[i]])
            out[rim] = start + (place[r] - start) * f[:, None]
        some = np.flatnonzero(~rim)
        i, j = a[some], a[some] + self.steps[k]
        gap = d[j] - d[i]
        f = np.clip((level - d[i]) / np.where(gap == 0, 1.0, gap), 0.0, 1.0)
        t, z = f.copy(), self.z[i] + (self.z[j] - self.z[i]) * f
        if self.walls[k] is not None and len(some):
            rows, ts, zs, fars = self.walls[k]
            on = np.flatnonzero(rows[i] >= 0)
            w = rows[i[on]]
            x = f[on] * fars[w, -1]
            c = np.clip((fars[w] <= x[:, None]).sum(axis=1) - 1, 0, ts.shape[1] - 2)
            g = (x - fars[w, c]) / np.maximum(fars[w, c + 1] - fars[w, c], 1e-12)
            t0, t1, z0, z1 = ts[w, c], ts[w, c + 1], zs[w, c], zs[w, c + 1]
            upright = _upright(ts[w])[np.arange(len(w)), c]
            t[on] = np.where(upright, np.where(z0 < z1, t0, t1), t0 + (t1 - t0) * g)
            z[on] = z0 + (z1 - z0) * g
            wall[some[on]] = upright
        out[some, :2] = self.xy[i] + (self.xy[j] - self.xy[i]) * t[:, None]
        out[some, 2] = z
        return out, wall

    def rounds(self, d, level, first=False):
        """The closed ways at `level` from the border, the inside on their left: [(places,
        on a wall, the numbers of the edges they cross)]."""
        a = self.ok if first else self.ok & (d >= level)
        nx, n = self.nx, len(a)
        c = np.flatnonzero(
            (a[: n - nx - 1] != a[1 : n - nx])
            | (a[: n - nx - 1] != a[nx : n - 1])
            | (a[: n - nx - 1] != a[nx + 1 :])
        )
        if not len(c):
            return []
        # the cell's sides, anticlockwise: below, right, above, left (an edge's number: 2 x the
        # node it begins at, + 1 for one that goes up)
        corner = np.column_stack([a[c], a[c + 1], a[c + nx + 1], a[c + nx]])
        side = np.column_stack([2 * c, 2 * (c + 1) + 1, 2 * (c + nx), 2 * c + 1])
        ahead = np.roll(corner, -1, axis=1)
        out, into = corner & ~ahead, ~corner & ahead
        follow = {}
        for k in range(4):
            open_ = out[:, k].copy()
            for back in (1, 2, 3):
                j = (k - back) % 4
                rows = open_ & into[:, j]
                follow.update(zip(side[rows, k].tolist(), side[rows, j].tolist()))
                open_ &= ~rows
        edges = np.fromiter(follow, dtype=np.int64, count=len(follow))
        found, wall = np.empty((len(edges), 3)), np.zeros(len(edges), dtype=bool)
        for k in (0, 1):
            some = np.flatnonzero(edges % 2 == k)
            found[some], wall[some] = self.places(k, edges[some] // 2, d, level, first)
        index = dict(zip(edges.tolist(), range(len(edges))))
        loops = []
        while follow:
            start, at = follow.popitem()
            loop = [index[start]]
            while at != start:
                loop.append(index[at])
                at = follow.pop(at)
            loops.append((found[loop], wall[loop], edges[loop]))
        return loops


def _upright(ts):
    """Which pieces of the ways found by _wall are the wall itself: the last halves."""
    return np.diff(ts, axis=1) < 1.5 * 0.5**HALVES


def _calmed(grid):
    """Every value the middle of the three round it, each way: what is only here or there goes."""
    for axis in (0, 1):
        a = np.roll(grid, 1, axis=axis)
        b = np.roll(grid, -1, axis=axis)
        grid = np.maximum(np.minimum(a, b), np.minimum(grid, np.maximum(a, b)))
    return grid


def smoothed(points, wall, closed, cell, most):
    """A way found on the net without the net's little steps: every place nearer to the middle
    of its neighbours, by `most` at the most. On a wall and at its rim it stays."""
    if len(points) < 5:
        return points
    drop = np.abs(np.roll(points[:, 2], -1) - points[:, 2]) > 4.0 * cell
    fixed = wall | drop | np.roll(drop, 1)
    fixed |= np.roll(fixed, 1) | np.roll(fixed, -1)
    if not closed:
        fixed[[0, -1]] = True
    p = points.copy()
    for _turn in range(12):
        middle = (np.roll(p, 1, axis=0) + np.roll(p, -1, axis=0)) / 2.0
        by = p + 0.5 * (middle - p) - points
        size = np.sqrt((by * by).sum(axis=1))
        by *= np.minimum(1.0, most / np.maximum(size, 1e-12))[:, None]
        p = np.where(fixed[:, None], points, points + by)
    return p


def _over_rims(ground, p, wall, run, tolerance):
    """The ways with two places more wherever one goes over a wall's rim between two of its
    places: straight from one to the other it would cut the rim off."""
    way = p[1:] - p[:-1]
    flat = np.hypot(way[:, 0], way[:, 1])
    i = np.flatnonzero(
        (run[1:] == run[:-1])
        & ~(wall[1:] | wall[:-1])
        & (flat > tolerance)
        & (np.abs(way[:, 2]) > 2.0 * flat)
    )
    if not len(i):
        return p, wall, run
    a, way = p[i, :2], way[i]
    t0, t1, z0, z1 = np.zeros(len(i)), np.ones(len(i)), p[i, 2].copy(), p[i + 1, 2].copy()
    for _turn in range(12):
        t = (t0 + t1) / 2.0
        z = ground.drop.over(a + way[:, :2] * t[:, None])
        first = np.abs(z - z0) > np.abs(z1 - z)  # (the bigger step is before it)
        t0, z0 = np.where(first, t0, t), np.where(first, z0, z)
        t1, z1 = np.where(first, t, t1), np.where(first, z, z1)
    # at the lower side of the rim: from its height down to the foot
    at = a + way[:, :2] * np.where(z0 > z1, t1, t0)[:, None]
    one, two = np.column_stack([at, z0]), np.column_stack([at, z1])
    order = np.argsort(np.concatenate([np.arange(len(p)), i + 0.3, i + 0.6]), kind="stable")
    more = np.ones(len(i), dtype=bool)
    return (
        np.concatenate([p, one, two])[order],
        np.concatenate([wall, more, more])[order],
        np.concatenate([run, run[i], run[i]])[order],
    )


def laid(ground, runs, walls, cell, tolerance):
    """Ways found on the net, laid on the part for good: every place on its height, and more
    between them where the straight way would cut into the part or pass over a hollow."""
    if not runs:
        return []
    p, wall = np.concatenate(runs), np.concatenate(walls)
    run = np.repeat(np.arange(len(runs)), [len(r) for r in runs])
    z = ground.drop.over(p[~wall, :2])
    p[~wall, 2] = np.where(z > NONE / 2, z, p[~wall, 2])
    p, wall, run = _over_rims(ground, p, wall, run, tolerance)
    open_ = np.ones(len(p), dtype=bool)
    for _turn in range(14):
        i = np.flatnonzero((run[1:] == run[:-1]) & open_[:-1])
        if not len(i):
            break
        q = (p[i] + p[i + 1]) / 2.0
        z, slope, _face = ground.drop.over(q[:, :2], True)
        lean = np.hypot(*slope.T)
        flat = np.hypot(*(p[i + 1, :2] - p[i, :2]).T)
        off = (z - q[:, 2]) / np.sqrt(1.0 + lean * lean)
        # (over a hollow: down into it. Not from a way along a wall down to the wall's foot)
        along = wall[i] | wall[i + 1]
        foot = z > np.minimum(p[i, 2], p[i + 1, 2]) - tolerance
        deep = (off > tolerance) | ((off < -tolerance) & (z > NONE / 2) & (foot | ~along))
        deep &= flat > 0.5 * tolerance
        open_[i[~deep]] = False
        i, q, z, slope, lean, off = (v[deep] for v in (i, q, z, slope, lean, off))
        # (beside a wall: away from it by as little as it takes, at the same height)
        lift = np.ones(len(i), dtype=bool)
        steep = np.flatnonzero((lean > 3.0) & (off > 0.0))
        if len(steep):
            down = -slope[steep] / lean[steep][:, None]
            high = np.full(len(steep), tolerance)
            free = np.zeros(len(steep), dtype=bool)
            for _k in range(8):
                at = ground.drop.over(q[steep, :2] + down * high[:, None])
                free |= at <= q[steep, 2] + 1e-6
                if free.all():
                    break
                high = np.where(free, high, np.minimum(high * 2.0, 0.6 * cell))
            q[steep[free], :2] += (down * high[:, None])[free]
            lift[steep[free]] = False
        q[lift, 2] = z[lift]
        order = np.argsort(np.concatenate([np.arange(len(p)), i + 0.5]), kind="stable")
        p = np.concatenate([p, q])[order]
        run = np.concatenate([run, run[i]])[order]
        wall = np.concatenate([wall, ~lift])[order]
        open_ = np.concatenate([open_, np.ones(len(i), dtype=bool)])[order]
    return [p[some] for some in np.split(np.arange(len(p)), np.flatnonzero(np.diff(run)) + 1)]


def _size(points):
    return float(np.sqrt((np.diff(points, axis=0) ** 2).sum(axis=1)).sum())


def _close(points):
    return np.concatenate([points, points[:1]])


def scallop(ground, spec):
    over = float(spec["stepover"])
    net = _Net(ground, max(min(over / 2.0, ground.drop.radius / 10.0), 0.02))
    if not net.ok.any():
        return []
    net.measure()
    if ground.drop.corner > 1e-6:
        net.hollows(ground.drop.corner)
    net.borders()
    d = net.from_border()
    reached = net.ok & (d < FAR)
    most = float(d[reached].max()) if reached.any() else 0.0
    if most / over * net.nx > MOST:
        raise SurfaceError(MANY)
    band = np.where(reached, np.floor(np.where(reached, d, 0.0) / over), -1)
    # how far it is to the pass inside: where two sides meet there is none, and what lies
    # between them may be nearly two Stepovers wide
    inner = np.full(len(d), FAR)
    for by, length in zip(*net.sides()[:2]):
        i = np.flatnonzero(reached & (length < FAR))
        i = i[reached[i + by] & (band[i + by] > band[i])]
        f = ((band[i] + 1.0) * over - d[i]) / np.maximum(d[i + by] - d[i], 1e-12)
        np.minimum.at(inner, i, length[i] * np.clip(f, 0.0, 1.0))
    inner = np.minimum(net.spread(inner, 2.0 * over, band), 3.0 * over)
    runs, walls, levels, closed = [], [], [], []
    for k in range(int(most / over) + 1):
        for points, wall, _edges in net.rounds(d, k * over, k == 0):
            if k:  # (the border itself stays where it is)
                points = smoothed(points, wall, True, net.cell, SMOOTH * over)
            runs.append(_close(points))
            walls.append(np.append(wall, wall[0]))
            levels.append(float(k))
            closed.append(True)
        for points, wall, edges in net.rounds(d, (k + 0.5) * over):
            a = edges // 2
            b = a + np.where(edges % 2 == 1, net.nx, 1)
            # (between two nodes, one in the strip before or after, perhaps: straight on)
            u, v = (np.where(band[n] == k, inner[n], (k + 1) * over - d[n]) for n in (a, b))
            f = np.clip(((k + 0.5) * over - d[a]) / np.where(d[b] == d[a], 1.0, d[b] - d[a]), 0, 1)
            for some in _stretches(u + (v - u) * f > ALONE * over):
                if _size(points[some]) > 0.5 * over:
                    line = smoothed(points[some], wall[some], False, net.cell, SMOOTH * over)
                    runs.append(line)
                    walls.append(wall[some])
                    levels.append(k + 0.5)
                    closed.append(False)
    # (a pass on either side of an inner corner leaves something in it: one along it too)
    for line in _valleys(net, CORNER):
        if _size(line) > over:
            runs.append(line)
            walls.append(np.zeros(len(line), dtype=bool))
            levels.append(most / over + 1.0)
            closed.append(False)
    out = laid(ground, runs, walls, net.cell, spec["fine"])
    # (climb: what is still to cut lies on the right of the way)
    if (spec["direction"] == "climb") == (spec["order"] != "inside_out"):
        out = [r[::-1] for r in out]
    return _in_order(out, levels, closed, spec["order"] == "inside_out", over)


def _stretches(wanted):
    """The stretches of a closed way that are wanted, as lists of its places."""
    n = len(wanted)
    if wanted.all():
        return [np.append(np.arange(n), 0)]
    if not wanted.any():
        return []
    order = (np.arange(n) + int(np.flatnonzero(~wanted)[0])) % n
    pieces = np.split(order, np.flatnonzero(np.diff(wanted[order].astype(int))) + 1)
    return [some for some in pieces if wanted[some[0]] and len(some) > 1]


def _in_order(runs, levels, closed, outward, over):
    """One pass after the other, from the border inwards (or the other way), each begun where
    the tool is; an area is finished before the tool goes to the next."""
    sign = -1.0 if outward else 1.0
    left = np.array(sorted(range(len(runs)), key=lambda i: sign * levels[i]), dtype=int)
    boxes = np.array([np.concatenate([r.min(axis=0), r.max(axis=0)]) for r in runs])
    out, here = [], None
    while len(left):
        pick, at = int(left[0]), 0
        if here is not None:
            gap = np.maximum(np.maximum(boxes[left, :3] - here, here - boxes[left, 3:]), 0.0)
            gap = np.sqrt((gap * gap).sum(axis=1))
            best = FAR
            for i, least in sorted(zip(left.tolist(), gap.tolist()), key=lambda v: v[1]):
                if least >= best:
                    break
                ends = runs[i] if closed[i] else runs[i][[0, -1]]
                far = np.sqrt(((ends - here) ** 2).sum(axis=1))
                # (of several right beside: the one whose turn it is)
                cost = max(float(far.min()), 2.0 * over) + 1e-3 * sign * levels[i] * over
                if cost < best:
                    best, pick, at = cost, i, int(far.argmin())
        left = left[left != pick]
        run = runs[pick]
        if not closed[pick]:
            run = run[::-1] if at else run
        else:
            run = _close(np.roll(run[:-1], -(at % (len(run) - 1)), axis=0))
        out.append(run)
        here = run[-1]
    return out


def pencil(ground, spec, finder):
    """The ways along the inner corners. finder: the Ground of the tool the corners are looked
    for with (thicker by the Overthickness)."""
    net = _Net(finder, max(min(ground.drop.radius / 10.0, 0.5), 0.02))
    runs = _valleys(net, float(spec["bitangency"]), ground.drop)
    level = [np.zeros(len(r), dtype=bool) for r in runs]
    lines = laid(ground, runs, level, net.cell, spec["fine"])
    lines = [r for r in lines if _size(r) > 3 * net.cell]
    count = int(spec.get("stepovers") or 0)
    beside = _beside(ground, lines, count, spec, net.cell) if lines and count else []
    return beside + _nearest(lines)


def _valleys(net, angle, drop=None):
    """Where the surface the tip moves on has a sharp valley: ways of places. drop: the tool
    that runs there, when the net is a thicker one's."""
    thick = 0.0 if drop is None else net.ground.drop.corner - drop.corner
    least = math.radians(max(1.0, angle))
    n = len(net.ok)
    at = {}
    for k, step in enumerate(net.steps[:2]):
        a = np.flatnonzero(net.ok[: n - step] & net.ok[step:])
        b = a + step
        bend = np.arctan(net.slope[b, k]) - np.arctan(net.slope[a, k])
        some = (bend > 0.5 * least) | (np.abs(net.z[b] - net.z[a]) > 1.5 * net.cell)
        a, b = a[some], b[some]
        if not len(a):
            continue
        way = net.xy[b] - net.xy[a]
        t0, t1 = np.zeros(len(a)), np.ones(len(a))
        z0, z1, s0, s1 = net.z[a], net.z[b], net.slope[a], net.slope[b]
        for _turn in range(12):
            t = (t0 + t1) / 2.0
            z, slope, _face = net.ground.drop.over(net.xy[a] + way * t[:, None], True)
            size = (t1 - t0) * net.cell / 2.0
            u, v, w = s0[:, k], slope[:, k], s1[:, k]
            # (a wall inside one half: it rises far more than at both its ends)
            up = np.abs(np.column_stack([z - z0, z1 - z])) / size[:, None]
            lean = np.abs(np.column_stack([u, v, w]))
            up -= 2.0 * np.maximum(lean[:, :2], lean[:, 1:]) + 1.0
            more = np.arctan(v) - np.arctan(u) > np.arctan(w) - np.arctan(v)
            left = np.where(up.max(axis=1) > 0.0, up[:, 0] > up[:, 1], more)
            t0, t1 = np.where(left, t0, t), np.where(left, t, t1)
            z0, z1 = np.where(left, z0, z), np.where(left, z, z1)
            s0, s1 = np.where(left[:, None], s0, slope), np.where(left[:, None], slope, s1)
        jump = np.abs(z1 - z0) > 20.0 * np.maximum((t1 - t0) * net.cell, 1e-9)
        low = z0 <= z1
        # a wall: between its foot's own lean and upright; else between the two sides
        foot = np.where(low, s0[:, k], -s1[:, k])
        turn = np.arctan(s1[:, k]) - np.arctan(s0[:, k])
        wide = np.where(jump, math.pi / 2.0 - np.arctan(foot), _between(s0, s1) * np.sign(turn))
        good = wide >= least
        t = np.where(jump, np.where(low, t0, t1), (t0 + t1) / 2.0)
        z = np.where(jump, np.minimum(z0, z1), (z0 + z1) / 2.0)
        places = np.column_stack([net.xy[a] + way * t[:, None], z])[good]
        if thick > 1e-6 and len(places):
            places = _into(drop, places, thick, s0[good], s1[good])
        at.update(zip((2 * a[good] + k).tolist(), places.tolist()))
    return _joined(net, at, drop or net.ground.drop)


def _into(drop, places, thick, one, two):
    """Pencil's Overthickness: from where the thicker tool touches two sides (their slopes) to
    the middle of the corner for the tool itself: half its way from the one side to the other."""
    feet, tops = [], []
    for slope in (one, two):
        size = np.sqrt(1.0 + (slope * slope).sum(axis=1))
        feet.append(places[:, :2] + thick * slope / size[:, None])
        tops.append(places[:, 2] + thick * (1.0 - 1.0 / size))
    f = np.linspace(0.0, 1.0, 33)
    xy = feet[0][:, None] + (feet[1] - feet[0])[:, None] * f[None, :, None]
    z = drop.over(xy.reshape(-1, 2)).reshape(len(places), -1)
    # (beside a wall: not up on it, only as high as the tool touches it)
    z[:, 0], z[:, -1] = tops
    top = np.maximum(*tops)
    z = np.minimum(z, top[:, None])
    size = np.sqrt((np.diff(xy, axis=1) ** 2).sum(axis=2) + np.diff(z, axis=1) ** 2)
    far = np.column_stack([np.zeros(len(places)), np.cumsum(size, axis=1)])
    out = np.zeros((len(places), 3))
    for k in range(len(places)):
        at = np.interp(far[k, -1] / 2.0, far[k], f)
        out[k, :2] = feet[0][k] + (feet[1][k] - feet[0][k]) * at
    return np.column_stack([out[:, :2], np.minimum(drop.over(out[:, :2]), top)])


def _between(s, t):
    """The angle between the faces of two slopes."""
    a = np.column_stack([-s, np.ones(len(s))])
    b = np.column_stack([-t, np.ones(len(t))])
    dot = (a * b).sum(axis=1) / np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))
    return np.arccos(np.clip(dot, -1.0, 1.0))


def _joined(net, at, drop):
    """The places on the net's edges as ways: from side to side of each cell."""
    cells, links = {}, {}
    for e in at:
        node = e // 2
        for c in (node, node - 1 if e % 2 else node - net.nx):
            cells.setdefault(c, []).append(e)
    for edges in cells.values():
        pairs = sorted(
            (math.dist(at[p], at[q]), p, q) for i, p in enumerate(edges) for q in edges[i + 1 :]
        )
        # (a valley goes in and out: two places; three or more: valleys meet)
        used = set()
        for far, p, q in pairs:
            if far > 6.0 * net.cell or (p in used and q in used):
                continue
            links.setdefault(p, []).append(q)
            links.setdefault(q, []).append(p)
            used.update((p, q))
    done, out = set(), []

    def walk(start, here):
        way, before = [start], start
        while True:
            way.append(here)
            done.update(((before, here), (here, before)))
            if len(links[here]) != 2 or here == start:
                return _mitred(np.array([at[e] for e in way]), net, drop)
            before, here = here, links[here][links[here][0] == before]

    for loose in (True, False):  # (first the ways with ends, then the closed ones)
        for e in links:
            if (len(links[e]) != 2) != loose:
                continue
            for then in links[e]:
                if (e, then) not in done:
                    out.append(walk(e, then))
    return out


def _mitred(p, net, drop):
    """The corner put back where a way turns sharply inside one cell."""
    out = [p[0]]
    for i in range(1, len(p)):
        if 1 < i < len(p) - 1:
            b, c = p[i - 1], p[i]
            u, v, w = (b - p[i - 2])[:2], (p[i + 1] - c)[:2], (c - b)[:2]
            turn = u[0] * v[1] - u[1] * v[0]
            if abs(turn) > 0.5 * math.hypot(*u) * math.hypot(*v) > 0:
                f = (w[0] * v[1] - w[1] * v[0]) / turn
                q = b[:2] + u * f
                near = max(math.dist(q, b[:2]), math.dist(q, c[:2])) < 1.5 * net.cell
                if f > 0 and near:
                    z = float(drop.over([q])[0])
                    if abs(z - (b[2] + c[2]) / 2.0) < net.cell:
                        out.append(np.array([q[0], q[1], z]))
        out.append(p[i])
    return np.array(out)


def _nearest(runs):
    """The runs one after the other, always the nearest next, from its nearer end."""
    left, out, here = list(runs), [], None
    while left:
        pick, back = 0, False
        if here is not None:
            ends = np.array([[r[0], r[-1]] for r in left])
            far = ((ends - here) ** 2).sum(axis=2)
            pick, back = divmod(int(far.argmin()), 2)
        run = left.pop(pick)
        out.append(run[::-1] if back else run)
        here = out[-1][-1]
    return out


def _beside(ground, lines, count, spec, cell):
    """Pencil's Stepovers: passes on both sides of the corner, the outermost first."""
    over = float(spec["stepover"])
    net = _Net(ground, max(min(over / 2.0, cell), 0.02))
    net.measure()
    net.borders()
    d = np.full(len(net.ok), FAR)
    for line in lines:
        p = _finer(line, net.cell / 2.0)
        ix = np.floor((p[:, 0] - net.x0) / net.cell).astype(int)
        iy = np.floor((p[:, 1] - net.y0) / net.cell).astype(int)
        for by in (0, 1, net.nx, net.nx + 1):
            node = np.clip(iy * net.nx + ix + by, 0, len(d) - 1)
            gap = np.column_stack([net.xy[node], net.z[node]]) - p
            np.minimum.at(d, node, np.sqrt((gap * gap).sum(axis=1)))
    d = net.spread(np.where(net.ok, d, FAR), (count + 1.5) * over)
    d = np.where(net.ok, np.minimum(d, (count + 2) * over), FAR)
    out = []
    for k in range(count, 0, -1):
        runs, walls = [], []
        for points, wall, edges in net.rounds(d, k * over):
            a = edges // 2
            b = a + np.where(edges % 2 == 1, net.nx, 1)
            for some in _stretches(net.ok[a] & net.ok[b]):  # (not along the area's border)
                runs.append(points[some])
                walls.append(wall[some])
        out += _nearest(laid(ground, runs, walls, net.cell, spec["fine"]))
    return out


def _finer(p, step):
    size = np.sqrt((np.diff(p, axis=0) ** 2).sum(axis=1))
    many = np.maximum(1, np.ceil(size / step)).astype(int)
    i = np.repeat(np.arange(len(size)), many)
    f = (np.arange(len(i)) - np.repeat(np.cumsum(many) - many, many)) / many[i]
    return np.concatenate([p[i] + (p[i + 1] - p[i]) * f[:, None], p[-1:]])


# -- the whole path ----------------------------------------------------------------------------


def linked(ground, runs, spec):
    """How the tool gets from each run to the next: None (up, across and down) or the places
    between: over the part's surface when the next one begins near."""
    ways, near = [None] * max(0, len(runs) - 1), []
    for i in range(len(ways)):
        a, b = runs[i][-1], runs[i + 1][0]
        if math.dist(a, b) < 1e-6:
            ways[i] = np.empty((0, 3))
        elif math.dist(a[:2], b[:2]) <= spec["hop"]:
            near.append(i)
    if not near:
        return ways
    a = np.array([runs[i][-1] for i in near])
    b = np.array([runs[i + 1][0] for i in near])
    many = np.ceil(np.hypot(*(b - a)[:, :2].T) / (8.0 * spec["fine"])).astype(int)
    many = np.clip(many, 2, 400) + 1
    first = np.cumsum(many) - many
    which = np.repeat(np.arange(len(near)), many)
    f = (np.arange(len(which)) - first[which]) / (many[which] - 1.0)
    p = a[which] + (b - a)[which] * f[:, None]
    z, ok = ground.at(p[:, :2])
    ends = (f <= 0) | (f >= 1)
    # (between two places as high as the higher one: the straight way never dips under a rim)
    top = np.where((z > NONE / 2) & ~ends, z, -FAR)
    top = np.maximum(top, np.maximum(np.append(top[1:], -FAR), np.append([-FAR], top[:-1])))
    p[:, 2] = np.maximum(p[:, 2], np.where(ends, -FAR, top))
    lost = set(which[~ok & ~ends].tolist())
    for n, i in enumerate(near):
        if n not in lost:
            way = p[first[n] : first[n] + many[n]]
            # (up at its beginning, down at its end, not slanting through a rim)
            rise = np.array([[*way[0][:2], way[1][2]], [*way[-1][:2], way[-2][2]]])
            rise[:, 2] = np.maximum(rise[:, 2], way[[0, -1], 2])
            ways[i] = np.concatenate([way[:1], rise[:1], way[1:-1], rise[1:], way[-1:]])
    return ways


def written(runs, ways, spec):
    """The G-code, in FreeCAD's units (mm/s). spec: "lift", "feed", "plunge"."""
    lift, feed, plunge = float(spec["lift"]), float(spec["feed"]), float(spec["plunge"])
    out = ["G0 Z%.6f" % lift]
    here = None
    for i, run in enumerate(runs):
        points = run
        if i and ways[i - 1] is not None:
            points = np.concatenate([ways[i - 1], run])
        else:
            if here is not None:
                out.append("G0 Z%.6f" % lift)
            here = (run[0][0], run[0][1], lift)
            out.append("G0 X%.6f Y%.6f Z%.6f" % here)
        for x, y, z in points.tolist():
            level = abs(x - here[0]) < 1e-9 and abs(y - here[1]) < 1e-9
            if level and abs(z - here[2]) < 1e-9:
                continue
            f = plunge if level and z < here[2] else feed
            out.append("G1 X%.6f Y%.6f Z%.6f F%.6f" % (x, y, z, f))
            here = (x, y, z)
    out.append("G0 Z%.6f" % lift)
    return "\n".join(out)


NOTHING = {
    "pencil": tr(
        "This tool touches the part on two sides nowhere: there is no inner corner for it. "
        "Try a bigger tool, more Overthickness or a smaller Bitangency Angle (Passes tab)."
    ),
    None: tr(
        "The tool touches nothing of the part there: look at the Machining Boundary (Geometry "
        "tab) and at the Bottom Height (Heights tab)."
    ),
}


def path(points, triangles, spec):
    """The toolpath of spec["kind"] over the part given as triangles, as G-code. spec: {"kind",
    "tool", "tolerance", "loops" (the boundary, or None), "off", "bottom", "top", "radial",
    "axial" (stock to leave), "lift", "feed", "plunge" (mm/s), "left": anticlockwise, and what
    the strategy asks}. Raises SurfaceError with a sentence."""
    if np is None:
        raise SurfaceError(tr("This strategy needs numpy, which this FreeCAD does not have."))
    part = Part(points, triangles)
    d = float(spec["tool"]["diameter"])
    fine = max(0.0005, 0.3 * float(spec["tolerance"]))
    spec = dict(spec, fine=fine, sample=max(d / 16.0, 0.02), hop=d)
    ground, kind = Ground(part, spec), spec["kind"]
    if kind == "pencil":
        finder, thick = ground, float(spec.get("thick") or 0.0)
        if thick > 0:
            finder = Ground(part, spec)
            drop = ground.drop
            finder.drop = Drop(part, drop.flat, drop.corner + thick, drop.lift)
        runs = pencil(ground, spec, finder)
    else:
        runs = {"radial": radial, "spiral": spiral, "scallop": scallop}[kind](ground, spec)
    runs = [r for r in thinned(runs, fine) if len(r) > 1]
    if not runs:
        raise SurfaceError(NOTHING.get(kind, NOTHING[None]))
    ways = linked(ground, runs, spec)
    some = [i for i, w in enumerate(ways) if w is not None and len(w) > 2]
    for i, way in zip(some, thinned([ways[i] for i in some], fine)):
        ways[i] = way
    return written(runs, ways, spec)
