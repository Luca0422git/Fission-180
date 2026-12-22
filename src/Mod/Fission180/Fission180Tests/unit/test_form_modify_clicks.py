# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert Point's clicks: each place belongs to the ray of its own click."""

import types
import unittest

import numpy as np

from fission180 import form_cage as fc, form_modify as fm


class Clicks(unittest.TestCase):
    def test_each_click_has_its_own_place(self):
        """Edges along X from 0 to 10 at y = 0 and y = 10, clicked at x = 2 and x = 5.3 (the middle takes
        hold); the dialog only refreshes after the second."""
        points = np.array([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)], dtype=float)
        look = types.SimpleNamespace(points=points, chain_of={(0, 1): [0, 1], (2, 3): [2, 3]})
        picks = {"edges": [], "points": []}
        panel = types.SimpleNamespace(
            picks=lambda: picks, values={}, schedule=lambda: None,
            session=types.SimpleNamespace(base=types.SimpleNamespace(look=look)))  # fmt: skip
        clicks = fm.Clicks(panel)
        self.assertFalse(clicks.clicked((2, 0, 50), (0, 0, -1)))
        picks["edges"].append((0, 1))
        clicks.clicked((5.3, 10, 50), (0, 0, -1))
        picks["edges"].append((2, 3))
        clicks.update()
        found = {edge: at for _kind, edge, at in panel.values["places"]}
        self.assertAlmostEqual(found[(0, 1)], 0.2, places=2)
        self.assertEqual(found[(2, 3)], 0.5)
        self.assertEqual(fc.edge(3, 2), (2, 3))


if __name__ == "__main__":
    unittest.main()
