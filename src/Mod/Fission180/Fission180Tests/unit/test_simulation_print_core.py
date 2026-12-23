# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of a 3D-printed body (fission180/simulation_print_core.py) without FreeCAD: settings, the
mixes of walls and infill, strength across the layers, how much of a tetrahedron is within a wall."""

import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import simulation_core as core  # noqa: E402
from fission180 import simulation_print_core as rules  # noqa: E402

PLA = {"youngs_mpa": 3640.0, "poisson": 0.36, "density": 1240.0, "yield_mpa": 35.9, "ultimate_mpa": 26.4}


class Settings(unittest.TestCase):
    def test_whole_and_within_limits(self):
        self.assertIsNone(rules.options(None))
        found = rules.options({"infill": 250, "walls": 2.0, "direction": [0, 0, 5], "colour": "red"})
        self.assertEqual(found, dict(rules.DEFAULTS, infill=100.0, walls=2))
        self.assertIsInstance(found["walls"], int)
        self.assertEqual(rules.options({"direction": [0, 0, 0]})["direction"], [0.0, 0.0, 1.0])
        found["direction"][2] = 9.0  # (nobody changes the defaults through it)
        self.assertEqual(rules.DEFAULTS["direction"], [0.0, 0.0, 1.0])

    def test_words(self):
        text = rules.describe(rules.options({"walls": 1, "direction": [-1, 0, 0]}))
        self.assertEqual(text, "20 % infill, 1 wall, layers stacked along X")
        name, _props = rules.effective("PLA", PLA, rules.options({}), 0.5)
        self.assertEqual(name, "PLA, 3D-printed, 20 %")
        self.assertEqual((rules.plain_name(name), rules.mark_of(name + "#1.4")), ("PLA", ", 3D-printed, 20 %"))
        self.assertEqual(rules.base_name(name + "#1.4"), name)


class Values(unittest.TestCase):
    def test_between_nothing_and_solid(self):
        last = (0.0, 0.0, 0.0)
        for infill in (5, 20, 50, 80, 100):
            found = rules.infill_shares(rules.options({"infill": infill}))
            self.assertTrue(all(a > b for a, b in zip(found, last)), found)
            self.assertLessEqual(max(found[1:]), found[0] + 1e-12)
            last = found
        self.assertEqual(last, (1.0, 1.0, 1.0))
        self.assertAlmostEqual(rules.conducts(0.13, 1.0), 0.13)
        self.assertAlmostEqual(rules.conducts(0.13, 0.0), 0.026)

    def test_full_print_and_hollow(self):
        _name, full = rules.effective("PLA", PLA, rules.options({"infill": 100}), 1.0)
        self.assertAlmostEqual(full["youngs_mpa"], 0.7 * 3640)
        self.assertEqual((full["density"], full["yield_mpa"]), (1240.0, 35.9))
        self.assertAlmostEqual(rules.weakest(full), 26.4 * 0.33)  # (it breaks before it yields)
        self.assertEqual(rules.weakest(PLA), 26.4)
        _name, half = rules.effective("PLA", PLA, rules.options({"infill": 0}), 0.5)
        self.assertAlmostEqual(half["density"], 620.0)
        self.assertEqual(PLA["youngs_mpa"], 3640.0)

    def test_safety(self):
        printed = dict(rules.options({"infill": 100}), across=0.33)
        along, across, pressed = [5.0, 0, 0, 0, 0, 0], [0, 0, 5.0, 0, 0, 0], [0, 0, -5.0, 0, 0, 0]
        found = rules.safety([along, across, pressed, [0] * 6], [1, 1, 1, 1], 35.9, printed)
        wanted = [35.9 / 5, 0.33 * 35.9 / 5, 35.9 / 5, core.SAFETY_CAP]
        np.testing.assert_allclose(found, wanted)

    def test_wall_sizes_and_note(self):
        usual = rules.options({})
        self.assertEqual(rules.wall_sizes([("a", rules.options({"infill": 100}), 1e6)]), {})
        self.assertAlmostEqual(rules.wall_sizes([("a", usual, 1000.0)])["a"], 1.2)
        big = rules.wall_sizes([("a", usual, 1e6)])["a"]
        self.assertAlmostEqual(8.5 * 1e6 / big**3, rules.WALL_ELEMENTS)
        self.assertIsNone(rules.wall_note("A", usual, 1.4))
        for size, off in ((1.6, 20), (2.4, 35), (4.0, 50), (6.0, 65), (8.0, 70), (9.0, 85)):
            self.assertIn("up to about %d %%" % off, rules.wall_note("A", usual, size))
        # (measured: elements so many times the skin, how much too soft)
        for times, measured in ((1.6, 12), (2.1, 21), (3.03, 32), (5.6, 53)):
            said = int(rules.wall_note("A", usual, times).split("up to about ")[1].split(" ")[0])
            self.assertTrue(measured <= said <= measured + 15, (times, said))


class Shares(unittest.TestCase):
    def test_part_of_a_tetrahedron(self):
        random = np.random.default_rng(1)
        weights = random.dirichlet([1, 1, 1, 1], 40000)
        values = random.uniform(-0.5, 2.5, (40, 4))
        sampled = (weights @ values.T < 1.0).mean(axis=0)
        np.testing.assert_allclose(rules.part_below(values), sampled, atol=0.01)

    def test_a_cube_with_walls(self):
        """A 10 mm cube of 6 x 8^3 tetrahedra, walls of 1.35 and layers of 1 mm: the solid share is the
        box less its hollow."""
        n, size = 8, 10.0
        ticks = np.linspace(0, size, n + 1)
        xyz = np.array([[x, y, z] for x in ticks for y in ticks for z in ticks])
        at = lambda i, j, k: (i * (n + 1) + j) * (n + 1) + k  # noqa: E731
        ways = [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]
        tets = []
        for i in range(n):
            for j in range(n):
                for k in range(n):
                    for way in ways:
                        corner, row = [i, j, k], [at(i, j, k)]
                        for axis in way:
                            corner[axis] += 1
                            row.append(at(*corner))
                        tets.append(row)
        shares = rules.solid_shares(xyz, np.array(tets), rules.options({}))
        hollow = (size - 2.7) ** 2 * (size - 2.0) / size**3
        self.assertAlmostEqual(shares.mean(), 1 - hollow, delta=0.02)
        self.assertTrue(shares.min() == 0.0 and shares.max() > 0.99)
        mixes = rules.bins(dict(enumerate(shares.tolist())))
        self.assertLessEqual(len(mixes), rules.BINS)
        self.assertAlmostEqual(sum(s * len(e) for s, e in mixes) / len(tets), shares.mean())

    def test_orientation(self):
        for direction in ([0, 0, 1], [1, 0, 0], [1, 2, 3]):
            _name, card = rules.orientation(1, direction)
            six = [float(v) for v in card.splitlines()[1].split(",")]
            third = np.cross(six[:3], six[3:])
            np.testing.assert_allclose(third, core.unit_vector(direction), atol=1e-9)


if __name__ == "__main__":
    unittest.main()
