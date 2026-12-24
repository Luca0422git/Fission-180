# SPDX-License-Identifier: LGPL-2.1-or-later
"""The engine of Shape Optimization and Generative Design: the grid, the solver on cubes, the optimizer, the ways of
making. Formulas and exact properties here; published results: headless/shape_opt_benchmarks.py.

Needs NumPy and SciPy; where they are not, test_shape_opt_freecad.py runs these tests in FreeCAD's own Python."""

import itertools
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    import numpy as np
except ImportError:
    np = None
try:
    import scipy.ndimage
except ImportError:
    scipy = None

if np is not None:
    from fission180 import shape_make_core as making
    from fission180 import shape_opt_core as opt
    from fission180 import voxel_fem_core as fem
    from fission180.voxel_core import (
        Case, Cut, Grid, Mill, Options, Print, Problem, Stopped, VoxelError, axis_of,
    )


def cantilever(shape=(24, 10, 14), force=(0, 0, -100.0), **more):
    """Held on the left wall, pushed on a small kept block in the middle of the right one."""
    grid = Grid((5, -3, 2), 2.0, shape)
    nx, ny, nz = shape
    keep = np.zeros(shape, bool)
    keep[-2:, ny // 2 - 1 : ny // 2 + 1, nz // 2 - 1 : nz // 2 + 1] = True
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    wall = np.flatnonzero(i == 0)
    tip = np.flatnonzero((i == nx) & (abs(j - ny // 2) <= 1) & (abs(k - nz // 2) <= 1))
    case = Case("tip").push(tip, force).hold(wall)
    return Problem(grid, np.ones(shape, bool), keep, 70000.0, 0.3, 2.7e-9, 250.0, [case], **more)


def bridge():
    """72 x 20 x 28 mm on both lower ends, pushed in the middle of the top."""
    grid = Grid((0, 0, 0), 2.0, (36, 10, 14))
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    ends = np.flatnonzero((k == 0) & ((i <= 2) | (i >= 34)))
    middle = np.flatnonzero((k == 14) & (abs(i - 18) <= 1))
    case = Case("down").hold(ends).push(middle, (0, 0, -1000.0))
    return Problem(grid, np.ones(grid.shape, bool), None, 70000.0, 0.33, 2.7e-9, 240.0, [case])


def bracket():
    """A steel L of 80 x 40 x 80 mm, 20 thick, 8 mm round inside, on four 7 mm bolts; a 12 mm hole is pushed down, and in
    a second case sideways: nearly the cubes that headless/shape_study_check.py's l_bracket gives."""
    grid = Grid((0, 0, 0), 2.5, (32, 16, 32))
    x, y, z = np.moveaxis(grid.centers(), -1, 0)
    box = (x < 20) | (z < 20) | ((x < 28) & (z < 28) & ((x - 28) ** 2 + (z - 28) ** 2 > 50))
    far = np.minimum.reduce([np.hypot(y - a, z - b) for a in (10, 30) for b in (35, 68)])
    hole = np.hypot(x - 65, y - 20)
    bolts, load = (far < 3.5) & (x < 20), (hole < 6) & (z < 20)
    solid = box & ~bolts & ~load
    keep = solid & (((far < 8.6) & (x < 20)) | ((hole < 11) & (z < 20)))

    def rim(air):
        """The nodes between these cells and the material."""
        touch = [np.zeros(grid.node_shape, bool) for _ in range(2)]
        for corner in np.ndindex(2, 2, 2):
            window = tuple(slice(c, c + n) for c, n in zip(corner, grid.node_shape))
            for found, cells in zip(touch, (air, solid)):
                found |= np.pad(cells, 1)[window]
        return np.flatnonzero(touch[0] & touch[1])

    cases = [
        Case(name).hold(rim(bolts)).push(rim(load), force)
        for name, force in (("down", (0, 0, -500.0)), ("sideways", (0, 175.0, 0)))
    ]
    return Problem(grid, solid & ~keep, keep, 210000.0, 0.3, 7.9e-9, 207.0, cases)


def beam(*cases):
    """A steel bar of 400 x 40 x 80 mm on cubes of 10, both ends kept, held at x = 0; each case: ((force), (pull))."""
    grid = Grid((0, 0, 0), 10.0, (40, 4, 8))
    i = np.indices(grid.node_shape)[0].reshape(-1)
    keep = np.zeros(grid.shape, bool)
    keep[:2] = keep[-2:] = True
    made = []
    for force, pull in cases:
        case = Case(pull=pull).hold(np.flatnonzero(i == 0))
        made.append(case.push(np.flatnonzero(i == 40), force) if any(force) else case)
    return Problem(grid, ~keep, keep, 210000.0, 0.3, 7.85e-9, 250.0, made)


@unittest.skipIf(np is None, "NumPy is not here")
class TheGrid(unittest.TestCase):
    def test_places(self):
        grid = Grid((1, 2, 3), 0.5, (2, 3, 4))
        self.assertEqual(grid.node_count, 3 * 4 * 5)
        self.assertEqual(grid.centers()[1, 2, 3].tolist(), [1.75, 3.25, 4.75])
        self.assertEqual(grid.nodes()[grid.node_index([1, 2, 3])].tolist(), [1.5, 3.0, 4.5])
        self.assertEqual(grid.cell_of([1.75, 3.25, 4.75]).tolist(), [1, 2, 3])
        with self.assertRaises(VoxelError):
            grid.node_index([3, 0, 0])
        with self.assertRaises(VoxelError):
            Grid((0, 0, 0), 0, (1, 1, 1))

    def test_a_shared_force_adds_up(self):
        case = Case().push([3, 4, 5], (0, 0, -9), [1, 1, 4]).push([3], (1, 0, 0))
        self.assertEqual(case.forces.sum(axis=0).tolist(), [1, 0, -9])
        self.assertEqual(case.forces[2].tolist(), [0, 0, -6])

    def test_directions(self):
        self.assertEqual(axis_of((0, -3, 0)), (1, -1))
        with self.assertRaises(VoxelError):
            axis_of((1, 1, 0))


@unittest.skipIf(scipy is None, "SciPy is not here")
class TheSolver(unittest.TestCase):
    def test_the_quick_product_is_the_assembled_matrix(self):
        random = np.random.default_rng(0)
        shape, nodes = (3, 4, 5), (4, 5, 6)
        for kind in ("plain", "bending"):
            brick = fem.Brick(0.3, kind)
            bricks = fem.Bricks(shape, brick)
            e, u = random.random(shape), random.random((3, *nodes))
            whole = np.zeros((360, 360))
            for cell in np.ndindex(shape):
                corners = np.ravel_multi_index(tuple((np.array(cell) + fem.CORNERS).T), nodes)
                dof = (3 * corners[:, None] + np.arange(3)).reshape(-1)
                whole[np.ix_(dof, dof)] += e[cell] * brick.matrix
            wanted = np.moveaxis((whole @ np.moveaxis(u, 0, -1).reshape(-1)).reshape(*nodes, 3), -1, 0)
            self.assertLess(abs(bricks.apply(u, e) - wanted).max(), 1e-13)
            self.assertAlmostEqual(float((bricks.energy(u) * e).sum()), float((u * wanted).sum()), 10)
            self.assertLess(abs(bricks.diagonal(e).reshape(-1) - np.diag(whole)[1::3]).max(), 1e-13)

    def test_going_to_the_coarser_grid_is_the_transpose_of_coming_back(self):
        random = np.random.default_rng(1)
        for nodes in ((6, 7, 8), (2, 5, 9)):
            big = tuple(-(-(n - 1) // 2) + 1 for n in nodes)
            a, b = random.random((3, *nodes)), random.random((3, *big))
            self.assertAlmostEqual(float((fem.coarser(a) * b).sum()), float((a * fem.finer(b, nodes)).sum()), 10)

    def test_even_strain_comes_out_exactly(self):
        """The patch test: the outside moved as in a block under even strain, the inside follows, whatever is asked."""
        grid = Grid((0, 0, 0), 0.7, (5, 4, 6))
        strain = np.array([[1.0, 0.3, -0.2], [0.3, -0.5, 0.4], [-0.2, 0.4, 0.8]]) * 1e-3
        wanted = grid.nodes() @ strain
        ijk = np.indices(grid.node_shape).reshape(3, -1).T
        skin = np.flatnonzero(((ijk == 0) | (ijk == np.array(grid.shape))).any(axis=1))
        case = Case(held=skin, moved=wanted[skin])
        problem = Problem(grid, np.ones(grid.shape, bool), e=200000.0, nu=0.3, cases=[case])
        moves, stresses = fem.solve(problem, np.ones(grid.shape), 1e-12)
        self.assertLess(abs(moves[0].reshape(3, -1).T - wanted).max(), 1e-12)
        sigma = 200000 / 1.3 * (strain + 0.3 / 0.4 * np.trace(strain) * np.eye(3))
        away = sigma - np.trace(sigma) / 3 * np.eye(3)
        self.assertLess(abs(stresses[0] - np.sqrt(1.5 * (away**2).sum())).max(), 1e-3)

    def test_a_beam_bends_as_the_formula_says(self):
        """40 x 4 x 4, held at one end: P L^3 / 3 E I + 6 P L / 5 G A, with only 4 cubes across. The ordinary brick is
        several percent too stiff here, that is why it is not used."""
        grid = Grid((0, 0, 0), 1.0, (40, 4, 4))
        i, j, k = np.indices(grid.node_shape).reshape(3, -1)
        end = np.flatnonzero(i == 40)
        share = np.where(np.isin(j[end], (0, 4)), 0.5, 1) * np.where(np.isin(k[end], (0, 4)), 0.5, 1)
        case = Case().push(end, (0, 0, -1.0), share).hold(np.flatnonzero(i == 0), (True, False, False))
        case.hold(np.flatnonzero((i == 0) & (k == 2)), (False, False, True))
        case.hold(np.flatnonzero((i == 0) & (j == 2)), (False, True, False))
        problem = Problem(grid, np.ones(grid.shape, bool), e=1000.0, nu=0.3, cases=[case])
        moves, stresses = fem.solve(problem, np.ones(grid.shape))
        inertia = 4 * 4**3 / 12
        wanted = 40**3 / (3 * 1000 * inertia) + 6 * 40 / (5 * 1000 / 2.6 * 16)
        self.assertAlmostEqual(-moves[0][2].reshape(-1)[end].mean() / wanted, 1, delta=0.01)
        # the stress at the skin 10 from the wall: M z / I (the grid gives the middle of a cube's side)
        self.assertAlmostEqual(stresses[0][10, 1:3, 0].mean() / (29.5 * 2 / inertia), 1, delta=0.02)

    def test_guides_and_given_movements(self):
        """A block pulled by a movement, free to get thinner; and one held by slanted guides instead of the axes."""
        grid = Grid((0, 0, 0), 1.0, (6, 4, 4))
        i, j, k = np.indices(grid.node_shape).reshape(3, -1)
        case = Case().hold(np.flatnonzero(i == 0), (True, False, False)).hold([0], (False, True, True))
        case.hold(np.flatnonzero((i == 0) & (j == 4) & (k == 0)), (False, False, True))
        case.hold(np.flatnonzero(i == 6), (True, False, False), (0.006, 0, 0))
        problem = Problem(grid, np.ones(grid.shape, bool), e=1000.0, nu=0.3, cases=[case])
        _moves, stresses = fem.solve(problem, np.ones(grid.shape))
        self.assertLess(abs(stresses[0] - 1.0).max(), 1e-3)
        r = np.sqrt(0.5)
        wall = np.flatnonzero(i == 0)
        plain = Case().push(np.flatnonzero(i == 6), (3.0, 2.0, 1.0)).hold(wall)
        guided = Case().push(np.flatnonzero(i == 6), (3.0, 2.0, 1.0))
        for way in ((r, r, 0), (r, -r, 0), (0, 0, 2)):
            guided.guide(wall, way)
        one = fem.solve(Problem(grid, np.ones(grid.shape, bool), e=1000.0, cases=[plain]), np.ones(grid.shape))
        two = fem.solve(Problem(grid, np.ones(grid.shape, bool), e=1000.0, cases=[guided]), np.ones(grid.shape))
        self.assertLess(abs(one[0][0] - two[0][0]).max(), 2e-3 * abs(one[0][0]).max())

    def test_own_weight(self):
        """A column under its own weight gets shorter by density g H^2 / 2 E (free to get wider at the foot)."""
        grid = Grid((0, 0, 0), 5.0, (3, 3, 20))
        i, j, k = np.indices(grid.node_shape).reshape(3, -1)
        case = Case(pull=(0, 0, -9810.0)).hold(np.flatnonzero(k == 0), (False, False, True))
        case.hold([grid.node_index([0, 0, 0])]).hold([grid.node_index([3, 0, 0])], (False, True, False))
        problem = Problem(grid, np.ones(grid.shape, bool), e=1000.0, density=7.85e-9, cases=[case])
        moves, _stresses = fem.solve(problem, np.ones(grid.shape))
        wanted = 7.85e-9 * 9810 * 100**2 / 2 / 1000
        self.assertAlmostEqual(-moves[0][2][:, :, -1].mean() / wanted, 1, delta=0.01)

    def test_empty_cells_do_not_slow_it_down(self):
        problem = cantilever((32, 16, 16))
        density = np.zeros(problem.grid.shape)
        density[:, 5:11, 2:6] = density[:, 5:11, 10:14] = density[-4:, 5:11] = 1
        loads = opt.Loads(problem, fem.Brick(0.3))
        loads.solve(density, opt.Tuning(tolerance=1e-6))
        self.assertLess(loads.solvers[0].iterations, 60)


    def test_a_comb_of_thin_bars(self):
        """The coarser grids know nothing of gaps between long thin bars: what they leave over is not passed on."""
        shape = (60, 60, 8)
        grid = Grid((0, 0, 0), 1.0, shape)
        comb = np.zeros(shape)
        for at in range(0, 60, 6):
            comb[at : at + 2, :, 3:5] = 1
        comb[:, :2, 3:5] = 1
        i, j, k = np.indices(grid.node_shape).reshape(3, -1)
        on = grid.touched(comb > 0).reshape(-1)
        tip, wall = np.flatnonzero(on & (j == 60) & (i >= 54)), np.flatnonzero(on & (i == 0))
        problem = Problem(grid, np.ones(shape, bool), e=70000.0, yield_=250.0, cases=[Case().push(tip, (0, 0, -1.0)).hold(wall)])
        loads = opt.Loads(problem, fem.Brick(0.3))
        value, _slope, _each, moves = loads.solve(comb, opt.Tuning(), 1e-6)
        self.assertLess(loads.left, 1e-5)
        solver = loads.solvers[0]
        rest = (loads.forces[0] - solver._apply(moves[0], np.where(comb > 0, solver.e64, 0))) * solver.free64
        self.assertLess(np.sqrt((rest**2).sum() / (loads.forces[0] ** 2).sum()), 1e-5)
        self.assertAlmostEqual(value, float((loads.forces[0] * moves[0]).sum()), delta=1e-4 * value)

    def test_pieces_that_do_not_touch(self):
        """While it looks for a shape the optimizer meets parts with a gap, whose far end hangs on empty cells: that has
        to be solved as well, whatever the part before looked like (it once ended in numbers that are none)."""
        problem = cantilever((40, 16, 24))
        loads = opt.Loads(problem, fem.Brick(0.3))
        random = np.random.default_rng(0)
        for turn in range(3):
            gap, kept = np.zeros(problem.grid.shape), np.zeros(problem.grid.shape)
            gap[:12] = gap[-6:] = 1
            dust = (random.random(problem.grid.shape) > 0.6) * 1.0
            for name, density in (("gap", gap), ("kept", kept), ("dust", dust), ("full", np.ones_like(gap))):
                density[problem.keep] = 1
                loads.solvers[0].iterations = 0
                with self.subTest(name=name, turn=turn):
                    value, slope, _each, _moves = loads.solve(density, opt.Tuning())
                    self.assertTrue(np.isfinite(slope).all() and value > 0)
                    self.assertLess(loads.solvers[0].left, 0.01)
                    self.assertLess(loads.solvers[0].iterations, 100)


@unittest.skipIf(scipy is None, "SciPy is not here")
class TheSlope(unittest.TestCase):
    """d goal / d numbers against differences, through blur, step, mirror, the way of making, several load cases, own
    weight, a slanted guide and a given movement."""

    def test_against_differences(self):
        shape = (9, 7, 8)
        grid = Grid((0, 0, 0), 1.0, shape)
        random = np.random.default_rng(2)
        design = np.ones(shape, bool)
        design[:3, :, 5:] = False
        keep = np.zeros(shape, bool)
        keep[-1, 2:5, 3:5] = True
        i, j, k = np.indices(grid.node_shape).reshape(3, -1)
        wall, tip = np.flatnonzero((i == 0) & (k <= 5)), np.flatnonzero((i == 9) & (j == 3))
        cases = [
            Case("a").push(tip, (0, 0, -100)).hold(wall),
            Case("b", 2.0, pull=(0, 0, -9.81e8)).push(tip[:3], (30, 20, 0)).hold(wall[:12]).guide(tip[5:7], (1, 2, 3)),
            Case("c").hold(wall).hold(tip, (False, False, True), (0, 0, 0.01)),
        ]
        problem = Problem(grid, design, keep, e=1000.0, cases=cases)
        loads = opt.Loads(problem, fem.Brick(0.3))
        tuning = opt.Tuning(tolerance=1e-12)
        for make in (
            None, Print((0, 0, 1), 45), Print((-1, 0, 0), 30), Print((0, 1, 0), 62), Mill([(0, 0, -1)]),
            Mill([(0, 0, -1), (1, 0, 0)], 4, 6), Cut((0, 1, 0)),
        ):
            with self.subTest(make=type(make).__name__):
                mirrors = opt.Mirrors(grid, problem.design, (False, True, False), opt._middle(grid, problem.solid))
                blur = opt.Blur(problem.solid, 1.9, 0.5 if make else 0.0, tip)
                chain = opt.Chain(problem.design, problem.keep, mirrors, blur, opt._made(Options(make=make), problem))
                x = random.random(shape) * 0.6 + 0.2
                way = random.standard_normal(shape) * problem.design

                def goal(x, chain=chain):
                    part = chain.part(chain.blurred(x), 0.6, 3.0)
                    value, slope, _each, _moves = loads.solve(part.density, tuning)
                    return value, chain.back(part.back(slope)), part

                _value, slope, part = goal(x)
                cost = chain.back(part.back(np.ones(shape)))
                (up, _s, more), (down, _s, less) = goal(x + 1e-5 * way), goal(x - 1e-5 * way)
                self.assertAlmostEqual((up - down) / 2e-5 / float((slope * way).sum()), 1, delta=2e-4)
                share = (more.density.sum() - less.density.sum()) / 2e-5
                self.assertAlmostEqual(share / float((cost * way).sum()), 1, delta=1e-5)


@unittest.skipIf(scipy is None, "SciPy is not here")
class TheOptimizer(unittest.TestCase):
    def check(self, problem, options, result):
        full = result.density >= 0.5
        self.assertAlmostEqual(result.part, options.part, delta=0.02 * options.part)
        self.assertEqual(float(result.density[problem.keep].min()), 1.0)
        self.assertEqual(float(abs(result.density[~problem.solid]).sum()), 0.0)
        self.assertEqual(scipy.ndimage.label(full)[1], 1)
        self.assertLess(float((4 * result.density * (1 - result.density)).mean()), 0.12)
        self.assertGreater(result.compliance, result.full)

    def test_the_stiffest_part(self):
        problem = cantilever()
        options = Options(part=0.3, mirror=(False, True, True))
        said = []
        result = opt.optimize(problem, options, lambda *a: said.append(a[0]))
        self.check(problem, options, result)
        self.assertTrue(result.met)
        for axis in (1, 2):
            self.assertEqual(float(abs(result.density - np.flip(result.density, axis)).max()), 0.0)
        self.assertEqual(said, sorted(said))
        # far better than nearly the same material as a plain bar that is just as symmetric
        plate = np.zeros(problem.grid.shape)
        plate[:, 3:7, 2:12] = 1
        plate[problem.keep] = 1
        even = opt.Loads(problem, fem.Brick(0.3)).solve(plate, opt.Tuning())[0]
        self.assertLess(result.compliance, 0.8 * even)

    def test_a_kept_area_without_a_load_is_joined(self):
        problem = cantilever()
        keep = problem.keep.copy()
        keep[-3:, :2, -2:] = True  # (the far upper corner, where no force passes)
        problem = Problem(
            problem.grid, np.ones(keep.shape, bool), keep, 70000.0, yield_=250.0, cases=problem.cases
        )
        options = Options(part=0.3)
        result = opt.optimize(problem, options)
        self.check(problem, options, result)
        self.assertTrue(any("rib" in n for n in result.notes))

    def test_the_thinnest_rib(self):
        """Ribs as thick as asked for, or it is said."""
        problem = cantilever((36, 14, 18))
        for part, cubes in ((0.35, 3), (0.2, 2)):
            with self.subTest(part=part):
                result = opt.optimize(problem, Options(part=part, thinnest=cubes * problem.grid.step))
                free = np.where(problem.keep, 0, result.density)
                self.assertLess(opt.thinner(free, 2), 0.06)
                self.assertAlmostEqual(opt.thinner(free, cubes), result.thin, places=6)
                self.assertLess(result.thin, 0.15)
                self.assertGreater(result.efficiency, 0.4)
                self.assertEqual(any("thinner than" in n for n in result.notes), result.thin > 0.05)

    def test_thin_ribs_that_nobody_ruled_out(self):
        """The search's own second go, with ribs of two cubes, is nobody's wish: ribs thinner still are all it missed (`only_thin`). With
        the same thickness typed they are a fault. (45.95 g held with 2.54 of 2 and was left out for 48.73 g, 2026-12-24.)"""
        problem = cantilever((12, 4, 8))
        result = opt.optimize(problem, Options(part=0.3))
        self.assertTrue(any("about two cubes" in n for n in result.notes), result.notes)  # (the second go was the one taken)
        self.assertGreaterEqual(result.thin, 0.2)
        self.assertFalse(result.met)
        self.assertTrue(result.only_thin, result.notes)
        typed = opt.optimize(problem, Options(part=0.3, thinnest=2 * problem.grid.step))
        self.assertFalse(typed.only_thin, typed.notes)

    def test_more_material_is_stiffer(self):
        """An arm of 80 x 16 x 40 mm, 2 mm cubes, 100 N at the free end, one share after the other: more material moves
        less, and it does not work much worse for its weight (a run that ends in a poor shape shows here)."""
        grid = Grid((0, 0, 0), 2.0, (40, 8, 20))
        n = grid.nodes()
        tip = np.flatnonzero((n[:, 0] > 80 - 1e-6) & (abs(n[:, 2] - 20) < 3))
        case = Case("down").hold(np.flatnonzero(n[:, 0] < 1e-6)).push(tip, (0, 0, -100.0))
        problem = Problem(grid, np.ones(grid.shape, bool), None, 70000.0, 0.33, 2.7e-9, 240.0, [case])
        last = None
        for part in (0.12, 0.2, 0.3, 0.5):
            with self.subTest(part=part):
                result = opt.optimize(problem, Options(part=part, mirror=(False, True, False)))
                self.assertTrue(result.met)
                self.assertGreater(result.efficiency, 1.0)
                self.assertLess(result.thin, 0.05)
                # the thinner, judged part still holds the load
                self.assertLess(result.history[-1][1], opt.Tuning().lost * result.compliance)
                if last:
                    self.assertLess(result.compliance, 0.8 * last.compliance)
                    self.assertGreater(result.efficiency, 0.95 * last.efficiency)
                last = result

    def test_parts_that_were_softer_once(self):
        """Floors, so that a change that helps one kind of part cannot cost another unseen."""
        still, down = (0, 0, 0), (0, 0, -9810.0)
        for name, problem, part, floor in (
            ("bridge", bridge(), 0.3, 1.5), ("bracket", bracket(), 0.35, 0.9),
            ("2000 N and 1 N", beam(((0, 0, -2000.0), still), ((0, 1.0, 0), still)), 0.45, 1.0),
            ("own weight", beam((still, down)), 0.45, 3.0),
            ("turned, with own weight", beam(((250.0, 0, -433.0), (4905.0, 0, -8495.7))), 0.45, 1.0),
        ):
            with self.subTest(part=name):
                mirror = (False, name[0] == "b", False)
                result = opt.optimize(problem, Options(part=part, mirror=mirror))
                self.assertGreater(result.efficiency, floor)
                self.assertTrue(result.met or "thinner than" in result.notes[0], result.notes)  # (missed: said first)
                self.assertEqual(scipy.ndimage.label(result.density >= 0.5)[1], 1)

    def test_the_blur_is_the_cone(self):
        """Every cell the mean of the cells nearer than the radius, each worth radius - distance."""
        cells = np.ones((7, 6, 5), bool)
        cells[2:4, :3, 1] = False
        values = np.random.default_rng(1).random(cells.shape) * cells
        where = np.argwhere(cells)
        far = np.sqrt(((where[:, None] - where[None]) ** 2).sum(axis=2))
        for radius in (1.5, 2.6, 3.0):
            cone = np.maximum(radius - far, 0)
            found = opt.Blur(cells, radius).forward(values)[cells]
            np.testing.assert_allclose(found, cone @ values[cells] / cone.sum(axis=1), atol=1e-9)

    def test_idle_areas(self):
        """Kept areas that carry nothing are not held against a part; the walls of its loaded holes are not idle."""
        problem = bracket()
        self.assertEqual(opt._idle(problem), 0.0)
        problem.keep[-4:, :2, :2] = True
        self.assertAlmostEqual(opt._idle(problem), 16 / problem.solid.sum(), delta=1e-4)

    def test_a_poor_shape_is_said(self):
        """Without the hold on the loads' places the judged part comes apart: no such part is called good."""
        problem = cantilever()
        found = opt.Result(problem.keep, [(1, 5000.0, 0.3, 0.0)], 1.0, 0.3, full=0.25)
        self.assertGreater(opt._softness(found, 2.0, opt.Tuning()), 1)
        found.history = [(1, 2.0, 0.3, 0.0)]
        self.assertLess(opt._softness(found, 2.0, opt.Tuning()), 1)
        self.assertGreater(opt._softness(found, 0.5, opt.Tuning()), 1)

    def test_too_little_for_ribs_that_thick(self):
        problem = cantilever()
        try:
            result = opt.optimize(problem, Options(part=0.06, thinnest=5 * problem.grid.step))
        except VoxelError as error:
            self.assertIn("Ribs 10 mm thick", str(error))
            self.assertIn("stay", str(error))
        else:
            self.assertFalse(result.met)
            self.assertTrue(result.notes)

    def test_ways_of_making_are_obeyed(self):
        for make in (Print((0, 0, 1)), Mill([(0, 0, -1), (0, 0, 1)]), Cut((0, 1, 0))):
            with self.subTest(make=type(make).__name__):
                problem = cantilever()
                options = Options(part=0.35, make=make, mirror=(False, True, False))
                result = opt.optimize(problem, options)
                found = making.broken(make, problem, result.density)
                self.assertLessEqual(found["cells"].sum() - found["kept"], 0.01 * (result.density >= 0.5).sum())
                self.assertEqual(float(abs(result.density - result.density[:, ::-1]).max()), 0.0)

    def test_stopping(self):
        with self.assertRaises(Stopped):
            opt.optimize(cantilever(), Options(), lambda fraction, words, density: len(words) < 0)

    def test_what_cannot_work_says_why(self):
        base = cantilever()
        wall, tip = base.cases[0].held, base.cases[0].nodes
        gap = np.ones(base.grid.shape, bool)
        gap[10:12] = False
        whole = np.ones(base.grid.shape, bool)
        foot = whole.copy()
        foot[12:20, :, :3] = False
        i, _j, k = np.indices(base.grid.node_shape).reshape(3, -1)
        below = np.flatnonzero((i >= 14) & (i <= 18) & (k == 0))
        for words, design, case, options in (
            ("Nothing is held", whole, Case().push(tip, (0, 0, -1)), {}),
            ("load is 0", whole, Case().push(tip, (0, 0, 0)).hold(wall), {}),
            ("slide along Z", whole, Case().push(tip, (0, 0, -1)).hold(wall, (True, True, False)), {}),
            ("turn around", whole, Case().push(tip, (0, 0, -1)).hold(wall[:1]), {}),
            ("a gap", gap, Case().push(tip, (0, 0, -1)).hold(wall), {}),
            ("no load case", whole, None, {}),
            ("already", whole, Case().push(tip, (0, 0, -1)).hold(wall), {"part": 0.002}),
            ("more than 0", whole, Case().push(tip, (0, 0, -1)).hold(wall), {"part": 0}),
            ("more than 0", whole, Case().push(tip, (0, 0, -1)).hold(wall), {"mass": 0.0}),
            ("constraint .* no material", foot, Case().push(tip, (0, 0, -1)).hold(wall).hold(below), {}),
            ("falls", gap, Case(pull=(0, 0, -9810.0)).hold(wall), {}),
            ("mirror plane at X = 500 mm lies outside", whole, Case().push(tip, (0, 0, -1)).hold(wall),
             {"mirror": (True, False, False), "planes": (500.0, 0, 0)}),
            ("weighs less", whole, Case().push(tip, (0, 0, -1)).hold(wall), {"mass": 1.0}),
            ("safety factor of about", whole, Case().push(tip, (0, 0, -1e6)).hold(wall), {"goal": "light"}),
        ):
            with self.subTest(words=words):
                problem = Problem(base.grid, design, base.keep, yield_=250.0, cases=[case] if case else [])
                with self.assertRaisesRegex(VoxelError, words):
                    opt.optimize(problem, Options(**options))
        small = cantilever((12, 4, 6))  # (lighter ones are tried here, one after the other)
        small.cases = [Case(pull=(0, 0, -9810.0)).hold(small.cases[0].held)]
        with self.assertRaisesRegex(VoxelError, "moves about"):
            opt.optimize(small, Options(goal="light", movement=1e-12))
        problem = Problem(base.grid, ~whole, None, yield_=250.0, cases=base.cases)
        with self.assertRaisesRegex(VoxelError, "no material to work on"):
            opt.optimize(problem, Options())
        most, opt.MOST = opt.MOST, 1000
        try:
            with self.assertRaisesRegex(VoxelError, "too many"):
                opt.optimize(base, Options())
        finally:
            opt.MOST = most

    def test_all_of_it_kept(self):
        base = cantilever()
        whole = np.ones(base.grid.shape, bool)
        problem = Problem(base.grid, whole, whole, 70000.0, 0.3, 2.7e-9, 250.0, base.cases)
        for goal in ("stiff", "light"):
            result = opt.optimize(problem, Options(goal=goal))
            self.assertEqual(result.part, 1.0)
            self.assertIn(opt.ALL_KEPT, result.notes)
            self.assertEqual(result.met, goal == "light")

    def test_lists_may_come_as_tuples(self):
        problem = cantilever((12, 6, 6))
        problem.cases[0].pull = (0.0, 0.0, -9810.0)
        self.assertGreater(opt.optimize(problem, Options(part=0.4, rounds=10)).compliance, 0)

    def test_crumbs_do_not_fall(self):
        """A bit of a few cubes that hangs on nothing is left out where own weight pulls."""
        problem = cantilever()
        problem.cases[0].pull = (0.0, 0.0, -9810.0)
        problem.design[8:14, 3:8, 9:] = False
        problem.design[10:12, 5:7, 12:14] = True
        found, cells = opt._without_crumbs(problem)
        self.assertEqual(cells, 8)
        self.assertFalse(found.design[10:12, 5:7, 12:14].any())
        self.assertGreater(opt.Loads(found, fem.Brick(0.3)).solve(np.where(found.solid, 1.0, 0), opt.Tuning())[0], 0)

    def test_a_small_load_keeps_its_material(self):
        """0.3 N far away from 1000 N: hardly worth a thing to the goal, and still something has to carry it."""
        grid = Grid((0, 0, 0), 2.0, (30, 8, 16))
        i, j, k = np.indices(grid.node_shape).reshape(3, -1)
        small = np.flatnonzero((i == 30) & (j == 4) & (k == 8))
        case = Case().push(np.flatnonzero((i >= 6) & (i <= 10) & (k == 16)), (0, 0, -1000.0)).push(small, (0, 0, -0.3))
        case.hold(np.flatnonzero(i == 0))
        problem = Problem(grid, np.ones(grid.shape, bool), None, 70000.0, yield_=250.0, cases=[case])
        result = opt.optimize(problem, Options(part=0.2))
        labels, count = scipy.ndimage.label(result.density >= 0.5)
        self.assertEqual(count, 1)
        self.assertEqual(opt._touching(grid, labels, small).max(), 1)
        self.assertLess(result.movement, 0.1)
        self.assertTrue(any("small load" in n for n in result.notes))

    def test_a_tiny_load_in_a_case_of_its_own(self):
        """The same 0.3 N beside 1000 N, each in its own load case."""
        grid = Grid((0, 0, 0), 2.0, (30, 8, 16))
        i, j, k = np.indices(grid.node_shape).reshape(3, -1)
        wall = np.flatnonzero(i == 0)
        small = np.flatnonzero((i == 30) & (j == 4) & (k == 8))
        big = Case("big").push(np.flatnonzero((i >= 6) & (i <= 10) & (k == 16)), (0, 0, -1000.0)).hold(wall)
        cases = [big, Case("small").push(small, (0, 0, -0.3)).hold(wall)]
        problem = Problem(grid, np.ones(grid.shape, bool), None, 70000.0, yield_=250.0, cases=cases)
        result = opt.optimize(problem, Options(part=0.2))
        labels, count = scipy.ndimage.label(result.density >= 0.5)
        self.assertEqual(count, 1)
        self.assertEqual(opt._touching(grid, labels, small).max(), 1)
        self.assertLess(result.movement, 0.1)
        self.assertTrue(result.met)

    def test_a_poor_shape_under_its_own_weight(self):
        """Own weight makes the efficiency read too high. Layouts drawn by hand on two bars: the solid ones are poor, a
        truss, a bar in two steps and a deep plate are not."""
        for shape in ((40, 6, 10), (24, 6, 10)):
            grid = Grid((0, 0, 0), 10.0, shape)
            end = np.zeros(shape, bool)
            end[-2:] = True
            wall = np.flatnonzero(np.indices(grid.node_shape)[0].reshape(-1) == 0)
            case = Case(pull=(0, 0, -9810.0)).hold(wall)
            problem = Problem(grid, ~end, end, 210000.0, 0.3, 7.85e-9, 250.0, [case])
            loads = opt.Loads(problem, fem.Brick(0.3))
            full, _slope, _each, moves = loads.solve(np.ones(shape), opt.Tuning(), 1e-6)
            self.assertAlmostEqual(loads.heavy(moves, full), 1.0, delta=1e-3)
            along, _y, up = np.indices(shape)
            back = np.abs((along + 8) % 16 - 8)  # 0..8..0: the zigzag of a truss
            layouts = {
                "solid": (up >= 2) & (up < 7),
                "flat": up < 2,
                "truss": (up < 2) | (up >= 8) | ((up >= back) & (up < back + 2)),
                "steps": np.where(along < shape[0] // 2, (up >= 1) & (up < 9), (up >= 3) & (up < 8)).astype(bool),
                "deep": up >= 0,
            }
            for name, cells in layouts.items():
                if name != "flat":
                    cells = cells & (_y >= 2) & (_y < 4)
                density = np.where(end, 1.0, cells)
                goal = loads.solve(density, opt.Tuning(), 1e-6)[0]
                found = opt.Result(density, [], goal, float(density.mean()), full=full)
                softness = opt._softness(found, goal, opt.Tuning(), opt._idle(problem), 1.0)
                with self.subTest(shape=shape, layout=name):
                    self.assertEqual(softness > 1, name in ("solid", "flat"), f"{softness:.3g}")

    def test_what_a_lightest_part_breaks_is_said(self):
        """A bridge between two walls cannot be printed as it is, and there is hardly a gram to spare."""
        problem = cantilever((24, 6, 10))
        problem.design[4:20, :, :4] = False
        full = fem.solve(problem, np.ones(problem.grid.shape))[1][0].max()
        problem.yield_ = float(full) * 2.02
        result = opt.optimize(problem, Options(goal="light", safety=2.0, make=Print()))
        bad = making.broken(Print(), problem, result.density)
        self.assertGreater(int(bad["cells"].sum()) - bad["kept"], 0.01 * (result.density >= 0.5).sum())
        self.assertFalse(result.met)
        self.assertTrue(any("cannot be made" in n for n in result.notes))

    def test_mirrors(self):
        """The plane is in the middle of the whole part, kept areas counted; what is not the same on both sides is said."""
        problem = cantilever()
        problem.keep[20:] = True
        problem.design &= ~problem.keep
        planes = opt._planes(problem, Options(mirror=(True, False, False)))
        self.assertEqual(planes[0], 5 + 24)
        options = Options(mirror=(True, False, True), planes=planes)
        even = np.ones(problem.grid.shape)
        self.assertEqual(opt._uneven(problem, options, even, 1.0), ([], False))
        even[6:10, :, :3] = 0  # neither at the other end nor at the top
        words, bad = opt._uneven(problem, options, even, 1.0)
        self.assertTrue(bad)
        self.assertIn("no twin", words[0])
        lone = np.zeros(problem.grid.shape)
        lone[20:] = 1
        words, bad = opt._uneven(problem, Options(mirror=(True, False, False), planes=planes), lone, 1.0)
        self.assertFalse(bad)
        self.assertIn("not the same on both sides", words[0])
        result = opt.optimize(cantilever(), Options(part=0.35, mirror=(False, False, True), make=Mill([(0, 0, -1)])))
        self.assertFalse(result.met)
        self.assertTrue(any("way of making does not allow it" in n for n in result.notes))

    def test_a_lighter_part_sags_less(self):
        """Under its own weight alone a lighter bar can keep a limit that the whole one breaks."""
        problem = beam(((0, 0, 0), (0, 0, -9810.0)))
        whole = np.ones(problem.grid.shape)
        loads = opt.Loads(problem, fem.Brick(0.3))
        sag = loads.furthest(loads.solve(whole, opt.Tuning(), 1e-6)[3], whole)
        self.assertAlmostEqual(sag, 7.85e-9 * 9810 * 400**4 / 8 / 210000 / (80**2 / 12), delta=0.05 * sag)
        result = opt.optimize(problem, Options(goal="light", safety=2.0, movement=0.9 * sag))
        self.assertLessEqual(result.movement, 0.9 * sag)
        self.assertLess(result.part, 0.7)

    def test_the_lightest_part(self):
        problem = cantilever(force=(0, 0, -1500.0))
        result = opt.optimize(problem, Options(goal="light", safety=2.0))
        self.assertGreaterEqual(result.safety, 2.0)
        self.assertLess(result.part, 0.6)
        self.assertTrue(result.met)


@unittest.skipIf(scipy is None, "SciPy is not here")
class TheChecker(unittest.TestCase):
    """broken() on parts whose answer is known."""

    def setUp(self):
        self.grid = Grid((0, 0, 0), 1.0, (12, 12, 12))
        self.problem = Problem(self.grid, np.ones((12, 12, 12), bool))

    def count(self, make, v):
        return int(making.broken(make, self.problem, v)["cells"].sum())

    def test_print(self):
        table = np.zeros((12, 12, 12))
        table[4:8, 4:8, :] = 1
        table[:, :, -1] = 1
        # the plate on the leg: all but the leg and the cells right beside it hang in the air
        self.assertEqual(self.count(Print(), table), 144 - 16 - 16)
        self.assertEqual(self.count(Print((0, 0, -1)), table), 0)
        stairs = np.zeros((12, 12, 12))
        for n in range(12):
            stairs[n, :, n] = 1
        self.assertEqual(self.count(Print(), stairs), 0)
        self.assertEqual(self.count(Print(angle=60), stairs), 12 * 10)

    def test_mill(self):
        box = np.ones((12, 12, 12))
        box[3:9, 3:9, 4:8] = 0
        self.assertEqual(self.count(Mill(), box), 144)
        self.assertEqual(self.count(Mill([(0, 0, -1), (0, 0, 1)]), box), 144)
        box[3:9, 3:9, 4:] = 0
        self.assertEqual(self.count(Mill(), box), 0)
        self.assertEqual(self.count(Mill(depth=6), box), 36 * 2)
        # the four corners of the pocket are too tight for a round tool: 6 across, 4 cells missing a corner each
        self.assertGreater(self.count(Mill(tool=5), box), 0)
        self.assertEqual(self.count(Mill(tool=5), box) % 32, 0)

    def test_a_free_place_shut_in(self):
        """A bolt's head room under a rib: only where the caller says which cells stay free, and never one that the kept area shuts in."""
        design = np.ones((12, 12, 12), bool)
        design[4:8, 4:8, 4:8] = False
        part, both = np.where(design, 1.0, 0.0), Mill([(0, 0, -1), (0, 0, 1)])
        problem = Problem(self.grid, design)
        self.assertEqual(making.broken(both, problem, part)["cells"].sum(), 0)  # (as it always was)
        problem.clear = ~design
        found = making.broken(both, problem, part)
        self.assertEqual((int(found["cells"].sum()), found["kept"]), (64, 0))
        self.assertEqual(making.broken(Mill([(1, 0, 0), (0, 0, 1)]), problem, np.where(design & (np.arange(12)[:, None, None] >= 4), 1.0, 0.0))["cells"].sum(), 0)
        keep = np.zeros_like(design)
        keep[4:8, 4:8, 2:4] = keep[4:8, 4:8, 8:10] = True  # (the person's own hollow)
        problem = Problem(self.grid, design, keep)
        problem.clear = ~design & ~keep
        self.assertEqual(making.broken(both, problem, part)["cells"].sum(), 0)
        self.assertEqual(making.broken(Print(), problem, np.ones((12, 12, 12)))["cells"].sum(), 0)

    def test_the_smooth_rule_agrees(self):
        """What the rules let through is let through by the checker too."""
        random = np.random.default_rng(3)
        for make in (Print(), Print(angle=60), Print(angle=30), Mill(), Mill([(1, 0, 0), (0, 0, 1)]), Mill(tool=5), Cut()):
            v = scipy.ndimage.gaussian_filter(random.standard_normal((12, 12, 12)), 1.2)
            v = (v > 0).astype(float)
            out = making.rule(make, self.problem).forward(v)[0]
            with self.subTest(make=vars(make)):
                self.assertEqual(self.count(make, out), 0)
                self.assertGreater(out.sum(), 0)


@unittest.skipIf(np is None, "NumPy is not here")
class Shape(unittest.TestCase):
    @unittest.skipIf(scipy is None, "SciPy is not here")
    def test_how_thin(self):
        for across in (1, 2, 3, 4, 6):
            plate = np.zeros((14, 14, 14))
            plate[:, 2:12, 3 : 3 + across] = 1
            for asked in (2, 3, 4, 5):
                with self.subTest(across=across, asked=asked):
                    # (the ball leaves the very corners of the plate out)
                    self.assertAlmostEqual(opt.thinner(plate, asked), float(across < asked), delta=0.12)
        self.assertEqual(opt.thinner(np.zeros((4, 4, 4)), 3), 0.0)

    def test_corners(self):
        self.assertEqual(fem.CORNERS.tolist(), [list(c) for c in itertools.product((0, 1), repeat=3)])


if __name__ == "__main__":
    unittest.main()
