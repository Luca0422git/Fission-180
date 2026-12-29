# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where parts of a big design come near each other, by their triangles (contact.py).

The kernel takes 5 to 100 ms for two sculpted faces and nobody can say beforehand how long; a design of
many such parts has thousands of pairs of them. So in a big design (contact.Watcher.later) every part
is read once as triangles (a Net), and all pairs are asked about together: a tree of boxes over each
part's triangles says which are near each other, and those are measured, triangle against triangle.

How right that is: a flat face is its triangles. The triangles of a curved face are at most FINE mm from
it, so two curved faces stop within 2 * FINE = 0.05 mm of where they touch. What is said follows from
the shapes and where they stand alone, never from a clock.

Only numpy: no FreeCAD in here but in Net.read."""

import numpy as np

FINE = 0.025  # mm between a curved face and its triangles
ANGLE = 2.0  # radians from one triangle to the next: FINE alone says how many there are
INNER = 0.15  # mm: how far the skin drawn into a part lies in it (which way is out, and how far)
LEAF = 4  # triangles in one box of the lowest level
FAR = 1e18
TIE = 1e-6  # mm: places as near as the nearest one count too (a block lies on more than one corner)
SPOTS = 4  # ... at most so many for two faces
CHUNK = 200000  # pairs of triangles measured at once


class Net:
    """One part's triangles, in its own frame."""

    @classmethod
    def read(cls, shape):
        """Of a Part shape. Its faces are meshed together, so that they have their edges in common."""
        import MeshPart

        shape = shape.copy()
        # (tessellate alone also asks for 10 degrees at most from one triangle to the next, which makes
        # nine times as many of them and takes ten times as long for a coil or a cord)
        MeshPart.meshFromShape(
            Shape=shape, LinearDeflection=FINE, AngularDeflection=ANGLE, Relative=False
        )
        corners, faces, flat, straight = [], [], [], []
        for index, face in enumerate(shape.Faces):
            points, triangles = face.tessellate(FINE)  # (what is there already)
            flat.append(face.Surface.TypeId == "Part::GeomPlane")
            straight.append(
                flat[-1] and all(e.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment")
                                 for e in face.Edges if not e.Degenerated)
            )  # fmt: skip
            if triangles:
                points = np.array([(p.x, p.y, p.z) for p in points])
                corners.append(points[np.array(triangles, dtype=int)])
                faces.append(np.full(len(triangles), index))
        if not corners:
            return cls(np.zeros((0, 3, 3)), np.zeros(0, dtype=int), flat, straight)
        return cls(np.concatenate(corners), np.concatenate(faces), flat, straight)

    def __init__(self, corners, faces, flat, straight):
        """`corners` (n, 3, 3) of the triangles, counter-clockwise from outside; `faces` (n): the face
        each is of; `flat`, `straight`: of each face, whether it is flat, and its edges too."""
        self.flat = np.array(flat, dtype=bool)
        self.straight = np.array(straight, dtype=bool)
        across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        size = np.linalg.norm(across, axis=1)
        real = size > 1e-12
        corners, faces, across = corners[real], np.asarray(faces)[real], across[real]
        ways = across / size[real][:, None]
        if len(corners) and float(np.einsum("ki,ki->", corners[:, 0], across)) < 0.0:
            corners, ways = corners[:, ::-1], -ways  # (it was inside out)
        order = _along_a_curve(corners.mean(axis=1)) if len(corners) else np.zeros(0, dtype=int)
        self.corners, self.faces, self.ways = corners[order], faces[order], ways[order]
        self.inner = self._drawn_in()
        self._plant()

    def __len__(self):
        return len(self.corners)

    def _drawn_in(self):
        """The corners moved INNER into the part: each so that every face there goes in by as much."""
        n = len(self.corners)
        if not n:
            return self.corners
        points = self.corners.reshape(-1, 3)
        _some, which = np.unique(np.round(points, 4), axis=0, return_inverse=True)
        which = which.reshape(-1)
        ways = np.repeat(self.ways, 3, axis=0)
        many = int(which.max()) + 1
        a, b = np.zeros((many, 3, 3)), np.zeros((many, 3))
        for i in range(3):
            b[:, i] = np.bincount(which, ways[:, i], many)
            for k in range(3):
                a[:, i, k] = np.bincount(which, ways[:, i] * ways[:, k], many)
        # (small ones are left out: round an edge that is nearly smooth nothing says how far along)
        go = -INNER * np.einsum("kij,kj->ki", np.linalg.pinv(a, rcond=0.03, hermitian=True), b)
        far = np.linalg.norm(go, axis=1)
        go *= np.minimum(1.0, 3.0 * INNER / np.maximum(far, 1e-12))[:, None]
        return (points + go[which]).reshape(-1, 3, 3)

    def _plant(self):
        """The tree: node 0 holds all, 2 i + 1 and 2 i + 2 the halves of i; `leaf`: the first of the
        lowest level, each LEAF triangles."""
        n = len(self.corners)
        leaves = 1
        while leaves * LEAF < n:
            leaves *= 2
        low, high = np.full((leaves * LEAF, 3), FAR), np.full((leaves * LEAF, 3), -FAR)
        low[:n], high[:n] = self.corners.min(axis=1), self.corners.max(axis=1)
        low = low.reshape(leaves, LEAF, 3).min(axis=1)
        high = high.reshape(leaves, LEAF, 3).max(axis=1)
        levels = [(low, high)]
        while len(low) > 1:
            low, high = np.minimum(low[::2], low[1::2]), np.maximum(high[::2], high[1::2])
            levels.append((low, high))
        self.low = np.concatenate([level[0] for level in reversed(levels)])
        self.high = np.concatenate([level[1] for level in reversed(levels)])
        self.leaf = leaves - 1

    def holds(self, point, sure=False):
        """Whether a place is inside (how much of the sky round it the triangles fill); `sure`: not when
        it is on the skin."""
        if not len(self) or (point < self.low[0]).any() or (point > self.high[0]).any():
            return False
        a, b, c = (self.corners[:, i] - point for i in range(3))
        la, lb, lc = (np.linalg.norm(x, axis=1) for x in (a, b, c))
        up = np.einsum("ki,ki->k", a, np.cross(b, c))
        down = (
            la * lb * lc
            + np.einsum("ki,ki->k", a, b) * lc
            + np.einsum("ki,ki->k", b, c) * la
            + np.einsum("ki,ki->k", c, a) * lb
        )
        size = 1e-9 * la * lb * lc
        if ((np.abs(up) <= size) & (down <= size)).any():
            return not sure  # (it lies on a triangle)
        return abs(float(np.arctan2(up, down).sum())) > np.pi  # (2 pi inside, 0 outside)


def _along_a_curve(points):
    """The order of places along a curve that fills space: neighbours stay together."""
    low, high = points.min(axis=0), points.max(axis=0)
    cell = ((points - low) / max(float((high - low).max()), 1e-9) * 1023.0).astype(np.int64)
    key = np.zeros(len(points), dtype=np.int64)
    for bit in range(10):
        for axis in range(3):
            key |= ((cell[:, axis] >> bit) & 1) << (3 * bit + axis)
    return np.argsort(key, kind="stable")


class Spot:
    """Where two faces come nearest: `i`, `k` the faces, `room` (mm; below 0: that deep in each other),
    `loose`: how wrong that may be, `points` [(on part 1, on part 2, the way from 1 to 2)], in part
    1's frame. `lost`: they cross and nothing says which way is out."""

    __slots__ = ("i", "k", "room", "loose", "points", "lost")

    def __init__(self, i, k, room, loose, points, lost=False):
        self.i, self.k, self.room, self.loose = i, k, room, loose
        self.points, self.lost = points, lost


def spots(asked, near):
    """For each (net 1, net 2, 4 x 4: part 2 seen from part 1) of `asked`: ([Spot of the faces nearer
    than `near`], how far apart (mm, at least) everything else is)."""
    out = [([], FAR) for _ in asked]
    asked = [(n, *a) for n, a in enumerate(asked) if len(a[0]) and len(a[1])]
    if not asked:
        return out
    forest = _Forest(asked)
    which, one, other, gaps, rest = forest.close(near)
    for n, far in zip(forest.number, rest):
        out[n] = ([], float(far))
    if not len(which):
        return out
    same = np.einsum("ki,ki->k", forest.ways[one], forest.turned(which, forest.ways[other], way=True))
    keep = same < 1e-9  # (those that look the same way never push each other: an edge's other face does)
    which, one, other, gaps = which[keep], one[keep], other[keep], gaps[keep]
    if not len(which):
        return out
    # two faces at a time: what is known of them so far tells which triangles need no look
    key = np.stack([which, forest.faces[one], forest.faces[other]])
    order = np.lexsort((gaps, key[2], key[1], key[0]))
    which, one, other, gaps, key = which[order], one[order], other[order], gaps[order], key[:, order]
    first = np.nonzero(np.r_[True, (key[:, 1:] != key[:, :-1]).any(axis=0)])[0]
    group = np.zeros(len(which), dtype=int)
    group[first] = 1
    group = np.cumsum(group) - 1
    found = _nearest(forest, which, one, other, gaps, group, len(first), forest.corners, near)
    far, spot, p, q, crossed = found
    across = np.nonzero(crossed)[0]
    lost = np.zeros(len(first), dtype=bool)
    deep = None
    if len(across):
        # they touch or cross: the second one drawn into its part tells the way out and how far
        some = np.isin(group, across)
        again = np.cumsum(crossed)[group[some]] - 1
        deep = _nearest(
            forest, which[some], one[some], other[some], np.zeros(int(some.sum())), again, len(across),
            forest.inner, FAR, real=forest.corners,
        )  # fmt: skip
        lost[across] = deep[4]
    number = np.cumsum(crossed) - 1
    for g in range(len(first)):
        a = first[g]
        n, i, k = int(which[a]), int(key[1, a]), int(key[2, a])
        if crossed[g]:
            if lost[g]:
                out[forest.number[n]][0].append(Spot(i, k, -FAR, 0.0, [], True))
                continue
            d = number[g]
            got = deep[1][d]
            ps, qs, reals = deep[2][d], deep[3][d], deep[5][d]
            ways = (qs - ps) / np.maximum(np.linalg.norm(qs - ps, axis=1), 1e-12)[:, None]
            out1 = forest.ways[one[some][got]]
            out2 = forest.turned(which[some][got], forest.ways[other[some][got]], way=True)
            push = (np.einsum("ki,ki->k", out1, ways) > 1e-3) & (
                np.einsum("ki,ki->k", out2, ways) < -1e-3
            )
            if not push.any():
                continue
            ps, qs, ways = ps[push], reals[push], ways[push]
            rooms = np.einsum("ki,ki->k", qs - ps, ways)
            into = (deep[3][d][push] - qs) * (0.3 / INNER) * np.abs(rooms)[:, None]
            ps = qs - ways * rooms[:, None]  # (over the place itself: beside it, it would have a lever)
            room = float(rooms.min())
            if room < -TIE and not forest.share(n, qs + into):
                continue  # (they pass each other at an edge: other faces there say how they stand)
        else:
            if far[g] > near:
                n = forest.number[n]
                out[n] = (out[n][0], min(out[n][1], float(far[g])))
                continue
            ps, qs, room = p[g], q[g], float(far[g])
            ways = (qs - ps) / room
            got = spot[g]
            out1 = np.einsum("ki,ki->k", forest.ways[one[got]], ways)
            out2 = np.einsum("ki,ki->k", forest.turned(which[got], forest.ways[other[got]], way=True), ways)
            push = (out1 > -0.01) & (out2 < 0.01)
            if not push.any():
                # (the way leads through the parts: two faces that went past each other a little, side by
                # side, or two that do not look at each other at all)
                push = (out1 < -0.5) & (out2 > 0.5)
                if room > INNER or not push.any() or not forest.share(n, 0.5 * (ps + qs)):
                    continue
                room, ways = -room, -ways
            ps, qs, ways = ps[push], qs[push], ways[push]
        pick = _spread(ps)
        ps, qs, ways = ps[pick], qs[pick], ways[pick]
        loose = forest.loose(n, i, k, ways[0])
        out[forest.number[n]][0].append(
            Spot(i, k, room, loose, [(tuple(a), tuple(b), tuple(w)) for a, b, w in zip(ps, qs, ways)])
        )
    return out


def _spread(points):
    """Which (at most SPOTS) of the places to keep: far from each other."""
    if len(points) == 1:
        return [0]
    pick = [0]
    far = np.linalg.norm(points - points[0], axis=1)
    while len(pick) < SPOTS:
        k = int(np.argmax(far))
        if far[k] <= 1e-3:
            break
        pick.append(k)
        far = np.minimum(far, np.linalg.norm(points - points[k], axis=1))
    return pick


class _Forest:
    """The nets of some pairs of parts, all in one."""

    def __init__(self, asked):
        nets = {}
        for _n, a, b, _m in asked:
            for net in (a, b):
                nets.setdefault(id(net), (len(nets), net))
        nets = [net for _k, net in nets.values()]
        place = {id(net): k for k, net in enumerate(nets)}
        self.nets = nets
        self.number = [a[0] for a in asked]
        self.pair = np.array([(place[id(a)], place[id(b)]) for _n, a, b, _m in asked])
        self.seen = np.array([m for _n, _a, _b, m in asked], dtype=float).reshape(-1, 4, 4)
        self.corners = np.concatenate([n.corners for n in nets])
        self.inner = np.concatenate([n.inner for n in nets])
        self.ways = np.concatenate([n.ways for n in nets])
        self.faces = np.concatenate([n.faces for n in nets])
        low, high = np.concatenate([n.low for n in nets]), np.concatenate([n.high for n in nets])
        self.empty = low[:, 0] > high[:, 0]
        self.middle = np.where(self.empty[:, None], 0.0, 0.5 * (low + high))
        self.half = np.where(self.empty[:, None], 0.0, 0.5 * (high - low))
        self.nodes = np.cumsum([0] + [len(n.low) for n in nets])[:-1]
        self.start = np.cumsum([0] + [len(n) for n in nets])[:-1]
        self.many = np.array([len(n) for n in nets])
        self.leaf = np.array([n.leaf for n in nets])

    def turned(self, which, points, way=False):
        """Places (or ways) of part 2 of the pairs `which`, seen from part 1."""
        m = self.seen[which]
        if points.ndim == 3:
            return np.einsum("kij,klj->kli", m[:, :3, :3], points) + m[:, None, :3, 3]
        out = np.einsum("kij,kj->ki", m[:, :3, :3], points)
        return out if way else out + m[:, :3, 3]

    def share(self, n, points):
        """Whether a place among some (or halfway between two, or in their middle) lies in both parts:
        without one two faces that seem to be past each other only touch at an edge."""
        a, b = (self.nets[k] for k in self.pair[n])
        turn, move = self.seen[n, :3, :3], self.seen[n, :3, 3]
        points = points[_spread(points)]
        tries = [points.mean(axis=0), *points, *(0.5 * (points[1:] + points[:-1]))]
        return any(a.holds(x, True) and b.holds((x - move) @ turn, True) for x in tries)

    def loose(self, n, i, k, way):
        """How wrong the room between two faces may be."""
        out = 0.0
        for net, face, along in (
            (self.nets[self.pair[n, 0]], i, way),
            (self.nets[self.pair[n, 1]], k, self.seen[n, :3, :3].T @ way),
        ):
            if net.straight[face]:
                continue
            if net.flat[face]:
                normal = net.ways[int(np.argmax(net.faces == face))]
                if abs(float(normal @ along)) > 0.9999:
                    continue  # (it lies on the face itself: only its round edge is not exact)
            out += FINE
        return out

    def _gaps(self, which, a, b):
        """How far apart, at least, the boxes of nodes are."""
        turn, move = self.seen[which, :3, :3], self.seen[which, :3, 3]
        size = np.abs(turn)
        between = np.einsum("kij,kj->ki", turn, self.middle[b]) + move - self.middle[a]
        gap = np.abs(between) - self.half[a] - np.einsum("kij,kj->ki", size, self.half[b])
        back = np.abs(np.einsum("kji,kj->ki", turn, between))
        back -= self.half[b] + np.einsum("kji,kj->ki", size, self.half[a])
        gap = np.maximum(gap.max(axis=1), back.max(axis=1))
        gap[self.empty[a] | self.empty[b]] = FAR
        return gap

    def close(self, near):
        """(pair, triangle of part 1, of part 2, how far apart at least) of all triangles that may be
        nearer than `near`, and of each pair how far apart the others are at least."""
        rest = np.full(len(self.pair), FAR)
        which = np.arange(len(self.pair))
        a, b = np.zeros(len(which), dtype=int), np.zeros(len(which), dtype=int)  # (nodes of each tree)
        ends = []
        while len(which):
            one, other = self.pair[which, 0], self.pair[which, 1]
            gap = self._gaps(which, self.nodes[one] + a, self.nodes[other] + b)
            go = gap <= near
            np.minimum.at(rest, which[~go], gap[~go])
            which, a, b, one, other = which[go], a[go], b[go], one[go], other[go]
            low1, low2 = a >= self.leaf[one], b >= self.leaf[other]
            end = low1 & low2
            if end.any():
                ends.append((which[end], a[end] - self.leaf[one[end]], b[end] - self.leaf[other[end]]))
            parts = []
            for some, down1, down2 in (
                (~low1 & ~low2, (1, 2), (1, 2)),
                (~low1 & low2, (1, 2), (None,)),
                (low1 & ~low2, (None,), (1, 2)),
            ):
                if not some.any():
                    continue
                w, x, y = which[some], a[some], b[some]
                for i in down1:
                    for k in down2:
                        parts.append(
                            (w, x if i is None else 2 * x + i, y if k is None else 2 * y + k)
                        )
            if not parts:
                break
            which, a, b = (np.concatenate(c) for c in zip(*parts))
        if not ends:
            none = np.zeros(0, dtype=int)
            return none, none, none, np.zeros(0), rest
        which, a, b = (np.concatenate(c) for c in zip(*ends))
        i, k = np.divmod(np.arange(LEAF * LEAF), LEAF)
        which = np.repeat(which, LEAF * LEAF)
        a = (a[:, None] * LEAF + i).reshape(-1)
        b = (b[:, None] * LEAF + k).reshape(-1)
        one, other = self.pair[which, 0], self.pair[which, 1]
        real = (a < self.many[one]) & (b < self.many[other])
        which, a, b = which[real], a[real] + self.start[one[real]], b[real] + self.start[other[real]]
        gap = np.zeros(len(which))
        for s in range(0, len(which), CHUNK):
            c = slice(s, s + CHUNK)
            p, q = self.corners[a[c]], self.turned(which[c], self.corners[b[c]])
            gap[c] = np.maximum(p.min(axis=1) - q.max(axis=1), q.min(axis=1) - p.max(axis=1)).max(axis=1)
            # ... and along each triangle's own way out, which tells most of two that lie side by side
            for way, mine, theirs in (
                (self.ways[a[c]], p, q),
                (self.turned(which[c], self.ways[b[c]], way=True), q, p),
            ):
                high = np.einsum("ki,kji->kj", way, theirs - mine[:, :1])
                gap[c] = np.maximum(gap[c], np.maximum(high.min(axis=1), -high.max(axis=1)))
        go = gap <= near
        np.minimum.at(rest, which[~go], gap[~go])
        return which[go], a[go], b[go], gap[go], rest


def _nearest(forest, which, one, other, gaps, group, many, second, near, real=None):
    """Of each of `many` groups of pairs of triangles (sorted by group, then by `gaps`: how far apart at
    least): (how far apart; which pairs are that near; the places on both; whether they touch or
    cross; `real`: the same places on the second ones as they really are)."""
    best = np.full(many, FAR)
    first = np.nonzero(np.r_[True, group[1:] != group[:-1]])[0]
    kept = []
    # (a few of each group first: they tell which of the others need no look)
    rank = np.arange(len(group)) - first[group]
    done = np.zeros(len(group), dtype=bool)
    for upto in (2, 16, 10**9):
        some = np.nonzero(~done & (rank < upto) & (gaps <= best[group] + TIE))[0]
        done |= rank < upto
        for s in range(0, len(some), CHUNK):
            c = some[s : s + CHUNK]
            c = c[gaps[c] <= best[group[c]] + TIE]
            if not len(c):
                continue
            far, p, q, r = _measure(
                forest.corners[one[c]],
                forest.turned(which[c], second[other[c]]),
                None if real is None else forest.turned(which[c], real[other[c]]),
            )
            np.minimum.at(best, group[c], far)
            tie = far <= best[group[c]] + TIE
            kept.append((c[tie], far[tie], p[tie], q[tie], r[tie] if r is not None else q[tie]))
    index, far, p, q, r = (np.concatenate(x) for x in zip(*kept))
    tie = far <= best[group[index]] + TIE
    index, p, q, r = index[tie], p[tie], q[tie], r[tie]
    order = np.argsort(index, kind="stable")
    index, p, q, r = index[order], p[order], q[order], r[order]
    cut = np.searchsorted(group[index], np.arange(1, many))
    crossed = best <= 1e-7
    out = (best, np.split(index, cut), np.split(p, cut), np.split(q, cut), crossed)
    return out if real is None else (*out, np.split(r, cut))


def _dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def _measure(p, q, real=None):
    """How far apart each triangle of `p` (n, 3, 3) is from that of `q`, the nearest place on each, and
    the same place of `q`'s triangle on `real`'s (0 far: they touch or cross)."""
    n = len(p)
    rows = np.arange(n)
    best = np.full(n, FAR)
    on_p, on_q = np.zeros((n, 3)), np.zeros((n, 3))
    share = np.zeros((n, 3))  # (of the corners of q)

    def better(far, a, b, w):
        go = far < best
        best[go], on_p[go], on_q[go], share[go] = far[go], a[go], b[go], w[go]

    # each edge against each edge
    d1, d2 = np.roll(p, -1, axis=1) - p, np.roll(q, -1, axis=1) - q
    aa, ee = _dot(d1, d1), _dot(d2, d2)
    r = p[:, :, None] - q[:, None, :]  # (n, 3, 3, 3)
    c = np.einsum("kai,kabi->kab", d1, r)
    f = np.einsum("kbi,kabi->kab", d2, r)
    b = np.einsum("kai,kbi->kab", d1, d2)
    a, e = np.maximum(aa, 1e-24)[:, :, None], np.maximum(ee, 1e-24)[:, None, :]
    down = a * e - b * b
    with np.errstate(divide="ignore", invalid="ignore"):
        s = np.where(down > 1e-12 * a * e, np.clip((b * f - c * e) / down, 0.0, 1.0), 0.0)
    t = (b * s + f) / e
    s = np.where(t < 0.0, np.clip(-c / a, 0.0, 1.0), np.where(t > 1.0, np.clip((b - c) / a, 0.0, 1.0), s))
    t = np.clip(t, 0.0, 1.0)
    apart = r + s[..., None] * d1[:, :, None] - t[..., None] * d2[:, None, :]
    far = _dot(apart, apart).reshape(n, 9)
    k = far.argmin(axis=1)
    i, j = np.divmod(k, 3)
    si, tj = s[rows, i, j][:, None], t[rows, i, j][:, None]
    w = np.zeros((n, 3))
    w[rows, j] = 1.0 - tj[:, 0]
    w[rows, (j + 1) % 3] = tj[:, 0]
    better(np.sqrt(far[rows, k]), p[rows, i] + si * d1[rows, i], q[rows, j] + tj * d2[rows, j], w)
    # each corner over the inside of the other triangle, and each edge through it
    for flip, (tri, others) in enumerate(((q, p), (p, q))):
        u, v = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        way = np.cross(u, v)
        size = np.maximum(_dot(way, way), 1e-30)
        up = np.einsum("kci,ki->kc", others - tri[:, :1], way) / np.sqrt(size)[:, None]  # (mm above it)
        after = np.roll(others, -1, axis=1)
        above = np.roll(up, -1, axis=1)
        through = (up > 0.0) != (above > 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            part = np.where(through, up / (up - above), 0.0)
        for spot, high, ok in (
            (others - up[..., None] * (way / np.sqrt(size)[:, None])[:, None], np.abs(up), None),
            (others + np.nan_to_num(part)[..., None] * (after - others), np.zeros((n, 3)), through),
        ):
            x = spot - tri[:, :1]
            y = np.einsum("ki,kci->kc", np.cross(way, u), x) / size[:, None]  # ... along v
            z = np.einsum("ki,kci->kc", np.cross(v, way), x) / size[:, None]  # ... along u
            inside = (y >= 0.0) & (z >= 0.0) & (y + z <= 1.0)
            if ok is not None:
                inside &= ok
            far = np.where(inside, high, FAR)
            k = far.argmin(axis=1)
            here, corner = spot[rows, k], (others[rows, k] if ok is None else spot[rows, k])
            if flip:
                w = np.zeros((n, 3))
                if ok is None:
                    w[rows, k] = 1.0
                else:
                    w[rows, k] = 1.0 - np.nan_to_num(part)[rows, k]
                    w[rows, (k + 1) % 3] = np.nan_to_num(part)[rows, k]
                better(far[rows, k], here, corner, w)
            else:
                w = np.stack([1.0 - y[rows, k] - z[rows, k], z[rows, k], y[rows, k]], axis=1)
                better(far[rows, k], corner, here, w)
    return best, on_p, on_q, None if real is None else np.einsum("kc,kci->ki", share, real)
