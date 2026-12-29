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

import itertools
import math
import weakref

import numpy as np

FINE = 0.025  # mm between a curved face and its triangles
ANGLE = 2.0  # radians from one triangle to the next: FINE alone says how many there are
INNER = 0.15  # mm: how far the skin drawn into a part lies in it (which way is out, and how far)
LEAF = 2  # triangles in one box of the lowest level
FAR = 1e18
TIE = 1e-6  # mm: places as near as the nearest one count too (a block lies on more than one corner)
SPOTS = 4  # ... at most so many for two faces
SHORT = 1e-4  # mm: boxes are kept in short numbers
WIDE = 100000  # pairs of boxes compared at once
CHUNK = 20000  # pairs of triangles measured at once (a few hundredths of a second)
MORE = 0.3  # mm: triangles that much farther apart are kept for the next looks at the same two parts
ROOM = 2.0  # mm: how much room two parts have that do not come near is found out up to here


class Net:
    """One part's triangles, in its own frame."""

    @classmethod
    def read(cls, shape, breathe=None):
        """Of a Part shape. One large part takes seconds: `breathe` is called in between."""
        return run(cls.reading(shape), breathe)

    @classmethod
    def reading(cls, shape):
        """`read`, piece by piece (run). Its faces are meshed one by one: they are of one shape, so they
        have their edges in common all the same."""
        import MeshPart

        shape = shape.copy()
        # (tessellate alone also asks for 10 degrees at most from one triangle to the next, which makes
        # nine times as many of them and takes ten times as long for a coil or a cord)
        corners, faces, flat, straight = [], [], [], []
        for index, face in enumerate(shape.Faces):
            yield
            MeshPart.meshFromShape(
                Shape=face, LinearDeflection=FINE, AngularDeflection=ANGLE, Relative=False
            )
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
        self._inner = None
        self.around = weakref.WeakKeyDictionary()  # {other Net: which of their triangles are near} (_nearby)
        self._plant()

    def __len__(self):
        return len(self.corners)

    @property
    def inner(self):
        """The corners moved INNER into the part, worked out when two parts that cross first ask."""
        if self._inner is None:
            self._inner = self._drawn_in()
        return self._inner

    def _drawn_in(self):
        """`inner`: each corner so that every face there goes in by as much."""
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
        # (x, y and z one after the other: many times faster to go through than a row for each)
        self.middle = np.where(empty, 1e9, 0.5 * (self.low + self.high)).T.astype(np.float32, order="C")
        self.half = np.where(empty, 0.0, 0.5 * (self.high - self.low)).T.astype(np.float32, order="C")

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


def run(steps, breathe=None):
    """What work written as a generator comes to. `breathe` is called at each of its stops (the window's
    events); contact_ahead does it a few stops at a time instead."""
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value
        if breathe is not None:
            breathe()


def spots(asked, near, breathe=None):
    """For each (net 1, net 2, 4 x 4: part 2 seen from part 1) of `asked`: ([Spot of the faces nearer
    than `near`], how far apart (mm, at least) everything else is)."""
    return run(looking(asked, near), breathe)


def looking(asked, near):
    """`spots`, piece by piece (run)."""
    out = yield from _looking(asked, near)
    for n, (found, rest) in enumerate(out):
        if not found:
            out[n] = found, (yield from _room(*asked[n], rest))
    return out


def _looking(asked, near):
    out, rows = [], []
    for n, (a, b, m) in enumerate(asked):
        one, other, gaps, rest = yield from _nearby(a, b, m, near)
        if len(one):
            ways1, ways2 = a.ways[one], b.ways[other] @ m[:3, :3].T
            # (those that look the same way never push each other: an edge's other face does)
            keep = np.einsum("ki,ki->k", ways1, ways2) < 1e-9
            rest = min(rest, float(np.maximum(gaps[~keep], 0.0).min(initial=FAR)))
            if keep.any():
                rows.append((n, one[keep], other[keep], gaps[keep], ways1[keep], ways2[keep]))
        out.append(([], rest))
    if not rows:
        return out
    which = np.concatenate([np.full(len(r[1]), r[0]) for r in rows])
    one, other, gaps, ways1, ways2 = (np.concatenate(x) for x in list(zip(*rows))[1:])

    def corners(some, skin="corners"):
        """The triangles of the rows `some` (which are sorted by pair), all seen from part 1."""
        p, q = [], []
        for n, part in _parts(which[some]):
            a, b, m = asked[n]
            p.append(getattr(a, skin)[one[some][part]])
            q.append(getattr(b, skin)[other[some][part]] @ m[:3, :3].T + m[:3, 3])
        return np.concatenate(p), np.concatenate(q)

    def beside(n, far):
        """Faces that do not push each other, but are that near."""
        out[n] = (out[n][0], min(out[n][1], float(far)))

    # two faces at a time: what is known of them so far tells which triangles need no look
    key = np.stack(
        [
            which,
            np.concatenate([asked[r[0]][0].faces[r[1]] for r in rows]),
            np.concatenate([asked[r[0]][1].faces[r[2]] for r in rows]),
        ]
    )
    order = np.lexsort((other, one, gaps, key[2], key[1], key[0]))
    which, one, other, gaps, key = which[order], one[order], other[order], gaps[order], key[:, order]
    ways1, ways2 = ways1[order], ways2[order]
    first = np.nonzero(np.r_[True, (key[:, 1:] != key[:, :-1]).any(axis=0)])[0]
    group = np.zeros(len(which), dtype=int)
    group[first] = 1
    group = np.cumsum(group) - 1
    whose, i_of, k_of = which[first], key[1, first], key[2, first]
    far, got, p, q, _mine, _theirs = yield from _nearest(corners, gaps, group, len(first))
    crossed = np.unique(whose[far <= 1e-7]).tolist()
    found = {n: [] for n in np.unique(whose).tolist()}
    for g in range(len(first)):
        yield
        n = int(whose[g])
        if n in crossed:
            continue
        if far[g] > near:
            beside(n, far[g])
            continue
        ways = (q[g] - p[g]) / far[g]
        out1, out2 = _dot(ways1[got[g]], ways), _dot(ways2[got[g]], ways)
        push = (out1 > -0.01) & (out2 < 0.01)
        if push.any():
            found[n].append((float(far[g]), p[g][push], q[g][push], ways[push], g))
            continue
        # (the way leads through the parts: two faces that do not look at each other at all, or that went
        # past each other a little, all along)
        beside(n, far[g])
        if far[g] <= INNER and ((out1 < -0.5) & (out2 > 0.5)).any():
            if (yield from _share(*asked[n], 0.5 * (p[g] + q[g]))):
                crossed.append(n)
    if crossed:
        # they touch or cross: with both skins drawn in they stand apart, and the places that are nearest
        # then tell the way out, and how deep they really are in each other along it
        some = np.nonzero(np.isin(which, crossed))[0]
        groups, again = np.unique(group[some], return_inverse=True)
        far, got, p, q, mine, theirs = yield from _nearest(
            lambda c: corners(some[c], "inner"), np.zeros(len(again)), again.reshape(-1), len(groups)
        )
        got = [some[x] for x in got]
        for n in crossed:
            found[n] = []
        for x, g in enumerate(groups):
            yield
            n = int(whose[g])
            if far[x] <= 1e-7:
                found[n].append((-FAR, None, None, None, g, None))
                continue
            ways = (q[x] - p[x]) / far[x]
            looks = ways1[got[x]], ways2[got[x]]
            out1, out2 = _dot(looks[0], ways), _dot(looks[1], ways)
            push = (out1 > -1e-3) & (out2 < 1e-3)
            tri1, tri2 = corners(got[x])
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
            found[n].append((float(rooms[push].min()), a, b, ways[push][least], g, tri1, tri2, *looks, at))
        for n in crossed:
            found[n] = yield from _best_ways(found[n])
    for n, those in found.items():
        for room, ps, qs, ways, g in those:
            yield
            i, k = int(i_of[g]), int(k_of[g])
            if ps is None:
                out[n][0].append(Spot(i, k, room, 0.0, [], True))
                continue
            pick = _spread(ps)
            points = [(tuple(ps[x]), tuple(qs[x]), tuple(ways[x])) for x in pick]
            loose = _loose(*asked[n], i, k, ways[pick[0]])
            out[n][0].append(Spot(i, k, room, loose, points))
    return out


def nearest_faces(one, other):
    """(how far apart two parts are that stand in one frame, the faces of `one`, those of `other` that can hold
    their nearest places), by their triangles: nothing nearer is left out, how far may be 2 * FINE wrong."""
    stand, points = np.eye(4), [net.corners.reshape(-1, 3) for net in (one, other)]
    some = [p[:: len(p) // 1000 + 1] for p in points]
    near = math.sqrt(min(((some[1] - at) ** 2).sum(axis=1).min() for at in some[0]))
    for _again in range(3):  # (a few triangles of those nearer than that bring it down)
        a, b, _gaps, _rest = run(_close(one, other, stand, near, 2000))
        if len(a):
            near = min(near, float(_measure(one.corners[a], other.corners[b])[0].min()))
    more = 8.0 * FINE  # (each of four faces up to FINE off, and as much again to be sure)
    a, b, gaps, _rest = run(_close(one, other, stand, near + more))
    order = np.argsort(gaps, kind="stable")
    a, b, gaps, far = a[order], b[order], gaps[order], np.full(len(a), FAR)
    for start in range(0, len(a), CHUNK):
        if gaps[start] > near + more:
            break
        part = slice(start, start + CHUNK)
        far[part] = _measure(one.corners[a[part]], other.corners[b[part]])[0]
        near = min(near, float(far[part].min()))
    keep = far <= near + more
    return near, np.unique(one.faces[a[keep]]).tolist(), np.unique(other.faces[b[keep]]).tolist()


def _room(one, other, seen, rest):
    """How far apart two parts are at least of which no faces come near each other. `rest`: what the boxes
    say, often hardly more than was asked for: then the two would be looked at again however little they
    go, and most parts of a big design that stand side by side would, at every step (2026-12-29)."""
    if rest >= ROOM:
        return rest

    def measured(a, b):
        return float(_measure(one.corners[a], other.corners[b] @ seen[:3, :3].T + seen[:3, 3])[0].min())

    a, b, _gaps, _rest = yield from _close(one, other, seen, ROOM, 300)  # (a few of them say how near at most)
    near = min(ROOM, measured(a, b)) if len(a) else ROOM
    yield
    a, b, gaps, rest = yield from _close(one, other, seen, near)
    order, far = np.argsort(gaps, kind="stable"), FAR
    for s in range(0, len(order), 1000):
        some = order[s : s + 1000]
        if gaps[some[0]] >= far:
            break
        yield
        far = min(far, measured(a[some], b[some]))
    return min(rest, far)


def _best_ways(found):
    """Where corners or edges of two parts meet, the way between the nearest places is not always the one
    they are the least deep in each other along (two blocks side by side whose edges pass each other
    only touch): one that a face there looks may tell them apart better. `found`: [room, places on 1,
    on 2, ways, group, triangles of 1, of 2, their ways out of 1, of 2] of two parts; the first five."""
    out = []
    mids = [None if x[1] is None else 0.5 * (x[1] + x[2]) for x in found]
    known = [x for x in found if x[1] is not None]
    if known:
        tri1, tri2, look1, look2, places = (np.concatenate([x[k] for x in known]) for k in range(5, 10))
    for n, (room, ps, qs, ways, g, *_rest) in enumerate(found):
        if ps is None or room > -TIE:
            out.append((room, ps, qs, ways, g))
            continue
        yield
        at = np.linalg.norm(places - mids[n][:1], axis=1) < 0.1 * INNER
        tries = np.unique(np.round(np.concatenate([look1[at], -look2[at]]), 9), axis=0)
        rooms = (tri2[at].reshape(-1, 3) @ tries.T).min(axis=0)
        rooms = rooms - (tri1[at].reshape(-1, 3) @ tries.T).max(axis=0)
        best = int(np.argmax(rooms))
        if rooms[best] > room + TIE:
            room, way = float(rooms[best]), tries[best]
            ps, qs = mids[n] - 0.5 * room * way, mids[n] + 0.5 * room * way
            ways = np.tile(way, (len(ps), 1))
        out.append((room, ps, qs, ways, g))
    return out


def drawn(one, other, seen, breathe=None):
    """Whether two parts are surely deep in each other: their skins cross even drawn in. False does not
    say that they are not."""
    return run(crossing(one, other, seen), breathe)


def crossing(one, other, seen):
    """`drawn`, piece by piece (run)."""
    if not len(one) or not len(other):
        return False
    a, b, _gaps, _rest = yield from _close(one, other, seen, 0.0, 3000)
    # (from all over them: where they lie in each other most of it crosses)
    order = np.argsort(np.arange(len(a)) * 0.6180339887498949 % 1.0, kind="stable")
    for start, size in ((0, 500), (500, 5000), (5500, 50000)):
        some = order[start : start + size]
        if not len(some):
            break
        yield
        q = other.inner[b[some]] @ seen[:3, :3].T + seen[:3, 3]
        if (_measure(one.inner[a[some]], q)[0] <= 1e-7).any():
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


def _parts(which):
    """[(value, the slice where it stands)] of a sorted list of numbers."""
    first = np.nonzero(np.r_[True, which[1:] != which[:-1]])[0].tolist() if len(which) else []
    return [(int(which[a]), slice(a, b)) for a, b in zip(first, [*first[1:], len(which)])]


def _loose(one, other, seen, i, k, way):
    """How wrong the room between two faces may be."""
    out = 0.0
    for net, face, along in ((one, i, way), (other, k, seen[:3, :3].T @ way)):
        if net.straight[face]:
            continue
        if net.flat[face]:
            normal = net.ways[int(np.argmax(net.faces == face))]
            if abs(float(normal @ along)) > 0.9999:
                continue  # (it lies on the face itself: only its round edge is not exact)
        out += FINE
    return out


def _share(one, other, seen, points):
    """Whether a place among some (or halfway between two, or in their middle) lies in both parts:
    without one two faces that seem to be past each other only touch at an edge."""
    if len(points) > 40:
        points = points[:: len(points) // 40 + 1]
    tries = [points.mean(axis=0), *points, *(0.5 * (points[1:] + points[:-1]))]
    turn, move = seen[:3, :3], seen[:3, 3]
    for x in tries:
        yield
        if one.holds(x, True) and other.holds((x - move) @ turn, True):
            return True
    return False


def _close(one, other, seen, near, most=None):
    """(triangles of part 1, those of part 2, how far apart each two are at least) of all that may be
    nearer than `near`, and how far apart the others are at least. `most`: only so many at a time, from
    all over the parts."""
    none = np.zeros(0, dtype=int), np.zeros(0, dtype=int), np.zeros(0)
    if not len(one) or not len(other):
        return *none, FAR
    turn, move = seen[:3, :3].astype(np.float32), seen[:3, 3].astype(np.float32)
    size = np.abs(turn)
    rest = FAR
    todo = [(np.zeros(1, dtype=int), np.zeros(1, dtype=int))]  # (nodes of each tree)
    ends = []

    def drop(gap):
        """Which are near, by how far apart they are at least; what is not counts for `rest`."""
        nonlocal rest
        go = np.flatnonzero(gap <= near)
        if len(go) < len(gap):
            rest = min(rest, float(gap.min(where=gap > near, initial=FAR)))
        return go

    while todo:
        yield
        a, b = todo.pop()
        if most is None and len(a) > WIDE:  # (wide faces side by side: a second and more at once)
            todo += [(a[s : s + WIDE], b[s : s + WIDE]) for s in range(0, len(a), WIDE)]
            continue
        half1, half2 = one.half.take(a, axis=1), other.half.take(b, axis=1)
        between = turn @ other.middle.take(b, axis=1)
        between += move[:, None]
        between -= one.middle.take(a, axis=1)
        gap = _most(np.abs(between) - half1 - size @ half2) - SHORT
        go = drop(gap)
        if len(go) < 0.7 * len(gap):  # (most: the rest of the work is for fewer)
            a, b, gap = a[go], b[go], gap[go]
            between, half1, half2 = (x.take(go, axis=1) for x in (between, half1, half2))
        np.maximum(gap, _most(np.abs(turn.T @ between) - half2 - size.T @ half1) - SHORT, out=gap)
        go = drop(gap)
        if most is not None and len(gap) > most:
            go = go[go * 0.6180339887498949 % 1.0 < most / len(gap)]
        a, b = a[go], b[go]
        low1, low2 = a >= one.leaf, b >= other.leaf
        if (low1 & low2).any():
            end = low1 & low2
            ends.append((a[end] - one.leaf, b[end] - other.leaf))
        parts = []
        for some, down1, down2 in (
            (~(low1 | low2), (1, 2), (1, 2)),
            (~low1 & low2, (1, 2), (None,)),
            (low1 & ~low2, (None,), (1, 2)),
        ):
            x, y = a[some], b[some]
            if len(x):
                parts += [
                    (x if i is None else 2 * x + i, y if k is None else 2 * y + k)
                    for i in down1
                    for k in down2
                ]
        if parts:
            todo.append(tuple(np.concatenate(c) for c in zip(*parts)))
    if not ends:
        return *none, rest
    a, b = (np.concatenate(c) for c in zip(*ends))
    i, k = np.divmod(np.arange(LEAF * LEAF), LEAF)
    found, some = [], CHUNK // (LEAF * LEAF)
    for s in range(0, len(a), some):
        yield
        x = (a[s : s + some, None] * LEAF + i).reshape(-1)
        y = (b[s : s + some, None] * LEAF + k).reshape(-1)
        real = (x < len(one)) & (y < len(other))
        if not real.all():
            x, y = x[real], y[real]
        *those, far = _gaps(one, other, seen, near, x, y)
        found.append(those)
        rest = min(rest, far)
    return *(np.concatenate(c) for c in zip(*found)), rest


def _gaps(one, other, seen, near, x, y):
    """Of the triangles `x` of part 1 and `y` of part 2, two and two: those that may be nearer than `near`,
    how far apart they are at least, and how far the others are."""
    turn, move, rest = seen[:3, :3], seen[:3, 3], FAR
    p, there = _rows(one.corners.take(x, axis=0)), _rows(other.corners.take(y, axis=0))
    q = np.empty_like(there)
    for n in range(3):
        q[:, n] = _sum(turn[n], there.transpose(1, 0, 2))
        q[:, n] += move[n]
    (low1, high1), (low2, high2) = _ends(p), _ends(q)
    gap = _most(np.maximum(low1 - high2, low2 - high1))
    # ... and along each triangle's own way out, which tells most of two that lie side by side
    for last in (False, False, True):
        go = np.flatnonzero(gap <= near)
        if len(go) < len(gap):
            rest = min(rest, float(gap.min(where=gap > near, initial=FAR)))
            x, y, gap = x[go], y[go], gap[go]
            if not last:
                p, q = p.take(go, axis=2), q.take(go, axis=2)
        if last:
            return x, y, gap, rest
        if there is not None:
            way, mine, theirs, there = one.ways.take(x, axis=0).T, p, q, None
        else:
            way, mine, theirs = other.ways.take(y, axis=0).T, q, p
            way = [_sum(turn[n], way) for n in range(3)]
        low, high = _ends([_sum([c[n] - mine[0, n] for n in range(3)], way) for c in theirs])
        gap = np.maximum(gap, np.maximum(low, -high))


def _nearby(one, other, seen, near):
    """`_close` for parts that are looked at again and again while they hardly move: what stands near is
    found once, with MORE room round it, and then only that is looked at."""
    if not len(one) or not len(other):
        return (yield from _close(one, other, seen, near))
    kept = one.around.get(other)
    went = FAR if kept is None or kept[1] != near else _went(one, other, seen, kept[0])
    if went > MORE:
        one.around[other] = seen, near, None
        return (yield from _close(one, other, seen, near))
    if kept[2] is None:
        kept = one.around[other] = seen, near, (yield from _close(one, other, seen, near + MORE))
        went = 0.0
    x, y, gaps, rest = kept[2]
    go = np.flatnonzero(gaps <= near + went)
    if len(go) < len(gaps):
        rest = min(rest, float(gaps.min(where=gaps > near + went, initial=FAR)))
    rest, found = rest - went, []
    for s in range(0, len(go), CHUNK):
        yield
        some = go[s : s + CHUNK]
        *those, far = _gaps(one, other, seen, near, x[some], y[some])
        found.append(those)
        rest = min(rest, far)
    if not found:
        return x[:0], y[:0], gaps[:0], rest
    return *(np.concatenate(c) for c in zip(*found)), rest


def _went(one, other, seen, then):
    """How far (mm, at most) any place of two parts went against the other since `then`."""
    out = FAR
    for net, now, was in ((other, seen, then), (one, np.linalg.inv(seen), np.linalg.inv(then))):
        change = now - was
        corners = np.array(list(itertools.product(*zip(net.low[0], net.high[0]))))
        went = corners @ change[:3, :3].T + change[:3, 3]
        out = min(out, float(np.linalg.norm(went, axis=1).max()))
    return out


def _most(v):
    """The greatest of three rows."""
    return np.maximum(np.maximum(v[0], v[1]), v[2])


def _ends(v):
    """The least and the greatest of three rows."""
    low, high = np.minimum(v[0], v[1]), np.maximum(v[0], v[1])
    return np.minimum(low, v[2]), np.maximum(high, v[2])


def _nearest(corners, gaps, group, many):
    """Of each of `many` groups of pairs of triangles (sorted by group, then by `gaps`: how far apart at
    least): how far apart; and for each group which pairs are that near, the places on both, and where
    they are on their triangles (shares of the corners). `corners(rows)`: the triangles of some."""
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
            yield
            c = some[s : s + CHUNK]
            c = c[gaps[c] <= best[group[c]] + TIE]
            if not len(c):
                continue
            far, *said = _measure(*corners(c))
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


# (from here on x, y and z stand one after the other, each a row as long as there are pairs of triangles:
# many times faster to go through than a small matrix for each)
_NEXT = [1, 2, 0]  # the corner at the other end of each edge


def _sum(a, b):
    """The scalar products of vectors given as three rows each."""
    out = a[0] * b[0]
    out += a[1] * b[1]
    out += a[2] * b[2]
    return out


def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _least(rows, same=0.0):
    """(the least of the rows, which it is: the first of those that are no more than `same` apart)."""
    best, which = rows[0].copy(), np.zeros(rows.shape[1], dtype=np.intp)
    for k in range(1, len(rows)):
        less = rows[k] < best - same
        np.copyto(best, rows[k], where=less)
        which[less] = k
    return best, which


def _rows(corners):
    """(n, 3, 3) triangles as [corner][x, y or z] of rows."""
    return np.ascontiguousarray(corners.transpose(1, 2, 0))


def _measure(p, q):
    """How far apart each triangle of `p` (n, 3, 3) is from that of `q` (0: they touch or cross), the
    nearest place on each, and the shares the corners of each have in it."""
    n = len(p)
    rows = np.arange(n)
    p, q = _rows(p), _rows(q)
    share_p, share_q = np.zeros((n, 3)), np.zeros((n, 3))
    # each edge against each edge
    d1, d2 = p[_NEXT] - p, q[_NEXT] - q
    one, other = [d1[:, None, i] for i in range(3)], [d2[None, :, i] for i in range(3)]
    r = [p[:, None, i] - q[None, :, i] for i in range(3)]
    a, e = np.maximum(_sum(one, one), 1e-24), np.maximum(_sum(other, other), 1e-24)
    b, c, f = _sum(one, other), _sum(one, r), _sum(other, r)
    whole = a * e
    down = whole - b * b
    with np.errstate(divide="ignore", invalid="ignore"):
        s = np.where(down > 1e-12 * whole, np.clip((b * f - c * e) / down, 0.0, 1.0), 0.0)
    t = (b * s + f) / e
    before, after = t < 0.0, t > 1.0
    if before.any():
        s = np.where(before, np.clip(-c / a, 0.0, 1.0), s)
    if after.any():
        s = np.where(after, np.clip((b - c) / a, 0.0, 1.0), s)
    np.clip(t, 0.0, 1.0, out=t)
    far = 0.0
    for i in range(3):
        apart = r[i] + s * one[i] - t * other[i]
        far = far + apart * apart
    far, k = _least(far.reshape(9, n), 1e-13)  # (parallel edges are as near at both ends)
    best = np.sqrt(far)
    i, j = np.divmod(k, 3)
    si, tj = s[i, j, rows], t[i, j, rows]
    on_p = p[i, :, rows] + si[:, None] * d1[i, :, rows]
    on_q = q[j, :, rows] + tj[:, None] * d2[j, :, rows]
    share_p[rows, i], share_p[rows, (i + 1) % 3] = 1.0 - si, si
    share_q[rows, j], share_q[rows, (j + 1) % 3] = 1.0 - tj, tj
    # each corner over the inside of the other triangle, and each edge through it
    for tri, others, mine, theirs, ours, its in (
        (q, p, on_q, on_p, share_q, share_p),
        (p, q, on_p, on_q, share_p, share_q),
    ):
        first = tri[0]
        u, v = tri[1] - first, tri[2] - first
        way = _cross(u, v)
        size = np.maximum(_sum(way, way), 1e-30)
        long = np.sqrt(size)
        up = _sum([others[:, i] - first[i] for i in range(3)], way) / long  # (mm above it)
        above = up[_NEXT]
        through = (up > 0.0) != (above > 0.0)
        along_v, along_u = _cross(way, u), _cross(v, way)
        for edges in (False, True):
            if edges:
                if not through.any():
                    continue
                with np.errstate(divide="ignore", invalid="ignore"):
                    part = np.where(through, up / (up - above), 0.0)
                spot = [others[:, i] + part * (others[_NEXT, i] - others[:, i]) for i in range(3)]
            else:
                spot = [others[:, i] - up * (way[i] / long) for i in range(3)]
            x = [spot[i] - first[i] for i in range(3)]
            y, z = _sum(along_v, x) / size, _sum(along_u, x) / size
            inside = (y >= 0.0) & (z >= 0.0) & (y + z <= 1.0)
            if edges:
                inside &= through
            if not inside.any():
                continue
            far, k = _least(np.where(inside, 0.0 if edges else np.abs(up), FAR))
            go = np.nonzero(far < best)[0]
            if not len(go):
                continue
            k = k[go]
            best[go] = far[go]
            here = np.stack([x[k, go] for x in spot], axis=1)
            y, z = y[k, go], z[k, go]
            mine[go], ours[go] = here, np.stack([1.0 - y - z, z, y], axis=1)
            theirs[go] = here if edges else others[k, :, go]
            at, along = np.zeros((len(go), 3)), part[k, go] if edges else 0.0
            at[np.arange(len(go)), k] = 1.0 - along
            at[np.arange(len(go)), (k + 1) % 3] = along
            its[go] = at
    return best, on_p, on_q, share_p, share_q
