# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling: what really lies between two bodies that touch on the grid. A gap that is too narrow for the cells, a
hole they do not have, or a sheet thinner than a cell is no cell of its own: the bodies meet there, face to face. The drawing
says what is between them, so that is counted as a resistance on the face (air_heat_core.Heat). NumPy only."""

from . import air_grid_core as ag

np = ag.np

GAP_DRAWN = 0.03  # mm: parts closer than this are taken as touching: round parts have flat sides here (0.01 mm off at a radius of 50)
STEFAN = 5.670374e-8  # W/(m2 K4)


def through(mesh, centers, axis):
    """(column, goes in at, comes out at) of the lines along `axis` through the cells' middles that meet a closed mesh:
    what the grid is asked to hold. A column is numbered over the two other directions, in their order."""
    n1, n2 = [n for n in range(3) if n != axis]
    corners = np.asarray(mesh[0], float)[np.asarray(mesh[1], int).reshape(-1, 3)]
    u, v = (centers[n] + move * (np.gradient(centers[n]) if len(centers[n]) > 1 else 1.0) for n, move in ((n1, 1.3e-5), (n2, 2.1e-5)))
    first = [np.searchsorted(c, corners[:, :, n].min(axis=1)) for c, n in ((u, n1), (v, n2))]
    count = [np.searchsorted(c, corners[:, :, n].max(axis=1)) - f for (c, n), f in zip(((u, n1), (v, n2)), first)]
    many = count[0] * count[1]
    which = np.repeat(np.arange(len(many)), many)
    nth = np.arange(len(which)) - np.repeat(np.cumsum(many) - many, many)
    i, j = first[0][which] + nth // count[1][which], first[1][which] + nth % count[1][which]
    a, b, c = (corners[which, k] for k in range(3))
    x, y = u[i], v[j]
    double = (b[:, n1] - a[:, n1]) * (c[:, n2] - a[:, n2]) - (c[:, n1] - a[:, n1]) * (b[:, n2] - a[:, n2])
    with np.errstate(divide="ignore", invalid="ignore"):
        one = ((b[:, n1] - x) * (c[:, n2] - y) - (c[:, n1] - x) * (b[:, n2] - y)) / double
        two = ((c[:, n1] - x) * (a[:, n2] - y) - (a[:, n1] - x) * (c[:, n2] - y)) / double
        hit = (np.abs(double) > 1e-12) & (one >= 0) & (two >= 0) & (one + two <= 1)
    deep = one[hit] * a[hit, axis] + two[hit] * b[hit, axis] + (1 - one[hit] - two[hit]) * c[hit, axis]
    column = i[hit] * len(v) + j[hit]
    order = np.lexsort((deep, column))
    column, deep, up = column[order], deep[order], double[hit][order] > 0
    # a line through an edge meets both triangles there, and it goes in only once
    again = (column[1:] == column[:-1]) & (up[1:] == up[:-1]) & (np.abs(deep[1:] - deep[:-1]) < 1e-7 * (1.0 + np.abs(deep[1:])))
    keep = np.concatenate([np.ones(min(len(column), 1), bool), ~again])
    column, deep = column[keep], deep[keep]
    _u, start, size = np.unique(column, return_index=True, return_counts=True)
    into = np.concatenate([np.arange(s, s + n, 2) for s, n in zip(start, size) if n % 2 == 0] or [np.zeros(0, int)])
    return column[into], deep[into], deep[into + 1]


def pieces(case, grid):
    """Per axis: (column, low, high, body before, body after) of all that lies between the bodies as they are drawn, along the
    lines through the cells' middles: air, or nothing at all (high - low about 0) where they touch; and, per body, what through()
    says of it. A column is numbered over the two other directions."""
    middles = grid.centers()
    out = []
    for axis in range(3):
        found = [through(s.mesh, middles, axis) for s in case.solids]
        whose = np.repeat(np.arange(len(found)), [len(row[0]) for row in found])
        column, into, end = (np.concatenate(part) for part in zip(*found))
        order = np.lexsort((into, column))
        column, into, end, whose = column[order], into[order], end[order], whose[order]
        far = 4.0 * (grid.edges[axis][-1] - grid.edges[axis][0])
        until = np.maximum.accumulate(end + column * far)  # (a body inside another ends nothing)
        last = np.maximum.accumulate(np.where(end + column * far >= until, np.arange(len(end)), 0))
        same = column[1:] == column[:-1]
        out.append((column[1:][same], (until - column * far)[:-1][same], into[1:][same], whose[last][:-1][same], whose[1:][same], found))
    return out


def nearest(mesh, points):
    """The points of a mesh's surface that lie nearest to `points`."""
    corners = np.asarray(mesh[0], float)[np.asarray(mesh[1], int).reshape(-1, 3)]
    a, b, c = (corners[:, k] for k in range(3))
    ab, ac_, bc = b - a, c - a, c - b
    up = np.cross(ab, ac_)
    size = np.maximum(np.einsum("ij,ij->i", up, up), 1e-30)
    dot = lambda p, q: np.einsum("ij,ij->i", p, q)  # noqa: E731
    out = np.zeros((len(points), 3))
    for n, p in enumerate(np.asarray(points, float)):
        # the foot on each plane counts when it is inside the triangle, else the nearest place on an edge does
        foot = p - up * (dot(p - a, up) / size)[:, None]
        inside = (dot(np.cross(ab, foot - a), up) >= 0) & (dot(np.cross(bc, foot - b), up) >= 0) & (dot(np.cross(-ac_, foot - c), up) >= 0)
        best = [np.where(inside[:, None], foot, np.inf)]
        for start, way in ((a, ab), (b, bc), (a, ac_)):
            best.append(start + way * np.clip(dot(p - start, way) / np.maximum(dot(way, way), 1e-30), 0.0, 1.0)[:, None])
        best = np.concatenate(best)
        out[n] = best[int(np.argmin(((best - p) ** 2).sum(axis=1)))]
    return out


def drawn(case):
    """Whether every body has a closed surface to measure: contacts() can say nothing of one that is only boxes."""
    return bool(case.solids) and all(s.mesh is not None and len(s.mesh[1]) for s in case.solids)


def touching(case, grid, label):
    """mm, per pair of bodies: how close they are drawn when they touch. Between two flat faces a hair of air is really drawn."""
    hairs = {frozenset(row[:2]) for row in ag.closed_gaps(case, grid, label)}
    names = [s.name for s in case.solids]
    return np.array([[ag.TOUCHING if a != b and frozenset((a, b)) in hairs else GAP_DRAWN for b in names] for a in names])


TRIED = 48  # faces per pair of bodies of which the distance is measured; the others take the nearest one's
FINE = 3  # so many lines a cell and direction tell how much a gap lets through altogether


def _by_distance(case, grid, axis, at, line, one, other):
    """mm between the bodies one[k] and other[k] near the face behind cell at[k] of column line[k]: the shortest way near by."""
    others = [n for n in range(3) if n != axis]
    middles = grid.centers()
    where = np.zeros((len(at), 3))
    where[:, axis] = grid.edges[axis][at + 1]
    where[:, others[0]], where[:, others[1]] = (middles[n][k] for n, k in zip(others, np.divmod(line, len(middles[others[1]]))))
    key = np.minimum(one, other) * len(case.solids) + np.maximum(one, other)
    out = np.zeros(len(at))
    for pair in np.unique(key).tolist():
        a, b = divmod(pair, len(case.solids))
        mine = np.flatnonzero(key == pair)
        some = mine[np.unique(np.linspace(0, len(mine) - 1, TRIED).astype(int))]
        p = where[some]
        for _again in range(6):  # (from one to the other and back)
            q = nearest(case.solids[a].mesh, p)
            p = nearest(case.solids[b].mesh, q)
        gap = np.sqrt(((p - q) ** 2).sum(axis=1))
        out[mine] = gap[[int(np.argmin(((where[some] - w) ** 2).sum(axis=1))) for w in where[mine]]]
    return out


def _beyond(case, grid, label):
    """Where a cell counts for a body that its middle is not in: rasterize makes thin walls whole that way, and thin bodies."""
    out = np.zeros(label.shape, bool)
    for n, solid in enumerate(case.solids):
        mine = label == n
        if mine.any():
            out |= mine & ~ag._inside_mesh(*solid.mesh, grid.centers(), 2)[0]
    return out


class _Finer:
    """The lines of a grid, FINE times as many in every direction."""

    def __init__(self, grid):
        shares = (np.arange(FINE) + 0.5) / FINE
        self.edges = grid.edges
        self._centers = [(e[:-1, None] + np.diff(e)[:, None] * shares).ravel() for e in grid.edges]

    def centers(self):
        return self._centers


def _let_through(case, grid, label, close, held):
    """W/K, per pair of bodies: what the still air between them lets through, wherever this grid has no air there. Of a gap that
    lies askew every line sees a part of the area and a longer way; the three directions together give all of it."""
    count = len(case.solids)
    out = np.zeros((count, count))
    for axis, (column, low, high, before, after, _found) in enumerate(pieces(case, _Finer(grid))):
        n1, n2 = [n for n in range(3) if n != axis]
        gap = high - low
        real = gap > close[before, after]
        column, low, high, before, after, gap = (v[real] for v in (column, low, high, before, after, gap))
        i, j = (k // FINE for k in np.divmod(column, FINE * grid.shape[n2]))
        k = np.clip(np.searchsorted(grid.edges[axis], 0.5 * (low + high)) - 1, 0, grid.shape[axis] - 1)
        filled = np.moveaxis(label, axis, 0)[k, i, j] >= 0
        area = np.diff(grid.edges[n1])[i] * np.diff(grid.edges[n2])[j] / FINE**2 * 1e-6
        np.add.at(out, (np.minimum(before, after)[filled], np.maximum(before, after)[filled]), (area / held(gap, before, after))[filled])
    return out


def contacts(case, grid, label, air):
    """[per axis: m2 K/W on the upper face of every cell], or None when nothing is missing: the air (still, and what shines
    across it) and the thin sheets that are drawn between two cells of bodies that meet on this grid.

    A line through the middles of both cells meets one such face, so each face gets what lies on its own line. A cell that only
    makes a thin wall whole (rasterize) may have its middle beside its body: there the line says nothing, and the shortest way
    between the two bodies near by is what counts. The steps that a round or a slanted gap has on a rough grid are not as large
    as the gap: all faces of a pair together let through what the gap as drawn does."""
    if not drawn(case):
        return None
    middles, count = grid.centers(), len(case.solids)
    close = touching(case, grid, label)
    shine = np.array([max(1e-3, float(s.emissivity)) for s in case.solids])
    warm = 4.0 * STEFAN * (float(case.ambient) + ag.ZERO_C) ** 3

    def held(gap, a, b):
        """m2 K/W of so many mm of still air between these bodies."""
        return 1.0 / (air.conductivity / (gap * 1e-3) + warm / (1.0 / shine[a] + 1.0 / shine[b] - 1.0))

    beyond = _beyond(case, grid, label)
    out, gaps, there = [], [], np.zeros((count, count))
    for axis, (column, low, high, before, after, found) in enumerate(pieces(case, grid)):
        n1, n2 = [n for n in range(3) if n != axis]
        area = np.outer(np.diff(grid.edges[n1]), np.diff(grid.edges[n2])).ravel() * 1e-6
        cells = np.moveaxis(label, axis, 0).reshape(len(middles[axis]), -1)
        holds = np.zeros(cells.shape)
        for n, (line, into, end) in enumerate(found):  # sheets without a cell of their own
            at = np.searchsorted(middles[axis], into)
            none = (at == np.searchsorted(middles[axis], end)) & (at > 0) & (at < len(middles[axis])) & (end - into > 1e-6)
            at, line, thick = at[none], line[none], (end - into)[none]
            one, other = cells[at - 1, line], cells[at, line]
            gone = (one >= 0) & (other >= 0) & (one != n) & (other != n)
            k = float(np.broadcast_to(np.asarray(case.solids[n].conductivity, float), 3)[axis])
            np.add.at(holds, (at[gone] - 1, line[gone]), thick[gone] * 1e-3 / k)
        some_air = np.concatenate([np.zeros((1, cells.shape[1]), int), np.cumsum(cells < 0, axis=0)])
        changes = np.concatenate([np.zeros((1, cells.shape[1]), int), np.cumsum(cells[1:] != cells[:-1], axis=0)])
        gap = high - low
        first, last = np.searchsorted(middles[axis], low), np.searchsorted(middles[axis], high)
        real = (gap > close[before, after]) & (first > 0) & (last < len(middles[axis]))
        column, gap, before, after, first, last = (v[real] for v in (column, gap, before, after, first, last))
        meet = some_air[last, column] == some_air[first, column]  # every cell there is filled, or there is none
        meet &= (cells[first - 1, column] >= 0) & (cells[last, column] >= 0)
        # filled cells (a sheet made thicker): the air counts where one body ends and the other begins
        meet &= (first == last) | (changes[last, column] - changes[first - 1, column] == 1)
        column, gap, before, after, first, last = (v[meet] for v in (column, gap, before, after, first, last))
        face = first - 1
        for k in np.flatnonzero(first != last):
            row = cells[first[k] - 1 : last[k] + 1, column[k]]
            face[k] = first[k] - 1 + int(np.flatnonzero(row[1:] != row[:-1])[0])
        rows = [(face, column, gap, before, after)]
        beside = np.moveaxis(beyond, axis, 0).reshape(cells.shape)
        doubt = (beside[:-1] | beside[1:]) & (cells[:-1] >= 0) & (cells[1:] >= 0) & (cells[:-1] != cells[1:]) & (holds[:-1] == 0)
        doubt[face, column] = False
        if doubt.any():
            at, line = np.nonzero(doubt)
            one, other = cells[at, line], cells[at + 1, line]
            gap = _by_distance(case, grid, axis, at, line, one, other)
            apart = gap > close[one, other]
            rows.append(tuple(v[apart] for v in (at, line, gap, one, other)))
        for face, column, gap, before, after in rows:
            low, high = np.minimum(before, after), np.maximum(before, after)
            each = held(gap, before, after)
            np.add.at(there, (low, high), area[column] / each)
            gaps.append((axis, face, column, each, low, high))
        out.append(holds)
    if any(len(row[1]) for row in gaps):
        drawn_so = _let_through(case, grid, label, close, held)
        more = np.where((there > 0) & (drawn_so > 0), there / np.maximum(drawn_so, 1e-30), 1.0)
        for axis, face, column, each, low, high in gaps:
            np.add.at(out[axis], (face, column), each * more[low, high])
    elif not any(holds.any() for holds in out):
        return None
    for axis in range(3):
        others = [grid.shape[m] for m in range(3) if m != axis]
        out[axis] = np.moveaxis(out[axis].reshape([grid.shape[axis]] + others), 0, axis)
    return out
