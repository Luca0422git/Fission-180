# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization and Generative Design as numbers: where should material be? NumPy and SciPy only.

    result = optimize(problem, options, progress)      # words: voxel_core

How it works (the density method, "SIMP"; Bendsoe and Sigmund, Topology Optimization, Springer 2003):

1. Every design cell has a number 0..1. Its stiffness is E * (EMPTY + number^3 ...), so half full is not worth its weight.
2. The numbers are blurred over a radius (Bruns and Tortorelli 2001; Bourdin 2001) and sharpened again by a smooth step
   (Wang, Lazarov and Sigmund 2011, Struct. Multidisc. Optim. 43, 767) that gets steeper from round to round. What is
   judged is a slightly thinner part than the one that is given back (their "eroded" one): whatever is too thin
   vanishes in it and so does not pay. That keeps ribs as thick as asked for (Tuning.erode, `_radius`).
3. A way of making (shape_make_core) turns the numbers into a part that can be made that way; its derivative is followed
   back, so the optimizer knows about it.
4. voxel_fem_core gives the movements; the energy in each cell says what more material there is worth.
5. The numbers are moved by the optimality criterion (Bendsoe 1995), with the share of material linear in the step.

Everything on the way from the numbers to the part (Chain) has its exact derivative; test_shape_opt_core compares it with
differences.
"""

import copy
import math

import numpy as np

from . import voxel_fem_core as fem
from .voxel_core import LIGHT, STIFF, Case, Grid, Options, Problem, Result, Stopped, VoxelError

try:
    import scipy.fft
    import scipy.ndimage
    import scipy.sparse.csgraph
except ImportError:
    scipy = None

FEWEST = 2.0  # cells across the thinnest rib that a grid can show at all
USUAL = 3.0  # and when nobody said how thin


class TooLittle(VoxelError):
    """The material that may stay is not enough for ribs that thick."""


class Tuning:
    """How optimize() works inside; the defaults are for people's parts, the benchmarks set what a paper used."""

    def __init__(self, **changes):
        self.power = 3.0  # stiffness = density ** power
        self.empty = fem.EMPTY
        self.brick = "bending"  # or "plain"
        self.radius = None  # cells; None = from the thinnest rib
        # the same in the first stages (half full is worth more: fewer dead ends). The first one ends near the best spread
        # of the material, whatever the ribs do later: a good part ends at 0.4 to 1 times that goal
        self.powers = (1.5, 2.0, 2.5)
        self.weak = 1.8  # a part so many times softer than that is poor: ribs this thick are too few for the job
        self.lost = 10.0  # the judged, thinner part so many times softer than the part itself: it has come apart, and the
        # last rounds only tried to mend it instead of making the part stiffer
        self.poor = 0.4  # Result.efficiency under this
        self.usual = 1.0  # and under this (0.6 with a way of making) thinner ribs are tried too, if nobody said how thin
        self.hopeless = 20.0  # and so many times while the step is still soft: not worth going on. 0 = go on always
        self.thin = (1.0,)  # and what part of `erode` is taken off in them
        self.edge = 0.5  # how much of the emptiness beyond the edge of the part counts in the blur (see Blur)
        self.erode = 0.2  # the judged part is cut at 0.5 + this; 0 = the part itself
        self.sharp = (1.0, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0)  # steepness, one stage after the other; 0 = no step at all
        self.slack = 0.3  # the cut may be this much under 0.5 in the first stage (less and less, 0 in the last one)
        self.stage = 6  # rounds in each stage at most (Options.rounds shares them out evenly)
        self.settled = 0.002  # a stage ends when the goal changed less than this part of itself twice in a row; 0 = never
        self.move = 0.2  # the most a number changes in one round
        self.tolerance = 3e-3  # of the forces left over in each round (the last look is finer)
        self.big = 20000  # more cells than this start on a grid of cubes twice as big
        self.refine = (8.0, 32.0)  # and then go on with this steepness
        self.join = True  # kept areas nothing is attached to get a rib
        self.start = None  # cells to start from
        for name, value in changes.items():
            if not hasattr(self, name):
                raise TypeError(name)
            setattr(self, name, value)


# ------------------------------------------------------------------ from numbers to a part, and back
class Blur:
    """Every cell the mean of its neighbours among `cells`, the near ones more: weight radius - distance.

    edge 0: what lies beyond the part's edge is left out of the mean (the published codes). Then a sheet lying at the edge
    counts as if it went on outside and may be half as thick as asked for. edge 0.5: the emptiness beyond the edge counts
    half: a full wall and a sheet of three cubes still stand (0.8), a sheet of two does not (0.65; cut at 0.7). Not beside the `touched` nodes, where
    loads and constraints hold on: there the thinner, judged part would lose its hold and tell nothing any more."""

    def __init__(self, cells, radius, edge=0.0, touched=()):
        self.cells = cells
        self.radius = max(float(radius), 1.0)
        self.reach = int(math.ceil(self.radius)) - 1
        line = np.arange(-self.reach, self.reach + 1)
        far = np.sqrt(line[:, None, None] ** 2 + line[None, :, None] ** 2 + line[None, None, :] ** 2)
        kernel = np.maximum(self.radius - far, 0)
        self.size = tuple(scipy.fft.next_fast_len(n + self.reach, real=True) for n in cells.shape)
        full = np.zeros(self.size)
        np.add.at(full, tuple(np.meshgrid(line, line, line, indexing="ij")), kernel)  # negative places wrap around
        self.wave = scipy.fft.rfftn(full, workers=fem.THREADS).real
        weight = np.where(cells, np.maximum(self._spread(cells.astype(float)), 1e-9), 0.0)
        if edge and self.reach:
            empty = ~np.pad(cells, self.reach)
            holds = np.zeros(tuple(n + 1 + 2 * self.reach for n in cells.shape), bool)
            at = np.unravel_index(np.asarray(touched, int), tuple(n + 1 for n in cells.shape))
            holds[tuple(a + self.reach for a in at)] = True
            # the cells around a touched node, and as far on as the blur looks
            holds = scipy.ndimage.maximum_filter(holds, 2 * self.reach)[tuple(slice(1, None) for _ in range(3))]
            inside = tuple(slice(self.reach, -self.reach) for _ in range(3))
            out = Blur(np.ones(empty.shape, bool), self.radius)._spread((empty & ~holds).astype(float))[inside]
            weight = np.where(cells, weight + edge * np.maximum(out, 0), 0.0)
        self.weight = np.where(cells, weight, 1.0)

    def _spread(self, v):
        if not self.reach:
            return v * self.radius
        out = scipy.fft.rfftn(v, self.size, workers=fem.THREADS)
        out *= self.wave
        out = scipy.fft.irfftn(out, self.size, workers=fem.THREADS, overwrite_x=True)
        return out[tuple(slice(0, n) for n in v.shape)]

    def forward(self, v):
        return np.clip(self._spread(v * self.cells) / self.weight * self.cells, 0, 1)

    def back(self, g):
        return self._spread(g * self.cells / self.weight) * self.cells


def _middle(grid, cells):
    where = np.array(np.nonzero(cells))
    return grid.origin + grid.step * (where.min(axis=1) + where.max(axis=1) + 1) / 2


class Mirrors:
    """The same number on both sides of up to three planes, exactly. A cell whose image is no design cell is on
    its own."""

    def __init__(self, grid, cells, mirror, planes):
        self.order = None
        if not any(mirror) or not cells.any():
            return
        where = np.array(np.nonzero(cells))
        if planes is None:
            planes = _middle(grid, cells)
        flat = np.ravel_multi_index(tuple(where), grid.shape)
        lowest = flat.copy()
        size = np.array(grid.shape)[:, None]
        for turn in range(1, 8):
            axes = [a for a in range(3) if turn >> a & 1]
            if not all(mirror[a] for a in axes):
                continue
            image = where.copy()
            for a in axes:
                twice = round(2 * (planes[a] - grid.origin[a]) / grid.step)  # the plane, in half cells
                image[a] = twice - 1 - image[a]
            inside = ((image >= 0) & (image < size)).all(axis=0)
            index = np.ravel_multi_index(tuple(np.clip(image, 0, size - 1)), grid.shape)
            inside &= cells.reshape(-1)[index]
            lowest = np.where(inside, np.minimum(lowest, index), lowest)
        self.flat = flat
        _some, self.order, self.count = np.unique(lowest, return_inverse=True, return_counts=True)

    def even(self, v):
        """v with the mean of all images in each of them (its own transpose)."""
        if self.order is None:
            return v
        out = v.copy().reshape(-1)
        out[self.flat] = (np.bincount(self.order, out[self.flat]) / self.count)[self.order]
        return out.reshape(v.shape)


def step(v, at, sharp):
    """The smooth step of Wang et al. 2011: 0 -> 0, 1 -> 1, steepest at `at`."""
    if not sharp:
        return v
    low, high = math.tanh(sharp * at), math.tanh(sharp * (1 - at))
    return (low + np.tanh(sharp * (v - at))) / (low + high)


def step_slope(v, at, sharp):
    if not sharp:
        return np.ones_like(v)
    low, high = math.tanh(sharp * at), math.tanh(sharp * (1 - at))
    return sharp * (1 - np.tanh(sharp * (v - at)) ** 2) / (low + high)


class Part:
    """One part made from the numbers: `density`, and `back(slopes)`: from d/d density to d/d blurred numbers."""

    def __init__(self, chain, blurred, at, sharp):
        self.chain, self.blurred, self.at, self.sharp = chain, blurred, at, sharp
        v = np.where(chain.keep, 1.0, np.where(chain.design, step(blurred, at, sharp), 0.0))
        self.trace = None
        if chain.make is not None:
            v, self.trace = chain.make.forward(v)
            v = np.where(chain.keep, 1.0, np.where(chain.design, v, 0.0))
        self.density = v

    def back(self, slopes):
        chain = self.chain
        g = np.where(chain.design, slopes, 0.0)
        if chain.make is not None:
            g = np.where(chain.design, chain.make.back(g, self.trace), 0.0)
        return g * step_slope(self.blurred, self.at, self.sharp)


class Chain:
    """Numbers -> the same on both sides -> blurred -> stepped -> can be made -> part."""

    def __init__(self, design, keep, mirrors, blur, make):
        self.design, self.keep, self.mirrors, self.blur, self.make = design, keep, mirrors, blur, make

    def even(self, x):
        """The same on both sides of the planes, and all along the way a part is cut through."""
        x = self.mirrors.even(x)
        return self.make.even(x) if hasattr(self.make, "even") else x

    def blurred(self, x):
        return self.blur.forward(np.where(self.keep, 1.0, self.even(x)))

    def part(self, blurred, at=0.5, sharp=1.0):
        return Part(self, blurred, at, sharp)

    def back(self, g):
        """From d/d blurred to d/d numbers."""
        g = np.where(self.design, self.blur.back(g), 0.0)
        return self.mirrors.even(self.make.even(g) if hasattr(self.make, "even") else g)


# ------------------------------------------------------------------ the load cases
def _name(case, n):
    return f"“{case.name}”" if case.name else f"load case {n + 1}"


def _touching(grid, labels, nodes):
    """The pieces (labels > 0) that each node is a corner of: (m, 8), 0 = none."""
    at = np.array(np.unravel_index(nodes, grid.node_shape))
    out = np.zeros((len(nodes), 8), labels.dtype)
    size = np.array(grid.shape)[:, None]
    for n, corner in enumerate(fem.CORNERS):
        cell = at - corner[:, None]
        inside = ((cell >= 0) & (cell < size)).all(axis=0)
        out[inside, n] = labels[tuple(cell[:, inside])]
    return out


def _freedom(points, along):
    """How a piece held at `points` along the unit vectors `along` can still move: None or a sentence's end."""
    if not len(points):
        return "nothing holds it"
    r = points - points.mean(axis=0)
    size = max(np.abs(r).max(), 1e-9)
    rows = np.hstack([along, np.cross(r / size, along)])
    values, ways = np.linalg.eigh(rows.T @ rows / len(rows))
    loose = ways[:, values <= 1e-7]
    if not loose.shape[1]:
        return None
    # the way with no turning in it, if there is one
    _u, sizes, still = np.linalg.svd(loose[3:], full_matrices=True)
    still = still[int(np.sum(sizes > 1e-6)) :]
    if len(still):
        slide = loose @ still[0]
        return f"it can still slide along {'XYZ'[int(np.argmax(np.abs(slide[:3])))]}"
    return f"it can still turn around {'XYZ'[int(np.argmax(np.abs(loose[3:, 0])))]}"


class Loads:
    """The load cases on the grid, checked; the solvers, one for each different set of supports."""

    def __init__(self, problem, brick, threads=None):
        self.problem = problem
        grid = problem.grid
        if not problem.solid.any():
            raise VoxelError("There is no material to work on: the part has no cells at this size.")
        if not problem.e > 0:
            raise VoxelError("The material needs a stiffness (Young's modulus) of more than 0.")
        if not problem.cases:
            raise VoxelError("There is no load case: add a load and a constraint.")
        self.brick = brick
        self.solvers, self.forces, self.moved, self.which = [], [], [], []
        keys = {}
        pieces, _count = scipy.ndimage.label(problem.solid)
        shape = (3, *grid.node_shape)
        for n, case in enumerate(problem.cases):
            self._check(problem, pieces, case, n)
            force = np.zeros((grid.node_count, 3))
            np.add.at(force, case.nodes, case.forces)
            held = np.zeros((grid.node_count, 3), bool)
            moved = np.zeros((grid.node_count, 3))
            for a in range(3):
                mine = case.axes[:, a]
                held[case.held[mine], a] = True
                moved[case.held[mine], a] = case.moved[mine, a]
            key = (held.tobytes(), case.guided.tobytes(), case.along.tobytes())
            if key not in keys:
                keys[key] = len(self.solvers)
                springs = (case.guided, case.along, 1e3 * problem.e * grid.step) if len(case.guided) else None
                self.solvers.append(
                    fem.Solver(grid.shape, grid.step, problem.solid, brick, held.T.reshape(shape), springs, threads)
                )
            self.which.append(keys[key])
            self.forces.append(force.T.reshape(shape))
            self.moved.append(moved.T.reshape(shape) if moved.any() else None)
        self.last = [None] * len(problem.cases)
        weights = np.array([c.weight for c in problem.cases])
        self.weights = weights / weights.sum()
        self.pulls = [c.pull if np.any(c.pull) else None for c in problem.cases]

    @staticmethod
    def _check(problem, pieces, case, n):
        grid = problem.grid
        for nodes in (case.nodes, case.held, case.guided):
            if len(nodes) and (nodes.min() < 0 or nodes.max() >= grid.node_count):
                raise VoxelError("A load or a constraint lies outside the grid.")
        if not all(np.isfinite(v).all() for v in (case.forces, case.moved, case.pull)):
            raise VoxelError(f"A load in {_name(case, n)} is not a number.")
        pushed = np.abs(case.forces).sum(axis=1) > 0
        gives = bool((case.axes & (case.moved != 0)).any())
        if not pushed.any() and not gives and not np.any(case.pull):
            raise VoxelError(f"Nothing pushes in {_name(case, n)}: its load is 0.")
        if not case.axes.any() and not len(case.guided):
            raise VoxelError(f"Nothing is held in {_name(case, n)}: add a constraint.")
        loaded = _touching(grid, pieces, case.nodes[pushed])
        if len(loaded) and (loaded.max(axis=1) == 0).any():
            raise VoxelError(f"A load in {_name(case, n)} acts where there is no material.")
        points, along, held = [], [], []
        nodes = grid.nodes()
        for a in range(3):
            mine = case.held[case.axes[:, a]]
            points.append(nodes[mine])
            along.append(np.tile(np.eye(3)[a], (len(mine), 1)))
            held.append(mine)
        points.append(nodes[case.guided])
        along.append(case.along)
        held.append(case.guided)
        points, along, held = np.vstack(points), np.vstack(along), np.concatenate(held)
        around = _touching(grid, pieces, held)
        need = set(np.unique(loaded).tolist()) - {0}
        if np.any(case.pull):
            need |= set(np.unique(around).tolist()) - {0}
        for piece in sorted(need):
            mine = (around == piece).any(axis=1)
            why = _freedom(points[mine], along[mine])
            if why == "nothing holds it":
                raise VoxelError(
                    f"The load in {_name(case, n)} cannot reach a constraint: the material between them has a gap."
                )
            if why:
                raise VoxelError(f"The part is not held firmly in {_name(case, n)}: {why}. Add a constraint.")

    def force(self, n, density):
        """The forces of case n, with the part's own weight."""
        pull = self.pulls[n]
        if pull is None:
            return self.forces[n]
        p = self.problem
        own = fem.corner_sum(density) * (p.density * p.grid.cell_volume / 8)
        return self.forces[n] + own[None] * pull[:, None, None, None]

    def solve(self, density, tuning, tolerance=None):
        """(goal, d goal / d density, [goal of each case], [movements])."""
        p = self.problem
        power = tuning.power
        solid = p.solid
        density = np.maximum(density, 0.0)  # (a rounding under 0 has no root)
        stiff = np.where(solid, p.e * (tuning.empty + (1 - tuning.empty) * density**power), 0.0)
        for solver in self.solvers:
            solver.stiffness(stiff)
        slope = np.zeros_like(density)
        each = []
        for n in range(len(p.cases)):
            solver = self.solvers[self.which[n]]
            f = self.force(n, density)
            u = solver.solve(f, self.last[n], self.moved[n], tolerance or tuning.tolerance)
            self.last[n] = u
            energy = solver.bricks.energy(u) * p.grid.step
            worth = -p.e * (1 - tuning.empty) * power * density ** (power - 1) * energy
            # force times movement, less what the given movements take: 2 f.u - u'Ku
            value = 2 * fem.dot(f, u) - float((stiff * energy).sum()) - self._sprung(solver, u)
            if self.pulls[n] is not None:
                worth += 2 * self._weigh(u, self.pulls[n])
            each.append(value)
            slope += self.weights[n] * worth
        return float(np.dot(self.weights, each)), np.where(solid, slope, 0.0), each, list(self.last)

    def _weigh(self, u, pull):
        """d (own weight . u) / d density of each cell."""
        nx, ny, nz = self.problem.grid.shape
        down = np.tensordot(pull, u, 1)
        total = sum(down[a : a + nx, b : b + ny, c : c + nz] for a, b, c in fem.CORNERS)
        return total * (self.problem.density * self.problem.grid.cell_volume / 8)

    @staticmethod
    def _sprung(solver, u):
        if solver.springs is None:
            return 0.0
        nodes, blocks = solver.springs
        v = u.reshape(3, -1)[:, nodes]
        return float(np.einsum("am,mab,bm->", v, blocks, v))

    def furthest(self, moves):
        """mm: the furthest any loaded node moves."""
        most = 0.0
        for case, u in zip(self.problem.cases, moves):
            nodes = case.nodes[np.abs(case.forces).sum(axis=1) > 0]
            if len(nodes):
                most = max(most, float(np.sqrt((u.reshape(3, -1)[:, nodes] ** 2).sum(axis=0)).max()))
        return most


# ------------------------------------------------------------------ the optimizer
def _radius(options, grid, tuning):
    """The blur's radius in cells for the thinnest rib asked for: a rib narrower than b vanishes from a part cut at
    0.5 + erode when (b / radius)^2 / 4 = erode (a straight rib and this blur; Qian and Sigmund 2013, Comput. Methods
    Appl. Mech. Eng. 253, 15)."""
    if tuning.radius:
        return tuning.radius
    return max(_across(options, grid) / (2 * math.sqrt(tuning.erode or 0.2)), 1.5)


def _across(options, grid):
    """Cells across the thinnest rib."""
    return max(options.thinnest / grid.step, FEWEST) if options.thinnest else USUAL


def better(x, slope, cost, target, now, move, free):
    """The optimality criterion's next numbers: x * sqrt(worth / price), at most `move` away, with the price at which the
    share comes out as `target` (to first order: now + cost . change)."""
    worth = np.sqrt(np.maximum(-slope, 0) / np.maximum(cost, 1e-30))
    worth = np.where(cost > 1e-12 * cost.max(), worth, 1.0)[free]
    start, price = x[free], cost[free]
    top = float(worth.max()) or 1.0
    low, high = 1e-9 * top, 1e4 * top
    under, over = np.maximum(start - move, 0), np.minimum(start + move, 1)
    base = np.maximum(start, 1e-3)
    for _ in range(80):
        middle = math.sqrt(low * high)
        new = np.clip(base * (worth / middle), under, over)
        if now + fem.dot(price, new - start) > target:
            low = middle
        else:
            high = middle
        if high / low < 1 + 1e-7:
            break
    out = x.copy()
    out[free] = new
    return out


def _target(problem, options):
    """How many full cells may stay."""
    whole = float(problem.solid.sum())
    if options.mass:
        cells = options.mass / (problem.density * problem.grid.cell_volume)
        said = f"{options.mass * 1e6:.4g} g"
    else:
        cells = (options.part or 0) * whole
        said = f"{(options.part or 0) * 100:.3g} %"
    if not cells > 0:
        raise VoxelError("Say how much material may stay: more than 0.")
    kept = float(problem.keep.sum())
    if cells > whole * (1 + 1e-9):
        raise VoxelError(f"The whole part weighs less than the {said} asked for.")
    if cells < kept * 1.02 and problem.design.any():
        raise VoxelError(
            f"The areas to keep are already {kept / whole * 100:.3g} % of the part: ask for more than that, "
            "or keep less."
        )
    return cells


def _pieces(density, level=0.5):
    return scipy.ndimage.label(density >= level)


def _carrying(problem, density):
    """(bool cells: the pieces that carry something: they touch a load and a constraint; one bool: every load hangs
    together with a constraint)."""
    labels, count = _pieces(density)
    if not count:
        return np.zeros(density.shape, bool), False
    carry = np.zeros(count + 1, bool)
    joined = True
    for case in problem.cases:
        held = np.concatenate([case.held[case.axes.any(axis=1)], case.guided])
        at_held = np.zeros(count + 1, bool)
        at_held[np.unique(_touching(problem.grid, labels, held))] = True
        at_held[0] = False
        pushed = case.nodes[np.abs(case.forces).sum(axis=1) > 0]
        if len(pushed):
            loaded = _touching(problem.grid, labels, pushed)
            good = at_held[loaded]
            joined &= bool(good.any(axis=1).mean() > 0.5)
            carry[np.unique(loaded[good])] = True
        else:
            sizes = np.bincount(labels.reshape(-1), minlength=count + 1) * at_held
            carry[np.argmax(sizes)] = True
            joined &= bool(sizes.any())
    carry[0] = False
    return carry[labels], joined


def thick(full, cells=2):
    """The cells of `full` (bool) that lie in some full block of `cells` cubes each way."""
    room = tuple(n - cells + 1 for n in full.shape)
    out = np.zeros(full.shape, bool)
    if min(room) < 1:
        return out
    whole = np.ones(room, bool)
    windows = [tuple(slice(a, a + m) for a, m in zip(at, room)) for at in np.ndindex(cells, cells, cells)]
    for window in windows:
        whole &= full[window]
    for window in windows:
        out[window] |= whole
    return out


def thinner(density, cells):
    """0..1: how much of the material (cells at least half full) is thinner than `cells` cubes. Measured with an opening:
    whatever no ball of that size, wholly inside the part, reaches (for 2 cubes a block of 2 x 2 x 2). A slanted rib made
    of cubes is a little thinner between its steps: a third of a cube is let through."""
    full = density >= 0.5
    count = int(full.sum())
    if not count:
        return 0.0
    if cells < 2.5:
        good = thick(full)
    else:
        # on half cubes, where a rib of an even number of cubes has cells in its middle too
        half = np.pad(full, 1)
        for axis in range(3):
            half = np.repeat(half, 2, axis=axis)
        size = cells - 0.7
        core = scipy.ndimage.distance_transform_edt(half) >= size
        if not core.any():
            return 1.0
        near = half & (scipy.ndimage.distance_transform_edt(~core) < size)
        shape = tuple(n + 2 for n in full.shape)
        good = near.reshape(shape[0], 2, shape[1], 2, shape[2], 2).any(axis=(1, 3, 5))[1:-1, 1:-1, 1:-1]
    return float((full & ~good).sum()) / count


def _ribs(problem, blurred, density, width):
    """Cells that join every kept area (and every carrying piece) with the biggest piece: the way of the most
    material through design cells, `width` cells thick. bool cells, and how many areas it joined."""
    labels, count = _pieces(np.where(problem.keep, 1.0, density))
    ribs = np.zeros(density.shape, bool)
    main, _joined = _carrying(problem, density)
    wanted = np.unique(labels[(problem.keep | main) & (labels > 0)])
    if len(wanted) < 2:
        return ribs, 0
    sizes = np.bincount(labels[main] if main.any() else labels.reshape(-1), minlength=count + 1)
    home = int(wanted[np.argmax(sizes[wanted])])
    solid = problem.solid
    index = np.full(solid.shape, -1, np.int64)
    index[solid] = np.arange(int(solid.sum()))
    price = 0.02 + (1 - np.clip(blurred, 0, 1))[solid]
    price[labels[solid] > 0] = 1e-3
    rows, columns, values = [], [], []
    for axis in range(3):
        a = np.moveaxis(index, axis, 0)
        one, two = a[:-1].reshape(-1), a[1:].reshape(-1)
        both = (one >= 0) & (two >= 0)
        one, two = one[both], two[both]
        rows.append(one)
        columns.append(two)
        values.append((price[one] + price[two]) / 2)
    size = len(price)
    graph = scipy.sparse.coo_matrix(
        (np.concatenate(values), (np.concatenate(rows), np.concatenate(columns))), shape=(size, size)
    ).tocsr()
    source = int(index[labels == home][0])
    _far, before = scipy.sparse.csgraph.dijkstra(graph, directed=False, indices=source, return_predecessors=True)
    where = np.flatnonzero(solid.reshape(-1))
    flat = ribs.reshape(-1)
    joined = 0
    for piece in wanted:
        if piece == home:
            continue
        at = int(index[labels == piece][0])
        if before[at] < 0:
            continue
        joined += 1
        while at >= 0:
            flat[where[at]] = True
            at = int(before[at])
    away = scipy.ndimage.distance_transform_edt(~(ribs & (labels == 0)))
    ribs = (away <= max(width / 2, 1.0)) & problem.design
    return ribs, joined


def _made(options, problem):
    if options.make is None:
        return None
    from . import shape_make_core

    return shape_make_core.rule(options.make, problem)


def optimize(problem, options=None, progress=None, tuning=None):
    """The best part for `problem` as `options` ask: a voxel_core.Result.

    progress(fraction 0..1, words, density cells) is called each round; False stops: voxel_core.Stopped.
    VoxelError says in a sentence why it cannot be done."""
    options = options or Options()
    tuning = tuning or Tuning()
    if scipy is None:
        raise VoxelError("Shape optimization needs SciPy, which is not here.")
    if options.goal not in (STIFF, LIGHT):
        raise VoxelError(f"The goal is {STIFF} or {LIGHT}.")
    if options.goal == LIGHT:
        if not problem.yield_:
            raise VoxelError("The lightest part needs a material with a yield strength.")
        if not options.safety > 0:
            raise VoxelError("The safety factor has to be more than 0.")
        return _lightest(problem, options, tuning, progress)
    _target(problem, options)
    loads = Loads(problem, fem.Brick(problem.nu, tuning.brick))
    return _stiffest(problem, options, tuning, loads, progress)


def _strain(problem, options, result):
    """How near the limits a part is: 1 = just there, more = too weak or too soft."""
    ratio = options.safety * result.highest / problem.yield_
    if options.movement:
        ratio = max(ratio, result.movement / options.movement)
    return ratio


def _lightest(problem, options, tuning, progress):
    """The least material that keeps the safety factor and the movement asked for, as far as cubes can tell: the
    stiffest part is worked out for one share after the other. The stiffest part of a given weight is a near relation of
    the strongest one (every bit works about as hard), so its highest stress falls about as its share grows."""
    whole = float(problem.solid.sum())
    loads = Loads(problem, fem.Brick(problem.nu, tuning.brick))
    whole_part = np.where(problem.solid, 1.0, 0.0)
    value, _slope, _each, moves = loads.solve(whole_part, tuning, 1e-5)
    stress = fem.von_mises(problem, whole_part, moves, loads.brick)
    full = Result(
        whole_part.astype(np.float32), [], value, 1.0, stress, full=value, mass=problem.mass,
        highest=fem.highest(stress, whole_part), movement=loads.furthest(moves),
    )
    ratio = _strain(problem, options, full)
    if ratio > 1:
        if options.safety * full.highest / problem.yield_ > 1:
            raise VoxelError(
                f"Even the whole part only reaches a safety factor of about {problem.yield_ / full.highest:.2g}, not "
                f"{options.safety:.3g}: use a stronger material, a smaller load or more room."
            )
        raise VoxelError(
            f"Even the whole part moves about {full.movement:.3g} mm, more than the {options.movement:.3g} mm allowed: "
            "use a stiffer material, a smaller load or more room."
        )
    least = max(1.05 * float(problem.keep.sum()) / whole, 0.02)
    known = [(1.0, ratio)]  # (share, how near the limit)
    share = min(max(ratio**0.8, least, 0.05), 0.9)
    best, history = full, []
    turns = 9
    usual = tuning.usual * (0.6 if options.make else 1.0)
    start, begun = tuning.start, 0.0
    kept_share = float(problem.keep.sum()) / whole
    fine = bool(options.thinnest or tuning.radius)
    for turn in range(turns):
        ask = copy.copy(options)
        if fine and not (options.thinnest or tuning.radius):
            ask.thinnest = FEWEST * problem.grid.step
        ask.mass, ask.part = None, share
        inside = copy.copy(tuning)
        if begun and abs(math.log(share / begun)) > 0.15:
            start = None  # too far from the last shape: from the beginning, or it only comes apart
        carried_on = start is not None
        if carried_on:
            inside.start, inside.sharp, inside.stage = start, tuning.refine[1:], max(tuning.stage * 2 // 3, 3)

        def tell(fraction, words, density, turn=turn, share=share):
            done = 0.0 if not turn else 0.4 + 0.6 * (turn - 1) / (turns - 1)
            size = 0.4 if not turn else 0.6 / (turns - 1)
            return progress is None or progress(
                done + size * fraction, f"Try {turn + 1}, {share * 100:.1f} % of the material: {words}", density
            )

        try:
            run = _rounds(problem, ask, inside, loads, tell)
            result = _finish(problem, ask, inside, loads, run)
            poor = _softness(result, run.least, tuning, kept_share) > 1
            if poor and carried_on:
                start = None  # the same share again, from the beginning
                continue
            if not fine and (result.thin > 0.2 or poor or (_worth(result, kept_share) or usual) < usual):
                fine, start, known = True, None, known[:1]  # thinner ribs, the same share again
                continue
            if poor:
                raise TooLittle("a poor shape")
            ratio = _strain(problem, options, result)
            start, begun = np.where(run.chain.keep, 1.0, run.x), result.part
            history += result.history
            known.append((result.part, ratio))
            if ratio <= 1 and result.part < best.part:
                best = result
                best.notes = [n for n in result.notes if "asked for" not in n]
        except VoxelError:  # too little to join anything, or to make a good shape of
            if not fine:
                fine, start, known = True, None, known[:1]
                continue
            result, ratio, start = None, math.inf, None
            known.append((share, ratio))
        if 0.95 <= ratio <= 1 or (ratio <= 1 and share <= least * 1.001):
            break
        good = min(s for s, r in known if r <= 1)
        bad = max((s for s, r in known if r > 1 and s < good), default=0.0)
        if good - bad < 0.01 * good:
            break
        if math.isfinite(ratio):
            # the slope in logarithms between the two nearest tries; -1 with only one
            near = sorted((abs(math.log(max(r, 1e-6))), s, r) for s, r in known if math.isfinite(r))[:2]
            power = -1.0
            if len(near) == 2 and abs(math.log(near[0][1] / near[1][1])) > 0.01:
                power = math.log(near[0][2] / near[1][2]) / math.log(near[0][1] / near[1][1])
            power = min(max(power, -3.0), -0.6)
            share = near[0][1] * (0.975 / near[0][2]) ** (1 / power)
        else:
            share = (good + bad) / 2
        if not bad < share < good:
            share = math.sqrt(good * max(bad, least / 2))
        share = min(max(share, least), 1.0)
    best.history = [(n + 1, *h[1:]) for n, h in enumerate(history)]
    best.met = True
    if fine and best is not full and not (options.thinnest or tuning.radius):
        best.notes.append(_two_cubes(problem.grid.step))
    best.notes.append(
        "The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times "
        "as much in the parts compared), so check it before you rely on it."
    )
    return best


def _tell(progress, fraction, words, density):
    if progress is not None and progress(min(max(fraction, 0.0), 1.0), words, density) is False:
        raise Stopped()


def _halved(problem):
    """The same on cubes twice as big; only a place to start from: a big cell counts as soon as one of its eight does."""
    grid = problem.grid
    big = Grid(grid.origin, 2 * grid.step, tuple(-(-n // 2) for n in grid.shape))

    def some(cells):
        full = np.zeros(tuple(2 * n for n in big.shape), bool)
        full[tuple(slice(0, n) for n in cells.shape)] = cells
        x, y, z = big.shape
        return full.reshape(x, 2, y, 2, z, 2).any(axis=(1, 3, 5))

    def ends(nodes, *more):
        """Each node's place on the big grid: itself or, in between, all it lies between, with its part of each."""
        at = np.array(np.unravel_index(nodes, grid.node_shape))
        out, share = [], []
        for corner in fem.CORNERS:
            here = np.where(corner[:, None], (at + 1) // 2, at // 2)
            fits = ~((corner[:, None] == 1) & (at % 2 == 0)).any(axis=0)
            out.append(np.ravel_multi_index(tuple(np.minimum(here, np.array(big.shape)[:, None])), big.node_shape))
            share.append(np.where(fits, 0.5 ** (at % 2).sum(axis=0), 0.0))
        out, share = np.concatenate(out), np.concatenate(share)
        used = share > 0
        return (out[used], share[used], *(np.concatenate([m] * 8)[used] for m in more))

    cases = []
    for case in problem.cases:
        nodes, share, forces = ends(case.nodes, case.forces)
        held, _share, axes, moved = ends(case.held, case.axes, case.moved)
        new = Case(case.name, case.weight, nodes, forces * share[:, None], held, axes, moved, case.pull)
        guided, _share, along = ends(case.guided, case.along)
        cases.append(new.guide(guided, along) if len(guided) else new)
    keep = some(problem.keep)
    return Problem(big, some(problem.design), keep, problem.e, problem.nu, problem.density, problem.yield_, cases)


def _start(problem, options, tuning, progress):
    """(numbers from a run on bigger cubes, or None; its history)."""
    grid = problem.grid
    if tuning.start is not None or problem.solid.sum() <= tuning.big or min(grid.shape) < 4:
        return tuning.start, [], 0.0
    small = _halved(problem)
    more = copy.copy(tuning)
    more.radius = max(_radius(options, grid, tuning) / 2, 1.2)
    more.sharp, more.refine = tuple(tuning.sharp[:-1]), tuple(tuning.refine[:-1])
    ask = copy.copy(options)
    ask.mass = None
    share = _target(problem, options) / problem.solid.sum()
    ask.part = min(max(share, 1.05 * small.keep.sum() / small.solid.sum()), 1.0)
    if options.planes is None and any(options.mirror):
        ask.planes = tuple(_middle(grid, problem.design))
    try:
        loads = Loads(small, fem.Brick(problem.nu, tuning.brick))
        out = _rounds(small, ask, more, loads, lambda f, w, d: progress is None or progress(0.4 * f, w, d))
    except TooLittle:
        raise
    except VoxelError:
        return None, [], 0.0
    x = np.where(out.chain.keep, 1.0, out.x)
    for axis in range(3):
        x = np.repeat(x, 2, axis=axis)
    x = scipy.ndimage.uniform_filter(x, 3, mode="nearest")
    return x[tuple(slice(0, n) for n in grid.shape)], out.history, out.least


def _stiffest(problem, options, tuning, loads, progress):
    """One run; when it ends in a poor shape (ribs far too thin, or far softer than so much material can be) once more with
    ribs as thin as the cubes can show (if nobody said how thin), then once more slowly. The best of them."""
    step = problem.grid.step
    asked = options.thinnest or tuning.radius
    kept_share = float(problem.keep.sum() / max(problem.solid.sum(), 1))
    best, bad, failed, finer = None, 0.0, None, False
    at = 0.0  # (the bar of progress goes on where it stood)

    def tell(fraction, words, density):
        nonlocal at
        at = max(at, fraction if best is None and failed is None else 0.97)
        return progress is None or progress(at, words, density)

    def run(ask, more):
        nonlocal best, bad, failed
        try:
            out = _rounds(problem, ask, more, loads, tell)
            result = _finish(problem, ask, more, loads, out)
        except TooLittle as error:
            failed = failed or error
            return None
        soft = _softness(result, out.least, tuning, kept_share)
        if best is None or result.compliance < best.compliance:
            best, bad = result, soft
        return result

    first = copy.copy(tuning)
    first.hopeless = 0.0 if asked else tuning.hopeless
    result = run(options, first)
    more = copy.copy(tuning)
    more.hopeless = 0.0
    ask = options
    usual = tuning.usual * (0.6 if options.make else 1.0)
    if not asked and (result is None or bad > 1 or result.thin > 0.2 or (_worth(result, kept_share) or usual) < usual):
        thin = copy.copy(options)
        thin.thinnest = FEWEST * step
        kept, was, good = best, bad, best is not None and bad <= 1 and best.thin <= 0.2
        best, bad = None, 0.0
        second = run(thin, more)
        # thinner ribs than usual have to be worth it, unless the first try was no good at all
        if second is None or (kept is not None and kept.thin <= 0.2 and second.compliance > (0.85 if good else 1) * kept.compliance):
            best, bad = kept, was
        else:
            finer, ask = True, thin
    if best is None or bad > 1:
        more.stage, more.move = tuning.stage * 5 // 3, tuning.move / 2
        if problem.solid.sum() < 4 * tuning.big:
            more.big = 10**9  # another way in: not from bigger cubes
        slow = run(ask, more)
        finer = finer or (ask is not options and slow is not None and best is slow)
    if best is None:
        if options.thinnest and options.thinnest > 2.5 * step:
            share = _target(problem, options) / problem.solid.sum()
            raise TooLittle(
                f"Ribs {options.thinnest:.3g} mm thick cannot join the loads with the constraints when only {share * 100:.3g} % "
                f"stays: {_advice(problem, options)}"
            ) from failed
        raise TooLittle(
            f"{_target(problem, options) / problem.solid.sum() * 100:.3g} % of the material is too little to carry the load, even with "
            f"ribs of two cubes ({FEWEST * step:.2g} mm), the thinnest these cubes can show: let more stay, or use smaller cubes."
        ) from failed
    if finer:
        best.notes.append(_two_cubes(step))
    if bad > 1:
        best.met = False
        advice = (
            _advice(problem, options)
            if options.thinnest and options.thinnest > 2.5 * step
            else "let more material stay, or use smaller cubes."
        )
        best.notes.append(
            f"This shape is poor: {best.part * 100:.3g} % of the material carries only {best.full / best.compliance * 100:.2g} % of "
            f"the load that the whole part does at the same movement. To do better, {advice}"
        )
    return best


def _worth(result, kept):
    """The efficiency without the kept areas, `kept` of the whole: they may be there for another reason than the load."""
    return result.efficiency * result.part / max(result.part - kept, 0.1 * result.part) if result.efficiency else None


def _softness(result, least, tuning, kept=0.0):
    """How bad a shape is; over 1 is poor. Three signs: far softer than usual for its weight, far softer than its own first,
    soft stage, and a judged part that has come apart."""
    if not tuning.weak or not result.compliance > 0:
        return 0.0
    worth = _worth(result, kept)
    signs = [tuning.poor / worth if worth else 0.0]
    if least > 0:
        signs.append(result.compliance / least / tuning.weak)
    if result.history and tuning.erode:
        signs.append(result.history[-1][1] / result.compliance / tuning.lost)
    return max(signs)


def _two_cubes(step):
    return (
        f"The ribs are only about two cubes ({FEWEST * step:.2g} mm) thick: thicker ones would make a much softer part of so "
        f"little material. Cubes of {step * 2 / 3:.2g} mm show them better."
    )


def _advice(problem, options):
    share = _target(problem, options) / problem.solid.sum()
    return (
        f"allow ribs of about {max(options.thinnest * 0.65, 2 * problem.grid.step):.2g} mm, or let about "
        f"{min(share * 160, 100):.0f} % stay."
    )


class _Run:
    """What _rounds hands over."""


def _rounds(problem, options, tuning, loads, progress):
    out = _Run()
    target = _target(problem, options)
    grid = problem.grid
    whole = float(problem.solid.sum())
    design, keep = problem.design, problem.keep
    kept = float(keep.sum())
    radius = _radius(options, grid, tuning)
    mirrors = Mirrors(grid, design, options.mirror, options.planes)
    touched = np.unique(np.concatenate([np.concatenate([c.nodes, c.held, c.guided]) for c in problem.cases]).astype(int))
    blur = Blur(problem.solid, radius, tuning.edge, touched)
    blur.weight = np.where(design, mirrors.even(blur.weight), blur.weight)
    chain = Chain(design, keep, mirrors, blur, _made(options, problem))
    notes = []

    full = loads.solve(np.where(problem.solid, 1.0, 0.0), tuning)[0]
    even = float(np.clip((target - kept) / max(design.sum(), 1), 0.0, 1.0))
    begin, history, least = _start(problem, options, tuning, progress)
    before = 0.4 if history else 0.0
    if begin is not None:
        x = np.where(design, np.clip(begin, 0, 1), 0.0)
    else:
        x = np.where(design, even, 0.0)
        if options.seed:
            noise = np.random.default_rng(options.seed).standard_normal(grid.shape)
            noise = scipy.ndimage.gaussian_filter(noise, 2 * radius)
            noise /= max(noise[design].std(), 1e-12)
            x = np.where(design, np.clip(even * (1 + 0.35 * noise), 0.01, 1), 0.0)
    x = chain.even(x)

    stages = list(tuning.refine if history else tuning.sharp)
    each = tuning.stage
    most = len(history) + each * len(stages)
    if options.rounds:
        left = max(options.rounds - len(history), options.rounds // 3, 1)
        stages = stages[-left:]
        each = -(-left // len(stages))
        most = len(history) + left
    scale = 0.0
    calm = 0
    sharp = 0.0
    for stage, now in enumerate(stages):
        if tuning.join and now and stage and stage == max(len(stages) - 2, 1):
            _join(problem, chain, x, sharp, radius, notes)
        sharp = now
        step_back = None
        move = tuning.move
        early = stage if begin is None else len(tuning.powers) + len(tuning.thin)
        inside = copy.copy(tuning)
        inside.power = tuning.powers[early] if early < len(tuning.powers) else tuning.power
        thinner = tuning.erode * (tuning.thin[early] if early < len(tuning.thin) else 1.0)
        for turn in range(each):
            if len(history) >= most:
                break
            blurred = chain.blurred(x)
            # a cut at 0.5 kills every bar that is not yet full, and it does not come back: so at first the cut is where
            # the share comes out right
            slack = tuning.slack * (1 - stage / max(len(stages) - 1, 1))
            at = _cut(chain, blurred, sharp, target, 0.5 - slack, 0.5) if sharp and slack else 0.5
            part = chain.part(blurred, at, sharp)
            judged = chain.part(blurred, at + thinner, sharp) if thinner and sharp else part
            value, slope, _each, _moves = loads.solve(judged.density, inside)
            share = float(part.density.sum())
            merit = value * max(share / target, 1.0) ** 2 if value > 0 else value
            if turn and step_back is not None and merit > step_back[0] + 0.05 * abs(step_back[0]) and move > 0.03:
                # worse than before: half the step from there
                move /= 2
                _merit, last, slope, cost, share_then = step_back
                new = chain.even(np.where(chain.design, better(last, slope, cost, target, share_then, move, chain.design), 0))
            else:
                slope = chain.back(judged.back(slope))
                scale = scale or abs(value) or 1.0
                slope /= scale
                cost = chain.back(part.back(np.ones_like(x)))
                step_back = merit, x, slope, cost, share
                new = chain.even(np.where(chain.design, better(x, slope, cost, target, share, move, chain.design), 0))
                move = min(move * 1.2, tuning.move)
            change = float(np.abs(new - x).max())
            still = turn and abs(value - history[-1][1]) < tuning.settled * abs(value) and abs(share - target) < 0.01 * target
            calm = calm + 1 if still else 0
            history.append((len(history) + 1, value, share / whole, change))
            x = new
            _tell(
                progress, before + (0.97 - before) * (stage + (turn + 1) / each) / len(stages),
                f"Round {len(history)}: {share / whole * 100:.1f} % of the material",
                part.density.astype(np.float32),
            )
            if tuning.settled and (calm >= 2 or change < 1e-3):
                calm = 0
                break
        if begin is None and stage == 0 and inside.power < 2 and len(stages) > 4:
            least = history[-1][1]
        elif tuning.hopeless and least > 0 and stage == 3 and history[-1][1] > tuning.hopeless * least:
            raise TooLittle("Ribs this thick cannot carry the load with so little material.")
    out.chain, out.x, out.sharp, out.radius, out.target = chain, x, sharp, radius, target
    out.full, out.history, out.notes, out.least = full, history, notes, least
    return out


def _cut(chain, blurred, sharp, target, low, high, turns=8):
    """The cut between low and high at which the share is right, or the nearest end."""
    if chain.part(blurred, high, sharp).density.sum() >= target:
        return high
    if chain.part(blurred, low, sharp).density.sum() <= target:
        return low
    for _ in range(turns):
        at = (low + high) / 2
        if chain.part(blurred, at, sharp).density.sum() > target:
            low = at
        else:
            high = at
    return (low + high) / 2


def _join(problem, chain, x, sharp, radius, notes):
    blurred = chain.blurred(x)
    density = chain.part(blurred, 0.5, max(sharp, 8.0)).density
    ribs, joined = _ribs(problem, blurred, density, radius)
    if not joined:
        return
    ribs = chain.mirrors.even(ribs.astype(float)) > 0
    chain.keep = chain.keep | ribs
    chain.design = chain.design & ~ribs
    notes.append(
        "One area to keep carries no load; a rib joins it with the rest."
        if joined == 1
        else f"{joined} areas to keep carry no load; ribs join them with the rest."
    )


def _finish(problem, options, tuning, loads, out):
    """The step cut where the share is exactly right, loose bits away, then judged once more."""
    chain, x, sharp, radius, target, notes = out.chain, out.x, out.sharp, out.radius, out.target, out.notes
    whole = float(problem.solid.sum())
    blurred = chain.blurred(x)
    density = chain.part(blurred, _cut(chain, blurred, sharp, target, 0.02, 0.98, 30) if sharp else 0.5, sharp).density
    met = True
    if sharp:
        density = np.where(density < 1e-3, 0.0, np.where(density > 0.999, 1.0, density))
        main, joined = _carrying(problem, density)
        if not joined:
            raise TooLittle(
                "This little material cannot join the loads with the constraints: let more stay, or allow "
                "thinner ribs."
            )
        if tuning.join:
            ribs, orphans = _ribs(problem, blurred, density, radius)
            if orphans:
                ribs = chain.mirrors.even(ribs.astype(float)) > 0
                density = np.where(ribs, 1.0, density)
                main, joined = _carrying(problem, density)
        labels, _count = _pieces(density)
        home = np.unique(labels[main])
        loose = (labels > 0) & ~np.isin(labels, home)
        # the soft edge of the piece stays, the rest goes
        near = scipy.ndimage.binary_dilation((labels > 0) & ~loose, np.ones((3, 3, 3)))
        density = np.where(near & ~loose, density, 0.0)
        if (loose & problem.keep).any():
            met = False
            density = np.where(problem.keep, 1.0, density)
            notes.append("An area to keep hangs on nothing: there is no material between it and the rest.")
        elif len(home) > 1:
            notes.append("The loads are carried by separate pieces that do not touch.")
    value, _slope, _each, moves = loads.solve(density, tuning, min(tuning.tolerance, 1e-6))
    share = float(density.sum())
    stress = fem.von_mises(problem, density, moves, loads.brick)
    highest = fem.highest(stress, density)
    if abs(share - target) > 0.02 * target:
        met = False
        notes.append(
            f"{share / whole * 100:.3g} % of the material stayed, not the {target / whole * 100:.3g} % asked for."
        )
    across = _across(options, problem.grid)
    free = np.where(problem.keep, 0.0, density)  # (a kept plate may be as thin as it likes)
    thin = thinner(free, across) if sharp and not tuning.radius and thick(problem.solid).any() else 0.0
    if thin > 0.05:
        met = met and thin < 0.2
        size = problem.grid.step
        notes.append(
            f"{thin * 100:.0f} % of the shape is thinner than {across * size:.3g} mm: let more material stay, or use cubes "
            f"smaller than {size:.3g} mm."
        )
    if options.make and sharp:
        from . import shape_make_core

        found = shape_make_core.broken(options.make, problem, density)
        places = int(found["cells"].sum()) - found["kept"]
        if places > 0.01 * (density >= 0.5).sum():
            met = False
            notes.append(f"{places} cubes cannot be made the way asked for (the kept areas and their sides not counted).")
    return Result(
        density.astype(np.float32), out.history, value, share / whole, stress, full=out.full,
        mass=share * problem.grid.cell_volume * problem.density, highest=highest,
        safety=problem.yield_ / highest if problem.yield_ and highest > 0 else None,
        movement=loads.furthest(moves), met=met, notes=notes, thin=thin,
    )
