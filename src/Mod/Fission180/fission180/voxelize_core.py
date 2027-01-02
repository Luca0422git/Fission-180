# SPDX-License-Identifier: LGPL-2.1-or-later
"""A body as cubes (Shape Optimization, Generative Design): how much of each cube of a voxel_core.Grid lies inside a
closed triangle mesh, which nodes stand for a face, which cubes are near a face. No FreeCAD, no Qt, no SciPy: NumPy.
The plan: docs/fission180/dev/briefs/next-common.md. Tests: unit/test_voxelize_core.py.

One thing is under all of it (`pieces`): every triangle is cut along the grid's planes, so that each piece lies in one
cube. Then nothing is sampled:

* the share of a cube that is filled is a sum over the pieces above it and in it (the volume under a surface, column by
  column), so a wall thinner than a cube, a slanted one or a small hole counts with exactly its volume, and the shares
  times the cube's volume add up to the body's own volume;
* a face's area goes piece by piece to the eight corners of the piece's cube, by where the middle of the piece is
  between them: a pull shared that way has the same total and the same moment as the pull on the face itself."""

import numpy as np

from .voxel_core import Grid, VoxelError
from .i18n import tr, trn

AT_ONCE = 200000  # triangles cut in one go
EXACT = 1e-9  # shares this near to 0 or 1 are 0 or 1 (what is left of the sums' rounding)


def voxelize(points, triangles, h, pad=0, origin=None):
    """(Grid, filled) of a closed mesh: `filled` (nx, ny, nz) is the part of each cube inside it, 0..1.

    `h`: the cube's side in mm; `pad`: empty cubes more on each side; `origin`: where the grid starts (the first cube's
    lowest corner, `pad` cubes included). Without it the grid lies evenly over the body, so a mirrored body gives a
    mirrored grid. Raises VoxelError for a mesh with holes or without faces."""
    p, f = _mesh(points, triangles)
    h = float(h)
    if not (np.isfinite(h) and h > 0):
        raise VoxelError(tr("The cubes need a size of more than 0."))
    used = p[f.reshape(-1)]
    lo, hi = used.min(axis=0), used.max(axis=0)
    pad = int(pad)
    if origin is None:
        n = np.maximum(1, np.ceil((hi - lo) / h - 1e-6)).astype(np.int64) + 2 * pad
        origin = 0.5 * (lo + hi) - 0.5 * h * n
    else:
        origin = np.asarray(origin, dtype=float).reshape(3)
        n = np.maximum(1, np.ceil((hi - origin) / h - 1e-6)).astype(np.int64) + pad
    if float(n[0]) * float(n[1]) * float(n[2]) > 2e8:
        raise VoxelError(trn(
            "That would be {n} cube. Make it bigger.",
            "That would be {n} cubes. Make them bigger.",
            float(np.prod(n.astype(float))), n="%.3g" % float(np.prod(n.astype(float))),
        ))
    grid = Grid(origin, h, n)
    filled = fill(grid, p, f)
    if not filled.any():
        raise VoxelError(tr("The body has no volume."))
    return grid, filled


def step_for(points, cells):
    """A cube size (mm) that gives about `cells` cubes in the box round these points, a whole number of them along its
    shortest side (so that a plate's two faces lie on the cubes' sides)."""
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    size = p.max(axis=0) - p.min(axis=0)
    if not size.min() > 0:
        raise VoxelError(tr("The body is flat: it has no volume."))
    h = (float(np.prod(size)) / max(1.0, float(cells))) ** (1.0 / 3.0)
    return float(size.min() / max(1, round(float(size.min()) / h)))


def fill(grid, points, triangles):
    """What part of each cube of `grid` lies inside the closed mesh, 0..1: (nx, ny, nz). Shells that overlap count
    once, but for the cubes both of their surfaces run through. A mesh turned inside out is read the right way."""
    p, f = _mesh(points, triangles)
    p = _on_planes((p - grid.origin) / grid.step)
    nx, ny, nz = grid.shape
    beyond = np.zeros(nx * ny)
    here = np.zeros(nx * ny * nz)  # what a cube gets from the surface in it
    under = np.zeros(nx * ny * (nz + 1))  # the surface over a cube, seen from above: [i, j, k] is what is in or over k
    for first in range(0, len(f), AT_ONCE):
        poly, many, cell = p[f[first : first + AT_ONCE]], np.full(len(f[first : first + AT_ONCE]), 3), []
        for axis in range(3):
            poly, many, own, who = _cut_on(poly, many, axis)
            cell = [c[who] for c in cell] + [own]
            if axis < 2:  # (what is beside the grid counts for nothing; what is over it for all under it)
                inside = (own >= 0) & (own < grid.shape[axis])
                poly, many, cell = poly[inside], many[inside], [c[inside] for c in cell]
        flat, up = _seen_from_above(poly, many)
        column, k = cell[0] * ny + cell[1], cell[2]
        beyond += np.bincount(column, flat, nx * ny)
        some = k >= 0
        under += np.bincount((column * (nz + 1) + np.minimum(k, nz))[some], flat[some], nx * ny * (nz + 1))
        some &= k < nz
        here += np.bincount((column * nz + k)[some], (up - k * flat)[some], nx * ny * nz)
    # (a closed body's surface looks up as much as it looks down in every column)
    if np.abs(beyond).max() > 1e-6:
        raise VoxelError(tr("The body's surface has a hole in it, so what is inside cannot be told. Repair it first."))
    over = np.cumsum(under.reshape(nx * ny, nz + 1)[:, ::-1], axis=1)[:, ::-1]
    filled = here.reshape(nx * ny, nz) + over[:, 1:]
    if filled.sum() < 0:
        filled = -filled
    filled = np.where(filled < EXACT, 0.0, np.where(filled > 1.0 - EXACT, 1.0, filled))
    return filled.reshape(nx, ny, nz)


def face_nodes(grid, points, triangles, solid=None):
    """(nodes, shares) of a face (triangles, open or closed): the flat indices of the nodes round it, each once, and
    how many mm2 of the face each stands for. The shares add up to the face's area, and to the same middle: a force
    `total * shares / shares.sum()` pulls and turns the part just as the force spread over the face does.

    `solid` (bool cubes): only corners of these cubes get a share (the nodes the solver knows). A piece of the face over
    another cube goes to the nearest of them, up to two cubes away; then a share may be less than 0 (it is what keeps the
    moment right). Raises VoxelError where there is none so near."""
    p, f = _mesh(points, triangles)
    q = _on_planes((p - grid.origin) / grid.step)
    middles, areas, cells = [], [], []
    for first in range(0, len(f), AT_ONCE):
        poly, many, cell = pieces(q[f[first : first + AT_ONCE]])
        area, middle = _area_and_middle(poly, many)
        middles.append(middle)
        areas.append(area)
        cells.append(cell)
    middle, area, cell = np.concatenate(middles), np.concatenate(areas), np.concatenate(cells)
    whole = float(area.sum())
    if not whole > 0:
        raise VoxelError(tr("The face has no area."))
    some = area > 1e-15 * whole
    middle, area, cell = middle[some], area[some], cell[some]
    shape = np.array(grid.shape)
    cell = _beside(middle, cell)
    if solid is None:
        cell = np.clip(cell, 0, shape - 1)
        if (np.abs(middle - cell - 0.5).max(axis=1) > 1.51).any():
            raise VoxelError(tr("The face lies outside the cubes."))
    else:
        cell = _nearest_solid(middle, cell, np.asarray(solid, bool), area / whole)
    t = middle - cell
    shares = np.zeros(grid.node_count)
    for corner in range(8):
        d = np.array([corner >> 2 & 1, corner >> 1 & 1, corner & 1])
        weight = np.prod(np.where(d, t, 1.0 - t), axis=1)
        node = np.ravel_multi_index(tuple((cell + d).T), grid.node_shape)
        shares += np.bincount(node, weight * area, grid.node_count)
    nodes = np.flatnonzero(np.abs(shares) > 1e-12 * whole)
    return nodes, shares[nodes] * grid.step**2


def near(grid, points, triangles, distance):
    """Which cubes have their middle within `distance` mm of these triangles, on either side of them: bool (nx, ny, nz).
    Never less than the one layer of cubes the face runs through or along (`distance` is at least half a cube). For a
    keep area take `near(...) & (filled >= 0.5)`: beyond the face there is no body."""
    from . import mesh_distance_core

    p, f = _mesh(points, triangles)
    h = grid.step
    reach = max(float(distance), 0.5 * h) * (1.0 + 2e-6)
    # first how many cubes it is to the nearest one the face runs through: that settles most of them
    ring = int(np.ceil(reach / h + 1.0))
    around = np.full(tuple(n + 2 * ring for n in grid.shape), np.inf, dtype=np.float32)
    q = (p - grid.origin) / h
    for first in range(0, len(f), AT_ONCE):
        cell = np.floor(pieces(q[f[first : first + AT_ONCE]])[2]).astype(np.int64) + ring
        cell = cell[((cell >= 0) & (cell < np.array(around.shape))).all(axis=1)]
        around[cell[:, 0], cell[:, 1], cell[:, 2]] = 0.0
    for axis in range(3):
        around = _squared(around, ring, axis)
    steps = np.sqrt(around[ring:-ring, ring:-ring, ring:-ring])
    half = 0.8661  # (from a cube's middle to its corner)
    out = (steps + half) * h <= reach
    at = np.argwhere((steps <= reach / h + half) & ~out)
    if len(at):
        # (`nearest` gives the point itself back when nothing is near; a little off, no middle lies on a face)
        middle = grid.origin + h * (at + 0.5 + np.array([1.1e-7, 1.3e-7, 1.7e-7]))
        far = np.linalg.norm(mesh_distance_core.nearest(middle, p[f], reach) - middle, axis=1)
        out[tuple(at[(far > 0) & (far <= reach)].T)] = True
    return out


# ------------------------------------------------------------------ cutting along the grid
def pieces(t):
    """Triangles (n, 3, 3), in steps of the grid, cut along its planes: (corners (m, most, 3), how many of them count
    (m,), the cube each piece is in (m, 3)). A piece in a plane of the grid is given to one of the two cubes beside it."""
    poly, many = np.asarray(t, dtype=float), np.full(len(t), 3)
    cells = np.zeros((len(t), 0), dtype=np.int64)
    for axis in range(3):
        poly, many, cell, who = _cut_on(poly, many, axis)
        cells = np.column_stack([cells[who], cell])
    return poly, many, cells


def _on_planes(p):
    """Corners a hair off a plane of the grid are put on it: a flat face that rounding has made 14.000000000000007 high here
    and 14 there has no line where it crosses that plane, and its pieces would not add up to the face."""
    near = np.round(p)
    return np.where(np.abs(p - near) < 1e-7, near, p)


def _cut_on(poly, many, axis):
    """Convex polygons cut along the planes of one axis: (poly, many, which slab each piece is in, which one it is of)."""
    x = poly[:, :, axis]
    lo, hi = x.min(axis=1), x.max(axis=1)  # (what is behind the last corner repeats it: see _compact)
    first = np.floor(lo).astype(np.int64)
    last = np.maximum(first, np.ceil(hi).astype(np.int64) - 1)
    count = last - first + 1
    who = np.repeat(np.arange(len(poly)), count)
    slab = first[who] + np.arange(len(who)) - np.repeat(np.cumsum(count) - count, count)
    poly, many = poly[who], many[who]
    for side in (1, -1):
        plane = slab if side == 1 else slab + 1
        beyond = (side * (poly[:, :, axis] - plane[:, None]) < 0).any(axis=1)
        if beyond.any():
            cut, left = _half(poly[beyond], many[beyond], axis, plane[beyond], side)
            most = max(cut.shape[1], poly.shape[1])
            poly = _widened(poly, most)
            poly[beyond], many[beyond] = _widened(cut, most), left
    whole = many > 2
    return poly[whole], many[whole], slab[whole], who[whole]


def _half(poly, many, axis, plane, side):
    """The part of each convex polygon on one side of its plane."""
    n, most = poly.shape[:2]
    turn = np.arange(most)[None, :]
    real = turn < many[:, None]
    after = np.where(turn + 1 < many[:, None], np.minimum(turn + 1, most - 1), 0)
    d = side * (poly[:, :, axis] - plane[:, None])
    d2 = np.take_along_axis(d, after, axis=1)
    q = np.take_along_axis(poly, after[:, :, None], axis=1)
    crossing = real & ((d > 0) & (d2 < 0) | (d < 0) & (d2 > 0))
    with np.errstate(divide="ignore", invalid="ignore"):
        way = np.where(crossing, d / (d - d2), 0.0)
    at = poly + way[:, :, None] * (q - poly)
    at[:, :, axis] = np.where(crossing, plane[:, None], at[:, :, axis])
    out = np.empty((n, 2 * most, 3))
    out[:, 0::2], out[:, 1::2] = poly, at
    keep = np.empty((n, 2 * most), dtype=bool)
    keep[:, 0::2], keep[:, 1::2] = real & (d >= 0), crossing
    return _compact(out, keep)


def _compact(corners, keep):
    """The corners to keep moved to the front; what is behind them repeats the first."""
    many = keep.sum(axis=1)
    order = np.argsort(~keep, axis=1, kind="stable")[:, : max(3, int(many.max(initial=0)))]
    poly = np.take_along_axis(corners, order[:, :, None], axis=1)
    behind = np.arange(poly.shape[1])[None, :] >= many[:, None]
    return np.where(behind[:, :, None], poly[:, :1], poly), many


def _widened(poly, most):
    if poly.shape[1] >= most:
        return poly.copy()
    return np.concatenate([poly, np.repeat(poly[:, :1], most - poly.shape[1], axis=1)], axis=1)


# ------------------------------------------------------------------ sums over the pieces
def _fan(poly):
    """The polygons as triangles from their first corner: two sides of each and the sum of its corners."""
    a = poly[:, :1]
    b, c = poly[:, 1:-1], poly[:, 2:]
    return b - a, c - a, a + b + c


def _seen_from_above(poly, many):
    """(area seen from above, less than 0 for what looks down; the same times how high it is)."""
    u, v, total = _fan(poly)
    flat = 0.5 * (u[:, :, 0] * v[:, :, 1] - u[:, :, 1] * v[:, :, 0])
    return flat.sum(axis=1), (flat * total[:, :, 2] / 3.0).sum(axis=1)


def _area_and_middle(poly, many):
    u, v, total = _fan(poly)
    area = 0.5 * np.linalg.norm(np.cross(u, v), axis=2)
    whole = area.sum(axis=1)
    middle = (area[:, :, None] * total).sum(axis=1) / (3.0 * np.where(whole > 0, whole, 1.0))[:, None]
    return whole, np.where((whole > 0)[:, None], middle, poly[:, 0])


def _beside(middle, cell):
    """The cube each middle is in (a piece in a plane of the grid keeps the one it was given)."""
    inside = np.floor(middle).astype(np.int64)
    on = np.abs(middle - np.round(middle)) < 1e-9
    return np.where(on, cell, inside)


def _nearest_solid(middle, cell, solid, share):
    """For each point the nearest cube that is solid (its own when it is one), up to two cubes away."""
    shape = np.array(solid.shape)
    steps = np.array(np.meshgrid(*[np.arange(-2, 3)] * 3, indexing="ij")).reshape(3, -1).T
    found = cell.copy()
    own = ((cell >= 0) & (cell < shape)).all(axis=1)
    own[own] = solid[tuple(cell[own].T)]
    other = np.flatnonzero(~own)
    cell, share = cell[other], share[other]
    best, to = np.full(len(cell), np.inf), cell.copy()
    middle_of = middle[other][:, None]
    for first in range(0, len(cell), 20000):
        part = slice(first, first + 20000)
        c = cell[part][:, None] + steps[None]
        there = ((c >= 0) & (c < shape)).all(axis=2)
        safe = np.clip(c, 0, shape - 1)
        there &= solid[safe[..., 0], safe[..., 1], safe[..., 2]]
        off = np.maximum(np.abs(middle_of[part] - c - 0.5) - 0.5, 0.0)
        # (as near as another: the one whose middle is nearest)
        far = np.linalg.norm(off, axis=2) + 1e-6 * np.linalg.norm(middle_of[part] - c - 0.5, axis=2)
        far = np.where(there, far, np.inf)
        k = far.argmin(axis=1)
        row = np.arange(len(k))
        best[part], to[part] = far[row, k], c[row, k]
    if float(share[~np.isfinite(best)].sum()) > 0:
        raise VoxelError(tr("There are no cubes of the part at a face. Take smaller cubes, or another face."))
    found[other] = to
    return found


def _squared(d, ring, axis):
    """Squared distances to the nearest 0, up to `ring` cubes away, one axis more of them."""
    d = np.moveaxis(d, axis, 0)
    out = d.copy()
    for s in range(1, ring + 1):
        np.minimum(out[s:], d[:-s] + s * s, out=out[s:])
        np.minimum(out[:-s], d[s:] + s * s, out=out[:-s])
    return np.moveaxis(out, 0, axis)


def _mesh(points, triangles):
    """(points, triangles) as arrays, points in one place counted as one (an STL file names each corner anew)."""
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    f = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)
    if not len(f):
        raise VoxelError(tr("There are no faces."))
    if not np.isfinite(p[f.reshape(-1)]).all():
        raise VoxelError(tr("The body has a corner at no place (not a number)."))
    p, number = np.unique(p + 0.0, axis=0, return_inverse=True)
    f = number.reshape(-1)[f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    if not len(f):
        raise VoxelError(tr("The faces have no area."))
    return p, f
