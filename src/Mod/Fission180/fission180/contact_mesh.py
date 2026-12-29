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
LEAF = 2  # triangles in one box of the lowest level
FAR = 1e18
TIE = 1e-6  # mm: places as near as the nearest one count too (a block lies on more than one corner)
SPOTS = 4  # ... at most so many for two faces
SHORT = 1e-4  # mm: boxes are kept in short numbers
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
        empty = self.low[:, :1] > self.high[:, :1]
        self.middle = np.where(empty, 1e9, 0.5 * (self.low + self.high))
        self.half = np.where(empty, 0.0, 0.5 * (self.high - self.low))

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
    if not len(which):
        for n, far in zip(forest.number, rest):
            out[n] = ([], float(far))
        return out
    same = np.einsum("ki,ki->k", forest.ways[one], forest.turned(which, forest.ways[other], way=True))
    keep = same < 1e-9  # (those that look the same way never push each other: an edge's other face does)
    np.minimum.at(rest, which[~keep], np.maximum(gaps[~keep], 0.0))
    which, one, other, gaps = which[keep], one[keep], other[keep], gaps[keep]
    for n, far in zip(forest.number, rest):
        out[n] = ([], float(far))
    if not len(which):
        return out

    def beside(n, far):
        """Faces that do not push each other, but are that near."""
        n = forest.number[n]
        out[n] = (out[n][0], min(out[n][1], float(far)))

    # two faces at a time: what is known of them so far tells which triangles need no look
    key = np.stack([which, forest.faces[one], forest.faces[other]])
    order = np.lexsort((gaps, key[2], key[1], key[0]))
    which, one, other, gaps, key = which[order], one[order], other[order], gaps[order], key[:, order]
    first = np.nonzero(np.r_[True, (key[:, 1:] != key[:, :-1]).any(axis=0)])[0]
    group = np.zeros(len(which), dtype=int)
    group[first] = 1
    group = np.cumsum(group) - 1
    whose, i_of, k_of = which[first], key[1, first], key[2, first]
    far, got, p, q, _mine, _theirs = _nearest(forest, which, one, other, gaps, group, len(first))
    crossed = np.unique(whose[far <= 1e-7]).tolist()
    found = {n: [] for n in np.unique(whose).tolist()}
    for g in range(len(first)):
        n = int(whose[g])
        if n in crossed:
            continue
        if far[g] > near:
            beside(n, far[g])
            continue
        ways = (q[g] - p[g]) / far[g]
        out1, out2 = forest.outside(which[got[g]], one[got[g]], other[got[g]], ways)
        push = (out1 > -0.01) & (out2 < 0.01)
        if push.any():
            found[n].append((float(far[g]), p[g][push], q[g][push], ways[push], g))
            continue
        # (the way leads through the parts: two faces that do not look at each other at all, or that went
        # past each other a little, all along)
        beside(n, far[g])
        if far[g] <= INNER and ((out1 < -0.5) & (out2 > 0.5)).any():
            if forest.share(n, 0.5 * (p[g] + q[g])):
                crossed.append(n)
    if crossed:
        # they touch or cross: with both skins drawn in they stand apart, and the places that are nearest
        # then tell the way out, and how deep they really are in each other along it
        some = np.isin(which, crossed)
        groups, again = np.unique(group[some], return_inverse=True)
        far, got, p, q, mine, theirs = _nearest(
            forest, which[some], one[some], other[some], np.zeros(len(again)), again.reshape(-1),
            len(groups), forest.inner,
        )  # fmt: skip
        ones, others, whiches = one[some], other[some], which[some]
        for n in crossed:
            found[n] = []
        for x, g in enumerate(groups):
            n = int(whose[g])
            if far[x] <= 1e-7:
                found[n].append((-FAR, None, None, None, g, None))
                continue
            ways = (q[x] - p[x]) / far[x]
            out1, out2 = forest.outside(whiches[got[x]], ones[got[x]], others[got[x]], ways)
            push = (out1 > -1e-3) & (out2 < 1e-3)
            tri1 = forest.corners[ones[got[x]]]
            tri2 = forest.turned(whiches[got[x]], forest.corners[others[got[x]]])
            a, b = (mine[x][..., None] * tri1).sum(axis=1), (theirs[x][..., None] * tri2).sum(axis=1)
            rooms = np.einsum("ki,ki->k", b - a, ways)
            push &= rooms <= near
            if not push.any():
                beside(n, max(0.0, float(rooms.min())))
                continue
            # (where: the corner of the two, or the edge, not the place of a face over it)
            low1, low2 = (mine[x] < 1e-6).sum(axis=1), (theirs[x] < 1e-6).sum(axis=1)
            at = np.where((low1 > low2)[:, None], a, np.where((low2 > low1)[:, None], b, 0.5 * (a + b)))
            half = 0.5 * ways * rooms[:, None]
            least = rooms[push] <= rooms[push].min() + TIE
            a, b = (at - half)[push][least], (at + half)[push][least]
            looks = forest.ways[ones[got[x]]], forest.turned(whiches[got[x]], forest.ways[others[got[x]]], True)
            found[n].append((float(rooms[push].min()), a, b, ways[push][least], g, tri1, tri2, *looks, at))
        for n in crossed:
            found[n] = _best_ways(found[n])
    for n, spots_ in found.items():
        for room, ps, qs, ways, g in spots_:
            i, k = int(i_of[g]), int(k_of[g])
            if ps is None:
                out[forest.number[n]][0].append(Spot(i, k, room, 0.0, [], True))
                continue
            pick = _spread(ps)
            points = [(tuple(ps[x]), tuple(qs[x]), tuple(ways[x])) for x in pick]
            loose = forest.loose(n, i, k, ways[pick[0]])
            out[forest.number[n]][0].append(Spot(i, k, room, loose, points))
    return out


def _best_ways(found):
    """Where corners or edges of two parts meet, the way between the nearest places is not always the one
    they are the least deep in each other along (two blocks side by side whose edges pass each other
    only touch): one that a face there looks may tell them apart better. `found`: [room, places on 1,
    on 2, ways, group, triangles of 1, of 2, their ways out of 1, of 2] of two parts; the first five."""
    out = []
    mids = [None if x[1] is None else 0.5 * (x[1] + x[2]) for x in found]
    for n, (room, ps, qs, ways, g, *_rest) in enumerate(found):
        if ps is None or room > -TIE:
            out.append((room, ps, qs, ways, g))
            continue
        here = mids[n][:1]
        ones, others, tries = [], [], []
        for x, mid in zip(found, mids):
            if mid is None:
                continue
            at = np.linalg.norm(x[9] - here, axis=1) < 0.1 * INNER
            ones.append(x[5][at].reshape(-1, 3))
            others.append(x[6][at].reshape(-1, 3))
            tries += [x[7][at], -x[8][at]]
        tries = np.unique(np.round(np.concatenate(tries), 9), axis=0)
        rooms = (np.concatenate(others) @ tries.T).min(axis=0) - (np.concatenate(ones) @ tries.T).max(axis=0)
        best = int(np.argmax(rooms))
        if rooms[best] > room + TIE:
            room, way = float(rooms[best]), tries[best]
            ps, qs = mids[n] - 0.5 * room * way, mids[n] + 0.5 * room * way
            ways = np.tile(way, (len(ps), 1))
        out.append((room, ps, qs, ways, g))
    return out


def drawn(one, other, seen):
    """Whether two parts are surely deep in each other: their skins cross even drawn in. False does not
    say that they are not."""
    if not len(one) or not len(other):
        return False
    forest = _Forest([(0, one, other, seen)])
    which, a, b, _gaps, _rest = forest.close(0.0, 3000)
    # (from all over them: where they lie in each other most of it crosses)
    order = np.argsort(np.arange(len(which)) * 0.6180339887498949 % 1.0, kind="stable")
    for start, size in ((0, 500), (500, 5000), (5500, 50000)):
        some = order[start : start + size]
        if not len(some):
            break
        p, q = forest.inner[a[some]], forest.turned(which[some], forest.inner[b[some]])
        if (_measure(p, q)[0] <= 1e-7).any():
            return True
    return False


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
        # the boxes of each pair's trees, middle and half size, each in both parts' frames
        middles, halves = ([], []), ([], [])
        for (one, other), m in zip(self.pair, self.seen):
            turn, move = m[:3, :3], m[:3, 3]
            a, b = nets[one], nets[other]
            middles[0].append(np.hstack([a.middle, (a.middle - move) @ turn]))
            halves[0].append(np.hstack([a.half, a.half @ np.abs(turn)]))
            middles[1].append(np.hstack([b.middle @ turn.T + move, b.middle]))
            halves[1].append(np.hstack([b.half @ np.abs(turn).T, b.half]))
        self.nodes = [np.cumsum([0] + [len(x) for x in side])[:-1] for side in middles]
        self.middle = [np.concatenate(side).astype(np.float32) for side in middles]
        self.half = [np.concatenate(side).astype(np.float32) for side in halves]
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

    def outside(self, which, one, other, ways):
        """How much each way leads out of the triangle of part 1, and out of that of part 2."""
        out = self.turned(which, self.ways[other], way=True)
        return np.einsum("ki,ki->k", self.ways[one], ways), np.einsum("ki,ki->k", out, ways)

    def share(self, n, points):
        """Whether a place among some (or halfway between two, or in their middle) lies in both parts:
        without one two faces that seem to be past each other only touch at an edge."""
        a, b = (self.nets[k] for k in self.pair[n])
        turn, move = self.seen[n, :3, :3], self.seen[n, :3, 3]
        if len(points) > 40:
            points = points[:: len(points) // 40 + 1]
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
        """How far apart, at least, the boxes of nodes of a pair's two trees are."""
        a, b = a + self.nodes[0][which], b + self.nodes[1][which]
        gap = np.abs(self.middle[0].take(a, axis=0) - self.middle[1].take(b, axis=0))
        gap -= self.half[0].take(a, axis=0)
        gap -= self.half[1].take(b, axis=0)
        return gap.max(axis=1) - SHORT

    def close(self, near, most=None):
        """(pair, triangle of part 1, of part 2, how far apart at least) of all triangles that may be
        nearer than `near`, and of each pair how far apart the others are at least. `most`: only so many
        at a time, from all over the parts."""
        rest = np.full(len(self.pair), FAR)
        which = np.arange(len(self.pair))
        a, b = np.zeros(len(which), dtype=int), np.zeros(len(which), dtype=int)  # (nodes of each tree)
        ends = []
        while len(which):
            one, other = self.pair[which, 0], self.pair[which, 1]
            gap = self._gaps(which, a, b)
            go = gap <= near
            if most is not None and len(go) > most:
                go &= np.arange(len(go)) * 0.6180339887498949 % 1.0 < most / len(go)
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


def _nearest(forest, which, one, other, gaps, group, many, skin=None):
    """Of each of `many` groups of pairs of triangles (sorted by group, then by `gaps`: how far apart at
    least): how far apart; and for each group which pairs are that near, the places on both, and where
    they are on their triangles (shares of the corners). `skin`: the drawn in one."""
    skin = forest.corners if skin is None else skin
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
            far, *said = _measure(skin[one[c]], forest.turned(which[c], skin[other[c]]))
            np.minimum.at(best, group[c], far)
            tie = far <= best[group[c]] + TIE
            kept.append((c[tie], far[tie], *(x[tie] for x in said)))
    index, far, *said = (np.concatenate(x) for x in zip(*kept))
    tie = far <= best[group[index]] + TIE
    order = np.argsort(index[tie], kind="stable")
    index, said = index[tie][order], [x[tie][order] for x in said]
    cut = np.searchsorted(group[index], np.arange(1, many))
    return best, np.split(index, cut), *(np.split(x, cut) for x in said)


def _dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def _measure(p, q):
    """How far apart each triangle of `p` (n, 3, 3) is from that of `q` (0: they touch or cross), the
    nearest place on each, and the shares the corners of each have in it."""
    n = len(p)
    rows = np.arange(n)
    best = np.full(n, FAR)
    on_p, on_q = np.zeros((n, 3)), np.zeros((n, 3))
    share_p, share_q = np.zeros((n, 3)), np.zeros((n, 3))

    def better(far, a, b, v, w):
        go = far < best
        best[go], on_p[go], on_q[go] = far[go], a[go], b[go]
        share_p[go], share_q[go] = v[go], w[go]

    def along(k, t):
        """The shares of a place at `t` of the edge from corner k."""
        w = np.zeros((n, 3))
        w[rows, k] = 1.0 - t
        w[rows, (k + 1) % 3] = t
        return w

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
    better(
        np.sqrt(far[rows, k]), p[rows, i] + si * d1[rows, i], q[rows, j] + tj * d2[rows, j],
        along(i, si[:, 0]), along(j, tj[:, 0]),
    )  # fmt: skip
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
            inner = np.stack([1.0 - y[rows, k] - z[rows, k], z[rows, k], y[rows, k]], axis=1)
            edge = along(k, np.zeros(n) if ok is None else np.nan_to_num(part)[rows, k])
            if flip:
                better(far[rows, k], here, corner, inner, edge)
            else:
                better(far[rows, k], corner, here, edge, inner)
    return best, on_p, on_q, share_p, share_q
