# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D view's seam lines cut out of FreeCAD's line list (fission180/seam_edges.py,
collapse / polylines: no FreeCAD needed). A hidden edge's line is shrunk to no length (twice
its first point: it draws nothing) and every other line keeps its number: FreeCAD names a
picked line "EdgeN" from Coin's count of the lines before it, and Coin does not count a line
of ONE point (seam_edges_check F picks such lines with Coin itself)."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import seam_edges as se  # noqa: E402

# three edges: a circle (0..3), a seam (4, 5), a circle (6..9)
INDEX = [0, 1, 2, 3, 0, -1, 4, 5, -1, 6, 7, 8, 9, 6, -1]


class Polylines(unittest.TestCase):
    def test_lines_by_their_ends(self):
        self.assertEqual(se.polylines(INDEX), [[0, 1, 2, 3, 0], [4, 5], [6, 7, 8, 9, 6]])
        self.assertEqual(se.count_lines(INDEX), 3)

    def test_a_last_line_without_its_end(self):
        self.assertEqual(se.polylines([1, 2, -1, 3, 4]), [[1, 2], [3, 4]])

    def test_empty(self):
        self.assertEqual(se.polylines([]), [])
        self.assertEqual(se.count_lines([]), 0)


class Collapse(unittest.TestCase):
    def test_the_seam_shrinks_to_no_length(self):
        out = se.collapse(INDEX, {1})
        self.assertEqual(out, [0, 1, 2, 3, 0, -1, 4, 4, -1, 6, 7, 8, 9, 6, -1])

    def test_never_one_point(self):
        # (Coin counts no line of one point: every edge after it was named one too low)
        for line in se.polylines(se.collapse(INDEX, {0, 1, 2})):
            self.assertGreaterEqual(len(line), 2)

    def test_every_line_keeps_its_number(self):
        out = se.collapse(INDEX, {1})
        self.assertEqual(se.count_lines(out), se.count_lines(INDEX))
        self.assertEqual(se.polylines(out)[2], se.polylines(INDEX)[2])

    def test_nothing_hidden_changes_nothing(self):
        self.assertIsNone(se.collapse(INDEX, set()))
        self.assertIsNone(se.collapse(INDEX, {7}))  # (no such line)

    def test_twice_is_once(self):
        # (the 3D view's sensor hears its own write: the second pass must change nothing)
        once = se.collapse(INDEX, {1})
        self.assertIsNone(se.collapse(once, {1}))

    def test_as_if_each_line_was_gone_through(self):
        def slowly(index, hidden):
            lines = se.polylines(index)
            gone = {k for k in hidden if 0 <= k < len(lines) and lines[k] and not se.shrunk(lines[k])}
            out = [n for k, line in enumerate(lines) for n in ([line[0]] * 2 if k in gone else line) + [-1]]
            return out if gone else None

        some = random.Random(7)
        for _ in range(3000):
            index = []
            for _line in range(some.randrange(6)):  # (empty lines and lines of one point too)
                index += [some.randrange(4) for _ in range(some.randrange(5))] + [-1]
            index += [some.randrange(4) for _ in range(some.randrange(3))]  # (a last one without its end)
            hidden = {some.randrange(-1, 7) for _ in range(some.randrange(4))}
            self.assertEqual(se.collapse(index, hidden), slowly(index, hidden), (index, hidden))
            self.assertEqual(se.count_lines(index), len(se.polylines(index)), index)

    def test_several(self):
        out = se.collapse(INDEX, {0, 2})
        self.assertEqual(se.polylines(out), [[0, 0], [4, 5], [6, 6]])

    def test_shrunk(self):
        self.assertTrue(se.shrunk([4, 4]))
        self.assertTrue(se.shrunk([4]))
        self.assertFalse(se.shrunk([4, 5]))
        self.assertFalse(se.shrunk([0, 1, 2, 3, 0]))


if __name__ == "__main__":
    unittest.main()
