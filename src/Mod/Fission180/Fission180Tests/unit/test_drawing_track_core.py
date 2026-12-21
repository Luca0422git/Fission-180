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


class Root(unittest.TestCase):
    """An element's history name without the steps that only passed it on (2026-12-21: a boss
    added after a hole renumbered the edges, and the hole's dimension said the boss's 6 mm)."""

    HOLE = "Edge3;:M;CUT;:H-8dc:7,E;:H8dc,E;:H8dd,E"

    def test_steps_that_leave_it_alone_do_not_count(self):
        later = "Edge3;:M;CUT;:H-8dc:7,E;:H8dc,E;:H901,E;:H8dd,E"
        self.assertEqual(core.root(self.HOLE), core.root(later))
        self.assertEqual(core.root(""), "")

    def test_two_holes_differ_and_whose_edge_it_was_stays(self):
        self.assertNotEqual(core.root(self.HOLE), core.root(self.HOLE.replace("-8dc", "-8db")))
        self.assertEqual(core.root("Edge10;:H281,E;:H282,E"), "Edge10;:H281,E")

    def test_found_whole_trimmed_or_untrimmed_never_cut_in_two(self):
        bottom = "Edge10;:H281,E"
        trimmed = bottom + ";:M;FLT;:H284:7,E"
        self.assertEqual(core.by_root(bottom, {"Edge5": bottom, "Edge6": "Edge1;:H281,E"}), "Edge5")
        self.assertEqual(core.by_root(bottom, {"Edge4": trimmed}), "Edge4")
        self.assertEqual(core.by_root(trimmed, {"Edge5": bottom}), "Edge5")
        cut = {"Edge3": bottom + ";:M2;CUT;:H284:8,E", "Edge7": bottom + ";:M;CUT;:H284:7,E"}
        self.assertIsNone(core.by_root(bottom, cut))
        self.assertIsNone(core.by_root("", {"Edge1": ""}))

    def test_one_that_begins_alike_is_another(self):
        self.assertIsNone(core.by_root("Edge1;:H28,E", {"Edge2": "Edge1;:H281,E"}))


class Corners(unittest.TestCase):
    def test_only_a_length_along_one_edge(self):
        self.assertTrue(core.corners_do("DistanceX", ["line"]))
        self.assertFalse(core.corners_do("Diameter", ["circle"]))
        self.assertFalse(core.corners_do("Distance", ["line", "line"]))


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
