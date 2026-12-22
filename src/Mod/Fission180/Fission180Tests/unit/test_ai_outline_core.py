# SPDX-License-Identifier: LGPL-2.1-or-later
"""What defines an outline an AI drew (fission180/ai/outline_core.py): nothing left free,
nothing said twice, and the dimensions a person would put on it. Pure logic."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ai import outline_core as core  # noqa: E402


def loop(*points):
    return [("line", tuple(p), tuple(points[(i + 1) % len(points)])) for i, p in enumerate(points)]


ELL = loop((0, 0), (61, 0), (61, 7), (7, 7), (7, 45), (0, 45))
CHANNEL = loop((-30, 0), (30, 0), (30, 20), (25, 20), (25, 5), (-25, 5), (-25, 20), (-30, 20))
PULLEY = loop((6.5, 0), (37, 0), (30, 6), (30, 8), (37, 14), (24, 14), (24, 8), (16, 8), (16, 22), (6.5, 22))  # fmt: skip
BLOCK = [
    ("line", (-50, 0), (50, 0)), ("line", (50, 0), (50, 9)), ("line", (50, 9), (20, 9)),
    ("line", (20, 9), (20, 34)), ("arc", (0, 34), 20, (20, 34), (-20, 34)),
    ("line", (-20, 34), (-20, 9)), ("line", (-20, 9), (-50, 9)), ("line", (-50, 9), (-50, 0)),
]  # fmt: skip
HANDLE = [
    ("line", (0, 0), (0, 19)), ("arc", (10, 19), 10, (10, 29), (0, 19)),
    ("line", (10, 29), (88, 29)), ("arc", (88, 19), 10, (98, 19), (88, 29)),
    ("line", (98, 19), (98, 0)),
]  # fmt: skip


def sizes(curves, **options):
    """{name: value} of the plan's dimensions."""
    items = core.plan(curves, "o", **options)
    return {i["name"][2:]: round(i["value"], 6) for i in items if "value" in i}


def kinds(curves, kind):
    return [i for i in core.plan(curves, "o") if i["kind"] == kind]


class Defined(unittest.TestCase):
    def test_nothing_is_left_free(self):
        x = 3 * math.cos(math.radians(30))
        shaft = [("arc", (0, 0), 3, (-x, 1.5), (x, 1.5)), ("line", (x, 1.5), (-x, 1.5))]
        c, s = math.cos(0.3), math.sin(0.3)
        turned = [(5 + c * u - s * v, 3 + s * u + c * v) for u, v in ((0, 0), (40, 0), (40, 20), (0, 20))]  # fmt: skip
        sail = [("line", (0, 0), (10, 0)), ("fixed", (10, 0), (0, 8)), ("line", (0, 8), (0, 0))]
        loose = [("circle", (5, 5), 2), ("circle", (15, 5), 2), ("point", (3, 4))]
        shapes = (ELL, CHANNEL, PULLEY, BLOCK, HANDLE, shaft, loop(*turned), sail, loose)
        for curves in shapes:
            for measure in ("sizes", "origin"):
                self.assertEqual(core.degrees_left(curves, None, measure), 0, curves)

    def test_a_wall_has_one_thickness(self):
        self.assertEqual(sizes(ELL), {"width": 61, "height": 45, "w1": 7})
        self.assertEqual(len(kinds(ELL, "Equal")), 1)

    def test_symmetric_about_the_axis(self):
        self.assertEqual(sizes(CHANNEL), {"width": 60, "height": 20, "w1": 5, "h1": 5})
        self.assertEqual(len(kinds(CHANNEL, "Symmetric")), 4)

    def test_round_top(self):
        self.assertEqual(sizes(BLOCK), {"r": 20, "width": 100, "h1": 9, "h2": 34})

    def test_a_path(self):
        self.assertEqual(sizes(HANDLE), {"r": 10, "width": 98, "height": 29})
        self.assertEqual(len(kinds(HANDLE, "Tangent")), 4)

    def test_a_profile_to_revolve_is_measured_from_the_axis(self):
        found = sizes(PULLEY, measure="origin")
        self.assertEqual([found["x%d" % i] for i in range(1, 6)], [6.5, 16, 24, 30, 37])
        self.assertEqual([found["y%d" % i] for i in range(1, 6)], [6, 8, 8, 14, 22])

    def test_a_web_and_a_groove_at_one_height_are_two(self):
        """The pulley's groove starts at 8 and its web is 8 thick: each has its own dimension."""
        items = core.plan(PULLEY, "o", measure="origin")
        eights = [i["args"][2] for i in items if i.get("axis") == "y" and i["value"] == 8]
        self.assertEqual(len(set(eights)), 2)

    def test_a_square_is_no_wall(self):
        """A plain rectangle's equal sides are not tied: it may become longer one way."""
        self.assertEqual(sizes(loop((2, 3), (12, 3), (12, 13), (2, 13))), {
            "width": 10, "height": 10, "x": 2, "y": 3})  # fmt: skip


class Formulas(unittest.TestCase):
    def test_each_formula_has_its_dimension(self):
        given = {(1, 1, "x"): "L", (2, 1, "x"): "L", (2, 1, "y"): "t", (3, 1, "x"): "t",
                 (3, 1, "y"): "t", (4, 1, "x"): "t"}  # fmt: skip
        items = core.plan(ELL, "o", given)
        texts = {given[i["key"]] + i["axis"]: i["value"] for i in items if i.get("key")}
        self.assertEqual(texts, {"Lx": 61, "ty": 7, "tx": 7})
        self.assertEqual(core.degrees_left(ELL, given), 0)

    def test_two_formulas_at_one_height_stay_two(self):
        """45 and 45 by two parameters: tied, one could not change without the other."""
        curves = loop((0, 0), (30, 0), (30, 45), (20, 45), (20, 5), (10, 5), (10, 45), (0, 45))
        given = {(2, 1, "y"): "a", (3, 1, "y"): "a", (6, 1, "y"): "b", (7, 1, "y"): "b"}
        items = core.plan(curves, "o", given)
        self.assertEqual(sorted(given[i["key"]] for i in items if i.get("key")), ["a", "b"])


class Rounded(unittest.TestCase):
    def test_ends_that_meet_nearly(self):
        x = 3 * math.cos(math.radians(30))
        curves = [("arc", (0, 0), 3, (-x, 1.5), (x, 1.5)), ("line", (2.598, 1.5), (-2.598, 1.5))]
        near = core.tolerance(curves)
        self.assertEqual(near, core.ROUNDED)
        self.assertEqual(core.degrees_left(curves, near=near), 0)
        self.assertEqual(core.tolerance(ELL), core.NEAR)

    def test_too_many_curves(self):
        many = loop(*[(math.cos(i / 20), math.sin(i / 20)) for i in range(100)])
        self.assertIsNone(core.plan(many))


class Words(unittest.TestCase):
    def test_words(self):
        self.assertEqual(
            core.words(core.plan(ELL, "el")), "el.width 61, el.w1 7 (x 0 to 7), el.height 45"
        )


if __name__ == "__main__":
    unittest.main()
