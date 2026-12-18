# SPDX-License-Identifier: LGPL-2.1-or-later
"""drawing_track_core: a drawing dimension's reference re-found on the element its source is
seen as now (bug hunt 2026-12-18: a 20 mm dimension read 0 after its part was driven)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fission180 import drawing_track_core as core  # noqa: E402


def line(a, b):
    return {"kind": "line", "p1": a, "p2": b}


class Same(unittest.TestCase):
    def test_a_line_either_way_round(self):
        self.assertTrue(core.same(line((0, 0), (20, 0)), line((20, 0), (0, 0))))

    def test_a_line_moved_is_another(self):
        self.assertFalse(core.same(line((0, 0), (20, 0)), line((50, 0), (70, 0))))

    def test_a_line_is_not_a_vertex(self):
        self.assertFalse(core.same({"kind": "vertex", "point": (0, 0)}, line((0, 0), (0, 0))))

    def test_circle_centre_and_radius(self):
        c = {"kind": "circle", "center": (1, 2), "radius": 4}
        self.assertTrue(core.same(dict(c), c))
        self.assertFalse(core.same(dict(c, radius=4.5), c))
        self.assertFalse(core.same(dict(c, kind="arc"), c))

    def test_arc_ends_when_both_known(self):
        a = {"kind": "arc", "center": (0, 0), "radius": 5, "ends": [(5, 0), (0, 5)]}
        b = dict(a, ends=[(0, 5), (5, 0)])
        self.assertTrue(core.same(a, b))
        self.assertFalse(core.same(dict(a, ends=[(-5, 0), (0, -5)]), b))
        self.assertTrue(core.same({k: v for k, v in a.items() if k != "ends"}, b))

    def test_vertex(self):
        self.assertTrue(core.same({"kind": "vertex", "point": (3, 4)}, {"kind": "vertex", "point": (3, 4.00001)}))
        self.assertFalse(core.same(None, {"kind": "vertex", "point": (3, 4)}))


class Find(unittest.TestCase):
    def test_the_edge_where_the_moved_part_is_now(self):
        # Edge6 was the Post's 20 mm edge; after the drive Edge6 is a vertical edge and the
        # Post's edge is Edge9
        elems = [
            ("Edge6", line((10, -10), (10, 10))),
            ("Edge9", line((40, 10), (60, 10))),
            ("Vertex2", {"kind": "vertex", "point": (40, 10)}),
        ]
        self.assertEqual(core.find(elems, line((60, 10), (40, 10))), ["Edge9"])
        self.assertEqual(core.find(elems, line((0, 0), (1, 1))), [])


class Degenerate(unittest.TestCase):
    def test_a_line_seen_end_on(self):
        self.assertTrue(core.degenerate(line((1, 1), (1, 1))))
        self.assertFalse(core.degenerate(line((1, 1), (2, 1))))
        self.assertTrue(core.degenerate(None))


class Stored(unittest.TestCase):
    def test_round_trip(self):
        text = core.encode("Body", "Edge12", "line", 20.0, [0, 0, 0, 0, 0, 0, 1])
        self.assertEqual(core.decode(text)["element"], "Edge12")

    def test_unreadable_is_none(self):
        self.assertIsNone(core.decode(""))
        self.assertIsNone(core.decode("{"))
        self.assertIsNone(core.decode('{"body": "B"}'))

    def test_same_place(self):
        a = [1, 2, 3, 0, 0, 0, 1]
        self.assertTrue(core.same_place(a, [1, 2, 3, 0, 0, 0, -1]))
        self.assertFalse(core.same_place(a, [1, 2, 4, 0, 0, 0, 1]))
        self.assertFalse(core.same_place(a, None))


if __name__ == "__main__":
    unittest.main()
