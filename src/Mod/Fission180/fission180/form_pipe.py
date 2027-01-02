# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > Create > Pipe: a tube of four faces round, along the lines of a sketch, joined where they
meet (numpy only).

Lines that meet end to end run on as one tube; where three or more meet (also where one ends in the
middle of another) the tubes end short of the corner and their open ends are joined: in a flat
sketch each corner between two tubes is one point (a T gives two four-cornered faces), else by the
faces of the convex hull of the tubes' ends without the ends themselves, the way published methods
make a base mesh from a skeleton (Ji, Liu and Wang, "B-Mesh", 2010)."""

import math

import numpy as np

from . import form_cage as fc, form_create as create
from .i18n import tr

FormError = fc.FormError
# A square cage whose corners lie at R gives a tube of radius 4/6 R at its corners and, in the middle
# of its sides, (23 cos 45 + cos 135) / 24 R = 0.6482 R: the sides are what is typed (the diameter
# across them), the corners come 2.9 % further out.
WIDER = 1.0 / (22.0 * math.sqrt(0.5) / 24.0)
CORNER = WIDER * 4.0 / 6.0
ENDS = ("open", "square", "spike")
FLAT = math.radians(150)  # two tubes that lie further apart keep their own corners on that side


def pipe(lines, diameter, faces=None, end="open", sections=(), one_by_one=None):
    """lines: Lines (or rows of places). diameter: the smooth tube's. faces: along each tube (None: one
    for each 30 degrees it bends, short ones beside a corner). end: open, square (closed flat, its edge
    creased) or spike (closed with a point). one_by_one: {(x, y, z): end} for single ends. sections:
    [(place on a line, diameter)]: the tube changes evenly from one to the next."""
    lines = [create._line(p) for p in lines]
    if not lines:
        raise FormError(tr("Pick the lines the pipe follows."))
    radius = create._above(tr("Diameter"), diameter) / 2.0
    if end not in ENDS or any(e not in ENDS for e in (one_by_one or {}).values()):
        raise FormError("End Type is Open, Square or Spike.")  # no-tr
    if faces is not None:
        faces = create._count(tr("Segments"), faces, 1)
    size = max(float(np.ptp(np.vstack([p.points for p in lines]), axis=0).max()), radius)
    chains, meets = _chains(_split(lines, 1e-5 * size), 1e-5 * size)
    up = _flat_normal(chains)
    sizes = [(np.asarray(p, dtype=float), create._above(tr("Diameter"), d) / 2.0) for p, d in sections]
    tubes = [_Tube(chain, radius, faces, sizes, up) for chain in chains]
    build = _Build()
    for place, ways in meets:
        _junction(build, place, [(tubes[t], at_end) for t, at_end in ways], up)
    for tube in tubes:
        tube.make(build)
    for tube in tubes:
        for at_end in (0, 1):
            if tube.line.closed or tube.joined[at_end]:
                continue
            place = tube.line.points[-1 if at_end else 0]
            kind = end
            for where, other in (one_by_one or {}).items():
                if np.linalg.norm(np.asarray(where, dtype=float) - place) < 1e-4 * size:
                    kind = other
            _end(build, tube, at_end, kind)
    cage = fc.Cage(np.array(build.points), build.faces, build.creases)
    places, which = cage.points.copy(), sorted(build.targets)
    for i in which:
        places[i] = build.targets[i]
    if which:
        cage = create.through(cage, places, which)
    return create.outward(cage) if cage.is_closed() else cage


class _Build:
    def __init__(self):
        self.points, self.faces, self.creases, self.targets = [], [], [], {}

    def add(self, place, target=None):
        self.points.append(np.asarray(place, dtype=float))
        if target is not None:
            self.targets[len(self.points) - 1] = np.asarray(target, dtype=float)
        return len(self.points) - 1


# -------------------------------------------------------------------- lines -> chains and corners
def _split(lines, near):
    """The lines cut where another one ends in the middle of them."""
    ends = [p for line in lines if not line.closed for p in (line.points[0], line.points[-1])]
    out = []
    for line in lines:
        cuts = []
        for p in ends:
            a, step = line.chain[:-1], np.diff(line.chain, axis=0)
            t = np.clip(
                np.einsum("ij,ij->i", p - a, step) / np.maximum((step**2).sum(axis=1), 1e-300), 0, 1
            )
            far = np.linalg.norm(a + t[:, None] * step - p, axis=1)
            k = int(np.argmin(far))
            s = float(line.along[k] + t[k] * (line.along[k + 1] - line.along[k]))
            if far[k] < near and (line.closed or near < s < line.length - near):
                if all(abs(s - c) > near for c in cuts):
                    cuts.append(s)
        if not cuts:
            out.append(line)
            continue
        cuts.sort()
        if line.closed:
            pieces = list(zip(cuts, cuts[1:] + [cuts[0] + line.length]))
        else:
            pieces = list(zip([0.0] + cuts, cuts + [line.length]))
        for a, b in pieces:
            inner = [(s, i) for i, s in enumerate(line.along[: len(line.points)])]
            inner += [(s + line.length, i) for s, i in inner] if line.closed else []
            inner = [(s, i) for s, i in inner if a + near / 10 < s < b - near / 10]
            points = np.vstack([line.at([a]), line.points[[i for _s, i in inner]].reshape(-1, 3),
                                line.at([b])])  # fmt: skip
            out.append(
                create.Line(points, [k + 1 for k, (_s, i) in enumerate(inner) if i in line.corners])
            )
    return out


def _chains(lines, near):
    """(chains: Lines through every place where only two meet, meets: [(place, [(chain, 0 at its
    start or 1 at its end), ...])] where three or more do)."""
    spots, ends = [], []
    for line in lines:
        pair = []
        for p in () if line.closed else (line.points[0], line.points[-1]):
            for s, q in enumerate(spots):
                if np.linalg.norm(p - q) < near:
                    pair.append(s)
                    break
            else:
                pair.append(len(spots))
                spots.append(p)
        ends.append(pair)
    at = [[] for _ in spots]
    for i, pair in enumerate(ends):
        for k, s in enumerate(pair):
            at[s].append((i, k))
    used, chains, tips = set(), [line for line in lines if line.closed], {}

    def walk(i, k):
        """Lines in a row from end k of line i to the next place where not two meet."""
        points, corners = [], []
        while True:
            used.add(i)
            line = lines[i]
            p = line.points[::-1] if k else line.points
            c = [len(p) - 1 - j for j in line.corners] if k else list(line.corners)
            if points:
                here = len(points) - 1
                before, after = points[-1] - points[-2], p[1] - p[0]
                cos = float(before @ after) / np.linalg.norm(before) / np.linalg.norm(after)
                if cos < math.cos(math.radians(8)):
                    corners.append(here)
                corners += [here + j for j in c]
                points += list(p[1:])
            else:
                points, corners = list(p), c
            s = ends[i][1 - k]
            if len(at[s]) != 2:
                return points, corners, s
            i, k = next(e for e in at[s] if e != (i, 1 - k))
            if i in used:
                return points, corners, None

    for s, here in enumerate(at):
        if len(here) == 2:
            continue
        for i, k in here:
            if i in used:
                continue
            points, corners, last = walk(i, k)
            tips.setdefault(s, []).append((len(chains), 0))
            tips.setdefault(last, []).append((len(chains), 1))
            chains.append(create.Line(points, corners))
    for i in range(len(lines)):
        if i not in used and not lines[i].closed:
            points, corners, _ = walk(i, 0)
            before, after = points[-1] - points[-2], points[1] - points[0]
            cos = float(before @ after) / np.linalg.norm(before) / np.linalg.norm(after)
            if cos < math.cos(math.radians(8)):
                corners.append(0)
            chains.append(create.Line(points, corners, True))
    return chains, [(spots[s], ways) for s, ways in tips.items() if len(ways) > 2]


def _flat_normal(chains):
    """The normal of the plane all chains lie in, or None."""
    points = np.vstack([c.points for c in chains])
    middle = points - points.mean(axis=0)
    _u, s, v = np.linalg.svd(np.vstack([middle, np.zeros((3, 3))]), full_matrices=False)
    if s[2] > 1e-6 * s[0]:
        return None
    if s[1] < 1e-6 * s[0]:  # one straight line: a side of the tube looks up
        way = v[0]
        best = np.eye(3)[2] if abs(way[2]) < 0.9 else np.eye(3)[1]
        return create._unit(best - way * float(best @ way))
    normal = v[2]
    return normal if normal[int(np.argmax(abs(normal)))] > 0 else -normal


# -------------------------------------------------------------------- one tube
class _Tube:
    def __init__(self, line, radius, faces, sizes, up):
        self.line, self.radius, self.up = line, radius, up
        self.joined, self.rings = [False, False], [None, None]
        self.from_, self.to = 0.0, line.length
        self.sizes = []
        for place, r in sizes:
            far = np.linalg.norm(line.chain - place, axis=1)
            k = int(np.argmin(far))
            if far[k] <= 2 * radius + line.length / 50.0:
                self.sizes.append((float(line.along[k]), r))
        self.sizes.sort()
        self.faces = faces

    def width(self, s):
        """The tube's radius at a distance along it."""
        if not self.sizes:
            return self.radius
        at, r = zip(*self.sizes)
        if self.line.closed:
            at = (at[-1] - self.line.length, *at, at[0] + self.line.length)
            r = (r[-1], *r, r[0])
        return float(np.interp(s, at, r))

    def way(self, at_end):
        """The direction in which it leaves its start (or its end)."""
        before, after = self.line.directions([self.line.length if at_end else 0.0])
        return -before[0] if at_end else after[0]

    def frame(self, way):
        """(left, up) across the tube there, for a flat sketch."""
        return np.cross(self.up, way), self.up

    def ring(self, build, place, way, r, left, up, both=None, free=True):
        """Four points round `place` seen along `way`, begun at left + up. both: (direction before,
        after) at a corner of the path: the ring lies in the mitre."""
        out = []
        for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            step = (a * left + b * up) / math.sqrt(2.0)
            if both is not None:
                fold = both[1] - both[0]
                fold = fold / np.linalg.norm(fold)
                step = step + fold * float(step @ fold) * (
                    1.0 / max(float(way @ both[1]), 0.2) - 1.0
                )
            out.append(
                build.add(place + step * r * WIDER, place + step * r * CORNER if free else None)
            )
        return out

    def make(self, build):
        line = self.line
        a, b = self.from_, self.to
        if b - a < 0.2 * self.radius:
            raise FormError(tr("A line of {length} mm is too short for a pipe this wide.", length="%.4g" % line.length))
        marks = [s for i, s in enumerate(line.along[: len(line.points)]) if i in line.corners
                 and (line.closed or a < s < b)]  # fmt: skip
        stops = [a] + marks + [b]
        if line.closed:
            first = marks[0] if marks else 0.0
            stops = (marks or [0.0]) + [first + line.length]
        for s, _r in self.sizes:
            if (
                stops[0] + 1e-6 < s < stops[-1] - 1e-6
                and min(abs(s - q) for q in stops) > self.radius / 4
            ):
                stops.append(s)
        stops.sort()
        if not self.faces:  # (short faces beside a corner: the bend stays near it)
            near = []
            for p, q in zip(stops, stops[1:]):
                by = min(3.0 * self.radius, 0.4 * (q - p))
                near += [p + by] * (p in marks) + [q - by] * (
                    q in marks or q - line.length in marks
                )
            stops = sorted(stops + near)
        spots = []
        turning = np.cumsum(line._turning())
        shares = None
        if self.faces:
            shares = create._shares(np.diff(stops), max(self.faces, len(stops) - 1))
        for i, (p, q) in enumerate(zip(stops, stops[1:])):
            bend = np.interp(q % line.length or line.length, line.along, turning) - np.interp(
                p % line.length, line.along, turning)  # fmt: skip
            n = (
                shares[i]
                if shares
                else max(2 if len(stops) == 2 else 1, math.ceil(abs(bend) / 0.53))
            )
            spots += [p + (q - p) * k / n for k in range(n)]
        if line.closed and len(spots) < 3:
            spots = [stops[0] + line.length * k / 3 for k in range(3)]
        if not line.closed:
            spots.append(b)
        places = line.at(np.array(spots))
        before, after = line.directions(np.array(spots) % line.length if line.closed else spots)
        if not line.closed:
            before[0], after[-1] = after[0], before[-1]
        corner = [any(abs(s - m) < 1e-9 for m in marks) for s in spots]
        if self.up is not None:
            middle = before + after
            size = np.linalg.norm(middle, axis=1)
            if (size < 1e-3).any():
                raise FormError(tr("A line of the pipe turns straight back on itself."))
            middle /= size[:, None]
            left, up = np.cross(self.up, middle), np.repeat(self.up[None], len(spots), axis=0)
        else:
            middle, left, up = create.frames(places, before, after, line.closed)
        rings, last = [], len(spots) - 1
        for i, s in enumerate(spots):
            if i == 0 and self.rings[0]:
                ring = self.rings[0](middle[0], left[0], up[0])
            elif i == last and self.rings[1]:
                ring = self.rings[1](middle[i], left[i], up[i])
            else:
                both = (before[i], after[i]) if corner[i] else None
                ring = self.ring(build, places[i], middle[i], self.width(s), left[i], up[i], both,
                                 not corner[i])  # fmt: skip
            rings.append(ring)
        pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if line.closed else [])
        for one, two in pairs:
            for k in range(4):
                build.faces.append((one[k], one[(k + 1) % 4], two[(k + 1) % 4], two[k]))
        self.ends = (rings[0], rings[-1])
        self.middle = (-middle[0], middle[-1])


def _end(build, tube, at_end, kind):
    if kind == "open":
        return
    ring = tube.ends[at_end]
    ring = ring if at_end else ring[::-1]  # (seen from outside, against the clock)
    # the tube's own faces run against `ring` as made: the lid runs with it
    if kind == "square":
        build.faces.append(tuple(ring))
        build.creases += [fc.edge(a, b) for a, b in zip(ring, ring[1:] + ring[:1])]
        return
    s = tube.line.length if at_end else 0.0
    tip = build.add(
        tube.line.points[-1 if at_end else 0] + tube.middle[at_end] * tube.width(s) * 2.0
    )
    build.faces += [(a, b, tip) for a, b in zip(ring, ring[1:] + ring[:1])]


# -------------------------------------------------------------------- where three or more meet
def _junction(build, place, ways, up):
    outs = [tube.way(at_end) for tube, at_end in ways]
    wide = max(tube.width(tube.line.length if at_end else 0.0) for tube, at_end in ways) * WIDER
    if min(math.acos(max(-1.0, min(1.0, float(a @ b)))) for i, a in enumerate(outs)
           for b in outs[:i]) < math.radians(12):  # fmt: skip
        raise FormError(tr("Two lines of the pipe leave a corner almost the same way."))
    if up is not None:
        _flat_junction(build, place, ways, outs, wide / math.sqrt(2.0), up)
    else:
        _hull_junction(build, place, ways, outs, wide)


def _shorten(tube, at_end, by):
    tube.joined[at_end] = True
    if at_end:
        tube.to = tube.line.length - by
    else:
        tube.from_ = by


def _flat_junction(build, place, ways, outs, half, up):
    x = outs[0]
    y = np.cross(up, x)
    order = sorted(
        range(len(outs)), key=lambda i: math.atan2(outs[i] @ y, outs[i] @ x) % (2 * math.pi)
    )
    n = len(order)
    left_of, right_of, reach = {}, {}, {i: 0.0 for i in order}
    gaps = []
    for k, i in enumerate(order):
        j = order[(k + 1) % n]
        gap = (math.atan2(outs[j] @ y, outs[j] @ x) - math.atan2(outs[i] @ y, outs[i] @ x)) % (
            2 * math.pi
        )
        gaps.append((i, j, gap))
        if gap < FLAT:
            far = half / math.tan(gap / 2.0)
            reach[i], reach[j] = max(reach[i], far), max(reach[j], far)
    top, low = [], []
    for i, j, gap in gaps:
        side_i, side_j = np.cross(up, outs[i]), -np.cross(up, outs[j])
        if gap < FLAT:
            p = place + outs[i] * half / math.tan(gap / 2.0) + side_i * half
            pair = (build.add(p + up * half), build.add(p - up * half))
            left_of[i] = right_of[j] = pair
            top.append(pair[0])
            low.append(pair[1])
            continue
        for who, side, table in ((i, side_i, left_of), (j, side_j, right_of)):
            p = place + outs[who] * max(reach[who], half * 0.5) + side * half
            table[who] = (build.add(p + up * half), build.add(p - up * half))
            top.append(table[who][0])
            low.append(table[who][1])
        a, b = left_of[i], right_of[j]
        build.faces.append((a[1], a[0], b[0], b[1])[::-1])
    build.faces.append(tuple(top))
    build.faces.append(tuple(low[::-1]))
    for i in order:
        tube, at_end = ways[i]
        _shorten(tube, at_end, max(reach[i], half * 0.5))
        # seen along the chain's own way: left + up first (at its end the way is turned round)
        (lt, lb), (rt, rb) = left_of[i], right_of[i]
        ring = [rt, lt, lb, rb] if at_end else [lt, rt, rb, lb]
        tube.rings[at_end] = lambda *_args, ring=ring: ring


def _hull_junction(build, place, ways, outs, wide):
    near = min(math.acos(max(-1.0, min(1.0, float(a @ b)))) for i, a in enumerate(outs)
               for b in outs[:i])  # fmt: skip
    half = min(math.radians(38), near * 0.42)
    by = wide / math.tan(half)
    rings = []
    for (tube, at_end), way in zip(ways, outs):
        _shorten(tube, at_end, by)
        if tube.to - tube.from_ < 0.2 * tube.radius:
            raise FormError(
                tr("A line of {length} mm is too short for a pipe this wide.", length="%.4g" % tube.line.length)
            )
        first = np.eye(3)[int(np.argmin(abs(way)))]
        left = create._unit(np.cross(first, way))
        rings.append(tube.ring(build, place + way * by, way, wide / WIDER, left, np.cross(way, left),
                               free=False))  # fmt: skip
    numbers = [i for ring in rings for i in ring]
    for facet in _hull(np.array([build.points[i] for i in numbers])):
        named = [numbers[k] for k in facet]
        if any(set(named) == set(ring) for ring in rings):
            continue
        build.faces.append(tuple(named))
    for (tube, at_end), ring in zip(ways, rings):
        # the ring as the tube counts it: begun at its corner nearest left + up, turning its way
        def begin(way, left, up, ring=ring):
            want = [left + up, up - left, -left - up, left - up]
            there = [build.points[i] for i in ring]
            middle = np.mean(there, axis=0)
            best = None
            for turned in (ring, ring[::-1]):
                for k in range(4):
                    new = turned[k:] + turned[:k]
                    off = sum(float((build.points[i] - middle) @ w) for i, w in zip(new, want))
                    if best is None or off > best[0]:
                        best = (off, new)
            return best[1]

        tube.rings[at_end] = begin


def _hull(points):
    """The flat sides of the convex hull, each the ring of its points seen from outside (few points:
    every plane through three of them is tried)."""
    n, size = len(points), float(np.ptp(points, axis=0).max())
    middle, out = points.mean(axis=0), {}
    i, j, k = np.array([(a, b, c) for a in range(n) for b in range(a) for c in range(b)]).T
    normals = np.cross(points[j] - points[i], points[k] - points[i])
    sizes = np.linalg.norm(normals, axis=1)
    ok = sizes > 1e-9 * size * size
    normals, i = normals[ok] / sizes[ok, None], i[ok]
    normals *= np.where(np.einsum("ij,ij->i", normals, points[i] - middle) < 0, -1.0, 1.0)[:, None]
    high = normals @ points.T - np.einsum("ij,ij->i", normals, points[i])[:, None]
    near = 1e-7 * size
    for normal, row in zip(normals[(high < near).all(axis=1)], high[(high < near).all(axis=1)]):
        on = np.nonzero(row > -near)[0]
        key = tuple(on.tolist())
        if key in out:
            continue
        centre = points[on].mean(axis=0)
        x = create._unit(points[on[0]] - centre)
        y = np.cross(normal, x)
        turn = np.arctan2((points[on] - centre) @ y, (points[on] - centre) @ x)
        out[key] = on[np.argsort(turn)].tolist()
    return list(out.values())
