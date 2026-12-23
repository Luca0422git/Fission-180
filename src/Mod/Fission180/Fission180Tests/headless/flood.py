# SPDX-License-Identifier: LGPL-2.1-or-later
"""The empty spaces inside a closed mesh that nothing leads out of, found by flooding it: numpy alone, and
nothing of the code that made the mesh (used by the lattice's checks).

Many parallel lines run through the mesh along x; between two hits of a line lies material or nothing. Two empty
pieces of neighbouring lines that lie side by side belong together. What does not hang together with the outside
is closed. The lines must stand closer than the thinnest wall, or water runs through between two of them: count a
mesh whose number of closed spaces is known with the same `pitch` first; and a narrow end of a space can look cut
off, so tiny ones do not count."""

import numpy as np


def _hits(points, faces, pitch):
    """(the lines' numbers, where they are hit along x, sorted by both, how many lines there are along y, z)."""
    # (a little aside of round numbers, so that no line runs along an edge)
    low = points.min(axis=0) - 1.5 * pitch + np.array([0.0, 0.31415, 0.27182]) * pitch
    count = np.ceil((points.max(axis=0) - low) / pitch).astype(int) + 2
    t = points[faces]
    y, z = (t[:, :, 1] - low[1]) / pitch, (t[:, :, 2] - low[2]) / pitch
    lo = np.stack([np.ceil(y.min(axis=1)), np.ceil(z.min(axis=1))], axis=1).astype(int)
    hi = np.stack([np.floor(y.max(axis=1)), np.floor(z.max(axis=1))], axis=1).astype(int)
    lines, at = [], []
    size = np.maximum(hi - lo + 1, 0)
    many = size[:, 0] * size[:, 1]
    order = np.flatnonzero(many)
    for part in np.array_split(order, max(1, int(many.sum() // 2000000) + 1)):
        n = np.repeat(part, many[part])
        k = np.arange(len(n)) - np.repeat(np.cumsum(many[part]) - many[part], many[part])
        j, i = np.divmod(k, size[n, 0])
        py, pz = lo[n, 0] + i, lo[n, 1] + j
        area = (y[n, 1] - y[n, 0]) * (z[n, 2] - z[n, 0]) - (y[n, 2] - y[n, 0]) * (z[n, 1] - z[n, 0])
        b = ((py - y[n, 0]) * (z[n, 2] - z[n, 0]) - (y[n, 2] - y[n, 0]) * (pz - z[n, 0])) / np.where(area, area, 1)
        c = ((y[n, 1] - y[n, 0]) * (pz - z[n, 0]) - (py - y[n, 0]) * (z[n, 1] - z[n, 0])) / np.where(area, area, 1)
        ok = (area != 0) & (b >= 0) & (c >= 0) & (b + c <= 1)
        n, b, c = n[ok], b[ok], c[ok]
        lines.append(pz[ok] * count[1] + py[ok])
        at.append(t[n, 0, 0] + b * (t[n, 1, 0] - t[n, 0, 0]) + c * (t[n, 2, 0] - t[n, 0, 0]))
    lines, at = np.concatenate(lines), np.concatenate(at)
    order = np.lexsort((at, lines))
    return lines[order], at[order], count


def closed_spaces(points, faces, pitch):
    """The volumes of the empty spaces no way leads out of, the biggest first (mm3)."""
    points, faces = np.asarray(points, dtype=float), np.asarray(faces)
    lines, at, count = _hits(points, faces, pitch)
    amount = np.bincount(lines, minlength=count[1] * count[2])
    if (amount % 2).any():
        raise ValueError("%d lines meet an odd number of faces: not closed" % (amount % 2).sum())
    far = float(np.abs(points).max()) + 10 * pitch
    # each line's empty pieces: from outside to its 1st hit, from the 2nd to the 3rd, ... from the last to outside
    pieces = amount // 2 + 1
    start = np.cumsum(pieces) - pieces
    line = np.repeat(np.arange(len(pieces)), pieces)
    first, last = np.full(len(line), -far), np.full(len(line), far)
    place = np.arange(len(line)) - start[line]
    skipped = (np.cumsum(amount) - amount)[line]
    last[place < amount[line] // 2] = at[(skipped + 2 * place)[place < amount[line] // 2]]
    first[place > 0] = at[(skipped + 2 * place - 1)[place > 0]]
    # side by side: the pieces of a line and of the next one along y, along z (all lines in one row of numbers, so
    # that one search finds, for each piece, the first and the last one beside it)
    wide = 4.0 * far
    ends, begins = line * wide + last, line * wide + first
    one, two = [], []
    for step, there in ((1, line % count[1] < count[1] - 1), (count[1], line // count[1] < count[2] - 1)):
        own = np.flatnonzero(there)
        low = np.searchsorted(ends, begins[own] + step * wide, side="right")
        high = np.searchsorted(begins, ends[own] + step * wide, side="left")
        beside = np.maximum(high - low, 0)
        one.append(np.repeat(own, beside))
        two.append(np.arange(beside.sum()) - np.repeat(np.cumsum(beside) - beside, beside) + np.repeat(low, beside))
    one, two = np.concatenate(one), np.concatenate(two)
    of = np.arange(len(line))
    while True:  # (the lowest number of what hangs together)
        low = np.minimum(of[one], of[two])
        before = of.copy()
        np.minimum.at(of, of[one], low)
        np.minimum.at(of, of[two], low)
        of = of[of]
        if (of == before).all() and (of[one] == of[two]).all():
            break
    names, number = np.unique(of, return_inverse=True)
    held = np.bincount(number, weights=last - first) * pitch * pitch
    return sorted((float(v) for v in held[names != of[0]]), reverse=True)
