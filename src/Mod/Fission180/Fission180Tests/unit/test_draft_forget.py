# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft's kept shapes are let go when a Draft dialog or a design closes (drafting.forget,
draft_walls.forget: S04-05, 56 MB after one dragged symmetric draft). Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import draft_walls, drafting  # noqa: E402


class ForgetTests(unittest.TestCase):
    def test_every_cache_is_emptied(self):
        drafting._FACE_AT[("k", 1, 2, 3)] = ("Face1", object())
        drafting._remember(("k",), object(), object())
        drafting._UNPLACED.append(("k", object(), object()))
        drafting._VOLUMES.append(("k", object(), 1.0))
        draft_walls._cached(("engine", "k"), lambda: (["Face1"], object()))
        drafting.forget()
        self.assertEqual(drafting._FACE_AT, {})
        self.assertEqual(drafting._RESULTS, [])
        self.assertEqual(drafting._UNPLACED, [])
        self.assertEqual(drafting._VOLUMES, [])
        self.assertEqual(draft_walls._CACHE, {})

    def test_the_same_lists_stay(self):
        """Emptied in place: whoever holds the module's lists sees them empty."""
        results, unplaced, volumes = drafting._RESULTS, drafting._UNPLACED, drafting._VOLUMES
        face_at, walls = drafting._FACE_AT, draft_walls._CACHE
        drafting.forget()
        self.assertIs(drafting._RESULTS, results)
        self.assertIs(drafting._UNPLACED, unplaced)
        self.assertIs(drafting._VOLUMES, volumes)
        self.assertIs(drafting._FACE_AT, face_at)
        self.assertIs(draft_walls._CACHE, walls)

    def test_a_cache_fills_again_after(self):
        drafting.forget()
        made = []
        draft_walls._cached(("engine", "again"), lambda: made.append(1) or (["Face2"], None))
        draft_walls._cached(("engine", "again"), lambda: made.append(1) or (["Face2"], None))
        self.assertEqual(made, [1])
        drafting.forget()


if __name__ == "__main__":
    unittest.main()
