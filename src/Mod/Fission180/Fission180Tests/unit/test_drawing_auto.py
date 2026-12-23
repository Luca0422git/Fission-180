# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes add_drawing_dimension type auto picks (ai/drawing_auto.py), no FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ai import drawing_auto as auto  # noqa: E402


def _line(name, x1, y1, x2, y2, **more):
    return dict(kind="line", p1=(x1, y1), p2=(x2, y2), name=name, **more)


def _circle(name, x, y, r):
    return {"kind": "circle", "center": (x, y), "radius": r, "name": name}


def _box(w, h):
    corners = [(0, 0), (w, 0), (w, h), (0, h)]
    lines = [
        _line("Edge%d" % i, *(corners[i] + corners[(i + 1) % 4])) for i in range(4)
    ]
    return lines, corners


def _values(plan, kind):
    return [d["value"] for d in plan["dimensions"] if d["type"] == kind]


class Plan(unittest.TestCase):
    def test_plate_with_holes(self):
        lines, points = _box(100, 40)
        holes = [_circle("Edge4", 10, 10, 3), _circle("Edge5", 90, 10, 3), _circle("Edge6", 50, 30, 5)]
        plan = auto.plan(lines + holes, points + [h["center"] for h in holes])
        self.assertEqual(_values(plan, "DistanceX"), [10, 50, 90, 100])
        self.assertEqual(_values(plan, "DistanceY"), [10, 30, 40])
        rounds = {(d["value"], d["count"]) for d in plan["dimensions"] if d["type"] == "Diameter"}
        self.assertEqual(rounds, {(6, 2), (10, 1)})

    def test_a_row_of_fins_is_said_once(self):
        # 9 fins of 1.5 mm, 7.3125 apart, on a foot of 60: one distance, one width, the whole
        lines, points = _box(60, 5)
        for k in range(9):
            for x in (k * 7.3125, k * 7.3125 + 1.5):
                lines.append(_line("Edge%d" % len(lines), x, 5, x, 30))
                points += [(x, 5), (x, 30)]
        plan = auto.plan(lines, points)
        got = [(round(d["value"], 4), d.get("count", 1)) for d in plan["dimensions"] if d["type"] == "DistanceX"]
        self.assertEqual(got, [(7.3125, 8), (1.5, 9), (60, 1)])
        self.assertEqual(plan["left"], [])
        self.assertEqual(len(plan["covered"][0]), 18)

    def test_a_row_inside_says_where_it_begins(self):
        # 5 slots of 4 mm, 10 apart, the first 12 from the edge, and three holes that are no row
        lines, points = _box(100, 40)
        for k in range(5):
            for x in (12 + k * 10, 16 + k * 10):
                lines.append(_line("Edge%d" % len(lines), x, 10, x, 30))
                points += [(x, 10), (x, 30)]
        plan = auto.plan(lines, points)
        got = [(d["value"], d.get("count", 1)) for d in plan["dimensions"] if d["type"] == "DistanceX"]
        self.assertEqual(got, [(10, 4), (4, 5), (12, 1), (100, 1)])
        holes = [_circle("Edge%d" % i, x, 10, 3) for i, x in enumerate((20, 40, 60), 4)]
        lines, points = _box(100, 40)
        plan = auto.plan(lines + holes, points + [h["center"] for h in holes])
        self.assertEqual(_values(plan, "DistanceX"), [20, 40, 60, 100])

    def test_lines_stand_apart(self):
        lines, points = _box(100, 40)
        holes = [_circle("Edge4", 10, 10, 3)]
        plan = auto.plan(lines + holes, points + [(10, 10)], scale=0.5)
        # 10 and 20 mm on the sheet at 1:2 are 20 and 40 mm of the part, above and to the right
        ys = [d["at"][1] for d in plan["dimensions"] if d["type"] == "DistanceX"]
        xs = [d["at"][0] for d in plan["dimensions"] if d["type"] == "DistanceY"]
        self.assertEqual(ys, [60, 80])
        self.assertEqual(xs, [120, 140])

    def test_a_blind_hole_is_not_counted_with_the_through_ones(self):
        def hole(n, x, says):
            found = {"kind": "circle", "name": "Edge%d" % n, "center": (x, 0.0), "radius": 4.0}
            return dict(found, says=says)

        elements = [hole(0, 0.0, " THRU"), hole(1, 20.0, " THRU"), hole(2, 40.0, " 5 deep")]
        found = auto.plan(elements, [])["dimensions"]
        got = {(d["says"], d["count"]) for d in found if d["type"] == "Diameter"}
        self.assertEqual(got, {(" THRU", 2), (" 5 deep", 1)})

    def test_a_hole_s_text_stands_beside_the_view(self):
        rect, size = (100.0, 100.0, 200.0, 160.0), (30.0, 3.5)
        spots = auto.spots_outside(rect, (120.0, 115.0), size, (-1, 1))
        self.assertGreater(len(spots), 20)
        for x, y in spots:
            clear = x + 15.0 < 100.0 or x - 15.0 > 200.0 or y + 1.75 < 100.0 or y - 1.75 > 160.0
            self.assertTrue(clear, (x, y))
        # (the sides of the dimension lines, below and right, last)
        self.assertFalse(spots[0][1] < 100.0 or spots[0][0] > 200.0, spots[0])

    def test_a_slot_is_placed_by_its_ends(self):
        # (a slot from (30, 20) to (60, 20), 10 wide, in a 100 x 40 plate had no size along x)
        lines, points = _box(100, 40)
        ends = []
        for i, x, side in ((4, 30, -1), (5, 60, 1)):
            ends.append(
                {
                    "kind": "arc", "name": "Edge%d" % i, "center": (x, 20), "radius": 5,
                    "p1": (x, 15), "p2": (x, 25), "side": side,
                }
            )  # fmt: skip
        plan = auto.plan(lines + ends, points + [(30, 20), (60, 20)])
        self.assertEqual(_values(plan, "DistanceX"), [30, 60, 100])
        # a rounded corner (a quarter) has no place of its own
        corner = dict(ends[0], p1=(25, 20))
        plan = auto.plan(lines + [corner], points + [(30, 20)])
        self.assertEqual(_values(plan, "DistanceX"), [100])

    def test_hidden_lines_count_for_nothing(self):
        lines, points = _box(20, 20)
        plan = auto.plan(lines + [_line("Edge4", 5, 0, 5, 20, hidden=True)], points + [(5, 0)])
        self.assertEqual(_values(plan, "DistanceX"), [20])

    def test_known_from_another_view(self):
        lines, points = _box(100, 8)
        plan = auto.plan(lines, points, known=((100,), ()))
        self.assertEqual(_values(plan, "DistanceX"), [])
        self.assertEqual(_values(plan, "DistanceY"), [8])

    def test_round_ends(self):
        """A 40 x 14 slot shape: the rounds give their radius and centres, not their sides."""
        lines = [_line("Edge0", 0, 7, 26, 7), _line("Edge1", 0, -7, 26, -7)]
        arcs = [
            {"kind": "arc", "center": (0, 0), "radius": 7, "name": "Edge2", "p1": (0, 7), "p2": (0, -7)},
            {"kind": "arc", "center": (26, 0), "radius": 7, "name": "Edge3", "p1": (26, -7), "p2": (26, 7)},
        ]
        holes = [_circle("Edge4", 0, 0, 3), _circle("Edge5", 26, 0, 3)]
        points = [(0, 7), (26, 7), (0, -7), (26, -7), (0, 0), (26, 0)]
        plan = auto.plan(lines + arcs + holes, points)
        self.assertEqual(_values(plan, "DistanceX"), [26])
        radius = [d for d in plan["dimensions"] if d["type"] == "Radius"]
        self.assertEqual([(d["value"], d["count"]) for d in radius], [(7, 2)])
        self.assertEqual(sorted(auto.round_sides(arcs, 0)), [-7, 0, 7, 19, 26, 33])

    def test_too_many_are_said(self):
        # (squares: no four of them are equally far apart, so there is no row to say)
        lines = [_line("Edge%d" % i, i * i, 0, i * i, 5) for i in range(20)]
        plan = auto.plan(lines, [(i * i, 0) for i in range(20)])
        self.assertEqual(len(_values(plan, "DistanceX")), auto.MOST)
        self.assertEqual(_values(plan, "DistanceX")[-1], 361)
        self.assertIn("more sizes along x", plan["left"][0])

    def test_nothing(self):
        self.assertEqual(auto.plan([], [])["dimensions"], [])


if __name__ == "__main__":
    unittest.main()
