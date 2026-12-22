# SPDX-License-Identifier: LGPL-2.1-or-later
"""The outline a body sweeps when it is spun about an axis (sketch_spun.py), worked out from
slices: no FreeCAD here, so the rules are tested with plain numbers.

`slices(z)` gives, for a height z along the axis, the ranges of distance from the axis where the
spinning body has material: [(r0, r1), ...], from the axis outwards. Between the heights where
something begins or ends (`levels`) the ranges change smoothly: each side of each range is followed
and drawn with as few lines and arcs as stay within the tolerance.
"""

import math

STEP = 1.5e-4  # mm: a height is looked at this far above and below it (steps, flat faces);
# FreeCAD's slices come out empty nearer than 1e-4 to a flat face
_S = math.sqrt(2.0)
CARRY = (  # what is seen at 1, 2 and 4 STEPs carried to 0, for r = a + b sqrt(d) + c d: exact
    2 * _S / ((1 - _S) * (1 - 2)),  # for a slope and for a round that begins there
    2 / ((_S - 1) * (_S - 2)),
    _S / (2 - _S),
)
MEET = 1e-5  # mm: two distances closer than this are one
DEPTH = 16  # halvings of a stretch at most


def outline(slices, levels, tolerance=0.01, corners=()):
    """[("line", (r, z), (r, z)) or ("arc", start, middle, end)] around the area. `corners`: (r, z)
    of the body's own corners: an end that comes out next to one is put on it."""
    levels = _once(sorted(levels))
    spans = []
    for a, b in zip(levels, levels[1:]):
        spans += _smooth(slices, a, b, tolerance, corners)
    out = []
    before = []
    at = levels[0] if levels else 0.0
    for a, b, branches in spans:
        now = [(x[0], y[0]) for x, y in branches]
        out += _flats(before, now, a)
        for inner, outer in branches:
            for pieces in (inner[2], outer[2]):
                out += pieces
        before = [(x[1], y[1]) for x, y in branches]
        at = b
    out += _flats(before, [], at)
    return _joined(out)


def _joined(pieces):
    """The pieces with ends that are one point given the very same numbers; a piece with no
    length left goes."""
    known = []

    def one(p):
        for q in known:
            if abs(q[0] - p[0]) <= 2 * MEET and abs(q[1] - p[1]) <= 2 * MEET:
                return q
        known.append(p)
        return p

    out = []
    for piece in pieces:
        a, b = one(piece[1]), one(piece[-1])
        if a != b:
            out.append((piece[0], a) + tuple(piece[2:-1]) + (b,))
    return out


def _once(values, tol=MEET):
    out = []
    for v in values:
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def merged(ranges):
    """Ranges put together where they touch or overlap, those with no width left out."""
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + MEET:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return [(a, b) for a, b in out if b - a > MEET]


def _end(slices, z, up, room, corners, tolerance):
    """The ranges just above (up=1) or below (-1) height z, carried to z itself. `room`: how high
    the stretch is; the number of ranges in its middle is the one it has."""
    count = len(slices(z + up * room / 2))
    step = STEP
    while True:
        seen = [slices(z + up * k * step) for k in (1, 2, 4)]
        if all(len(s) == count for s in seen):
            break
        step *= 2  # (a cut found by halving may lie a hair beside the real change)
        if 4 * step >= room / 2:
            return slices(z + up * room / 2)
    near = sorted({r for r, cz in corners if abs(cz - z) <= MEET})

    def carried(*seen):
        r = sum(k * v for k, v in zip(CARRY, seen))
        close = min(near, key=lambda c: abs(c - r), default=None)
        if close is not None and abs(close - r) <= 2 * tolerance:
            r = close
        return 0.0 if r < MEET else r

    sides = [carried(p[side], q[side], s[side]) for p, q, s in zip(*seen) for side in (0, 1)]
    for k in range(len(sides) - 1):  # (where ranges part, join, begin or end in a point)
        if sides[k + 1] - sides[k] <= tolerance / 5:
            sides[k] = sides[k + 1] = (sides[k] + sides[k + 1]) / 2
    return list(zip(sides[::2], sides[1::2]))


def _smooth(slices, a, b, tolerance, corners):
    """[(z0, z1, [(inner side, outer side)])] of a stretch: cut where a range begins, ends, parts
    or joins on the way. A side: (r at z0, r at z1, [pieces])."""
    cuts = [a]
    _changes(slices, a, b, tolerance, cuts)
    cuts.append(b)
    out = []
    for z0, z1 in zip(cuts, cuts[1:]):
        low = _end(slices, z0, 1, z1 - z0, corners, tolerance)
        high = _end(slices, z1, -1, z1 - z0, corners, tolerance)
        count = len(low)
        samples = {}

        def side(i, k, z):
            if z not in samples:
                samples[z] = slices(z)
            found = samples[z]
            return found[i][k] if len(found) == count else None

        branches = []
        for i in range(count):
            pair = []
            for k in (0, 1):
                start, end = (low[i][k], z0), (high[i][k], z1)
                pair.append(
                    (start[0], end[0], _fit(lambda z, i=i, k=k: side(i, k, z), start, end, tolerance))
                )
            branches.append(tuple(pair))
        out.append((z0, z1, branches))
    return out


def _changes(slices, a, b, tolerance, cuts, parts=8):
    """The heights between a and b where the number of ranges changes, found by halving."""
    inside = (a + STEP, b - STEP)
    if inside[1] <= inside[0]:
        return
    zs = [inside[0] + (inside[1] - inside[0]) * n / parts for n in range(parts + 1)]
    counts = [len(slices(z)) for z in zs]
    for z0, z1, n0, n1 in zip(zs, zs[1:], counts, counts[1:]):
        if n0 == n1:
            continue
        fine = min(tolerance / 50.0, 1e-4)
        while z1 - z0 > fine:
            m = (z0 + z1) / 2
            if len(slices(m)) == n0:
                z0 = m
            else:
                z1 = m
        if (z0 + z1) / 2 - cuts[-1] > fine and b - (z0 + z1) / 2 > fine:
            cuts.append((z0 + z1) / 2)


def _fit(value, start, end, tolerance):
    """Lines and arcs from start to end (r, z) that keep to value(z) within the tolerance."""
    if start[0] <= MEET and end[0] <= MEET and (value((start[1] + end[1]) / 2) or 0.0) <= MEET:
        return [("line", (0.0, start[1]), (0.0, end[1]))]
    pieces = _split(value, start, end, tolerance / 2, 0)
    out = []
    for piece in pieces:  # (halves that one line or arc fits after all)
        while out:
            both = _one(value, out[-1][1], piece[-1], tolerance / 2, 9)
            if both is None:
                break
            out.pop()
            piece = both
        out.append(piece)
    return out


def _split(value, start, end, tol, depth):
    piece = _one(value, start, end, tol, 5)
    if piece is not None:
        return [piece]
    if depth >= DEPTH or end[1] - start[1] < tol / 10:
        return [("line", start, end)]
    z = (start[1] + end[1]) / 2
    r = value(z)
    if r is None:
        return [("line", start, end)]
    middle = (r, z)
    return _split(value, start, middle, tol, depth + 1) + _split(value, middle, end, tol, depth + 1)


def _one(value, start, end, tol, count):
    """One line or arc from start to end within tol of `count` places between, or None."""
    height = end[1] - start[1]
    places = []
    for n in range(1, count + 1):
        # (closer together at the ends: a round that starts square to the axis is steep there)
        z = start[1] + height * (1 - math.cos(math.pi * n / (count + 1))) / 2
        r = value(z)
        if r is not None:
            places.append((r, z))
    if not places:
        return ("line", start, end)
    if all(_off_line(p, start, end) <= tol for p in places):
        # (exactly a line, or as good as one)
        return ("line", start, end)
    middle = places[len(places) // 2]
    circle = circle_of(start, middle, end)
    if circle is None:
        return None
    (cr, cz), radius = circle
    if any(abs(math.hypot(r - cr, z - cz) - radius) > tol for r, z in places):
        return None
    # the arc must not turn back in height on its way: it stands for one r per height
    for p in (start, end, middle):
        if (p[0] - cr) * (middle[0] - cr) < -tol * radius:
            return None
    return ("arc", start, middle, end)


def _off_line(p, a, b):
    dr, dz = b[0] - a[0], b[1] - a[1]
    size = math.hypot(dr, dz)
    return abs((p[0] - a[0]) * dz - (p[1] - a[1]) * dr) / size if size else 0.0


def circle_of(a, b, c):
    """((r, z) of the centre, radius) of the circle through three points, or None (on a line)."""
    ax, ay, bx, by, cx, cy = a + b + c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    x = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    y = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
    return (x, y), math.hypot(ax - x, ay - y)


def _flats(below, above, z):
    """The lines along r at height z: where there is material on one side of it only."""
    marks = _once(sorted({r for pair in below + above for r in pair}), MEET)

    def has(ranges, r):
        return any(a < r < b for a, b in ranges)

    out = []
    for r0, r1 in zip(marks, marks[1:]):
        m = (r0 + r1) / 2
        if has(below, m) != has(above, m):
            if out and abs(out[-1][2][0] - r0) <= MEET:
                out[-1] = ("line", out[-1][1], (r1, z))
            else:
                out.append(("line", (r0, z), (r1, z)))
    return out


def chords(piece, count=64):
    """An arc piece as points."""
    _kind, a, b, c = piece
    (cr, cz), radius = circle_of(a, b, c)
    t0, t1, t2 = (math.atan2(p[1] - cz, p[0] - cr) for p in (a, b, c))
    turn = lambda t: (t - t0) % (2 * math.pi)
    sweep = turn(t2) if turn(t1) <= turn(t2) else turn(t2) - 2 * math.pi
    return [
        (cr + radius * math.cos(t0 + sweep * n / count), cz + radius * math.sin(t0 + sweep * n / count))
        for n in range(count + 1)
    ]
