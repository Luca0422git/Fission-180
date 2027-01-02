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
from .i18n import tjoin, tr, trn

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


PLATE = 8  # cubes: a part mostly thinner than this does not start on bigger cubes
MOST = 4_000_000  # cells of the grid: more does not fit an ordinary computer (about 1 kB each)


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
        self.poor = 0.35  # Result.efficiency under this
        self.sag = 0.5  # the same under own weight alone, as _softness counts it. By hand, on five steel bars: a solid
        # bar of the same weight 0.02 to 0.31, a truss mostly 0.5 to 1.2, one in two steps 0.5 to 1.3, a deep plate 0.8 to 1
        self.usual = 1.0  # and under this thinner ribs are tried too, if nobody said how thin
        self.hopeless = 20.0  # and so many times while the step is still soft: not worth going on. 0 = go on always
        self.thin = (1.0,)  # and what part of `erode` is taken off in them
        self.edge = 0.5  # how much of the emptiness beyond the edge of the part counts in the blur (see Blur)
        self.erode = 0.2  # the judged part is cut at 0.5 + this; 0 = the part itself
        self.sharp = (1.0, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0)  # steepness, one stage after the other; 0 = no step at all
        self.slack = 0.3  # the cut may be this much under 0.5 in the first stage (less and less, 0 in the last one)
        self.stage = 10  # rounds in each stage at most (Options.rounds shares them out evenly)
        self.settled = 0.002  # a stage ends when the goal changed less than this part of itself twice in a row; 0 = never
        self.move = 0.1  # the most a number changes in one round
        self.tolerance = 3e-3  # of the forces left over in each round (the last look is finer)
        self.big = 20000  # more cells than this start on a grid of cubes twice as big
        self.refine = (8.0, 32.0)  # and then go on with this steepness
        self.join = True  # kept areas nothing is attached to get a rib
        self.start = None  # cells to start from; set by the engine itself between two tries of the goal "light"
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

    whole = 0.84  # what a full part counts at least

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
            # (a plate thinner than the blur is wide is mostly edge: the whole part must still count as nearly full)
            weight = np.where(cells, np.minimum(weight + edge * np.maximum(out, 0), weight / self.whole), 0.0)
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
    return f"“{case.name}”" if case.name else tr("load case {number}", number=n + 1)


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
    """How a piece held at `points` along the unit vectors `along` can still move: None, "loose", or ("slide" or "turn", an axis)."""
    if not len(points):
        return "loose"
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
        return "slide", "XYZ"[int(np.argmax(np.abs(slide[:3])))]
    return "turn", "XYZ"[int(np.argmax(np.abs(loose[3:, 0])))]


class Loads:
    """The load cases on the grid, checked; the solvers, one for each different set of supports."""

    def __init__(self, problem, brick, threads=None):
        self.problem = problem
        grid = problem.grid
        _some(problem)
        if problem.solid.size > MOST:
            raise VoxelError(
                trn(
                    "{n} million cube is too many (the most is {most} million): use bigger ones.",
                    "{n} million cubes are too many (the most is {most} million): use bigger ones.",
                    problem.solid.size / 1e6, n=f"{problem.solid.size / 1e6:.3g}", most=f"{MOST / 1e6:.3g}",
                )
            )
        if not problem.e > 0:
            raise VoxelError(tr("The material needs a stiffness (Young's modulus) of more than 0."))
        if not problem.cases:
            raise VoxelError(tr("There is no load case: add a load and a constraint."))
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
        self.left = 0.0  # of the forces, in the last solve: how far it was from settled
        self.last = [None] * len(problem.cases)
        weights = np.array([c.weight for c in problem.cases])
        self.weights = weights / weights.sum()
        self.pulls = [c.pull if np.any(c.pull) else None for c in problem.cases]

    @staticmethod
    def _check(problem, pieces, case, n):
        grid = problem.grid
        for nodes in (case.nodes, case.held, case.guided):
            if len(nodes) and (nodes.min() < 0 or nodes.max() >= grid.node_count):
                raise VoxelError("A load or a constraint lies outside the grid.")  # no-tr
        if not all(np.isfinite(v).all() for v in (case.forces, case.moved, case.pull)):
            raise VoxelError(tr("A load in {case} is not a number.", case=_name(case, n)))
        pushed = np.abs(case.forces).sum(axis=1) > 0
        gives = bool((case.axes & (case.moved != 0)).any())
        if not pushed.any() and not gives and not np.any(case.pull):
            raise VoxelError(tr("Nothing pushes in {case}: its load is 0.", case=_name(case, n)))
        if not case.axes.any() and not len(case.guided):
            raise VoxelError(tr("Nothing is held in {case}: add a constraint.", case=_name(case, n)))
        loaded = _touching(grid, pieces, case.nodes[pushed])
        if len(loaded) and (loaded.max(axis=1) == 0).any():
            raise VoxelError(tr("A load in {case} acts where there is no material.", case=_name(case, n)))
        for nodes in (case.held[case.axes.any(axis=1)], case.guided):
            for mine in _patches(grid, nodes):
                if not _touching(grid, pieces, nodes[mine]).any():
                    raise VoxelError(tr("A constraint in {case} acts where there is no material.", case=_name(case, n)))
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
            need |= set(range(1, int(pieces.max()) + 1))
        for piece in sorted(need):
            mine = (around == piece).any(axis=1)
            why = _freedom(points[mine], along[mine])
            if why == "loose" and not (loaded == piece).any():
                raise VoxelError(
                    tr("A loose piece of the part falls in {case}: its own weight pulls it and nothing holds it.", case=_name(case, n))
                )
            if why == "loose":
                raise VoxelError(
                    tr("The load in {case} cannot reach a constraint: the material between them has a gap.", case=_name(case, n))
                )
            if why:
                if why[0] == "slide":
                    raise VoxelError(tr("The part is not held firmly in {case}: it can still slide along {axis}. Add a constraint.", case=_name(case, n), axis=why[1]))
                raise VoxelError(tr("The part is not held firmly in {case}: it can still turn around {axis}. Add a constraint.", case=_name(case, n), axis=why[1]))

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
        self.left = 0.0
        for n in range(len(p.cases)):
            solver = self.solvers[self.which[n]]
            f = self.force(n, density)
            u = solver.solve(f, self.last[n], self.moved[n], tolerance or tuning.tolerance)
            self.last[n] = u
            self.left = max(self.left, solver.left)
            energy = solver.bricks.energy(u) * p.grid.step
            worth = -p.e * (1 - tuning.empty) * power * density ** (power - 1) * energy
            # force times movement, less what the given movements take: 2 f.u - u'Ku
            counts = stiff if solver.bare is None else np.where(solver.bare, stiff, 0.0)
            value = 2 * fem.dot(f, u) - float((counts * energy).sum()) - self._sprung(solver, u)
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

    def heavy(self, moves, value):
        """0..1: how much of the goal of the whole part, `value`, its own weight makes."""
        if value <= 0 or not any(p is not None for p in self.pulls):
            return 0.0
        solid = self.problem.solid
        own = sum(w * float(self._weigh(u, p)[solid].sum()) for w, u, p in zip(self.weights, moves, self.pulls) if p is not None)
        return min(max(own / value, 0.0), 1.0)

    @staticmethod
    def _sprung(solver, u):
        if solver.springs is None:
            return 0.0
        nodes, blocks = solver.springs
        v = u.reshape(3, -1)[:, nodes]
        return float(np.einsum("am,mab,bm->", v, blocks, v))

    def furthest(self, moves, density):
        """mm: the furthest any loaded node moves; own weight loads every bit of the part."""
        most = 0.0
        for case, u in zip(self.problem.cases, moves):
            nodes = case.nodes[np.abs(case.forces).sum(axis=1) > 0]
            if np.any(case.pull):
                nodes = np.flatnonzero(self.problem.grid.touched(density >= 0.5))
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
    if options.mass is not None:
        cells = options.mass / (problem.density * problem.grid.cell_volume)
        said = f"{options.mass * 1e6:.4g} g"
    else:
        cells = (options.part or 0) * whole
        said = f"{(options.part or 0) * 100:.3g} %"
    if not cells > 0:
        raise VoxelError(tr("Say how much material may stay: more than 0."))
    kept = float(problem.keep.sum())
    if cells > whole * (1 + 1e-9):
        raise VoxelError(tr("The whole part weighs less than the {weight} asked for.", weight=said))
    if cells < kept * 1.02 and problem.design.any():
        raise VoxelError(
            tr("The areas to keep are already {share} % of the part: ask for more than that, "
               "or keep less.", share=f"{kept / whole * 100:.3g}")
        )
    return cells


def _pieces(density, level=0.5):
    return scipy.ndimage.label(density >= level)


def _patches(grid, nodes):
    """The groups of nodes that lie together, each as places in `nodes`."""
    if not len(nodes):
        return []
    here = np.zeros(grid.node_shape, bool)
    here.reshape(-1)[nodes] = True
    labels, count = scipy.ndimage.label(here, np.ones((3, 3, 3)))
    which = labels.reshape(-1)[nodes]
    return [np.flatnonzero(which == n) for n in range(1, count + 1)]


SMALL = 0.01  # of the forces of the biggest load case: so small a load is worth nothing to the goal, and a rib is enough


def _carrying(problem, density):
    """(bool cells: the pieces that carry something: they touch a load and a constraint; one bool: the loads hang together
    with a constraint, but for a small part of them; bool cells: around the loads that do not)."""
    labels, count = _pieces(density)
    lost = np.zeros(density.shape, bool)
    if not count:
        return lost.copy(), False, lost
    carry = np.zeros(count + 1, bool)
    joined = True
    most = max(float(np.sqrt((case.forces**2).sum(axis=1)).sum()) for case in problem.cases)
    for case in problem.cases:
        held = np.concatenate([case.held[case.axes.any(axis=1)], case.guided])
        at_held = np.zeros(count + 1, bool)
        at_held[np.unique(_touching(problem.grid, labels, held))] = True
        at_held[0] = False
        size = np.sqrt((case.forces**2).sum(axis=1))
        pushed = case.nodes[size > 0]
        size = size[size > 0]
        if len(pushed):
            loaded = _touching(problem.grid, labels, pushed)
            good = at_held[loaded]
            carry[np.unique(loaded[good])] = True
            alone = 0.0
            for mine in _patches(problem.grid, pushed):
                if good[mine].any(axis=1).mean() <= 0.5:
                    alone += size[mine].sum()
                    at = np.array(np.unravel_index(pushed[mine], problem.grid.node_shape))
                    for corner in fem.CORNERS:
                        cell = at - corner[:, None]
                        cell = cell[:, ((cell >= 0) & (cell < np.array(density.shape)[:, None])).all(axis=0)]
                        lost[tuple(cell)] = True
            joined &= bool(alone <= max(size.sum() / 3, SMALL * most))
        else:
            sizes = np.bincount(labels.reshape(-1), minlength=count + 1) * at_held
            carry[np.argmax(sizes)] = True
            joined &= bool(sizes.any())
    carry[0] = False
    return carry[labels], joined, lost & problem.solid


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


def _ribs(problem, blurred, density, width, loads_too=True):
    """Cells that join every kept area (and every carrying piece, and every load that lost its material) with the biggest
    piece: the way of the most material through design cells, `width` cells thick. bool cells, and how many kept areas that
    carry nothing and how many loads it joined."""
    main, joined, lost = _carrying(problem, density)
    lost = lost & (joined and loads_too)  # (a big load that came apart is no matter of a rib)
    labels, count = _pieces(np.where(problem.keep | lost, 1.0, density))
    ribs = np.zeros(density.shape, bool)
    wanted = np.unique(labels[(problem.keep | main | lost) & (labels > 0)])
    if len(wanted) < 2:
        return lost & problem.design, 0, 0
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
    joined, loads = 0, 0
    with_load = np.unique(labels[lost])
    touched = np.concatenate([np.concatenate([c.nodes, c.held, c.guided]) for c in problem.cases]).astype(int)
    busy = np.unique(_touching(problem.grid, labels, touched))
    for piece in wanted:
        if piece == home:
            continue
        at = int(index[labels == piece][0])
        if before[at] < 0:
            continue
        if piece in with_load:
            loads += 1
        elif piece not in busy:
            joined += 1
        while at >= 0:
            flat[where[at]] = True
            at = int(before[at])
    ribs = (ribs & (labels == 0)) | lost
    if ribs.any():
        ribs = scipy.ndimage.distance_transform_edt(~ribs) <= max(width / 2, 1.0)
    return ribs & problem.design, joined, loads


def _joined_words(kept, loads):
    words = []
    if kept:
        words.append(
            trn("One area to keep carries no load; a rib joins it with the rest.", "{n} areas to keep carry no load; ribs join them with the rest.", kept)
        )
    if loads:
        words.append(
            trn("One small load had lost its material; a rib joins it with the rest.", "{n} small loads had lost their material; ribs join them with the rest.", loads)
        )
    return words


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
        raise VoxelError(tr("Shape optimization needs SciPy, which is not here."))
    if options.goal not in (STIFF, LIGHT):
        raise VoxelError(f"The goal is {STIFF} or {LIGHT}.")  # no-tr
    _some(problem)
    options = copy.copy(options)
    options.planes = _planes(problem, options)
    problem, crumbs = _without_crumbs(problem)
    try:
        result = _asked(problem, options, tuning, progress)
    except MemoryError:
        raise VoxelError(tr("There is not enough memory for so many cubes: use bigger ones.")) from None
    if crumbs:
        result.notes.append(trn(
            "A loose bit that nothing holds ({n} cube) was left out.",
            "Loose bits that nothing holds ({n} cubes) were left out.",
            crumbs,
        ))
    return result


def _asked(problem, options, tuning, progress):
    if options.goal == LIGHT:
        if not problem.yield_:
            raise VoxelError(tr("The lightest part needs a material with a yield strength."))
        if not options.safety > 0:
            raise VoxelError(tr("The safety factor has to be more than 0."))
        return _lightest(problem, options, tuning, progress)
    _target(problem, options)
    loads = Loads(problem, fem.Brick(problem.nu, tuning.brick))
    if not problem.design.any():
        whole = _whole_part(problem, options, tuning, loads)
        whole.notes.append(ALL_KEPT)
        share = _target(problem, options) / problem.solid.sum()
        if share < 0.98:
            whole.met = False
            whole.notes.append(tr("So it is not the {share} % asked for.", share=f"{share * 100:.3g}"))
        return whole
    return _stiffest(problem, options, tuning, loads, progress)


ALL_KEPT = tr("All of the part is an area to keep: there is nothing to take away.")


def _some(problem):
    if not problem.solid.any():
        raise VoxelError(tr("There is no material to work on: the part has no cells at this size."))


def _without_crumbs(problem):
    """(the problem without small bits that hang on nothing and would fall by their own weight; how many cells they had)."""
    labels, count = scipy.ndimage.label(problem.solid)
    crumbs = np.zeros(count + 1, bool)
    for case in problem.cases:
        if count > 1 and np.any(case.pull):
            held = np.concatenate([case.held[case.axes.any(axis=1)], case.guided])
            alone = np.ones(count + 1, bool)
            alone[np.unique(_touching(problem.grid, labels, np.concatenate([held, case.nodes])))] = False
            crumbs |= alone
    crumbs[0] = False
    crumbs[np.unique(labels[problem.keep])] = False
    cells = crumbs[labels]
    if not 0 < cells.sum() <= 0.01 * problem.solid.sum():
        return problem, 0
    problem = copy.copy(problem)
    problem.design = problem.design & ~cells
    return problem, int(cells.sum())


def _planes(problem, options):
    """The mirror planes in mm: those asked for, or the middle of the part."""
    if options.planes is None or not any(options.mirror):
        return tuple(_middle(problem.grid, problem.solid))
    where = np.array(np.nonzero(problem.solid))
    low = problem.grid.origin + problem.grid.step * where.min(axis=1)
    high = problem.grid.origin + problem.grid.step * (where.max(axis=1) + 1)
    for a in range(3):
        if options.mirror[a] and not low[a] < options.planes[a] < high[a]:
            raise VoxelError(
                tr("The mirror plane at {axis} = {place} mm lies outside the part ({low} to {high} mm).",
                   axis="XYZ"[a], place=f"{options.planes[a]:.4g}", low=f"{low[a]:.4g}", high=f"{high[a]:.4g}")
            )
    return tuple(options.planes)


def _uneven(problem, options, density, reach):
    """What the mirror planes find different, as sentences, and whether that is the engine's or the way of making's doing
    (more than 1 % of the shape), not that of the part or of a kept area on one side only (and the `reach` cells around it)."""
    full = density >= 0.5
    ours, given = np.zeros(full.shape, bool), np.zeros(full.shape, bool)
    near = problem.keep
    if near.any():
        near = scipy.ndimage.distance_transform_edt(~near) <= reach
    for a in range(3):
        if not options.mirror[a]:
            continue
        twice = round(2 * (options.planes[a] - problem.grid.origin[a]) / problem.grid.step)
        image = twice - 1 - np.arange(full.shape[a])
        inside = (image >= 0) & (image < full.shape[a])

        def other(cells, a=a, image=image, inside=inside):
            found = np.take(cells, np.clip(image, 0, cells.shape[a] - 1), axis=a)
            return found & inside.reshape([-1 if n == a else 1 for n in range(3)])

        missing = full & ~other(full)
        theirs = ~other(problem.solid) | near | other(near)
        given |= missing & theirs
        ours |= missing & ~theirs
    count = max(int(full.sum()), 1)
    notes = []
    bad = ours.sum() > 0.01 * count
    if bad:
        notes.append(
            trn(
                "{n} cube has no twin on the other side of the mirror plane: the way of making does not allow it.",
                "{n} cubes have no twin on the other side of the mirror plane: the way of making does not allow it.",
                int(ours.sum()),
            )
            if options.make else trn(
                "{n} cube has no twin on the other side of the mirror plane.",
                "{n} cubes have no twin on the other side of the mirror plane.",
                int(ours.sum()),
            )
        )
    if given.sum() > 0.01 * count:
        notes.append(
            tr("The part or an area to keep is not the same on both sides of the mirror plane, so {share} % "
               "of the shape is not either.", share=f"{given.sum() / count * 100:.2g}")
        )
    return notes, bad


def _unmakeable(problem, options, density):
    """A sentence when the part breaks the way of making asked for, or None."""
    if not options.make:
        return None
    from . import shape_make_core

    found = shape_make_core.broken(options.make, problem, density)
    places = int(found["cells"].sum()) - found["kept"]
    if places <= 0.01 * (density >= 0.5).sum():
        return None
    return trn(
        "{n} cube cannot be made the way asked for (the kept areas and their sides not counted).",
        "{n} cubes cannot be made the way asked for (the kept areas and their sides not counted).",
        places,
    )


def _whole_part(problem, options, tuning, loads):
    """The Result of leaving everything."""
    density = np.where(problem.solid, 1.0, 0.0)
    value, _slope, _each, moves = loads.solve(density, tuning, 1e-5)
    if loads.left > fem.UNSETTLED:
        raise VoxelError(tr("The calculation of the whole part does not settle: something in it is hardly held."))
    stress = fem.von_mises(problem, density, moves, loads.brick)
    highest = fem.highest(stress, density)
    notes, bad = _uneven(problem, options, density, _radius(options, problem.grid, tuning))
    unmade = _unmakeable(problem, options, density)
    return Result(
        density.astype(np.float32), [], value, 1.0, stress, full=value, mass=problem.mass, highest=highest,
        safety=problem.yield_ / highest if problem.yield_ and highest > 0 else None,
        movement=loads.furthest(moves, density), met=not (bad or unmade), notes=notes + ([unmade] if unmade else []),
    )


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
    full = _whole_part(problem, options, tuning, loads)
    ratio = _strain(problem, options, full)
    ratio_full = ratio

    def too_weak(tried=False):  # (tried: lighter parts too)
        if options.safety * full.highest / problem.yield_ > 1:
            found, wanted = f"{full.safety:.2g}", f"{options.safety:.3g}"
            if tried:
                return VoxelError(tr("Even the whole part only reaches a safety factor of about {found}, not {wanted}: none of the lighter ones tried does better; "
                                     "use a stronger material, a smaller load or more room.", found=found, wanted=wanted))
            return VoxelError(tr("Even the whole part only reaches a safety factor of about {found}, not {wanted}: "
                                 "use a stronger material, a smaller load or more room.", found=found, wanted=wanted))
        found, wanted = f"{full.movement:.3g}", f"{options.movement:.3g}"
        if tried:
            return VoxelError(tr("Even the whole part moves about {found} mm, more than the {wanted} mm allowed: none of the lighter ones tried does better; "
                                 "use a stiffer material, a smaller load or more room.", found=found, wanted=wanted))
        return VoxelError(tr("Even the whole part moves about {found} mm, more than the {wanted} mm allowed: "
                             "use a stiffer material, a smaller load or more room.", found=found, wanted=wanted))

    # (only where own weight pulls can a lighter part do what the whole one cannot)
    if ratio > 1 and not (problem.design.any() and any(np.any(c.pull) for c in problem.cases)):
        raise too_weak()
    if not problem.design.any():
        full.notes.append(ALL_KEPT)
        return full
    least = max(1.05 * float(problem.keep.sum()) / whole, 0.02)
    known = [(1.0, ratio)]  # (share, how near the limit)
    share = max(min(max(ratio**0.8, least, 0.05), 0.9) if ratio <= 1 else 0.6, least)
    best, history = full, []
    turns = 9
    usual = tuning.usual
    start, begun = None, 0.0
    kept_share = _idle(problem)
    fine = bool(options.thinnest or tuning.radius)
    for turn in range(turns):
        ask = copy.copy(options)
        if fine and not (options.thinnest or tuning.radius):
            ask.thinnest, ask.typed = FEWEST * problem.grid.step, False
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
                done + size * fraction,
                tr("Try {number}, {share} % of the material: {doing}", number=turn + 1, share=f"{share * 100:.1f}", doing=words), density
            )

        try:
            run = _rounds(problem, ask, inside, loads, tell)
            result = _finish(problem, ask, inside, loads, run, exact=False)
            poor = _softness(result, run.least, tuning, kept_share, run.heavy) > 1
            if poor and carried_on:
                start = None  # the same share again, from the beginning
                continue
            if not fine and (result.thin > 0.2 or poor or (result.efficiency or usual) < usual):
                fine, start, known = True, None, known[:1]  # thinner ribs, the same share again
                continue
            if poor:
                raise TooLittle("a poor shape")  # no-tr (caught below)
            ratio = _strain(problem, options, result)
            start, begun = np.where(run.chain.keep, 1.0, run.x), result.part
            history += result.history
            known.append((result.part, ratio))
            if ratio <= 1 and (best is full or (result.met, -result.part) > (best.met, -best.part)):
                best = result  # (one that keeps to everything asked for, before a lighter one that does not)
        except VoxelError:  # too little to join anything, or to make a good shape of
            if not fine:
                fine, start, known = True, None, known[:1]
                continue
            result, ratio, start = None, math.inf, None
            known.append((share, ratio))
        if 0.95 <= ratio <= 1 or (ratio <= 1 and share <= least * 1.001):
            break
        good = min((s for s, r in known if r <= 1), default=None)
        if good is None:
            if share <= least * 1.001:
                break
            share = max(0.85 * share, least)
            continue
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
        if not bad < share < good or any(abs(math.log(share / s)) < 0.01 for s, _r in known):  # (not the same again)
            share = math.sqrt(good * max(bad, least / 2))
        share = min(max(share, least), 1.0)
    if best is full and ratio_full > 1:
        raise too_weak(tried=True)
    best.history = [(n + 1, *h[1:]) for n, h in enumerate(history)]
    if fine and best is not full and not (options.thinnest or tuning.radius):
        best.notes.append(_two_cubes(problem.grid.step))
    if best.efficiency and best.efficiency < SOFT:
        best.notes.append(_soft_words(best))
    best.notes.append(
        tr("The least material is an estimate on cubes. A study of the finished body mostly finds more stress (up to 1.5 times "
        "as much in the parts compared), so check it before you rely on it.")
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
    if thinner(problem.solid, PLATE) > 0.5:
        return None, [], 0.0  # a plate has too few of the bigger cubes across it to show a rib: it ended three times softer
    small = _halved(problem)
    more = copy.copy(tuning)
    more.radius = max(_radius(options, grid, tuning) / 2, 1.2)
    more.sharp, more.refine = tuple(tuning.sharp[:-1]), tuple(tuning.refine[:-1])
    ask = copy.copy(options)
    ask.mass = None
    share = _target(problem, options) / problem.solid.sum()
    ask.part = min(max(share, 1.05 * small.keep.sum() / small.solid.sum()), 1.0)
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
    kept_share = _idle(problem)
    best, bad, failed, finer = None, 0.0, None, False
    heavy = 0.0
    at = 0.0  # (the bar of progress goes on where it stood)

    def tell(fraction, words, density):
        nonlocal at
        at = max(at, fraction if best is None and failed is None else 0.97)
        return progress is None or progress(at, words, density)

    def run(ask, more):
        nonlocal best, bad, failed, heavy
        try:
            out = _rounds(problem, ask, more, loads, tell)
            result = _finish(problem, ask, more, loads, out)
        except TooLittle as error:
            failed = failed or error
            return None
        heavy = out.heavy
        soft = _softness(result, out.least, tuning, kept_share, out.heavy)
        if best is None or result.compliance < best.compliance:
            best, bad = result, soft
        return result

    # always from the beginning: carried on from the shape of another weight it ended softer (two bosses, 2026-12-23: 0.32 to
    # 0.61 of efficiency against 0.64)
    tuning = copy.copy(tuning)
    tuning.start = None
    first = copy.copy(tuning)
    first.hopeless = 0.0 if asked else tuning.hopeless
    result = run(options, first)
    more = copy.copy(tuning)
    more.hopeless = 0.0
    ask = options
    usual = tuning.usual
    if not asked and (result is None or bad > 1 or result.thin > 0.2 or (result.efficiency or usual) < usual):
        thin = copy.copy(options)
        thin.thinnest, thin.typed = FEWEST * step, False
        kept, was, good = best, bad, best is not None and bad <= 1 and best.thin <= 0.2
        best, bad = None, 0.0
        if problem.solid.sum() < 4 * tuning.big:
            more.big = 10**9  # another way in: not from bigger cubes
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
                tr("Ribs {thickness} mm thick cannot join the loads with the constraints when only {share} % "
                   "stays: allow ribs of about {thinner} mm, or let about {more} % stay.",
                   thickness=f"{options.thinnest:.3g}", share=f"{share * 100:.3g}", **_advice(problem, options))
            ) from failed
        raise TooLittle(
            tr("{share} % of the material is too little to carry the load, even with "
               "ribs of two cubes ({thickness} mm), the thinnest these cubes can show: let more stay, or use smaller cubes.",
               share=f"{_target(problem, options) / problem.solid.sum() * 100:.3g}", thickness=f"{FEWEST * step:.2g}")
        ) from failed
    if finer:
        best.notes.append(_two_cubes(step))
    if bad > 1:
        best.met, best.only_thin = False, False
        advice = (
            tr("To do better, allow ribs of about {thinner} mm, or let about {more} % stay.", **_advice(problem, options))
            if options.thinnest and options.thinnest > 2.5 * step
            else tr("To do better, let more material stay, or use smaller cubes.")
        )
        best.notes.insert(
            0,
            tjoin(" ", [
                tr("This shape is poor: under its own weight it gives far more than {share} % of the material has to.", share=f"{best.part * 100:.3g}")
                if heavy > 0.5
                else tr("This shape is poor: {share} % of the material carries only {load} % of "
                        "the load that the whole part does at the same movement.", share=f"{best.part * 100:.3g}", load=f"{best.full / best.compliance * 100:.2g}"),
                advice]),
        )
    elif best.efficiency and best.efficiency < SOFT:
        best.notes.append(_soft_words(best))
    return best


SOFT = 0.9  # an efficiency under this gets a sentence


def _soft_words(result):
    return (
        tr("For its weight this part is {share} % softer than the whole one: so little material makes "
           "ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.",
           share=f"{(1 - result.efficiency) * 100:.0f}")
    )


def _idle(problem):
    """The share of the whole that kept areas take up which no load and no constraint touches: they are there for another
    reason, and a part is not to blame for their weight."""
    labels, count = scipy.ndimage.label(problem.keep)
    if not count:
        return 0.0
    cells = np.pad(labels, 1)
    busy = set()
    for case in problem.cases:
        for nodes in (case.nodes, case.held, case.guided):
            i, j, k = np.unravel_index(np.asarray(nodes, int), problem.grid.node_shape)
            for a, b, c in np.ndindex(2, 2, 2):
                busy.update(np.unique(cells[i + a, j + b, k + c]).tolist())
    sizes = np.bincount(labels.reshape(-1), minlength=count + 1)
    return float(sum(sizes[n] for n in range(1, count + 1) if n not in busy) / max(problem.solid.sum(), 1))


def _worth(result, kept):
    """The efficiency without the idle kept areas, `kept` of the whole."""
    return result.efficiency * result.part / max(result.part - kept, 0.1 * result.part) if result.efficiency else None


def _softness(result, least, tuning, kept=0.0, heavy=0.0):
    """How bad a shape is; over 1 is poor. Three signs: far softer than usual for its weight, far softer than its own first,
    soft stage, and a judged part that has come apart.

    heavy: how much of the whole part's goal its own weight makes (Loads.heavy). Under a load a part of the share s cut
    from the whole one in its width alone has the goal full / s, and that is the efficiency 1. Under its own weight it
    carries less too, and the goal is full * s: the efficiency would read 1 / s^2 for the same plain bar, so that is taken
    off again. The first stage is no yardstick there: material half full weighs less and is hardly softer."""
    if not tuning.weak or not result.compliance > 0:
        return 0.0
    worth = _worth(result, kept)
    if worth:
        worth *= (1 - heavy * (1 - result.part)) ** 2
    poor = tuning.poor + (tuning.sag - tuning.poor) * heavy
    signs = [poor / worth if worth else 0.0]
    if least > 0:
        signs.append(result.compliance / least / tuning.weak * (1 - heavy))
    if result.history and tuning.erode:
        signs.append(result.history[-1][1] / result.compliance / tuning.lost)
    return min(max(signs), 1.0) if worth and worth >= 1 else max(signs)  # (stiffer than usual is never poor)


def _two_cubes(step):
    return (
        tr("The ribs are only about two cubes ({thickness} mm) thick: thicker ones would make a much softer part of so "
           "little material. Cubes of {size} mm show them better.", thickness=f"{FEWEST * step:.2g}", size=f"{step * 2 / 3:.2g}")
    )


def _advice(problem, options):
    share = _target(problem, options) / problem.solid.sum()
    return {"thinner": f"{max(options.thinnest * 0.65, 2 * problem.grid.step):.2g}", "more": f"{min(share * 160, 100):.0f}"}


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

    full, _slope, _each, moves = loads.solve(np.where(problem.solid, 1.0, 0.0), tuning)
    heavy = loads.heavy(moves, full)
    if loads.left > 0.1:
        raise VoxelError(tr("The calculation of the whole part does not settle: something in it is hardly held."))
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
                tr("Round {number}: {share} % of the material", number=len(history), share=f"{share / whole * 100:.1f}"),
                part.density.astype(np.float32),
            )
            if tuning.settled and (calm >= 2 or change < 1e-3):
                calm = 0
                break
        if begin is None and stage == 0 and inside.power < 2 and len(stages) > 4:
            least = history[-1][1]
        elif tuning.hopeless and least > 0 and stage == 3 and history[-1][1] > tuning.hopeless * least:
            raise TooLittle(tr("Ribs this thick cannot carry the load with so little material."))
    out.chain, out.x, out.sharp, out.radius, out.target = chain, x, sharp, radius, target
    out.full, out.heavy, out.history, out.notes, out.least = full, heavy, history, notes, least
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
    ribs, *joined = _ribs(problem, blurred, density, radius, False)
    if not ribs.any():
        return
    ribs = (chain.even(ribs.astype(float)) > 0) & chain.design
    chain.keep = chain.keep | ribs
    chain.design = chain.design & ~ribs
    notes += _joined_words(*joined)


def _finish(problem, options, tuning, loads, out, exact=True):
    """The step cut where the share is exactly right, loose bits away, then judged once more. exact: another share than the
    one asked for is a miss."""
    chain, x, sharp, radius, target, notes = out.chain, out.x, out.sharp, out.radius, out.target, out.notes
    whole = float(problem.solid.sum())
    blurred = chain.blurred(x)
    density = chain.part(blurred, _cut(chain, blurred, sharp, target, 0.02, 0.98, 30) if sharp else 0.5, sharp).density
    missed = []  # a sentence for each thing that was asked for and is not so

    def tidy(density):
        return np.where(density < 1e-3, 0.0, np.where(density > 0.999, 1.0, density))

    if sharp:
        density = tidy(density)
        main, joined, _lost = _carrying(problem, density)
        if not joined:
            raise TooLittle(
                tr("This little material cannot join the loads with the constraints: let more stay, or allow "
                "thinner ribs.")
            )
        if tuning.join:
            ribs, *joined = _ribs(problem, blurred, density, radius)
            if ribs.any():
                ribs = (chain.even(ribs.astype(float)) > 0) & problem.design
                notes += [n for n in _joined_words(*joined) if n not in notes]
                # what they weigh comes off the rest, as long as that holds together
                chain.keep, chain.design = chain.keep | ribs, chain.design & ~ribs
                less = tidy(chain.part(blurred, _cut(chain, blurred, sharp, target, 0.02, 0.98, 30), sharp).density)
                main, joined, lost = _carrying(problem, less)
                density = less if joined and not lost.any() else np.where(ribs, 1.0, density)
                main, _joined, _lost = _carrying(problem, density)
        labels, _count = _pieces(density)
        home = np.unique(labels[main])
        loose = (labels > 0) & ~np.isin(labels, home)
        # the soft edge of the piece stays, the rest goes
        near = scipy.ndimage.binary_dilation((labels > 0) & ~loose, np.ones((3, 3, 3)))
        density = np.where(near & ~loose, density, 0.0)
        if (loose & problem.keep).any():
            density = np.where(problem.keep, 1.0, density)
            missed.append(tr("An area to keep hangs on nothing: there is no material between it and the rest."))
        elif len(home) > 1:
            notes.append(tr("The loads are carried by separate pieces that do not touch."))
    value, _slope, _each, moves = loads.solve(density, tuning, min(tuning.tolerance, 1e-6))
    if loads.left > fem.UNSETTLED:
        missed.append(tr("The calculation of this shape did not settle: its stiffness, movement and stress may be far off."))
    share = float(density.sum())
    stress = fem.von_mises(problem, density, moves, loads.brick)
    highest = fem.highest(stress, density)
    if exact and abs(share - target) > 0.02 * target:
        said = tr("{share} % of the material stayed, not the {wanted} % asked for.", share=f"{share / whole * 100:.3g}", wanted=f"{target / whole * 100:.3g}")
        if share < target and any(np.any(c.pull) for c in problem.cases):
            said = tjoin(" ", [said, tr("More would only add weight to carry.")])
        missed.append(said)
    across = _across(options, problem.grid)
    free = np.where(problem.keep, 0.0, density)  # (a kept plate may be as thin as it likes)
    thin = thinner(free, across) if sharp and not tuning.radius and thick(problem.solid).any() else 0.0
    if thin > 0.05:
        size = problem.grid.step
        (missed if thin >= 0.2 else notes).append(
            tr("{share} % of the shape is thinner than the {wanted} mm its ribs should have: let more material stay, or use cubes "
               "smaller than {size} mm.", share=f"{thin * 100:.0f}", wanted=f"{across * size:.3g}", size=f"{size:.3g}")
        )
    if sharp:
        unmade = _unmakeable(problem, options, density)
        words, uneven = _uneven(problem, options, density, radius)
        (missed if uneven else notes).extend(words)
        missed += [unmade] if unmade else []
    return Result(
        density.astype(np.float32), out.history, value, share / whole, stress, full=out.full,
        mass=share * problem.grid.cell_volume * problem.density, highest=highest,
        safety=problem.yield_ / highest if problem.yield_ and highest > 0 else None,
        movement=loads.furthest(moves, density), met=not missed, notes=missed + notes, thin=thin, only_thin=thin >= 0.2 and len(missed) == 1 and not options.typed,
    )
