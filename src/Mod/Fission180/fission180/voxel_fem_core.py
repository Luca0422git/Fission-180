# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a part of cubes bends: linear elasticity in 3D on a voxel_core.Grid, NumPy and SciPy only.

`solve(problem, density)` is the way in for others; shape_opt_core uses `Solver` itself, once a round.

How it works:

1. Every cell is one brick with 8 corners. All bricks are the same up to their stiffness, so there is one
   24 x 24 matrix. The usual one is too stiff when a thin wall bends; "bending" adds the inner modes of
   Wilson et al. 1973 in the form of Taylor, Beresford and Wilson 1976 (Int. J. Num. Meth. Eng. 10, 1211), which
   for a cube is exact in bending; "plain" is the ordinary brick, as the published codes use it.
2. That matrix is never put together for the whole part: written in sums and differences of the corners along
   x, y and z it falls apart into 8 numbers (Brick), and the sums and differences of all cells are a few array
   additions, slab by slab, several slabs at a time (Bricks.apply).
3. The equations are solved by conjugate gradients with a multigrid V-cycle in front (Amir, Aage and Lazarov
   2014, "On multigrid-CG for efficient topology optimization", Struct. Multidisc. Optim. 49, 815): each coarser grid has
   cells twice as big and the exact Galerkin matrix P'KP, worked out cell by cell; Chebyshev smoothing (Adams et al.
   2003, J. Comput. Phys. 188, 593). The V-cycle is in single precision, the outer iteration in double.
"""

import itertools
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .voxel_core import VoxelError
from .i18n import tr

try:
    import scipy.sparse
    import scipy.sparse.linalg
except ImportError:  # Quest, Android: the commands are grey there
    scipy = None

EMPTY = 1e-6  # an empty design cell keeps this part of the stiffness, so that every node hangs on something (single
# precision, in which the V-cycle runs, tells parts of 1e-7 apart: 1e-9 made it go wrong where nothing joined two pieces)
CORNERS = np.array(list(itertools.product((0, 1), repeat=3)))  # corner c of a cell: x, y, z = CORNERS[c]
THREADS = max(1, min(4, os.cpu_count() or 1))
_pools = {}


def pool(threads):
    """One set of helpers for everybody (made once: a Solver is made often)."""
    if threads not in _pools:
        _pools[threads] = ThreadPoolExecutor(threads, "fission180-voxels")
    return _pools[threads]


def available():
    """Whether SciPy is there."""
    return scipy is not None


# ------------------------------------------------------------------ one brick
def elastic(nu):
    """The 6 x 6 matrix from strains (xx yy zz yz xz xy, shear as the full angle) to stresses, for E = 1."""
    c = np.zeros((6, 6))
    c[:3, :3] = nu
    c[range(3), range(3)] = 1 - nu
    c[range(3, 6), range(3, 6)] = (1 - 2 * nu) / 2
    return c / ((1 + nu) * (1 - 2 * nu))


def _strains(at, inner):
    """Strain at the point `at` (-1..1 each) of a cube with side 1 per corner movement: (6, 24), or (6, 33) with
    the 9 inner modes 1 - x^2, 1 - y^2, 1 - z^2."""
    signs = CORNERS * 2 - 1
    slope = np.empty((8, 3))
    for d in range(3):
        others = [o for o in range(3) if o != d]
        slope[:, d] = signs[:, d] / 4 * np.prod(1 + signs[:, others] * np.take(at, others), axis=1)
    if inner:
        slope = np.vstack([slope, np.diag(-4.0 * np.asarray(at, float))])
    out = np.zeros((6, 3 * len(slope)))
    for a, (x, y, z) in enumerate(slope):
        out[[0, 4, 5], 3 * a] = x, z, y
        out[[1, 3, 5], 3 * a + 1] = y, z, x
        out[[2, 3, 4], 3 * a + 2] = z, y, x
    return out


class Brick:
    """The stiffness of a cube with side 1 and E = 1: `matrix` (24, 24), dof 3 * corner + axis; `spectrum`: its 8 numbers
    (see Bricks); `strains(at)`: (6, 24), the inner modes already in."""

    def __init__(self, nu, kind="bending"):
        if not -0.95 <= nu <= 0.495:
            raise VoxelError(tr("Poisson's ratio has to be between 0 and 0.49."))
        self.nu, self.kind = nu, kind
        inner = kind == "bending"
        c = elastic(nu)
        gauss = 1 / np.sqrt(3)
        whole = 0
        for at in itertools.product((-gauss, gauss), repeat=3):
            b = _strains(at, inner)
            whole = whole + b.T @ c @ b / 8
        self._inner = None
        if inner:
            self._inner = -np.linalg.solve(whole[24:, 24:], whole[24:, :24])
            whole = whole[:24, :24] + whole[:24, 24:] @ self._inner
        self.matrix = (whole + whole.T) / 2
        # in sums and differences: pattern p (3 bits: difference along x, y, z) of the movement along axis c
        signs = CORNERS * 2 - 1
        self.patterns = np.array([np.prod(np.where(p, signs, 1), axis=1) for p in CORNERS], float)
        turn = np.kron(self.patterns, np.eye(3)) / 8
        m = turn @ self.matrix @ turn.T
        at = lambda p, c: 3 * p + c  # noqa: E731
        self.spectrum = tuple(
            float(m[i, j])
            for i, j in (
                (at(4, 0), at(4, 0)), (at(4, 0), at(2, 1)),  # stretch: with itself, with the others
                (at(2, 0), at(4, 1)),  # shear
                (at(7, 0), at(7, 0)),
                (at(5, 0), at(5, 0)), (at(5, 0), at(3, 1)),  # bending
                (at(3, 0), at(3, 0)), (at(3, 0), at(5, 1)),  # twist
            )
        )
        d = 1 / np.sqrt(np.diag(self.matrix))
        self.bound = float(np.linalg.eigvalsh(self.matrix * d[:, None] * d)[-1])

    def strains(self, at):
        b = _strains(at, self._inner is not None)
        return b if self._inner is None else b[:, :24] + b[:, 24:] @ self._inner


# ------------------------------------------------------------------ all bricks at once
class Bricks:
    """K u for cells (nx, ny, nz) with stiffness `e` each: movements and forces are (3, nx+1, ny+1, nz+1)."""

    def __init__(self, shape, brick, threads=None):
        self.shape = tuple(shape)
        self.brick = brick
        threads = threads or THREADS
        layer = self.shape[1] * self.shape[2]
        thick = max(1, min(-(-self.shape[0] // threads), max(1, 24000 // max(layer, 1))))
        self.slabs = [(a, min(a + thick, self.shape[0])) for a in range(0, self.shape[0], thick)]
        cells = layer * self.shape[0]
        self.pool = pool(threads) if threads > 1 and len(self.slabs) > 1 and cells > 20000 else None

    def _patterns(self, u, a, b):
        """The sums and differences of cells a..b along x: (2, 2, 2, 3, b - a, ny, nz), [dx, dy, dz, axis, ...]."""
        nx, (ny, nz) = b - a, self.shape[1:]
        one = np.empty((2, 3, nx, ny + 1, nz + 1), u.dtype)
        np.add(u[:, a + 1 : b + 1], u[:, a:b], out=one[0])
        np.subtract(u[:, a + 1 : b + 1], u[:, a:b], out=one[1])
        two = np.empty((2, 2, 3, nx, ny, nz + 1), u.dtype)
        np.add(one[..., 1:, :], one[..., :-1, :], out=two[:, 0])
        np.subtract(one[..., 1:, :], one[..., :-1, :], out=two[:, 1])
        three = np.empty((2, 2, 2, 3, nx, ny, nz), u.dtype)
        np.add(two[..., 1:], two[..., :-1], out=three[:, :, 0])
        np.subtract(two[..., 1:], two[..., :-1], out=three[:, :, 1])
        return three

    def _stressed(self, t):
        """The brick's matrix in sums and differences times t, in place."""
        s0, s1, g, h, p, r, m, n = (t.dtype.type(v) for v in self.brick.spectrum)
        t[0, 0, 0] = 0
        x, y, z = t[1, 0, 0, 0], t[0, 1, 0, 1], t[0, 0, 1, 2]
        for x, y, z, own, other in (
            (x, y, z, s0, s1),
            (t[0, 1, 1, 0], t[1, 0, 1, 1], t[1, 1, 0, 2], m, n),
        ):
            total = x + y
            total += z
            total *= other
            for v in (x, y, z):
                v *= own - other
                v += total
        for c, d in ((0, 1), (0, 2), (1, 2)):
            # movement c, different along d, and movement d, different along c: shear
            pc, pd = [0, 0, 0], [0, 0, 0]
            pc[d] = pd[c] = 1
            one, two = t[(*pc, c)], t[(*pd, d)]
            one += two
            one *= g
            two[...] = one
            # both also different along the third axis e: bending ... of c along c and e, of d along d and e
            e = 3 - c - d
            pc, pd = [0, 0, 0], [0, 0, 0]
            pc[c] = pc[e] = pd[d] = pd[e] = 1
            one, two = t[(*pc, c)], t[(*pd, d)]
            old = one * r
            one *= p
            one += two * r
            two *= p
            two += old
        t[1, 1, 1] *= h
        return t

    def _slab(self, u, e, out, a, b):
        t = self._stressed(self._patterns(u, a, b))
        t *= e[a:b]
        nx, (ny, nz) = b - a, self.shape[1:]
        two = np.empty((2, 2, 3, nx, ny, nz + 1), u.dtype)
        total, less = t[:, :, 0], t[:, :, 1]
        np.subtract(total, less, out=two[..., :-1])
        two[..., -1] = 0
        total += less
        two[..., 1:] += total
        one = np.empty((2, 3, nx, ny + 1, nz + 1), u.dtype)
        total, less = two[:, 0], two[:, 1]
        np.subtract(total, less, out=one[..., :-1, :])
        one[..., -1, :] = 0
        total += less
        one[..., 1:, :] += total
        total, less = one
        np.subtract(total, less, out=out[:, a:b])
        total += less
        out[:, a + 1 : b] += total[:, :-1]
        return total[:, -1].copy()

    def _each(self, work):
        if self.pool:
            return list(self.pool.map(lambda s: work(*s), self.slabs))
        return [work(*s) for s in self.slabs]

    def apply(self, u, e):
        """K u."""
        out = np.empty_like(u)
        out[:, -1] = 0
        for (_a, b), edge in zip(self.slabs, self._each(lambda a, b: self._slab(u, e, out, a, b))):
            out[:, b] += edge
        return out

    def energy(self, u, v=None):
        """u' K v of every cell for E = 1: (nx, ny, nz)."""
        out = np.empty(self.shape, u.dtype)

        def work(a, b):
            t = self._patterns(u, a, b)
            other = t.copy() if v is None else self._patterns(v, a, b)
            np.einsum("abcdxyz,abcdxyz->xyz", t, self._stressed(other), out=out[a:b])

        self._each(work)
        return out

    def diagonal(self, e):
        """The diagonal of K, one number for each node (it is the same along x, y and z)."""
        return corner_sum(e) * e.dtype.type(self.brick.matrix[0, 0])


def dot(a, b):
    """Sum of a * b. Not np.vdot: for these sizes BLAS wakes up its threads, which costs more than the sum."""
    return float(np.einsum("i,i->", a.reshape(-1), b.reshape(-1)))


def corner_sum(cells):
    """The sum of the up to 8 cells around each node."""
    out = np.zeros(tuple(n + 1 for n in cells.shape), cells.dtype)
    nx, ny, nz = cells.shape
    for a, b, c in CORNERS:
        out[a : a + nx, b : b + ny, c : c + nz] += cells
    return out


# ------------------------------------------------------------------ from grid to coarser grid and back
def _finer_axis(v, axis, count):
    """Along one axis: from the nodes of cells twice as big to `count` nodes, halfway ones as the mean."""
    v = np.moveaxis(v, axis, 0)
    out = np.empty((2 * len(v) - 1, *v.shape[1:]), v.dtype)
    out[::2] = v
    np.add(v[1:], v[:-1], out=out[1::2])
    out[1::2] *= v.dtype.type(0.5)
    return np.moveaxis(out[:count], 0, axis)


def _coarser_axis(v, axis):
    """The transpose of _finer_axis."""
    v = np.moveaxis(v, axis, 0)
    cells = -(-(len(v) - 1) // 2)
    out = np.zeros((cells + 1, *v.shape[1:]), v.dtype)
    even, odd = v[::2], v[1::2] * v.dtype.type(0.5)
    out[: len(even)] = even
    out[: len(odd)] += odd
    out[1 : len(odd) + 1] += odd
    return np.moveaxis(out, 0, axis)


def finer(v, nodes, first=1):
    """Nodes (.., X, Y, Z, ..) of the coarse grid to `nodes`; first: which axis X is."""
    for axis in (2, 1, 0):
        v = _finer_axis(v, first + axis, nodes[axis])
    return v


def coarser(v, first=1):
    for axis in range(3):
        v = _coarser_axis(v, first + axis)
    return v


def _halves():
    """For each of the 8 children of a big cell: (8, 8), how much its corners follow the big cell's corners."""
    out = np.empty((8, 8, 8))
    for n, child in enumerate(CORNERS):
        at = (CORNERS + child) / 2
        out[n] = np.prod(np.where(CORNERS[None], at[:, None], 1 - at[:, None]), axis=2)
    return out


HALVES = np.array([np.kron(h, np.eye(3)) for h in _halves()])  # (8, 24, 24)


class _Coarse:
    """One coarser grid: its matrix as rows of 3 x 3 blocks, single precision."""

    def __init__(self, cells, threads):
        self.cells = cells
        self.nodes = tuple(n + 1 for n in cells)
        count = int(np.prod(self.nodes))
        where = np.indices(self.nodes).reshape(3, -1)
        steps = CORNERS_27
        there = where[:, :, None] + steps.T[:, None, :]
        self.inside = ((there >= 0) & (there < np.array(self.nodes)[:, None, None])).all(axis=0)
        flat = (there[0] * self.nodes[1] + there[1]) * self.nodes[2] + there[2]
        self.columns = flat[self.inside].astype(np.int32)
        self.rows = np.concatenate([[0], np.cumsum(self.inside.sum(axis=1))]).astype(np.int32)
        self.size = 3 * count
        self.guess = None
        self.pool = pool(threads) if threads > 1 and count > 3000 else None
        layer = self.nodes[1] * self.nodes[2]
        parts = min(threads, self.nodes[0]) if self.pool else 1
        cuts = [round(n * self.nodes[0] / parts) * layer for n in range(parts + 1)]
        self.cuts = list(zip(cuts[:-1], cuts[1:]))

    def fill(self, bricks):
        """bricks: (cells, 24, 24), one matrix for each cell."""
        nx, ny, nz = self.cells
        blocks = np.zeros((*self.nodes, 27, 3, 3), np.float32)
        parts = bricks.reshape(nx, ny, nz, 8, 3, 8, 3)

        def one(first, last):
            for a, (i, j, k) in enumerate(CORNERS):
                low, high = max(first - i, 0), min(last - i, nx)
                if low >= high:
                    continue
                for b, other in enumerate(CORNERS):
                    step = other - CORNERS[a] + 1
                    n = step[0] * 9 + step[1] * 3 + step[2]
                    blocks[low + i : high + i, j : j + ny, k : k + nz, n] += parts[low:high, :, :, a, :, b, :]

        layer = self.nodes[1] * self.nodes[2]
        thick = max(1, 3000 // layer)
        self._each(one, [(a, min(a + thick, nx + 1)) for a in range(0, nx + 1, thick)])
        blocks = blocks.reshape(-1, 27, 3, 3)
        diagonal = blocks[:, 13, range(3), range(3)]
        top = diagonal.max()
        loose = diagonal <= top * 1e-14  # touches nothing: it gets a 1 and stays 0
        blocks[:, 13, range(3), range(3)] = np.where(loose, top, diagonal)
        self.inverse = 1 / blocks[:, 13, range(3), range(3)].reshape(-1)
        self.slices = [None] * len(self.cuts)

        def rows(n, first, last):
            start, end = self.rows[first], self.rows[last]
            self.slices[n] = scipy.sparse.bsr_matrix(
                (blocks[first:last][self.inside[first:last]], self.columns[start:end], self.rows[first : last + 1] - start),
                shape=(3 * (last - first), self.size), copy=False,
            )

        self._each(rows, [(n, *cut) for n, cut in enumerate(self.cuts)])

    def _each(self, work, jobs):
        if self.pool and len(jobs) > 1:
            return list(self.pool.map(lambda j: work(*j), jobs))
        return [work(*j) for j in jobs]

    def apply(self, u):
        if len(self.slices) == 1:
            return self.slices[0] @ u
        return np.concatenate(list(self.pool.map(lambda m: m @ u, self.slices)))

    def whole(self):
        return scipy.sparse.vstack(self.slices).tocsr()

    def bound(self):
        """The highest eigenvalue of (diagonal inverse) K, a little above (power iteration, from the last one)."""
        noise = np.random.default_rng(1).standard_normal(self.size).astype(np.float32)
        v = self.guess
        turns = 7
        if v is None:
            v, turns = noise, 14
        else:  # some of everything, or a new highest one could hide from the last one
            v = v / np.float32(math.sqrt(dot(v, v))) + noise / np.float32(3 * math.sqrt(self.size))
        root = np.sqrt(self.inverse)
        for _ in range(turns):
            v = v / np.float32(math.sqrt(dot(v, v)))
            w = root * self.apply(root * v)
            value = dot(v, w)
            v = w
        self.guess = v
        return max(value * 1.15, 1e-30)


CORNERS_27 = np.array(list(itertools.product((-1, 0, 1), repeat=3)))
WHOLE = 8000  # a part of at most so many cells is solved by elimination when the V-cycle does not get there
DIRECT = 1000  # a grid with at most so many unknowns is solved directly


class Solver:
    """Movements of one set of supports, for many forces and many densities.

    shape   cells (nx, ny, nz); step: their side in mm
    solid   bool cells that may have stiffness
    held    bool (3, nx+1, ny+1, nz+1): which movements are given
    springs (flat nodes (g,), directions (g, 3), stiffness N/mm (number)): stops along slanted directions
    """

    def __init__(self, shape, step, solid, brick, held, springs=None, threads=None):
        if scipy is None:
            raise VoxelError(tr("This needs SciPy, which is not here."))
        self.shape = tuple(shape)
        self.nodes = tuple(n + 1 for n in self.shape)
        self.step = float(step)
        self.brick = brick
        self.bricks = Bricks(self.shape, brick, threads)
        self.held = held
        self.free = corner_sum(np.asarray(solid, np.float32))[None] > 0
        self.free = np.broadcast_to(self.free, held.shape) & ~held
        self.free64 = self.free.astype(float)
        self.free32 = self.free.astype(np.float32)
        self.springs = None
        if springs is not None and len(springs[0]):
            nodes, along, stiff = springs
            blocks = np.zeros((int(np.prod(self.nodes)), 3, 3))
            np.add.at(blocks, nodes, stiff * along[:, :, None] * along[:, None, :])
            some = np.unique(nodes)
            self.springs = some, blocks[some]
        self.iterations = 0
        self.left = 0.0
        self.bare = None
        self._special()
        self.levels = []
        cells = self.shape
        while True:
            cells = tuple(-(-n // 2) for n in cells)
            self.levels.append(_Coarse(cells, threads or THREADS))
            if self.levels[-1].size <= DIRECT or max(cells) == 1:
                break

    def _special(self):
        """The cells whose corners are partly held (or on a spring): their matrices differ from the common one."""
        nx, ny, nz = self.shape
        touched = self.held.any(axis=0)
        around = np.zeros(self.shape, bool)
        for a, b, c in CORNERS:
            around |= touched[a : a + nx, b : b + ny, c : c + nz]
        self.odd = np.nonzero(around.reshape(-1))[0]
        where = np.array(np.unravel_index(self.odd, self.shape))
        mask = np.stack([self.held[:, where[0] + a, where[1] + b, where[2] + c] for a, b, c in CORNERS])  # (8, 3, m)
        mask = 1.0 - mask.reshape(24, -1).T
        change = self.brick.matrix * (mask[:, :, None] * mask[:, None, :] - 1)
        parent, child = self._family(where)
        self.odd_parent = parent
        self.odd_change = self._to_parent(child, change)
        self.spring_parent = None
        if self.springs is not None:
            nodes, blocks = self.springs
            keep = self.free.reshape(3, -1)[:, nodes].T
            self.springs = nodes, blocks * keep[:, :, None] * keep[:, None, :]
            at = np.array(np.unravel_index(nodes, self.nodes))
            cell = np.minimum(at, np.array(self.shape)[:, None] - 1)
            corner = at - cell
            corner = corner[0] * 4 + corner[1] * 2 + corner[2]
            whole = np.zeros((len(nodes), 24, 24))
            for a in range(3):
                for b in range(3):
                    whole[np.arange(len(nodes)), 3 * corner + a, 3 * corner + b] = self.springs[1][:, a, b]
            self.spring_parent, child = self._family(cell)
            self.spring_bricks = self._to_parent(child, whole).astype(np.float32)

    def _family(self, where):
        """The big cell (flat) that holds each cell (3, m), and which of its 8 children the cell is."""
        big = tuple(-(-n // 2) for n in self.shape)
        parent = np.ravel_multi_index(tuple(where // 2), big)
        odd = where % 2
        return parent, odd[0] * 4 + odd[1] * 2 + odd[2]

    @staticmethod
    def _to_parent(child, matrices):
        out = np.empty_like(matrices)
        for n in range(8):
            mine = child == n
            if mine.any():
                out[mine] = np.einsum("ab,mac,cd->mbd", HALVES[n], matrices[mine], HALVES[n], optimize=True)
        return out.astype(np.float32)

    # -------------------------------------------------------------- a new density
    def stiffness(self, e):
        """e: Young's modulus of each cell in MPa (0 only outside `solid`). Rebuilds the coarser grids."""
        e = np.asarray(e, float) * self.step
        self.top = float(e.max())
        self.e64 = e
        self.e32 = e.astype(np.float32)
        diagonal = np.broadcast_to(self.bricks.diagonal(e), self.held.shape)
        if self.springs is not None:
            diagonal = diagonal.copy()
            flat = diagonal.reshape(3, -1)
            flat[:, self.springs[0]] += self.springs[1][:, range(3), range(3)].T
        self.inverse = np.where(self.free, 1 / np.where(self.free, diagonal, 1), 0).astype(np.float32)
        family = np.array([h.T @ self.brick.matrix @ h for h in HALVES]).reshape(8, -1).astype(np.float32)
        big = self.levels[0]
        children = self._children(self.e32, big.cells)
        bricks = (children @ family).reshape(-1, 24, 24)
        if len(self.odd):
            np.add.at(bricks, self.odd_parent, self.odd_change * self.e32.reshape(-1)[self.odd][:, None, None])
        if self.spring_parent is not None:
            np.add.at(bricks, self.spring_parent, self.spring_bricks)
        self.bounds = [self.brick.bound if self.springs is None else None]
        for n, level in enumerate(self.levels):
            level.fill(bricks)
            if n + 1 < len(self.levels):
                self.bounds.append(level.bound())
                bricks = self._bigger(bricks, level.cells, self.levels[n + 1].cells)
        whole = self.levels[-1].whole().astype(float)
        whole = whole + whole.T  # (twice it)
        self.scale = 1 / np.sqrt(whole.diagonal() / 2)
        scale = scipy.sparse.diags(self.scale)
        whole = scale @ whole @ scale / 2 + scipy.sparse.identity(len(self.scale)) * 1e-7
        self.direct = scipy.sparse.linalg.splu(whole.tocsc(), permc_spec="MMD_AT_PLUS_A", options={"SymmetricMode": True})
        if self.bounds[0] is None:
            self.bounds[0] = self._bound()

    def _bound(self):
        v = np.random.default_rng(1).standard_normal(self.held.shape).astype(np.float32)
        for _ in range(14):
            v /= math.sqrt(dot(v, v))
            w = self.inverse * self._apply(v * self.free32, self.e32)
            size = math.sqrt(dot(w, w))
            v = w
        return size * 1.2

    @staticmethod
    def _children(cells, big):
        """(big cells, 8): each big cell's 8 cells, 0 beyond the edge."""
        full = np.zeros(tuple(2 * n for n in big), cells.dtype)
        full[tuple(slice(0, n) for n in cells.shape)] = cells
        x, y, z = big
        return full.reshape(x, 2, y, 2, z, 2).transpose(0, 2, 4, 1, 3, 5).reshape(-1, 8)

    @staticmethod
    def _bigger(bricks, cells, big):
        out = np.zeros((int(np.prod(big)), 24, 24), np.float32)
        bricks = bricks.reshape(*cells, 24, 24)
        halves = HALVES.astype(np.float32)
        for n, (a, b, c) in enumerate(CORNERS):
            part = bricks[a::2, b::2, c::2]
            if not part.size:
                continue
            where = np.indices(part.shape[:3]).reshape(3, -1)
            flat = np.ravel_multi_index(tuple(where), big)
            part = part.reshape(-1, 24, 24)
            out[flat] += halves[n].T @ (part @ halves[n])
        return out

    # -------------------------------------------------------------- solving
    def _apply(self, u, e):
        out = self.bricks.apply(u, e)
        if self.springs is not None:
            nodes, blocks = self.springs
            flat, given = out.reshape(3, -1), u.reshape(3, -1)[:, nodes]
            flat[:, nodes] += np.einsum("mab,bm->am", blocks, given).astype(u.dtype)
        return out

    def _fine(self, u):
        out = self._apply(u, self.e32)
        out *= self.free32
        return out

    @staticmethod
    def _smooth(apply, inverse, bound, f, u, turns):
        """Chebyshev: damps what is above bound / 8. u: None = 0. Gives (u, None)."""
        high, low = bound, bound / 8
        middle, half = (high + low) / 2, (high - low) / 2
        sigma = middle / half
        rho = 1 / sigma
        r = f if u is None else f - apply(u)
        d = r * inverse
        d *= f.dtype.type(1 / middle)
        u = d.copy() if u is None else u + d
        for _ in range(turns - 1):
            r = f - apply(u)
            r *= inverse
            new = 1 / (2 * sigma - rho)
            d *= f.dtype.type(new * rho)
            r *= f.dtype.type(2 * new / half)
            d += r
            u += d
            rho = new
        return u

    TURNS = TURNS_USUAL = (1, 1, 3)  # smoothing before and after: on the fine grid, on the next one, on the others

    def _cycle(self, r):
        """One V-cycle: about K^-1 r, single precision."""
        r = r.astype(np.float32)
        u = self._smooth(self._fine, self.inverse, self.bounds[0], r, None, self.TURNS[0])
        rest = r - self._fine(u)
        down = np.moveaxis(coarser(rest), 0, -1).reshape(-1)
        up = self._down(0, down)
        level = self.levels[0]
        up = np.moveaxis(up.reshape(*level.nodes, 3), -1, 0)
        u += finer(up, self.nodes) * self.free32
        return self._smooth(self._fine, self.inverse, self.bounds[0], r, u, self.TURNS[0])

    def _down(self, n, f):
        level = self.levels[n]
        if n + 1 == len(self.levels):
            return (self.scale * self.direct.solve(self.scale * f)).astype(np.float32)
        turns = self.TURNS[min(n + 1, 2)]
        u = self._smooth(level.apply, level.inverse, self.bounds[n + 1], f, None, turns)
        rest = f - level.apply(u)
        down = coarser(rest.reshape(*level.nodes, 3), 0).reshape(-1)
        up = self._down(n + 1, down).reshape(*self.levels[n + 1].nodes, 3)
        u += finer(up, level.nodes, 0).reshape(-1)
        return self._smooth(level.apply, level.inverse, self.bounds[n + 1], f, u, turns)

    def solve(self, forces, start=None, moved=None, tolerance=1e-6, most=400):
        """Movements (3, nx+1, ny+1, nz+1) for forces of the same shape; start: a guess (the last answer);
        moved: the given movements at the held places. tolerance: of the forces left over, relative. What is really left
        over is `left`. A part of thin bars, on which the coarser grids are no help, is solved by elimination if it is small
        enough (then `bare` is the bool cells that counted: the nearly empty ones are left out), and otherwise once more with
        a lot of smoothing."""
        self.bare = None
        strong = self.e64 > 0
        if strong.sum() > WHOLE:
            strong = self.e64 > 2 * EMPTY * self.top
        small = bool(strong.sum() <= WHOLE)
        u = self._solve(forces, start, moved, tolerance, min(most, 100) if small else most)
        if self.left <= 5 * tolerance:
            return u
        best = self.left, u
        if small:
            again = self._whole(forces, moved, strong)
            if self.left < best[0]:
                self.bare = strong
                return again
        self.TURNS = (4, 4, 6)
        try:
            again = self._solve(forces, u, moved, tolerance, most)
        finally:
            self.TURNS = self.TURNS_USUAL
        if self.left < best[0]:
            return again
        self.left = best[0]
        return u

    def _whole(self, forces, moved, strong):
        """The movements by elimination, of the `strong` cells alone (nodes in empty ones stay where they are)."""
        cells = np.array(np.nonzero(strong))
        corner = np.stack([np.ravel_multi_index(tuple(cells + c[:, None]), self.nodes) for c in CORNERS])
        count = int(np.prod(self.nodes))
        dof = (corner[:, None, :] + count * np.arange(3)[None, :, None]).reshape(24, -1)
        stiff = (self.brick.matrix.reshape(-1, 1) * self.e64[strong]).reshape(-1)
        rows, columns = np.repeat(dof, 24, axis=0).reshape(-1), np.tile(dof, (24, 1)).reshape(-1)
        if self.springs is not None:
            nodes, blocks = self.springs
            for a in range(3):
                for b in range(3):
                    rows = np.concatenate([rows, nodes + a * count])
                    columns = np.concatenate([columns, nodes + b * count])
                    stiff = np.concatenate([stiff, blocks[:, a, b]])
        size = 3 * count
        whole = scipy.sparse.csr_matrix((stiff, (rows, columns)), shape=(size, size))
        f = forces.reshape(-1).astype(float)
        out = np.zeros(size)
        if moved is not None and np.any(moved):
            out = np.where(self.held, moved, 0.0).reshape(-1)
            f = f - whole @ out
        used = np.zeros(size, bool)
        used[dof.reshape(-1)] = True
        used &= self.free.reshape(-1)
        part = whole[used][:, used]
        # (a hair of extra stiffness, for a bit that hangs on nothing)
        firm = part + scipy.sparse.diags(part.diagonal() * 1e-10)
        firm = scipy.sparse.linalg.splu(
            firm.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True}
        )
        for _again in range(6):  # (and that hair and the rounding taken out again)
            out[used] += firm.solve(f[used] - part @ out[used])
        size = float(np.sqrt(dot(f * self.free64.reshape(-1), f)))
        f[used] -= part @ out[used]  # (a force on a node of empty cells only is left over whole)
        self.left = float(np.sqrt(dot(f * self.free64.reshape(-1), f))) / size if size else 0.0
        return out.reshape(self.held.shape)

    def _solve(self, forces, start, moved, tolerance, most):
        e = self.e64
        given = None
        f = forces
        if moved is not None and np.any(moved):
            given = np.where(self.held, moved, 0.0)
            f = forces - self._apply(given, e)
        f = f * self.free64
        size = float(np.sqrt(dot(f, f)))
        if not size:
            self.left = 0.0
            return np.zeros_like(f) if given is None else given
        if start is None:
            u, r = np.zeros_like(f), f.copy()
        else:
            u = start * self.free64
            r = f - self._apply(u, e) * self.free64
            if dot(r, r) > size**2:
                u, r = np.zeros_like(f), f.copy()
        p = last = None
        before = 0.0
        best = math.inf
        plain = 0  # rounds to go without the V-cycle, after it went wrong
        for _turn in range(most):
            left = math.sqrt(dot(r, r))
            if left <= tolerance * size:
                break
            if not left < 1e4 * max(best, size):  # (also what is not a number)
                u, r, p, best, plain = np.zeros_like(f), f.copy(), None, math.inf, most
                left = size
            best = min(best, left)
            z = r * self.inverse if plain else self._cycle(r / left).astype(float) * left
            now = dot(r, z)
            if not now > 0:  # the V-cycle is no help here (or not a number): the diagonal always is
                plain, p = max(plain, 20), None
                z = r * self.inverse
                now = dot(r, z)
            plain = max(plain - 1, 0)
            if p is None:
                p = z
            else:
                p *= (now - dot(last, z)) / before  # (Polak-Ribiere: the V-cycle is rounded)
                p += z
            last = r.copy()
            before = now
            q = self._apply(p, e) * self.free64
            step = now / dot(p, q)
            u += step * p
            r -= step * q
            self.iterations += 1
        else:
            left = math.sqrt(dot(r, r))
        self.left = left / size
        return u if given is None else u + given


# ------------------------------------------------------------------ stresses
def stresses(grid, u, e, brick, cells=None):
    """The stress of full material (MPa: xx yy zz yz xz xy) in the cells `cells` (bool; None = all): (m, 6, 6), at the
    middles of the six sides of each cell (x low, x high, y low, ...)."""
    cells = np.ones(grid.shape, bool) if cells is None else cells
    where = np.nonzero(cells)
    corners = np.stack([u[:, where[0] + a, where[1] + b, where[2] + c] for a, b, c in CORNERS])  # (8, 3, m)
    corners = corners.reshape(24, -1)
    c = elastic(brick.nu) * (e / grid.step)
    out = np.empty((corners.shape[1], 6, 6))
    for n in range(6):
        at = np.zeros(3)
        at[n // 2] = n % 2 * 2 - 1
        out[:, n] = (c @ brick.strains(at) @ corners).T
    return out


def mises(s):
    """Von Mises of (..., 6) stresses."""
    xx, yy, zz, yz, xz, xy = np.moveaxis(s, -1, 0)
    return np.sqrt(
        np.maximum(((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) / 2 + 3 * (yz**2 + xz**2 + xy**2), 0)
    )


def von_mises(problem, density, moves, brick):
    """float32 cells, MPa: the highest of all load cases, 0 in cells less than half full. The stresses of two cells at
    their common side are averaged first, so that a step of the cubes counts less as a sharp edge."""
    cells = density >= 0.5
    out = np.zeros(density.shape, np.float32)
    if not cells.any():
        return out
    for u in moves:
        s = stresses(problem.grid, u, problem.e, brick, cells)
        whole = np.zeros((6, *density.shape, 6))
        whole[(slice(None), *np.nonzero(cells))] = s.transpose(1, 0, 2)
        for axis in range(3):
            low, high = whole[2 * axis], whole[2 * axis + 1]
            a = tuple(slice(0, -1) if n == axis else slice(None) for n in range(3))
            b = tuple(slice(1, None) if n == axis else slice(None) for n in range(3))
            both = (cells[a] & cells[b])[..., None]
            mean = (high[a] + low[b]) / 2
            high[a] = np.where(both, mean, high[a])
            low[b] = np.where(both, mean, low[b])
            out = np.maximum(out, np.maximum(mises(low), mises(high)).astype(np.float32))
    return out * cells


def highest(stress, density):
    """MPa: the highest anywhere in the part. A study of the finished body found 0.98 to 1.45 times as much in five
    comparisons (three parts, 2026-12-23): cubes know no notch smaller than themselves. (Without the worst 0.5 % it was 1.2
    to 2.3 times.)"""
    some = stress[density >= 0.5]
    return float(some.max()) if some.size else 0.0


UNSETTLED = 3e-3  # forces left over, relative: more than this and the numbers are not to be trusted


def solve(problem, density, tolerance=1e-7):
    """The movements and stresses of a part as it is: ([(3, nx+1, ny+1, nz+1) mm for each case], [(nx, ny, nz) MPa von
    Mises for each case]). A cell with density d is d^3 as stiff as a full one."""
    from . import shape_opt_core

    tuning = shape_opt_core.Tuning(tolerance=tolerance)
    loads = shape_opt_core.Loads(problem, Brick(problem.nu, tuning.brick))
    density = np.where(problem.solid, np.asarray(density, float), 0.0)
    moves = loads.solve(density, tuning)[3]
    if loads.left > UNSETTLED:
        raise VoxelError(tr("The calculation did not settle: something in the part is hardly held, or the cubes are too coarse."))
    return moves, [von_mises(problem, density, [u], loads.brick) for u in moves]
