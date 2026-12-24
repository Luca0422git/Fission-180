# SPDX-License-Identifier: LGPL-2.1-or-later
"""The air and heat solver of Electronics Cooling (fission180/air_grid_core.py, air_core.py, air_heat_core.py):
small cases with a known answer, and what a person must be told. The published benchmarks are in
Fission180Tests/headless/air_benchmarks.py."""

import math
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import air_grid_core as ag  # noqa: E402

try:
    import numpy as np
    import scipy.sparse  # noqa: F401

    from fission180 import air_core as ac
    from fission180 import air_heat_core as ah
except ImportError:
    np = None

needs_scipy = unittest.skipUnless(np is not None, "NumPy or SciPy not installed")


def box(fan=False, vents=False, power=2.0):
    """A closed plastic box with a board and a warm chip, in still air."""
    case = ag.Case((0, 0, 0), (100, 60, 30), ambient=25.0)
    case.sides = {k: ag.Side(film=10.0) for k in ag.SIDES}
    case.solids = [
        ag.Solid("Case", boxes=[((0, 0, 0), (100, 60, 2)), ((0, 0, 28), (100, 60, 30)), ((0, 0, 0), (2, 60, 30)),
                                ((98, 0, 0), (100, 60, 30)), ((0, 0, 0), (100, 2, 30)), ((0, 58, 0), (100, 60, 30))],
                 conductivity=0.2, emissivity=0.9),
        ag.Solid("Board", boxes=[((10, 8, 8), (90, 52, 9.6))], conductivity=(20, 20, 0.3), emissivity=0.9),
        ag.Solid("Chip", boxes=[((40, 22, 9.6), (55, 37, 11.6))], conductivity=20.0, power=power, emissivity=0.9),
    ]
    if fan:
        case.fans = [ag.Fan("Fan", (0, 15, 5), (2, 45, 25), curve=[(0.0, 20.0), (0.004, 0.0)])]
    if fan or vents:
        case.vents = [ag.Vent("Grille", (98, 15, 5), (100, 45, 25), free=0.5)]
    if vents and not fan:
        case.vents.append(ag.Vent("Low", (0, 15, 5), (2, 45, 25), free=0.5))
    return case


class PlainRules(unittest.TestCase):
    """What needs no SciPy."""

    def test_an_open_grille_brakes_nothing_and_a_dense_one_much(self):
        self.assertAlmostEqual(ag.grille_loss(1.0), 0.0)
        self.assertGreater(ag.grille_loss(0.2), ag.grille_loss(0.5))

    def test_few_cells_in_a_gap_let_too_much_air_through(self):
        self.assertAlmostEqual(ag.gap_error(4), 0.125)
        self.assertLess(ag.gap_error(ag.SURE_GAP), 0.06)

    def test_when_a_part_counts_as_settled(self):
        """The rule agreed for the study: 0.5 K or 1 % of the rise is still settled, up to 5 % swings a little."""
        for rise, swing, drift, said in (
            (100, 0.0, 0.0, "settled"), (100, 1.0, 0.0, "settled"), (100, 1.1, 0.0, "swings"), (100, 5.0, 0.0, "swings"),
            (100, 5.1, 0.0, "moving"), (10, 0.5, 0.0, "settled"), (10, 0.51, 0.0, "moving"), (20, 0.9, 0.0, "swings"),
            (100, 0.0, 1.0, "moving"), (100, 0.0, -1.0, "moving"), (100, 0.9, 0.9, "settled"), (0, 0.4, 0.0, "settled"),
            (100, 0.0, float("nan"), "moving"),
        ):
            self.assertEqual(ag.steadiness(rise, swing, drift), said, (rise, swing, drift))
        # a wide swing: only when its highest value came back as well
        self.assertEqual(ag.steadiness(100, 12.0, 0.2, 0.9), "swings")
        self.assertEqual(ag.steadiness(100, 12.0, 0.2, -1.1), "moving")
        self.assertEqual(ag.steadiness(100, 12.0, 1.1, 0.1), "moving")


def hollow_box(size, wall, turn=None):
    """The closed mesh of a box with a closed hollow, as a drawn case gives it."""
    corners = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], float)
    faces = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                      [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    size = np.array(size, float)
    points = np.vstack([corners * size, wall + corners * (size - 2 * wall)])
    if turn is not None:
        points = (points - size / 2) @ turn.T + size / 2
    return points, np.vstack([faces, faces[:, ::-1] + 8])


@needs_scipy
class ThinWalls(unittest.TestCase):
    """A wall may be far thinner than the cells: it is still there, and it is closed."""

    def closed(self, case, grid):
        from scipy import ndimage

        label, _openings, notes = ag.rasterize(case, grid)
        places = ndimage.label(label < 0)[0]
        middle = 0.5 * (np.array(case.lo) + case.hi)
        at = tuple(int(v[0]) for v in grid.find(middle))
        self.assertLess(label[at], 0, "there is air in the middle")
        return places[at] != places[0, 0, 0], label, notes

    def case_of(self, size, solids):
        lo, hi = ag.open_air((0, 0, 0), size)
        middle = np.array(size, float) / 2
        around = np.maximum(middle - lo, hi - middle)  # so that the middle of the space is the middle of the case
        case = ag.Case(tuple(middle - around), tuple(middle + around))
        case.sides = {k: ag.Side("open") for k in ag.SIDES}
        case.solids = solids
        return case

    def test_flat_walls_keep_their_thickness_on_every_grid(self):
        for size in ((120, 80, 40), (200, 150, 60), (300, 200, 100), (304, 300, 400), (600, 400, 1200)):
            x, y, z = size
            for t in (1.0, 2.0, 3.0):
                boxes = [((0, 0, 0), (x, y, t)), ((0, 0, z - t), (x, y, z)), ((0, 0, 0), (t, y, z)),
                         ((x - t, 0, 0), (x, y, z)), ((0, 0, 0), (x, t, z)), ((0, y - t, 0), (x, y, z))]
                drawn = x * y * z - (x - 2 * t) * (y - 2 * t) * (z - 2 * t)
                board = ag.Solid("Board", boxes=[((0.2 * x, 0.2 * y, 0.25 * z), (0.8 * x, 0.8 * y, 0.25 * z + 1.6))])
                for solid in (ag.Solid("Case", mesh=hollow_box(size, t)), ag.Solid("Case", boxes=boxes)):
                    case = self.case_of(size, [solid, board])
                    for cells in (5000, 60000, 200000):  # the rough first grid, Fast, Normal
                        grid = ag.make_grid(case, ag.Options(cells=cells))
                        closed, label, _notes = self.closed(case, grid)
                        name = (size, t, cells, "mesh" if solid.mesh else "boxes")
                        self.assertTrue(closed, name)
                        self.assertAlmostEqual(grid.volumes()[label == 0].sum() / drawn, 1.0, places=6, msg=name)

    def test_a_hair_of_air_under_a_board_stays(self):
        """0.3 mm of air is no contact; parts that touch, to a tenth of a millimetre, do."""
        for gap, air in ((0.3, True), (0.0, False)):
            size = (300, 200, 100)
            board = ag.Solid("Board", boxes=[((60, 40, 1 + gap), (240, 160, 2.6 + gap))])
            case = self.case_of(size, [ag.Solid("Case", mesh=hollow_box(size, 1.0)), board])
            for cells in (5000, 60000):
                grid = ag.make_grid(case, ag.Options(cells=cells))
                label = ag.rasterize(case, grid)[0]
                i, j, k = (int(v[0]) for v in grid.find((150, 100, 1.05 + gap)))
                self.assertEqual(label[i, j, k], 1)
                self.assertEqual(label[i, j, k - 1], -1 if air else 0, (gap, cells))

    def test_a_slanted_sheet_becomes_a_closed_staircase_and_says_so(self):
        a, b = math.radians(30), math.radians(20)
        turn = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        turn = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]]) @ turn
        size = (120.0, 80.0, 50.0)
        case = self.case_of(size, [ag.Solid("Case", mesh=hollow_box(size, 0.5, turn))])
        for step in (3.0, 5.0, 7.0):
            grid = ag.Grid(*(np.arange(lo, hi + step, step) for lo, hi in zip(case.lo, case.hi)))
            closed, _label, notes = self.closed(case, grid)
            self.assertTrue(closed, step)
            self.assertTrue(any("Case" in n and "one cell thick" in n for n in notes), notes)

    def test_a_sheet_thicker_than_drawn_carries_no_more_heat(self):
        """A slanted strip of 1 mm on 5 mm cells: along it the heat must not run better than in the strip
        as drawn, P L / (k A), and not much worse: the way over the steps is up to twice as hard."""
        length, wide, thick, k, power = 120.0, 40.0, 1.0, 200.0, 5.0
        solid, faces = hollow_box((length, wide, thick), 0.1)
        solid, faces = solid[:8], faces[:12]
        a = math.radians(30)
        turn = np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])
        points = solid @ turn.T
        far = length * np.array([math.cos(a), 0, math.sin(a)])
        case = ag.Case((-20, 0, -20), tuple(far + (20, wide, 20)), ambient=20.0)
        case.solids = [
            ag.Solid("Strip", mesh=(points, faces), conductivity=k),
            ag.Solid("Hot", boxes=[((-5, 0, -5), (5, wide, 5))], conductivity=k, power=power),
            ag.Solid("Cold", boxes=[(tuple(far - (5, wide, 5) + (0, wide, 0)), tuple(far + (5, wide, 5)))], conductivity=k, held=20.0),
        ]
        grid = [np.arange(lo, hi + 2.5, 5.0) for lo, hi in zip(case.lo, case.hi)]
        case.hi = tuple(g[-1] for g in grid)
        out = ah.solve(case, ag.Options(flow=False, radiation=False, edges=tuple(grid)))
        right = power * (length - 10) * 1e-3 / (k * wide * thick * 1e-6)
        self.assertTrue(0.95 < (out.solid_result("Hot").mean - 20.0) / right < 2.2, (out.solid_result("Hot").mean, right))

    def test_a_lost_wall_is_refused_by_name(self):
        """Should the walls ever get lost again: no result, and the body is named."""
        size = x, y, z = (120.0, 80.0, 50.0)
        t = 0.5
        boxes = [((0, 0, 0), (x, y, t)), ((0, 0, z - t), (x, y, z)), ((0, 0, 0), (t, y, z)),
                 ((x - t, 0, 0), (x, y, z)), ((0, 0, 0), (x, t, z)), ((0, y - t, 0), (x, y, z))]
        for solid in (ag.Solid("Case", mesh=hollow_box(size, t)), ag.Solid("Case", boxes=boxes)):
            case = self.case_of(size, [solid])
            grid = ag.Grid(*(np.arange(lo + 0.7, hi, 6.0) for lo, hi in zip(case.lo, case.hi)))
            with self.assertRaisesRegex(ag.BadCase, "walls of Case are lost"):
                ag.rasterize(case, grid, thin=False)
            ag.rasterize(case, grid)
        case.solids[0].boxes = boxes[1:]  # drawn open below: nothing is lost
        ag.rasterize(case, grid, thin=False)

    def test_a_gap_beside_a_sheet_stays_open(self):
        """Closing walls must not close the air beside them: a sheet with a hole lets air through."""
        case = ag.Case((0, 0, 0), (60, 60, 60))
        case.solids = [ag.Solid("Sheet", boxes=[((0, 0, 30.2), (20, 60, 30.4)), ((40, 0, 30.2), (60, 60, 30.4))])]
        label = ag.rasterize(case, ag.Grid(*([np.arange(0, 61, 4.0)] * 3)))[0]
        shut = (label >= 0).any(axis=2)
        self.assertTrue(shut[:5].all() and shut[10:].all())
        self.assertFalse(shut[5:10].any())


@needs_scipy
class VentOnAWall(unittest.TestCase):
    """A vent drawn flat on a wall without a hole opens the wall, not what stands behind it."""

    def cut(self, lo, hi, boxes, axis=0):
        case = ag.Case((0, 0, 0), (60, 40, 40), ambient=20.0)
        case.solids = [ag.Solid("Case", boxes=boxes)]
        case.vents = [ag.Vent("Vent", lo, hi, axis=axis)]
        grid = ag.Grid(np.arange(0, 61, 1.0), np.arange(0, 41, 2.0), np.arange(0, 41, 2.0))
        label, openings, notes = ag.rasterize(case, grid)
        return label, openings[0], notes

    def test_a_rib_behind_the_wall_stays(self):
        wall, rib = ((10, 0, 0), (13, 40, 40)), ((13, 18, 0), (33, 22, 40))
        for lo, hi in (((10, 10, 10), (10, 30, 30)), ((13, 10, 10), (13, 30, 30)), ((9.98, 10, 10), (13.02, 30, 30))):
            label, opening, notes = self.cut(lo, hi, [wall, rib])
            self.assertTrue((label[10:13, 5:15, 5:15] == -1).all(), "the wall is open")
            self.assertTrue((label[13:33, 9:11, :] == 0).all(), (lo, "the rib stands"))
            self.assertTrue((label[10:13, :5, :] == 0).all(), "the wall around it stands")
            open_ = opening.faces[5:15, 5:15]
            if lo[0] == 13:  # drawn on the wall's back: over the rib it is shut
                self.assertEqual(open_.sum(), 80)
            else:
                self.assertTrue(open_.all())
            if lo[0] != 9.98:  # with the wall's depth given there is nothing to find out
                self.assertTrue(any("such as a rib" in n for n in notes), notes)

    def test_a_wall_without_a_rib_opens_all_through(self):
        label, _o, notes = self.cut((10, 10, 10), (10, 30, 30), [((10, 0, 0), (13, 40, 40))])
        self.assertTrue((label[:, 5:15, 5:15] == -1).all())
        self.assertFalse([n for n in notes if "such as a rib" in n])


@needs_scipy
class Swinging(unittest.TestCase):
    """The rule on a made-up series of temperatures, one per round."""

    def parts(self, series, ambient=20.0):
        run = types.SimpleNamespace(heat=types.SimpleNamespace(ambient=ambient), bodies=[[0]])
        run.seen = [(np.array([t]), None) for t in series]
        run.samples = [types.SimpleNamespace(round=n + 1) for n in range(0, len(series), 4)]
        run.taken = len(run.samples)
        return ah._per_part(run)[0], ah._parts_rest(run)

    def test_a_swing_is_told_with_its_lowest_and_highest(self):
        n = np.arange(100)
        (middle, low, high, drift, steady), rest = self.parts(80 + np.sin(n * 2 * np.pi / 25))
        self.assertAlmostEqual(middle, 80, places=6)
        self.assertAlmostEqual(high - low, 2, delta=0.02)
        self.assertEqual((steady, rest), ("swings", True))

    def test_a_wide_swing_counts_when_it_comes_back_the_same(self):
        wave = lambda count: 6 * np.sin(np.arange(count) * 2 * np.pi / 25)
        (*_x, steady), rest = self.parts(80 + wave(100))
        self.assertEqual((steady, rest), ("swings", False), "one stretch is too short to believe it")
        (*_x, steady), rest = self.parts(80 + wave(200))
        self.assertEqual((steady, rest), ("swings", True))
        (*_x, steady), rest = self.parts(80 + wave(200) * np.linspace(0.6, 1, 200))  # it still grows
        self.assertEqual((steady, rest), ("moving", False))

    def test_a_slow_creep_is_no_swing(self):
        n = np.arange(100)
        for speed in (0.03, -0.03):  # 3 K over the stretch: its width alone would pass as a small swing
            (_m, _l, _h, drift, steady), rest = self.parts(80 + speed * n)
            self.assertAlmostEqual(drift, 50 * speed, places=6)
            self.assertEqual((steady, rest), ("moving", False))

    def test_too_short_a_stretch_says_nothing(self):
        (*_x, steady), rest = self.parts(np.full(40, 80.0))
        self.assertEqual((steady, rest), ("moving", False))


@needs_scipy
class OneState(unittest.TestCase):
    """Flag, parts and words say the same, and nothing is settled while heat or air is missing."""

    def state(self, heat, air, settled=True):
        part = ag.SolidResult("Chip", 80.0, 79.0, 78.0, 2.0, 1.5, 0.5, None, 9)
        one = types.SimpleNamespace(solids=[part], fans=[], notes=[], coarse=None, turbulence=None, touching=[],
                                    balance=ag.Balance(made=2.0, missing=heat, air_missing=air))
        ah._state(types.SimpleNamespace(samples=[]), one, settled)
        ah._judge(one, None, 20.0)
        return one

    def test_nothing_missing_is_settled(self):
        one = self.state(0.001, 0.001)
        self.assertEqual((one.steady, one.converged, one.solids[0].steady), ("settled", True, "settled"))
        self.assertTrue(one.words.startswith("Settled:"))

    def test_heat_or_air_missing_is_not_settled(self):
        for heat, air, what in ((0.61, 0.0, "61 % of the heat"), (0.0, 0.3, "30 % of the air"), (math.nan, 0.0, "")):
            one = self.state(heat, air)
            self.assertEqual((one.steady, one.converged, one.solids[0].steady), ("moving", False, "moving"))
            self.assertTrue(one.words.startswith("Not settled:"), one.words)
            self.assertIn(what, one.words)

    def test_a_large_doubt_judges_nothing(self):
        """More than a quarter of the rise: the numbers may stand still and still say nothing."""
        for off, thick, held, vague in ((10.0, 0.0, (), False), (30.0, 0.0, (), True), (0.0, 0.3, (), True), (0.0, 0.3, ("Chip",), False)):
            one = types.SimpleNamespace(
                solids=[ag.SolidResult("Chip", 80.0, 79.0, 78.0, 2.0, 1.5, 0.5, None, 9)], fans=[], notes=[], turbulence=None,
                balance=ag.Balance(made=2.0), wall_cells=thick, steady="settled", grid=types.SimpleNamespace(cells=200000), touching=[],
                coarse=types.SimpleNamespace(solids=[ag.SolidResult("Chip", 80.0 - off, 0, 0, 2.0, 1.5, 0.5, None, 9)]))
            ah._judge(one, None, 20.0, held=held)
            self.assertEqual(one.solids[0].vague, vague, (off, thick, held))
            self.assertEqual("use a finer grid" in one.words, vague)
            self.assertAlmostEqual(one.solids[0].unsure, 0.7 * off + (0 if held else thick * 60.0))
        # two grids that agree prove little: a floor, by the number of cells and with or without a fan (60 K of rise)
        one.wall_cells = 0.0
        for cells, blown, least in ((57600, True, 9.0), (57600, False, 3.6), (198400, True, 6.0), (198400, False, 0.0)):
            one.grid.cells = cells
            ah._judge(one, None, 20.0, blown=blown)
            self.assertAlmostEqual(one.solids[0].unsure, least, msg=(cells, blown))
            self.assertFalse(one.solids[0].vague)
            self.assertEqual(one.solids[0].highest, 80.0)
            one.solids[0].steady = "swings"  # its highest value may not have been seen yet: 2 % more
            ah._judge(one, None, 20.0, blown=blown)
            self.assertAlmostEqual(one.solids[0].unsure, least + 1.2, msg=(cells, blown))
            one.solids[0].steady = "settled"
            ah._judge(one, None, 20.0, blown=blown, held=("Chip",))
            self.assertEqual(one.solids[0].unsure, 0.0)

    def test_a_gap_that_is_closed_here_judges_neither_part(self):
        """Not with a finer grid either: the drawing must change, and the words must not say otherwise."""
        parts = [ag.SolidResult(n, 80.0, 79.0, 78.0, 2.0, 1.5, 0.5, 0.0, 9) for n in ("Chip", "Sink", "Board")]
        one = types.SimpleNamespace(
            solids=parts, fans=[], notes=[], coarse=types.SimpleNamespace(solids=parts), turbulence=None, wall_cells=0.0,
            balance=ag.Balance(made=2.0), steady="settled", grid=types.SimpleNamespace(cells=200000), touching=[("Chip", "Sink", 0.08)],
        )
        ah._judge(one, None, 20.0)
        self.assertEqual([s.vague for s in parts], [True, True, False])
        self.assertNotIn("finer grid", one.words)

    def test_out_of_rounds_is_not_settled(self):
        self.assertEqual(self.state(0.0, 0.0, settled=False).steady, "moving")


@needs_scipy
class Heat(unittest.TestCase):
    def test_heat_through_a_layered_wall_is_exact(self):
        case = ag.Case((0, 0, 0), (30, 20, 20), ambient=20.0)
        case.sides = {"x-": ag.Side(held=80.0), "x+": ag.Side(film=12.0)}
        case.solids = [ag.Solid("Steel", boxes=[((0, 0, 0), (10, 20, 20))], conductivity=16.0),
                       ag.Solid("Foam", boxes=[((10, 0, 0), (30, 20, 20))], conductivity=0.035)]
        r = ah.solve(case, ag.Options(cells=1500, flow=False, check=False))
        self.assertTrue(r.converged, r.words)
        self.assertAlmostEqual(r.sides["x+"]["heat"], 60 * 4e-4 / (0.01 / 16 + 0.02 / 0.035 + 1 / 12.0), places=5)

    def test_a_closed_box_gives_away_the_heat_its_chip_makes(self):
        r = ah.solve(box(), ag.Options(cells=6000))
        self.assertTrue(r.converged, r.words)
        self.assertLess(r.balance.missing, 0.01)
        self.assertAlmostEqual(r.balance.made, 2.0, places=6)
        chip = r.solid_result("Chip")
        self.assertGreater(chip.highest, r.solid_result("Board").lowest)
        self.assertGreater(chip.unsure, 0.0)
        self.assertIsNotNone(r.coarse)
        self.assertEqual({h["grid"] for h in r.history}, {1})

    def test_light_that_is_mirrored_on_counts(self):
        """The gap between two bare fins sends out far more than a flat plate of that metal: its walls pass the light on."""
        case = ag.Case((0, 0, 0), (40, 12, 60), ambient=20.0)
        case.sides = {k: ag.Side("open" if k == "z+" else "slip") for k in ag.SIDES}
        case.solids = [ag.Solid("Fins", boxes=[((0, 0, 0), (40, 12, 5)), ((0, 0, 0), (40, 1, 30)), ((0, 11, 0), (40, 12, 30))],
                                emissivity=0.2, held=60.0)]
        grid = (np.linspace(0, 40, 5), np.array([0, 1, 3.5, 6, 8.5, 11, 12.0]), np.array([0, 5, 10, 15, 20, 25, 30, 40, 60.0]))
        out = ah.solve(case, ag.Options(edges=grid, flow=False))
        flat = 5.670374e-8 * (333.15**4 - 293.15**4) * 0.04 * 0.012 * 0.2
        self.assertTrue(2.2 < out.balance.by_radiation / flat < 2.8, out.balance.by_radiation / flat)
        self.assertLess(out.balance.missing, 1e-3)

    def test_a_very_hot_body_settles_by_radiation(self):
        still = ag.Air(density=1.0, viscosity=1e-5, heat=1000.0, conductivity=1e-9, expansion=0.003)
        case = ag.Case((-60, -60, -60), (100, 100, 100), ambient=20.0, air=still)
        case.sides = {k: ag.Side("open") for k in ag.SIDES}
        case.solids = [ag.Solid("Cube", boxes=[((0, 0, 0), (40, 40, 40))], conductivity=1e4, power=1000.0, emissivity=0.6)]
        out = ah.solve(case, ag.Options(cells=2000, flow=False, check=False, tolerance=1e-6))
        right = (1000.0 / (0.6 * 5.670374e-8 * 6 * 0.04**2) + 293.15**4) ** 0.25 - 273.15
        self.assertEqual(out.steady, "settled")
        self.assertAlmostEqual(out.solid_result("Cube").mean, right, delta=1.0)

    def test_light_goes_through_the_open_part_of_a_grille_only(self):
        """Against the formula for a hollow body with an opening; the bars are as warm as the body they lie in."""
        still = ag.Air(density=1.0, viscosity=1e-5, heat=1000.0, conductivity=1e-9, expansion=0.003)
        walls = [((0, 0, 0), (100, 100, 5)), ((0, 0, 95), (100, 100, 100)), ((0, 0, 0), (5, 100, 100)),
                 ((95, 0, 0), (100, 100, 100)), ((0, 0, 0), (100, 5, 100)), ((0, 95, 0), (100, 100, 100))]
        e = np.array([-40, -20, 0, 5, 20, 35, 50, 65, 80, 95, 100, 120, 140.0])
        glow, shine = 0.3, 5.670374e-8 * (333.15**4 - 293.15**4)

        def sent(*frees, fan=False):
            case = ag.Case((-40, -40, -40), (140, 140, 140), ambient=20.0, air=still)
            case.sides = {k: ag.Side("open") for k in ag.SIDES}
            case.solids = [ag.Solid("Case", boxes=walls, held=60.0, emissivity=glow)]
            if fan:
                case.fans = [ag.Fan("Fan", (95, 20, 20), (100, 80, 80), flow=1e-9)]
            case.vents = [ag.Vent(f"Grille {free}", (95, 20, 20), (100, 80, 80), free=free) for free in frees]
            return ah.solve(case, ag.Options(edges=(e, e, e), flow=False, check=False)).balance.by_radiation

        closed = shine * glow * 0.06
        self.assertAlmostEqual(sent() / closed, 1.0, places=3)
        # a fan lets half through (an assumption); a guard on the same hole stops its share of what is left
        for frees, fan, free in (((1.0,), False, 1.0), ((0.4,), False, 0.4), ((0.01,), False, 0.01), ((), True, 0.5),
                                 ((0.4,), True, 0.2), ((0.5, 0.4), False, 0.2)):
            hole, inside = free * 0.0036, 6 * 0.09**2 - free * 0.0036
            right = shine * (glow * (0.06 - hole) + 1 / (1 / hole + (1 - glow) / (glow * inside)))
            self.assertAlmostEqual(sent(*frees, fan=fan) / right, 1.0, delta=0.015, msg=(frees, fan))

    def test_a_board_conducts_its_own_way_in_each_direction(self):
        """Heat made evenly in a block and led away at one side: the far side is P L / (2 k A) warmer."""
        for a in range(3):
            k = [50.0, 50.0, 50.0]
            k[a] = 0.5
            case = ag.Case((0, 0, 0), (10, 10, 10), ambient=20.0)
            case.sides = {ag.SIDES[2 * a]: ag.Side(held=20.0)}
            case.solids = [ag.Solid("Block", boxes=[((0, 0, 0), (10, 10, 10))], conductivity=tuple(k), power=0.1)]
            e = np.linspace(0, 10, 21)
            r = ah.solve(case, ag.Options(edges=(e, e, e), flow=False, check=False))
            self.assertAlmostEqual(r.solids[0].highest - 20.0, 0.1 * 0.01 / (2 * 0.5 * 1e-4), delta=0.05, msg=a)

    def test_the_error_of_thick_first_cells(self):
        """A slab warms still air in one direction only: the first cell loses d of the D degrees, so it is 2 d / D of the
        warm layer, and 1.5 times the square of that is missing, 0.2 at most."""
        case = ag.Case((0, 0, 0), (12, 1, 1), ambient=20.0)
        case.sides = {"x+": ag.Side("open"), **{k: ag.Side("slip") for k in ("y-", "y+", "z-", "z+")}}
        case.solids = [ag.Solid("Slab", boxes=[((0, 0, 0), (2, 1, 1))], conductivity=1e6, power=1.0)]
        for first, missing in ((0.1, 1.5 * 0.2**2), (0.5, 0.2)):
            run = ah._Run(case, ag.Grid(np.linspace(0, 12, 13), [0, 1], [0, 1]), ag.Options(turbulence="laminar"), ag.air_at(20.0), ["Slab"])
            body = np.flatnonzero(run.heat.body)
            run.heat.t[:] = 20.0
            run.heat.t[body] = 60.0
            run.heat.t[body.max() + run.space.s[0]] = 60.0 - first * 40.0
            q = run.heat.spread[0][body.max()] * first * 40.0
            run.heat.source[:] = 0.0
            run.heat.source[body] = q / len(body)
            self.assertAlmostEqual(ah._thick_walls(run), missing, places=4)

    def test_twice_the_heat_is_warmer(self):
        a, b = (ah.solve(box(power=p), ag.Options(cells=4000, check=False)) for p in (1.0, 2.0))
        self.assertGreater(b.solid_result("Chip").highest, a.solid_result("Chip").highest + 5)


@needs_scipy
class Air(unittest.TestCase):
    def duct(self, fans=(), vents=()):
        """A smooth duct of 40 x 40 mm without friction, open at the far end: only what lies in the way counts."""
        case = ag.Case((0, 0, 0), (100, 40, 40), gravity=(0, 0, 0), air=ag.Air(1.2, 1.8e-5, 1005.0, 0.026, 20.0))
        case.sides = {"x-": ag.Side("open"), "x+": ag.Side("open"), **{k: ag.Side("slip") for k in ("y-", "y+", "z-", "z+")}}
        case.fans, case.vents = list(fans), list(vents)
        e = np.linspace(0, 40, 5)
        return ah.solve(case, ag.Options(edges=(np.linspace(0, 100, 11), e, e), check=False, turbulence="laminar", tolerance=1e-5))

    def test_air_from_outside_is_sped_up_once_whatever_lies_in_the_hole(self):
        """Bernoulli: behind an opening the pressure is (1 + losses) rho v^2 / 2 below the room's."""
        near, far = ((0, 0, 0), (0, 40, 40)), ((100, 0, 0), (100, 40, 40))
        fan = ag.Fan("Fan", *far, axis=0, flow=0.0032)  # 2 m/s, sucks
        for losses in ((), (0.0,), (4.0,), (4.0, 6.0)):
            r = self.duct([fan], [ag.Vent(f"V{n}", *near, axis=0, loss=k) for n, k in enumerate(losses)])
            self.assertAlmostEqual(float(r.pressure[5].mean()) / (0.6 * 2.0**2), -(1 + sum(losses)), delta=0.01, msg=losses)
            for vent, k in zip(r.vents, losses):
                self.assertAlmostEqual(vent.flow_in, 0.0032, delta=1e-6)
                self.assertAlmostEqual(vent.pressure, 2.4 * k, delta=0.03)

    def test_a_guard_on_the_hole_of_a_fan_brakes_like_one_at_the_outlet(self):
        near, far = ((0, 0, 0), (0, 40, 40)), ((100, 0, 0), (100, 40, 40))
        fan = ag.Fan("Fan", *near, axis=0, curve=[(0.0, 20.0), (0.004, 0.0)])
        a, b, c = 0.6 * 10.0, 20.0 / 0.004 * 0.0016, -20.0  # 10 rho v^2 / 2 = 20 (1 - q / 0.004)
        right = (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a) * 0.0016
        self.assertLess(right, 0.7 * 0.004)
        for where in (near, far):
            r = self.duct([fan], [ag.Vent("Guard", *where, axis=0, loss=10.0)])
            self.assertAlmostEqual(r.fans[0].flow / right, 1.0, delta=0.005, msg=where)
        # a fan that always blows the same must push that much harder
        steady = ag.Fan("Fan", *near, axis=0, flow=0.0032)
        self.assertAlmostEqual(self.duct([steady]).fans[0].pressure, 0.0, delta=0.05)
        r = self.duct([steady], [ag.Vent("Guard", *near, axis=0, loss=10.0, resistance=3.0)])
        self.assertAlmostEqual(r.fans[0].pressure, 24.0 + 6.0, delta=0.3)

    def test_turbulent_air_takes_up_heat_as_measured(self):
        """Air whose heat spreads like its speed (Prandtl number 0.9, the turbulent one) must have one law for both;
        real air follows B. A. Kader's fit to measurements (Int. J. Heat Mass Transfer 24 (1981) 1541)."""
        law = ac.WallLaw(ac.PRANDTL_T)
        np.testing.assert_allclose(law.heat, law.wall, rtol=1e-3)
        pr = 0.71
        law = ac.WallLaw(pr)
        up = np.sqrt(law.re / law.wall)
        for yp in (100.0, 300.0, 1000.0):
            ours = pr * yp / np.interp(yp, law.re / up, law.heat)
            kader = 2.12 * math.log(1 + yp) + (3.85 * pr ** (1 / 3) - 1.3) ** 2 + 2.12 * math.log(pr)
            self.assertAlmostEqual(ours / kader, 1.0, delta=0.06, msg=yp)

    def test_a_fan_cools_and_what_goes_in_comes_out(self):
        still = ah.solve(box(vents=True), ag.Options(cells=6000, check=False))
        blown = ah.solve(box(fan=True), ag.Options(cells=6000, check=False))
        self.assertEqual(blown.converged, blown.steady != "moving")
        self.assertTrue(blown.words.startswith({"settled": "Settled:", "swings": "Swings ", "moving": "Not settled:"}[blown.steady]))
        for s in blown.solids:
            self.assertLessEqual(s.valley, s.highest)
            self.assertLessEqual(s.highest, s.peak)
            self.assertAlmostEqual(s.swing, s.peak - s.valley)
        self.assertIn("may really be cooler than shown", blown.words)
        self.assertNotIn("may really be cooler than shown", still.words)
        self.assertLess(blown.solid_result("Chip").highest, still.solid_result("Chip").highest - 5)
        fan, grille = blown.fan("Fan"), blown.vent("Grille")
        self.assertAlmostEqual(fan.flow, grille.flow_out - grille.flow_in, delta=0.01 * fan.flow)
        # the working point lies on the line of the data sheet
        self.assertAlmostEqual(fan.pressure, 20.0 * (1 - fan.flow / 0.004), delta=0.2)

    def test_warm_air_rises(self):
        r = ah.solve(box(), ag.Options(cells=6000, check=False))
        self.assertGreater(float(r.velocity_at([(47.0, 29.0, 20.0)])[0][2]), 0.0)

    def test_warm_air_in_a_narrow_gap_rises_as_fast_as_its_weight_says(self):
        """No Boussinesq in the answer: weights, viscosity at the plates' temperature, ideal gas. The solver once
        counted the thinning of the warm air twice and was 12 % too slow here."""
        case = ag.Case((0, 0, 0), (1, 10, 100), ambient=20.0)
        case.sides = {"x-": ag.Side(held=60.0), "x+": ag.Side(held=60.0), "y-": ag.Side("slip"),
                      "y+": ag.Side("slip"), "z-": ag.Side("open"), "z+": ag.Side("open")}
        e = (np.linspace(0, 1, 11), [0, 10], np.linspace(0, 100, 41))
        r = ah.solve(case, ag.Options(edges=e, check=False, turbulence="laminar", tolerance=1e-5))
        warm, room = ag.air_at(60.0), ag.air_at(20.0)
        exact = (room.density - warm.density) * ag.GRAVITY * 1e-6 / 12 / warm.viscosity
        ours = float(r.velocity[:, 0, 20, 2].mean())
        self.assertAlmostEqual(ours / exact, 1.0 + ag.gap_error(10), delta=0.02)

    def test_a_creeping_flow_is_not_called_settled(self):
        """A lid-driven cavity at Re 100: it creeps to its answer, and was once taken for a swinging flow."""
        e = np.linspace(0, 1000.0, 34)
        case = ag.Case((0, 0, 0), (1000, 1000, 100), gravity=(0, 0, 0), air=ag.Air(1.0, 0.01, 1.0, 1.0, 1.0))
        case.sides = {"y+": ag.Side(velocity=(1, 0, 0)), "z-": ag.Side("slip"), "z+": ag.Side("slip")}
        r = ah.solve(case, ag.Options(edges=(e, e, [0, 100]), check=False, turbulence="laminar", tolerance=1e-4, rounds=1000))
        self.assertTrue(r.converged, r.words)
        self.assertAlmostEqual(float(r.velocity[16, 16, 0, 0]), -0.20581, delta=0.006)  # Ghia 1982, y = 0.5

    def test_a_square_duct_brakes_and_warms_the_air_as_in_the_books(self):
        """Shah and London 1978: friction times Re 56.91, Nusselt number 2.976. Long thin cells and walls on four
        sides: here the pressure once came out as zero although every other test passed."""
        high, n, speed = 10.0, 12, 0.775
        air = ag.air_at(25.0)
        re = speed * high * 1e-3 * air.density / air.viscosity
        y = np.concatenate([[0.0], np.cumsum(np.full(n, high / n))])
        x = np.concatenate([[0.0], np.cumsum(1.05 ** np.arange(40))]) * 600.0 / np.sum(1.05 ** np.arange(40))
        case = ag.Case((0, 0, 0), (600, high, high), gravity=(0, 0, 0), air=air)
        wall = ag.Side(held=26.0)
        case.sides = {"x+": ag.Side("open"), "y-": wall, "y+": wall, "z-": wall, "z+": wall}
        case.fans = [ag.Fan("in", (0, 0, 0), (0, high, high), flow=speed * high * high * 1e-6)]
        r = ah.solve(case, ag.Options(edges=(x, y, y), check=False, turbulence="laminar", tolerance=1e-4))
        self.assertEqual(r.steady, "settled", r.words)
        self.assertLess(r.balance.missing, 1e-3)
        i, j, c = 30, 36, 0.5e-3 * (x[1:] + x[:-1])
        p, u = r.pressure.mean((1, 2)), r.velocity[..., 0]
        bulk = (r.temperature * u).mean((1, 2)) / u.mean((1, 2))
        friction = (p[i] - p[j]) / (c[j] - c[i]) * 0.01 / (0.5 * air.density * speed**2)
        taken = air.density * speed * air.heat * 0.01 / 4 * math.log((26 - bulk[i]) / (26 - bulk[j])) / (c[j] - c[i])
        self.assertAlmostEqual(friction * re, 56.91, delta=0.03 * 56.91)
        self.assertAlmostEqual(taken * 0.01 / air.conductivity, 2.976, delta=0.04 * 2.976)

    def test_the_eddy_behind_a_step_stands_still(self):
        """Gartling's step (1990). With too few sweeps per round the eddies wandered for ever, and their mean was
        called settled. The grid is rough, so the place where the eddy ends (6.1) is only near."""
        high, up, n = 100.0, 400.0, 20
        y = np.linspace(0, high, n + 1)
        x = np.concatenate([np.linspace(0, up, 21), up + np.linspace(0, 1500, 101)[1:], np.linspace(1950, 2900, 20)])
        case = ag.Case((0, 0, 0), (x[-1], high, 10), gravity=(0, 0, 0), air=ag.Air(1.0, 0.1 / 800, 1.0, 1.0, 1.0))
        case.sides = {"x+": ag.Side("open"), "z-": ag.Side("slip"), "z+": ag.Side("slip")}
        case.solids = [ag.Solid("Step", boxes=[((0, 0, 0), (up, high / 2, 10))])]
        case.fans = [ag.Fan("Fan", (0, high / 2, 0), (0, high, 10), flow=0.5e-3)]
        r = ah.solve(case, ag.Options(edges=(x, y, [0, 10]), check=False, turbulence="laminar", tolerance=1e-3, rounds=800))
        self.assertTrue(r.converged, r.words)
        floor = r.velocity[21:120, 0, 0, 0]
        turns = np.flatnonzero(floor[:-1] * floor[1:] < 0)
        self.assertEqual(len(turns), 1, "one eddy on the floor, not a row of them")
        self.assertAlmostEqual((x[21 + turns[0] + 1] - up) / high, 5.3, delta=0.9)

    def test_small_holes_brake_slow_air_more(self):
        speeds = np.array([0.01, 0.1, 5.0])
        loss = ag.grille_loss(0.4, 2.0, speeds)
        self.assertGreater(loss[0], loss[1])
        self.assertGreater(loss[1], 1.5 * ag.grille_loss(0.4))
        self.assertEqual(loss[2], ag.grille_loss(0.4))  # fast air: the handbook's number
        wide, fine = box(vents=True), box(vents=True)
        for v in fine.vents:
            v.hole = 2.0
        wide, fine = (ah.solve(c, ag.Options(cells=4000, check=False)) for c in (wide, fine))
        self.assertLess(fine.vent("Low").flow_in, 0.8 * wide.vent("Low").flow_in)
        self.assertGreaterEqual(fine.solid_result("Chip").highest, wide.solid_result("Chip").highest)

    def test_too_few_rounds_are_not_called_settled(self):
        r = ah.solve(box(), ag.Options(cells=4000, check=False, rounds=5))
        self.assertFalse(r.converged)
        self.assertIn("Do not rely", r.words)

    def test_a_narrow_gap_is_said(self):
        case = box()
        r = ah.solve(case, ag.Options(cells=4000, check=False))
        self.assertTrue(any("across it" in n and "warmer" in n for n in r.notes), r.notes)


@needs_scipy
class Grid(unittest.TestCase):
    def test_the_gaps_between_fins_come_before_empty_air(self):
        """A heat sink in a long empty duct: with 2 cells between the fins it came out 48 % too hot."""
        case = ag.Case((0, 0, 0), (300, 50, 43))
        case.sides = {"x+": ag.Side("open")}
        fins = [((92, 7 + 5.67 * i, 3), (128, 9 + 5.67 * i, 41)) for i in range(7)]
        case.solids = [ag.Solid("Sink", boxes=[((85, 0, 0), (135, 50, 3))] + fins, conductivity=130.0, power=25.0)]
        case.fans = [ag.Fan("Fan", (0, 0, 3), (0, 50, 43), flow=0.0074)]
        grid = ag.make_grid(case, ag.Options(cells=40000))
        self.assertLessEqual(grid.cells, 40000)
        self.assertGreaterEqual(int(((grid.y > 9.01) & (grid.y < 12.66)).sum()) + 1, 4)

    def test_a_duct_keeps_its_cells_for_the_gaps_between_the_fins(self):
        """With 3 cells between the fins this measured heat sink is 30 % too warm, with 4 it is 5 %."""
        case = ag.Case((0, 0, 0), (300, 50, 43))
        case.sides = {"x+": ag.Side("open")}
        fins = [((92, 7 + 5.61 * i, 3), (128, 9 + 5.61 * i, 41)) for i in range(7)]
        case.solids = [ag.Solid("Floor", boxes=[((0, 0, 0), (300, 50, 3))], conductivity=1e-4),
                       ag.Solid("Sink", boxes=[((85, 0, 0), (135, 50, 3))] + fins, conductivity=130.0),
                       ag.Solid("Heater", boxes=[((85, 0, 0), (135, 50, 0.5))], conductivity=130.0, power=25.0)]
        case.fans = [ag.Fan("Fan", (0, 0, 3), (0, 50, 43), flow=0.0074)]
        grid = ag.make_grid(case, ag.Options(cells=40000))
        self.assertGreaterEqual(int(((grid.y > 9.01) & (grid.y < 12.60)).sum()) + 1, 4)

    def test_thin_cells_outside_a_case_and_through_a_board_with_a_chip(self):
        lo, hi = ag.open_air((0, 0, 0), (100, 60, 30))
        case = box()
        case.lo, case.hi = lo, hi
        case.sides = {k: ag.Side("open") for k in ag.SIDES}
        grid = ag.make_grid(case, ag.Options(cells=40000))
        self.assertLessEqual(grid.cells, 40000)
        for edges, a, b in zip(grid.edges, (0, 0, 0), (100, 60, 30)):
            self.assertLess(a - edges[edges < a - 1e-6].max(), 1.7)
            self.assertLess(edges[edges > b + 1e-6].min() - b, 1.7)
        through = grid.z[(grid.z > 8 - 1e-6) & (grid.z < 9.6 + 1e-6)]
        self.assertGreaterEqual(len(through) - 1, ag.PLATE_CELLS)
        # a plate of metal or of insulation, or a board without a chip on it, needs no more cells than before
        for k in (200.0, 1e-4):
            case.solids[1].conductivity = k
            self.assertEqual(ag._hot_plates(case), [[], [], []])
        case = box(power=0.0)
        self.assertEqual(ag._hot_plates(case), [[], [], []])


@needs_scipy
class Person(unittest.TestCase):
    def test_cancel_stops(self):
        with self.assertRaises(ag.Stopped):
            ah.solve(box(), ag.Options(cells=4000), lambda *_: False)

    def test_what_cannot_be_solved_is_refused_with_a_reason(self):
        case = box()
        case.solids[2].conductivity = 0.0
        with self.assertRaises(ag.BadCase):
            ah.solve(case, ag.Options(cells=4000))
        case = box()
        case.solids[2].boxes = [((400, 0, 0), (410, 10, 10))]  # outside, but it makes heat
        with self.assertRaises(ag.BadCase):
            ah.solve(case, ag.Options(cells=4000))

        with self.assertRaisesRegex(ag.BadCase, "nothing to work out"):  # it once ran away to infinity
            ah.solve(ag.Case((0, 0, 0), (60, 60, 60)), ag.Options(cells=2000))
        case = box(fan=True)
        case.fans.append(ag.Fan("Second", (0, 20, 5), (2, 50, 25), flow=0.001))
        with self.assertRaisesRegex(ag.BadCase, "Fan and Second blow through the same hole"):
            ah.solve(case, ag.Options(cells=4000))
        case.fans[1].lo, case.fans[1].hi = (0, 45, 5), (2, 55, 25)  # beside it
        ah.check_case(case, ag.Options())
        case.fans[1].lo, case.fans[1].hi = (2, 15, 5), (4, 45, 25)  # behind it
        ah.check_case(case, ag.Options())

    def test_two_parts_a_hair_apart_are_named(self):
        """Gaps up to 0.1 mm close on every grid, though so much air keeps much heat back."""
        for gap, told in ((0.0, []), (0.08, [("Sink", "Chip")]), (0.12, [])):
            case = ag.Case((-20, -20, 0), (60, 60, 60), ambient=25.0)
            case.sides = {k: ag.Side("open") for k in ag.SIDES}
            case.solids = [ag.Solid("Sink", boxes=[((0, 0, 3.6 + gap), (40, 40, 12.6 + gap))], conductivity=200.0),
                           ag.Solid("Chip", boxes=[((14, 14, 1.6), (26, 26, 3.6))], conductivity=100.0, power=5.0)]
            r = ah.solve(case, ag.Options(cells=4000, flow=False, check=False))
            self.assertEqual([t[:2] for t in r.touching], told, gap)
            self.assertEqual([s.vague for s in r.solids], [bool(told)] * 2, gap)
            self.assertEqual([n for n in r.notes if "Sink and Chip are drawn 0.08 mm apart" in n] != [], bool(told), gap)

    def test_air_that_no_grid_has_is_counted(self):
        """Two aluminium blocks, 2 W from one to the other through g mm of air: g / (k A) more K, whether the grid has that air or not."""
        def block(low, high):
            points = np.array([(x, y, z) for x in (0.0, 20.0) for y in (0.0, 20.0) for z in (low, high)])
            faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
            return points, np.array([t for a, b, c, d in faces for t in ((a, b, c), (a, c, d))])

        drop = {}
        for gap in (0.0, 0.05, 0.09, 0.2):
            case = ag.Case((-5, -5, 0), (25, 25, 30), ambient=25.0)
            case.solids = [ag.Solid("Low", mesh=block(0.0, 10.0), conductivity=200.0, held=25.0, emissivity=0.0),
                           ag.Solid("High", mesh=block(10.0 + gap, 20.0 + gap), conductivity=200.0, power=2.0, emissivity=0.0)]
            r = ah.solve(case, ag.Options(cells=4000, flow=False, check=False, radiation=False))
            drop[gap] = r.solid_result("High").lowest - 25.0
            self.assertEqual(r.touching, [])
        air = ag.air_at(25.0).conductivity
        for gap in (0.05, 0.09, 0.2):
            by_hand = 2.0 * gap * 1e-3 / (air * 4e-4)
            self.assertAlmostEqual((drop[gap] - drop[0.0]) / by_hand, 1.0, delta=0.1, msg=gap)  # (some goes round by the sides)

    def test_a_result_is_the_same_after_saving(self):
        r = ah.solve(box(fan=True), ag.Options(cells=4000, check=False))
        r.touching = [("Board", "Chip", 0.08)]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "air.npz")
            r.save(path)
            again = ag.load_result(path)
        np.testing.assert_allclose(again.temperature, r.temperature, rtol=1e-4)
        self.assertEqual((again.words, again.notes, again.converged, again.touching), (r.words, r.notes, r.converged, r.touching))
        self.assertAlmostEqual(again.solid_result("Chip").highest, r.solid_result("Chip").highest)
        self.assertAlmostEqual(again.fan("Fan").flow, r.fan("Fan").flow)

    def test_colours_and_airflow_lines(self):
        r = ah.solve(box(fan=True), ag.Options(cells=4000, check=False))
        t = r.temperature_at([(47.0, 29.0, 11.6), (47.0, 29.0, 9.6)], solid=2)
        self.assertTrue(np.isfinite(t).all())
        self.assertLessEqual(float(t.max()), r.solid_result("Chip").highest + 1e-6)
        points, speeds = r.airflow_lines([(10.0, 30.0, 20.0)])[0]
        self.assertGreater(len(points), 5)
        self.assertEqual(len(points), len(speeds))


def report():
    """For tools/fission180/run_tests.sh, inside FreeCAD: every test must run here, none may be skipped.
    Writes "passed" or "failed" to the file FISSION180_AIR_OUT."""
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    good = result.wasSuccessful() and result.testsRun > 0 and not result.skipped
    print("[Fission 180] air %s: %d tests, %d skipped" % ("passed" if good else "FAILED", result.testsRun, len(result.skipped)))
    with open(os.environ["FISSION180_AIR_OUT"], "w") as f:
        f.write("passed\n" if good else "failed\n")


if __name__ == "__main__":
    unittest.main()
