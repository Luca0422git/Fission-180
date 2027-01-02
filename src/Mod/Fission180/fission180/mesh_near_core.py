# SPDX-License-Identifier: LGPL-2.1-or-later
"""Finding faces of a mesh body without going through all of them (the MESH tools' picking):
the face under a line, the faces within a brush, a box or a lasso, what is in view and what is
joined. The faces are kept in small pieces of neighbours (mesh_fast_core.near_order), each with
the box around it, so a click or a paint move on millions of faces looks at a few thousand.

Numbers in, numbers out (numpy); no FreeCAD, no Qt. Face numbers come back as sorted arrays.
The unit tests ask the same questions face by face in plain Python and compare.
"""

from . import mesh_fast_core as fast

LEAF = 1024  # faces in one piece at most
PAIRS = 1 << 18  # (line of sight, face) pairs looked at in one go (Near.in_view)
SEEN = 1e-5  # the same for the lines of sight, which are asked in single precision
EDGE = 1e-9  # a line through a corner or an edge meets the faces there (none slips between them)


def _np():
    import numpy

    return numpy


def _dots(a, b):
    return _np().einsum("ij,ij->i", a, b)


def _unit(v):
    np = _np()
    v = np.asarray(v, dtype=np.float64)
    return v / (np.sqrt(v @ v) or 1.0)


class Faces:
    """The picked faces of a body: sorted numbers in an array (`array`), read like a list."""

    def __init__(self, numbers=()):
        np = _np()
        if not hasattr(numbers, "dtype"):
            numbers = np.array(sorted(set(numbers)), dtype=np.int64)
        self.array = numbers

    def __len__(self):
        return len(self.array)

    def __iter__(self):
        return iter(self.array.tolist())

    def __getitem__(self, at):
        return self.array.tolist()[at] if isinstance(at, slice) else int(self.array[at])

    def __eq__(self, other):
        try:
            return len(self) == len(other) and list(self) == list(other)
        except TypeError:
            return NotImplemented

    def __repr__(self):
        return "Faces(%s)" % (list(self) if len(self) < 20 else "%d of them" % len(self))  # no-tr

    def joined(self, more, remove=False):
        """These and `more`, or without them; this very object when that changes nothing."""
        np = _np()
        if remove:
            found = np.setdiff1d(self.array, more, assume_unique=True)
        else:
            found = np.union1d(self.array, more)
        return self if len(found) == len(self.array) else Faces(found)


def of_groups(groups, which):
    """Every face of the face groups the faces `which` are in (`groups`: one number a face)."""
    np = _np()
    groups = np.asarray(groups, dtype=np.int64)
    if not len(groups):
        return np.unique(which)
    return np.flatnonzero(np.isin(groups, np.unique(groups[which])))


def edge_pairs(faces, count):
    """(a, b): the places in `faces` of every two faces that share an edge (`count` points; with
    three faces on an edge each and the next)."""
    np = _np()
    f = np.asarray(faces, dtype=np.int64)
    u, v = f.reshape(-1), f[:, (1, 2, 0)].reshape(-1)
    key = np.minimum(u, v) * int(count) + np.maximum(u, v)
    order = fast.order_of(key)
    key = key[order]
    same = np.flatnonzero(key[1:] == key[:-1])
    return order[same] // 3, order[same + 1] // 3


class Near:
    """One mesh: `points` (n, 3), `faces` (m, 3). The arrays are not copied and must not be
    changed afterwards; `order`: near_order's answer when the caller has it (or a function
    that is asked for it when it is needed)."""

    def __init__(self, points, faces, order=None):
        np = _np()
        self.points = np.asarray(points, dtype=np.float64)
        self.faces = np.asarray(faces)
        self._order = order
        self._spans = self._low = self._high = self._joined = None
        self.looked = 0  # faces looked at one by one so far (tests)

    # -- the pieces ---------------------------------------------------------------------------
    def _pieces(self):
        """The order of the faces, where each piece begins, and the pieces' boxes."""
        if self._spans is None:
            np = _np()
            size = len(self.faces)
            if callable(self._order):
                self._order = self._order()
            if self._order is None:
                self._order = fast.near_order(self.points, self.faces)
            leaf = min(LEAF, max(64, size // 500))
            starts = np.arange(0, size, leaf)
            low, high = (np.empty((len(starts), 3)) for _ in range(2))

            def block(first, last):
                a, b = starts[first], min(size, starts[last - 1] + leaf)
                tri = self.points[self.faces[self._order[a:b]]]
                at = starts[first:last] - a
                low[first:last] = np.minimum.reduceat(tri.min(axis=1), at, axis=0)
                high[first:last] = np.maximum.reduceat(tri.max(axis=1), at, axis=0)

            fast._blocks(len(starts), block, step=max(1, fast.BLOCK // leaf))
            self._low, self._high = low, high
            self._spans = np.append(starts, size)
        return self._order, self._spans

    def size(self):
        """The diagonal of the box around the body."""
        np = _np()
        if not len(self.faces):
            return 0.0
        self._pieces()
        return float(np.linalg.norm(self._high.max(axis=0) - self._low.min(axis=0)))

    def _of_pieces(self, which):
        """The numbers of the faces in the pieces `which`."""
        np = _np()
        order, spans = self._pieces()
        found = [order[spans[k] : spans[k + 1]] for k in which]
        found = np.concatenate(found) if found else np.zeros(0, dtype=np.int64)
        self.looked += len(found)
        return found

    def _which(self, which):
        return which.array if isinstance(which, Faces) else _np().asarray(which, dtype="int64")

    def centres(self, which):
        return self.points[self.faces[self._which(which)]].mean(axis=1)

    def corners(self, which):
        """The corners of faces, three to a face."""
        return self.points[self.faces[self._which(which)]].reshape(-1, 3)

    def _out(self, which):
        """The faces' normals, each twice as long as the face is large."""
        np = _np()
        tri = self.points[self.faces[self._which(which)]]
        return np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])

    def mean_normal(self, which):
        """The common normal of faces, each counting by its area (unit), or None."""
        total = self._out(which).sum(axis=0)
        long = float(total @ total) ** 0.5
        return None if long < 1e-12 else tuple((total / long).tolist())

    def centre_of(self, which):
        """The middle of faces, each counting by its area, or None."""
        np = _np()
        areas = np.linalg.norm(self._out(which), axis=1)
        if not areas.sum() > 0.0:
            return None
        return tuple((areas @ self.centres(which) / areas.sum()).tolist())

    # -- the face under a line -----------------------------------------------------------------
    def hit(self, origin, way):
        """(face, how far, where) of the first face the line from `origin` along `way` meets,
        whichever side it shows, or None."""
        np = _np()
        if not len(self.faces):
            return None
        o, d = np.asarray(origin, dtype=np.float64), _unit(way)
        self._pieces()
        slack = 1e-7 * (self.size() or 1.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            one, two = (self._low - slack - o) / d, (self._high + slack - o) / d
            still = d == 0.0
            if still.any():  # the line runs along this side of the boxes: between them or not
                between = (self._low - slack <= o) & (o <= self._high + slack)
                one = np.where(still, np.where(between, -np.inf, np.inf), one)
                two = np.where(still, np.where(between, np.inf, np.inf), two)
        enter, leave = np.minimum(one, two).max(axis=1), np.maximum(one, two).min(axis=1)
        met = np.flatnonzero((enter <= leave) & (leave >= 0.0))
        met = met[np.argsort(enter[met], kind="stable")]
        best = None
        for k in met:
            if best is not None and enter[k] > best[1] + slack:
                break
            which = self._of_pieces((k,))
            a, b, c = (self.points[self.faces[which, i]] for i in range(3))
            e1, e2, back = b - a, c - a, o - a
            p = np.cross(d, e2)
            with np.errstate(divide="ignore", invalid="ignore"):
                flat = 1.0 / _dots(e1, p)
                u = _dots(back, p) * flat
                q = np.cross(back, e1)
                v = (q @ d) * flat
                far = _dots(e2, q) * flat
                good = (u >= -EDGE) & (v >= -EDGE) & (u + v <= 1.0 + EDGE) & (far >= 0.0)
            good &= np.isfinite(far)
            if good.any():
                i = np.flatnonzero(good)
                i = i[np.argmin(far[i])]
                if best is None or far[i] < best[1]:
                    best = (int(which[i]), float(far[i]))
        return None if best is None else (best[0], best[1], tuple((o + d * best[1]).tolist()))

    # -- joined faces --------------------------------------------------------------------------
    def around(self, seed, radius):
        """Fusion's paint brush: the faces joined to `seed` through shared edges whose centres
        lie within `radius` of its centre."""
        np = _np()
        middle = self.centres(np.array([seed]))[0]
        self._pieces()
        off = np.maximum(0.0, np.maximum(self._low - middle, middle - self._high))
        which = self._of_pieces(np.flatnonzero(_dots(off, off) <= radius * radius))
        away = self.centres(which) - middle
        which = np.sort(which[(_dots(away, away) <= radius * radius) | (which == seed)])
        group = fast.labels(len(which), *edge_pairs(self.faces[which], len(self.points)))
        return which[group == group[np.searchsorted(which, seed)]]

    def connected(self, which):
        """Every face joined to the faces `which` through shared edges."""
        np = _np()
        if self._joined is None:  # (the body's parts, worked out once)
            pairs = edge_pairs(self.faces, len(self.points))
            self._joined = fast.labels(len(self.faces), *pairs)
            self.looked += len(self.faces)
        group, which = self._joined, self._which(which)
        wanted = np.zeros(len(self.faces), dtype=bool)
        wanted[group[which]] = True
        return np.flatnonzero(wanted[group])

    def together(self, which):
        """The faces `which` in an order where neighbours lie together."""
        self._pieces()
        return self._order[self.mask(which)[self._order]]

    def mask(self, which):
        found = _np().zeros(len(self.faces), dtype=bool)
        found[self._which(which)] = True
        return found

    def _touching(self, which):
        """A yes or no for each face: whether it shares a corner with the faces `which`."""
        np = _np()
        corner = np.zeros(len(self.points), dtype=bool)
        corner[self.faces[which].reshape(-1)] = True
        return corner[self.faces].any(axis=1)

    def grow(self, which):
        """The faces touching the picked ones (by an edge or a corner) join them."""
        return _np().flatnonzero(self._touching(self._which(which)))

    def others(self, which):
        """The faces that are not among `which`."""
        return _np().flatnonzero(~self.mask(which))

    def shrink(self, which):
        """The picked faces touching a face that is not picked drop out."""
        picked = self.mask(which)
        return _np().flatnonzero(picked & ~self._touching(~picked))

    # -- what is on the screen -----------------------------------------------------------------
    def facing(self, which, look, eye=None):
        """The faces of `which` turned towards the viewer: `look` goes into the screen; `eye`,
        the camera's place in a perspective view (each face is judged from there)."""
        np = _np()
        which = self._which(which)
        good = np.zeros(len(which), dtype=bool)
        away = np.asarray(look if eye is None else eye, dtype=np.float64)

        def block(first, last):
            tri = self.points[self.faces[which[first:last]]]
            one, two = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
            out = np.empty_like(one)
            for k in range(3):
                i, j = (k + 1) % 3, (k + 2) % 3
                out[:, k] = one[:, i] * two[:, j] - one[:, j] * two[:, i]
            to = out @ away if eye is None else _dots(out, tri.mean(axis=1) - away)
            good[first:last] = to < 0.0

        fast._blocks(len(which), block)
        return which[good]

    def in_polygon(self, matrix, width, height, polygon, crossing=False):
        """The faces inside a polygon on the screen (pixels; the camera as
        mesh_fast_core.on_screen takes it): wholly, or `crossing`, with a corner."""
        np = _np()
        if len(polygon) < 3:
            return np.zeros(0, dtype=np.int64)
        screen = fast.on_screen(self.points, matrix, width, height)
        square = np.asarray(polygon, dtype=np.float64)
        near = np.flatnonzero(
            ((screen >= square.min(axis=0)) & (screen <= square.max(axis=0))).all(axis=1)
        )
        inside = np.zeros(len(self.points), dtype=bool)
        inside[near[fast._inside(screen[near], [tuple(p) for p in square.tolist()])]] = True
        corners = inside[self.faces]
        return np.flatnonzero(corners.any(axis=1) if crossing else corners.all(axis=1))

    def in_view(self, which, look, eye=None, tolerance=1e-4, tick=None):
        """The faces of `which` nothing of the body hides: no face lies on the line of sight to
        its centre, in front of it by more than `tolerance` times the body's size.

        All the lines of sight are asked together. The body is laid flat as the viewer sees it;
        every face goes into a cell of a grid as wide as the face itself (faces of all sizes: a
        grid for each doubling), so the faces over a spot are all in the four cells beside it.
        `tick`: told how far it is (0..1), and may stop it by raising."""
        np = _np()
        which = self._which(which)
        if not len(which):
            return which
        look = _unit(look)
        right = np.cross(look, (1.0, 0.0, 0.0) if abs(look[0]) < 0.8 else (0.0, 1.0, 0.0))
        right = _unit(right)
        up = np.cross(look, right)
        slack = tolerance * self.size()

        def flat(p):
            """What is seen of points: across, up and how deep; along a flat face each changes
            evenly (in a perspective view that holds for -1 / depth)."""
            if eye is None:
                return p @ right, p @ up, p @ look
            p = p - np.asarray(eye, dtype=np.float64)
            deep = p @ look
            deep = np.where(deep > 1e-12, deep, np.nan)  # (behind the eye: hides nothing)
            return (p @ right) / deep, (p @ up) / deep, -1.0 / deep

        middle = self.centres(which)
        cx, cy, limit = flat(middle)
        if eye is None:
            limit = limit - slack
        else:
            away = np.linalg.norm(middle - np.asarray(eye, dtype=np.float64), axis=1)
            limit = limit / np.maximum(1.0 - slack / np.maximum(away, 1e-300), 1e-9)
        left, right_, low, high = (np.nanmin(cx), np.nanmax(cx), np.nanmin(cy), np.nanmax(cy))
        depth = np.nanmax(limit)
        # the pieces that can lie over the spots, by the corners of their boxes
        self._pieces()
        ends = (self._low, self._high)
        box = np.stack([
            np.stack([ends[i][:, 0], ends[j][:, 1], ends[k][:, 2]], axis=1)
            for i in (0, 1) for j in (0, 1) for k in (0, 1)
        ])
        bx, by, bd = (v.reshape(8, -1) for v in flat(box.reshape(-1, 3)))
        beside = (bx.max(axis=0) < left) | (bx.min(axis=0) > right_) | (by.max(axis=0) < low)
        beside |= (by.min(axis=0) > high) | (bd.min(axis=0) >= depth)
        over = self._of_pieces(np.flatnonzero(~beside))
        # (from here on in single precision about the middle of the spots)
        aside, above = 0.5 * (left + right_), 0.5 * (low + high)
        deeper = np.nanmin(limit)
        cx, cy, limit = (
            (v - at).astype(np.float32) for v, at in ((cx, aside), (cy, above), (limit, deeper))
        )
        left, right_, low, high = left - aside, right_ - aside, low - above, high - above
        flats = np.empty((3, len(over), 3), dtype=np.float32)

        def laid(first, last):
            seen = flat(self.points[self.faces[over[first:last]]].reshape(-1, 3))
            for k, at in enumerate((aside, above, deeper)):
                flats[k, first:last] = (seen[k] - at).reshape(-1, 3)

        fast._blocks(len(over), laid)
        fx, fy, fd = flats
        x0, x1, y0, y1 = fx.min(axis=1), fx.max(axis=1), fy.min(axis=1), fy.max(axis=1)
        front = fd.min(axis=1)
        over = np.flatnonzero(
            (x1 >= left) & (x0 <= right_) & (y1 >= low) & (y0 <= high) & (front < depth - deeper)
        )
        if not len(over):
            return which
        wide = np.maximum(x1[over] - x0[over], y1[over] - y0[over])
        span = max(right_ - left, high - low)
        cell = max(float(np.median(wide)), span / (2.0 * np.sqrt(len(over)) + 1.0), 1e-300)
        step = np.ceil(np.log2(np.maximum(wide / cell, 1.0))).astype(np.int64)
        hidden = np.zeros(len(which), dtype=bool)
        sizes = np.unique(step).tolist()
        for turn, doubling in enumerate(sizes):
            h = cell * 2.0**doubling
            here = over[step == doubling]
            nx, ny = int((right_ - left) / h) + 3, int((high - low) / h) + 3
            at = (((y0[here] - low) / h).astype(np.int64) + (y0[here] >= low)) * nx
            at += ((x0[here] - left) / h).astype(np.int64) + (x0[here] >= left)
            # (a face deeper than every spot of the four cells it is asked from hides nothing)
            spot = (((cy - low) / h).astype(np.int64) + 1) * nx + ((cx - left) / h).astype(np.int64) + 1
            line = np.argsort(spot, kind="stable")
            cells, first = np.unique(spot[line], return_index=True)
            deepest = np.full((ny + 1) * nx + 1, -np.inf, dtype=np.float32)
            deepest[cells] = np.maximum.reduceat(limit[line], first)
            under = np.maximum(
                np.maximum(deepest[at], deepest[at + 1]),
                np.maximum(deepest[at + nx], deepest[at + nx + 1]),
            )
            counts = front[here] < under
            here, at = here[counts], at[counts]
            order = np.argsort(at, kind="stable")
            here, begin = here[order], np.zeros(nx * ny + 1, dtype=np.int64)
            np.cumsum(np.bincount(at, minlength=nx * ny), out=begin[1:])
            table = [v[here] for v in (front, x0, x1, y0, y1)] + [
                v[here] for v in (fx, fy, fd)
            ]
            for down in (0, 1):
                for side in (0, 1):
                    ask = np.flatnonzero(~hidden)
                    if not len(ask):
                        return which[:0]
                    col = ((cx[ask] - left) / h).astype(np.int64) + 1 - side
                    row = ((cy[ask] - low) / h).astype(np.int64) + 1 - down
                    place = row * nx + col
                    part = turn + 0.25 * (2 * down + side)
                    self._hidden(
                        ask, begin[place], begin[place + 1], table, (cx, cy, limit), hidden,
                        tick and (lambda done, part=part: tick((part + done / 4) / len(sizes))),
                    )
        return which[~hidden]

    def _hidden(self, ask, start, end, table, sight, hidden, tick=None):
        """Marks in `hidden` the lines of sight `ask` that a face between table places `start`
        and `end` crosses before its limit."""
        np = _np()
        front, x0, x1, y0, y1, fx, fy, fd = table
        cx, cy, limit = sight
        count = end - start
        ends = np.cumsum(count)
        self.looked += int(ends[-1]) if len(ends) else 0
        cuts = np.searchsorted(ends, np.arange(PAIRS, (ends[-1] if len(ends) else 0) + PAIRS, PAIRS))
        spans, first = [], 0
        for last in cuts.tolist():
            last = min(len(ask), max(last, first) + 1)
            if last > first:
                spans.append((first, last))
            first = last

        def block(span):
            a, b = span
            n = count[a:b]
            line = np.repeat(np.arange(a, b), n)
            face = np.arange(len(line)) - np.repeat(np.cumsum(n) - n, n) + np.repeat(start[a:b], n)
            asked = ask[line]
            keep = front[face] < limit[asked]
            for side, value in ((x0, cx), (y0, cy)):
                face, asked = face[keep], asked[keep]
                keep = side[face] <= value[asked]
            for side, value in ((x1, cx), (y1, cy)):
                face, asked = face[keep], asked[keep]
                keep = side[face] >= value[asked]
            face, asked = face[keep], asked[keep]
            ax, bx, gx = fx[face].T
            ay, by, gy = fy[face].T
            px, py = cx[asked] - gx, cy[asked] - gy
            with np.errstate(divide="ignore", invalid="ignore"):
                whole = 1.0 / ((by - gy) * (ax - gx) + (gx - bx) * (ay - gy))
                u = ((by - gy) * px + (gx - bx) * py) * whole
                v = ((gy - ay) * px + (ax - gx) * py) * whole
                w = 1.0 - u - v
                da, db, dc = fd[face].T
                there = u * da + v * db + w * dc
                over = (u >= -SEEN) & (v >= -SEEN) & (w >= -SEEN) & (there < limit[asked])
            return asked[over]

        for first in range(0, len(spans), 16):
            for found in fast.on_threads(block, spans[first : first + 16]):
                hidden[found] = True
            if tick is not None:
                tick(min(1.0, (first + 16) / len(spans)))
