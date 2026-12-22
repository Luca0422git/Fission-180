# SPDX-License-Identifier: LGPL-2.1-or-later
"""T points and Insert Edge's Exact (form_knots), without FreeCAD. A line put in half way halves its faces:
every place of the new surface at one fineness is then a place of the old one a step finer, found by
form_subdiv's ordinary halving, which knows nothing of T points."""

import random
import unittest

import numpy as np

from fission180 import form_cage as fc, form_knots as fk, form_subdiv as fs
from Fission180Tests import form_shapes


def off(new, old):
    """How far the new surface's places are from the old one's."""
    knots = [*fk.plain(new).cage.knots.values(), *new.knots.values()]
    finer = 1 + int(round(-np.log2(min(knots, default=1.0))))
    there = fs.Refined(old, finer).points
    places, worst = fs.Refined(new, 1).points, 0.0
    for start in range(0, len(places), 200):
        gap = ((places[start : start + 200, None] - there[None]) ** 2).sum(axis=2)
        worst = max(worst, float(np.sqrt(gap.min(axis=1).max())))
    return worst


class ByHand(unittest.TestCase):
    def test_one_row(self):
        """A flat strip with its points at x = 0, 1, 4, 5 in the middle: a line half way between the points
        at 1 and 4 stands at (1 + 4) / 2 = 2.5; the two beside it move by a sixth of the way to the points
        beyond them: 1 - (1 - 0) / 6 = 0.8333 and 4 + (5 - 4) / 6 = 4.1667."""
        xs = [-9.0, -3.0, 0.0, 1.0, 4.0, 5.0, 8.0, 14.0]
        n = len(xs)
        points = [(x, y, 0.0) for y in range(6) for x in xs]
        cage = fc.Cage(points, [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i)
                                for j in range(5) for i in range(n - 1)])  # fmt: skip
        row = [fc.edge(j * n + 3, (j + 1) * n + 3) for j in range(5)]
        for at in (0.5, -0.5):
            new, picks = fs.insert(cage, row, at)
            self.assertEqual((new.problems(), new.tees, len(new.faces)), ([], {}, 40))
            self.assertEqual(len(picks["edges"]), 5)
            x = sorted(p[0] for p in new.points if abs(p[1] - 2) < 1e-9)
            if at < 0:  # (the row runs up: on its right)
                want = [-9, -3, 0, 5 / 6, 2.5, 25 / 6, 5, 8, 14]
            else:  # between 0 and 1: 0.5, and 0 - 3 / 6, 1 + 3 / 6 beside it
                want = [-9, -3, -0.5, 0.5, 1.5, 4, 5, 8, 14]
            np.testing.assert_allclose(x, want, atol=1e-12)

    def test_a_third_of_the_way(self):
        """At 0.3 between points at 0 and 10, evenly spaced ones on both sides: knots -1 0 | 0.3 | 1 2:
        the new point (0.3 + 1) / 3 of the way = 4.3333, the others (0.3 + 2) / 3 of 10 - 10 = -2.3333 and
        10 + 0.3 / 3 * 10 = 11."""
        n = 8
        cage = fc.Cage([(10.0 * (i - 3), y, 0.0) for y in range(4) for i in range(n)],
                       [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i)
                        for j in range(3) for i in range(n - 1)])  # fmt: skip
        new, _ = fs.insert(cage, [fc.edge(j * n + 3, (j + 1) * n + 3) for j in range(3)], -0.3)
        x = sorted(p[0] for p in new.points if abs(p[1] - 1) < 1e-9)
        np.testing.assert_allclose(x, [-30, -20, -10, -7 / 3, 13 / 3, 11, 20, 30, 40], atol=1e-12)
        self.assertEqual({round(k, 9) for k in new.knots.values()}, {0.3, 0.7, 1.0})

    def test_a_short_line_leaves_the_rest_alone(self):
        cage = form_shapes.dome(8, 40.0)
        middle = [e for e in cage.edges() if (abs(cage.points[list(e), 0]) < 1e-9).all()
                  and (abs(cage.points[list(e), 1]) < 5.1).all()]  # fmt: skip
        new, picks = fs.insert(cage, middle, 0.5)
        self.assertEqual((len(new.tees), len(new.faces) - len(cage.faces)), (2, 2))
        self.assertEqual(len(picks["edges"]), 2)
        moved = np.linalg.norm(new.points[: len(cage.points)] - cage.points, axis=1) > 1e-12
        self.assertEqual(int(moved.sum()), 6)  # (three rows, the point on each side of the line)

    def test_stretches(self):
        cage = form_shapes.simple_line()
        knots = fk.stretches(cage)
        halves = [knots[fc.edge(t, end)] for t, side in cage.tees.items() for end in side]
        self.assertEqual(halves, [0.5] * 4)
        self.assertEqual({knots[side] for side in cage.tees.values()}, {1.0})

    def test_saved_with_its_knots(self):
        cage = form_shapes.line_part_way(0.3)
        again = fc.Cage.from_text(cage.to_text())
        self.assertEqual(again.knots, cage.knots)
        self.assertEqual(again.tees, cage.tees)
        np.testing.assert_array_equal(fs.Refined(again, 1).points, fs.Refined(cage, 1).points)
        self.assertNotIn("knots", fc.box(1, 1, 1).to_text())


class TheSurfaceStays(unittest.TestCase):
    def _check(self, cage, edges, at, name):
        new, picks = fs.insert(cage, edges, at)
        self.assertEqual(new.problems(), [], name)
        there = new.edges()
        self.assertTrue(picks["edges"] and all(e in there for e in picks["edges"]), name)
        self.assertLess(off(new, cage), 1e-11, name)
        return new

    def test_a_line_on_every_kind_of_cage(self):
        rng = random.Random(7)
        for name, cage in form_shapes.all_shapes().items():
            if len(cage.faces) > 100 or cage.tees or cage.knots:
                continue
            edges = list(cage.edges())
            for at in (-0.5, (0.5, -0.5)):
                self._check(cage, [rng.choice(edges)], at, "%s %s" % (name, at))

    def test_beside_star_points_from_every_side(self):
        for n in (3, 5, 6, 8):
            cage = form_shapes._wavy(form_shapes.star(n))
            star = 2 * n  # (the point in the middle of the top)
            lines = [e for e in cage.edges() if star in e]
            for some in (1, 2, n - 1, n):
                self._check(cage, lines[:some], 0.5, "%d of the %d lines" % (some, n))

    def test_one_after_the_other(self):
        """Lines put in on cages that have T points already: the surface stays, or it is said."""
        rng, exact, said = random.Random(11), 0, 0
        shapes = [c for c in form_shapes.all_shapes().values() if len(c.faces) < 60 and not c.tees]
        for _ in range(20):
            first = now = rng.choice(shapes)
            try:
                for _step in range(2):
                    e = rng.choice(list(now.edges()))
                    beside = [f for f in now.edges() if f != e and set(f) & set(e)]
                    now, _ = fs.insert(now, [e, rng.choice(beside)], rng.choice((0.5, -0.5)))
            except fc.FormError:
                said += 1
                continue
            self.assertEqual(now.problems(), [])
            self.assertLess(off(now, first), 1e-11)
            exact += 1
        self.assertGreater(exact, 10, said)

    def test_what_cannot_be_done_is_said(self):
        cage = fc.box(20, 20, 20)
        with self.assertRaisesRegex(fc.FormError, "between the picked edge"):
            fs.insert(cage, [next(iter(cage.edges()))], 1.0)
        with self.assertRaisesRegex(fc.FormError, "not there any more"):
            fs.insert(cage, [(0, 99)], 0.5)
        pyramid = fc.Cage([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0), (0, 0, 8)],
                          [(3, 2, 1, 0), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])  # fmt: skip
        with self.assertRaisesRegex(fc.FormError, "four corners"):
            fs.insert(pyramid, [(0, 4)], 0.5)


class DrawnWithTPoints(unittest.TestCase):
    def test_the_lists_of_a_drawing(self):
        """What the window draws: the cage's own points first, every edge as a row of points, every small face
        with its face of the cage."""
        for name in ("line part way", "simple line", "line beside star points"):
            cage = form_shapes.all_shapes()[name]
            made = fs.Refined(cage, 2)
            self.assertEqual(set(made.lines), set(cage.edges()), name)
            for (a, b), line in made.lines.items():
                self.assertEqual({line[0], line[-1]}, {a, b}, name)
            self.assertEqual(set(made.source.tolist()), set(range(len(cage.faces))), name)
            moved = cage.points * (1.0, 2.0, 1.0) + (3.0, 0.0, 0.0)
            np.testing.assert_allclose(made.places(moved), made.points * (1, 2, 1) + (3, 0, 0), atol=1e-10)

    def test_the_end_of_a_crease_is_on_the_surface(self):
        cage = form_shapes.crease_ends()
        ends = {}
        for e in cage.creases:
            for i in e:
                ends[i] = ends.get(i, 0) + 1
        point = next(i for i, n in ends.items() if n == 1)
        spots = [fs.Refined(cage, n).points[point] for n in (1, 2, 4)]
        np.testing.assert_allclose(spots[0], spots[2], atol=1e-13)
        np.testing.assert_allclose(spots[1], spots[2], atol=1e-13)


if __name__ == "__main__":
    unittest.main()
