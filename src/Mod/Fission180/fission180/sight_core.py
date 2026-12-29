# SPDX-License-Identifier: LGPL-2.1-or-later
"""What stands in front of many places at once, in numbers: how far from the eye the nearest triangle is on
the line of sight through each place. A selection box without Select Through asked the 3D view place by
place, a few thousandths of a second each: 25 s for one box on a big assembly (2026-12-28).
numpy only, no FreeCAD, no Coin.

Places and triangles are given on the screen (pixels, not rounded) with their distance along the sight.
"""

PAIRS = 2000000  # places against triangles looked at in one go


def _np():
    import numpy

    return numpy


def nearest(places, corners, corner_depths, perspective):
    """The distance of the nearest triangle on the line of sight of each place (infinite: none).

    places (n, 2); corners (m, 3, 2) and corner_depths (m, 3). perspective: the lines of
    sight meet in the eye (along the screen 1 / distance is then what changes evenly), else they are
    parallel. Only triangles wholly in front of the eye: the caller leaves the others out."""
    np = _np()
    out = np.full(len(places), np.inf)
    if not len(places) or not len(corners):
        return out
    low, high = corners.min(axis=1), corners.max(axis=1)
    near = ((high >= places.min(axis=0)) & (low <= places.max(axis=0))).all(axis=1)
    corners, far, low, high = corners[near], corner_depths[near], low[near], high[near]
    if not len(corners):
        return out
    far = 1.0 / far if perspective else far
    order = np.argsort(places[:, 0], kind="stable")
    spots = places[order]
    first = np.searchsorted(spots[:, 0], low[:, 0], "left")
    count = np.searchsorted(spots[:, 0], high[:, 0], "right") - first
    ends = np.cumsum(count)
    start = 0
    while start < len(corners):
        done = ends[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(ends, done + PAIRS, "right")))
        many = count[start:stop]
        which = np.repeat(np.arange(start, stop), many)  # (the triangle of each pair)
        spot = np.arange(len(which)) - np.repeat(np.cumsum(many) - many, many) + first[which]
        y = spots[spot, 1]
        keep = (y >= low[which, 1]) & (y <= high[which, 1])
        which, spot = which[keep], spot[keep]
        start = stop
        if not len(which):
            continue
        a, b, c = (corners[which, i] for i in range(3))
        p = spots[spot]
        twice = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        flat = np.abs(twice) < 1e-9  # (seen edge on: it hides nothing)
        twice = np.where(flat, 1.0, twice)
        v = ((p[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (p[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / twice
        w = ((b[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (p[:, 0] - a[:, 0])) / twice
        u = 1.0 - v - w
        inside = ~flat & (u >= -1e-9) & (v >= -1e-9) & (w >= -1e-9)
        which, spot, u, v, w = which[inside], spot[inside], u[inside], v[inside], w[inside]
        at = u * far[which, 0] + v * far[which, 1] + w * far[which, 2]
        np.minimum.at(out, order[spot], 1.0 / at if perspective else at)
    return out
