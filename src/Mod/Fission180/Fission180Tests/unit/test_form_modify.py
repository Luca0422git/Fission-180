# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: what each tool makes, counted and measured by hand."""

import math
import os
import time
import unittest

import numpy as np

from fission180 import form_cage as fc, form_modify as fm, form_modify_base as fb, form_subdiv as fs


def counts(cage):
    return len(cage.points), len(cage.edges()), len(cage.faces)


def both(one, two):
    """Two cages as one form."""
    n = len(one.points)
    return fc.Cage(np.vstack([one.points, two.points]),
                   one.faces + [tuple(i + n for i in f) for f in two.faces])  # fmt: skip


def moved(cage, by):
    return cage.copy(cage.points + np.array(by, dtype=float))


def at(cage, *place):
    """The number of the point there."""
    found = np.flatnonzero(np.linalg.norm(cage.points - place, axis=1) < 1e-9)
    assert len(found) == 1, (place, found)
    return int(found[0])


def side(cage, axis, value):
    """The faces with all their points at that value."""
    return [n for n, f in enumerate(cage.faces) if abs(cage.points[list(f), axis] - value).max() < 1e-9]


def level(cage, axis, value):
    """The edges with both points at that value."""
    return [e for e in cage.edges() if abs(cage.points[list(e), axis] - value).max() < 1e-9]


def tube(radii, n=8, step=5.0):
    """A tube round Z, open at both ends."""
    turn = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]
    points = [(r * x, r * y, step * k) for k, r in enumerate(radii) for x, y in turn]
    return fc.Cage(points, [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
                            for k in range(len(radii) - 1) for i in range(n)])  # fmt: skip


def apart(old, new, most=400):
    """How far the new surface lies from the old one, at most (small triangles of the old one)."""
    fine, places = fs.Refined(old, 4), fs.Refined(new, 3).points
    quads = fine.points[fine.quads]
    corners = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    middles, worst = corners.mean(axis=1), 0.0
    for x in places[:: max(1, len(places) // most)]:
        near = corners[np.argpartition(((middles - x) ** 2).sum(axis=1), 20)[:20]]
        target = fm.Triangles(near.reshape(-1, 3), np.arange(60).reshape(-1, 3))
        worst = max(worst, float(np.linalg.norm(target.closest([x])[0][0] - x)))
    return worst


class Case(unittest.TestCase):
    def sound(self, made, old=None):
        """(the new cage, what is picked), looked over."""
        cage, picks = made
        self.assertEqual(cage.problems(), [])
        self.assertEqual(fb.unsound(cage), [])
        self.assertEqual(set(picks) - {"note"}, {"points", "edges", "faces"})
        self.assertTrue(all(e in cage.edges() for e in picks["edges"]))
        self.assertTrue(all(f < len(cage.faces) for f in picks["faces"]))
        self.assertTrue(all(p < len(cage.points) for p in picks["points"]))
        return cage, picks

    def refused(self, text, tool, *args, **kw):
        with self.assertRaisesRegex(fc.FormError, text):
            tool(*args, **kw)


class InsertEdge(Case):
    def setUp(self):
        self.box = fc.box(20, 20, 20)
        self.ring = level(self.box, 2, 0)  # the 8 edges half way up

    def test_a_loop(self):
        """26 points, 48 edges, 24 faces; a line across 8 faces adds 8 points, 16 edges, 8 faces."""
        self.assertEqual(len(self.ring), 8)
        cage, picks = self.sound(fm.insert_edge(self.box, self.ring, 0.25))
        self.assertEqual(counts(cage), (34, 64, 32))
        self.assertEqual((cage.tees, len(picks["edges"]), cage.is_closed()), ({}, 8, True))
        new = {round(float(cage.points[p][2]), 9) for e in picks["edges"] for p in e}
        self.assertEqual(len(new), 1)
        self.assertEqual({abs(z) for z in new}, {2.5})  # a quarter of the 10 mm to the next line
        self.assertTrue((cage.points[:26] == self.box.points).all())  # Simple moves nothing
        other = fm.insert_edge(self.box, self.ring, -0.25)[0]
        self.assertAlmostEqual(other.points[26:, 2].mean(), -cage.points[26:, 2].mean())

    def test_both_sides(self):
        cage, picks = self.sound(fm.insert_edge(self.box, self.ring, 0.25, "both"))
        self.assertEqual(counts(cage), (42, 80, 40))
        self.assertEqual(len(picks["edges"]), 16)
        self.assertEqual({round(float(z), 9) for z in cage.points[26:, 2]}, {-2.5, 2.5})

    def test_one_edge_ends_in_t_points(self):
        sheet = fc.sheet(40, 40, (4, 4))
        cage, picks = self.sound(fm.insert_edge(sheet, [(11, 12)], 0.5))
        self.assertEqual((len(cage.points), len(cage.faces), len(picks["edges"])), (27, 17, 1))
        self.assertEqual(cage.tees, {at(cage, -10, 5, 0): (11, 16), at(cage, 0, 5, 0): (12, 17)})
        self.assertEqual(len(cage.rim()), 16)  # (T points are no rim)

    def test_the_neighbour_takes_the_t_point_up(self):
        """The next edge of the row, done afterwards, ends at the same point: one T point goes."""
        cage = fm.insert_edge(fc.sheet(40, 40, (4, 4)), [(11, 12)], 0.5)[0]
        cage, _picks = self.sound(fm.insert_edge(cage, [(12, 13)], 0.5))
        self.assertEqual((len(cage.points), len(cage.faces)), (28, 18))
        self.assertEqual(set(cage.tees.values()), {(11, 16), (13, 18)})

    def test_neighbours_cut_in_different_places(self):
        """12-13 cut at 0.25 beside a cut at 0.5: the T points would lie on both sides of 12-17, so the
        older line goes on through the new one's faces."""
        cage = fm.insert_edge(fc.sheet(40, 40, (4, 4)), [(11, 12)], 0.5)[0]
        self.sound(fm.insert_edge(cage, [(12, 13)], 0.25))

    def test_a_crease_that_is_cut_stays(self):
        up = fc.edge(at(self.box, 10, 10, 0), at(self.box, 10, 10, 10))
        self.box.creases.add(up)
        cage = self.sound(fm.insert_edge(self.box, self.ring, 0.5, "both"))[0]
        self.assertEqual(len(cage.creases), 2)
        self.assertEqual(len({p for e in cage.creases for p in e}), 3)

    def test_at_a_rim_only_one_side_is_there(self):
        sheet = fc.sheet(40, 40, (4, 4))
        for place in (0.5, -0.5):
            cage = self.sound(fm.insert_edge(sheet, [(i, i + 1) for i in range(4)], place))[0]
            self.assertEqual({float(y) for y in cage.points[25:, 1]}, {-15.0})

    def test_exact_keeps_the_surface(self):
        """All the way round, one edge, in the middle and not, near star points: to the last digit."""
        bumpy = fc.sheet(60, 60, (6, 6))
        bumpy.points[:, 2] = np.random.default_rng(1).normal(size=49) * 2
        fine = fc.box(20, 20, 20, (4, 4, 4))
        for cage, edges, at_ in ((self.box, self.ring, 0.5), (self.box, self.ring[:1], 0.5),
                                 (fine, level(fine, 2, 0)[:1], 0.3), (bumpy, [(23, 24)], 0.5)):  # fmt: skip
            made, picks = self.sound(fm.insert_edge(cage, edges, at_, mode="exact"))
            self.assertNotIn("note", picks)
            self.assertLess(apart(cage, made, 100), 1e-9)
        self.assertGreater(apart(self.box, fm.insert_edge(self.box, self.ring, 0.5)[0]), 0.5)

    def test_exact_lines_last(self):
        """What an Exact line kept stays kept when another body comes to the form, and when its faces
        are cut further on."""
        fine = fc.box(20, 20, 20, (4, 4, 4))
        cage = fm.insert_edge(fine, level(fine, 2, 0), 0.3, mode="exact")[0]
        self.assertTrue(cage.knots)
        from fission180 import form_tools as ft

        pair = ft.join(moved(fc.box(5, 5, 5), (90, 0, 0)), cage)
        alone = ft.part(pair, max(pair.bodies(), key=len))[0]
        self.assertEqual(sorted(alone.knots.values()), sorted(cage.knots.values()))
        self.assertAlmostEqual(fs.Refined(alone, 3).volume(), fs.Refined(cage, 3).volume(), places=9)
        self.assertLess(apart(fine, alone, 100), 0.01)
        again = self.sound(fm.insert_edge(cage, level(cage, 2, -10)[:1], 0.5, mode="exact"))[0]
        self.assertLess(apart(cage, again, 100), 0.01)

    def test_refused(self):
        self.refused("on an edge that is there", fm.insert_edge, self.box, self.ring, 0)
        self.refused("on an edge that is there", fm.insert_edge, self.box, self.ring, 1)
        self.refused("between -1 and 1", fm.insert_edge, self.box, self.ring, 2)
        self.refused("needs a number", fm.insert_edge, self.box, self.ring, float("nan"))
        self.refused("at least one edge", fm.insert_edge, self.box, [])
        self.refused("not there any more", fm.insert_edge, self.box, [(0, 999)])


class Subdivide(Case):
    def test_one_face(self):
        """2 x 2 in one face of a 4 x 4 sheet: 4 points on its sides, all T points, and its middle."""
        cage, picks = self.sound(fm.subdivide(fc.sheet(40, 40, (4, 4)), [5]))
        self.assertEqual((len(cage.points), len(cage.faces), len(cage.tees)), (30, 19, 4))
        self.assertEqual(len(picks["faces"]), 4)

    def test_length_and_width_run_the_same_way(self):
        """3 x 1 over two neighbours: 6 faces, whichever corner each starts at."""
        sheet = fc.sheet(40, 40, (4, 4))
        sheet.faces[6] = sheet.faces[6][1:] + sheet.faces[6][:1]
        cage, picks = self.sound(fm.subdivide(sheet, [5, 6], 3, 1))
        self.assertEqual(len(picks["faces"]), 6)
        self.assertEqual(len(cage.points), 25 + 8)  # two on each of the four sides along X
        for n in picks["faces"]:
            self.assertAlmostEqual(np.ptp(cage.points[list(cage.faces[n])], axis=0)[1], 10)

    def test_everything_exact_is_the_same_surface(self):
        box = fc.box(20, 15, 10, (2, 1, 2))
        box.creases.add(sorted(box.edges())[3])
        every = range(len(box.faces))
        two, _picks = self.sound(fm.subdivide(box, every, mode="exact"))
        self.assertLess(abs(fs.Refined(two, 2).points - fs.Refined(box, 3).points).max(), 1e-12)
        four, picks = self.sound(fm.subdivide(box, every, 4, 4, "exact"))
        self.assertEqual(len(picks["faces"]), 16 * len(box.faces))
        self.assertLess(abs(fs.Refined(four, 1).points - fs.Refined(box, 3).points).max(), 1e-12)

    def test_exact_on_a_part(self):
        """One face, and four faces 3 x 2: the surface to the last digit (new points at the halves lie
        on the fine triangles' corners; else four times nearer with each finer step: only measured)."""
        bumpy = fc.sheet(60, 60, (6, 6))
        bumpy.points[:, 2] = np.random.default_rng(1).normal(size=49) * 2
        cage, picks = self.sound(fm.subdivide(bumpy, [14], mode="exact"))
        self.assertEqual((len(picks["faces"]), "note" in picks), (4, False))
        self.assertLess(apart(bumpy, cage, 100), 1e-9)
        cage, picks = self.sound(fm.subdivide(bumpy, [14, 15, 20, 21], 3, 2, "exact"))
        self.assertEqual((len(picks["faces"]), "note" in picks), (24, False))
        self.assertLess(apart(bumpy, cage, 100), 5e-3)

    def test_a_face_of_five(self):
        """From its middle: 5 faces for 2 a side, 5 x 2 x 2 for 4 a side."""
        turn = [2 * math.pi * i / 5 for i in range(5)]
        five = fc.Cage([(math.cos(a), math.sin(a), 0) for a in turn], [(0, 1, 2, 3, 4)])
        self.assertEqual(counts(self.sound(fm.subdivide(five, [0]))[0]), (11, 15, 5))
        self.assertEqual(counts(self.sound(fm.subdivide(five, [0], 4))[0]), (31, 50, 20))
        self.refused("even number", fm.subdivide, five, [0], 3)

    def test_refused(self):
        self.refused("One by one", fm.subdivide, fc.box(1, 1, 1), [0], 1, 1)
        self.refused("whole number", fm.subdivide, fc.box(1, 1, 1), [0], 2.5)
        self.refused("at least one face", fm.subdivide, fc.box(1, 1, 1), [])


class InsertPoint(Case):
    def test_across_two_faces(self):
        """Three places over two faces next to each other: 2 edges, the outer places T points."""
        sheet = fc.sheet(40, 40, (4, 4))
        cage, picks = self.sound(fm.insert_point(sheet, [((6, 11), 0.5), ((7, 12), 0.5), ((8, 13), 0.5)]))
        self.assertEqual((len(cage.points), len(cage.faces), len(picks["edges"])), (28, 18, 2))
        self.assertEqual(set(cage.tees.values()), {(6, 11), (8, 13)})

    def test_exact(self):
        """Straight across: nothing changes. From corner to corner no way does that: it is said."""
        bumpy = fc.sheet(60, 60, (6, 6))
        bumpy.points[:, 2] = np.random.default_rng(1).normal(size=49) * 2
        across = [((16, 23), 0.5), ((17, 24), 0.5), ((18, 25), 0.5)]
        cage, picks = self.sound(fm.insert_point(bumpy, across, "exact"))
        self.assertEqual((len(cage.faces), len(picks["edges"]), "note" in picks), (38, 2, False))
        self.assertLess(apart(bumpy, cage, 100), 1e-9)
        cage, picks = self.sound(fm.insert_point(bumpy, [((16, 17), 0), ((24, 25), 0)], "exact"))
        self.assertRegex(picks["note"], "moved by up to [0-9.]+ mm")

    def test_from_corner_to_corner(self):
        cage, picks = self.sound(fm.insert_point(fc.sheet(20, 20, (1, 1)), [((0, 1), 0), ((1, 3), 1)]))
        self.assertEqual((counts(cage), picks["edges"]), ((4, 5, 2), [(0, 3)]))

    def test_refused(self):
        sheet = fc.sheet(40, 40, (4, 4))
        self.refused("two places", fm.insert_point, sheet, [((6, 11), 0.5)])
        self.refused("different sides", fm.insert_point, sheet, [((0, 1), 0.5), ((23, 24), 0.5)])
        self.refused("different sides", fm.insert_point, sheet, [((0, 1), 0.5), ((0, 1), 0.7)])


class MergeEdge(Case):
    def test_two_sheets(self):
        """Two sheets of 2 x 2, 1 mm apart, also with one inside out: 9 + 9 - 3 points, 12 + 12 - 2
        edges; the first comes to the second."""
        one, two = fc.sheet(10, 10), moved(fc.sheet(10, 10), (11, 0, 0))
        for faces in (two.faces, [f[::-1] for f in two.faces]):
            pair = both(one, fc.Cage(two.points, faces))
            cage, picks = self.sound(fm.merge_edge(pair, [(2, 5), (5, 8)], [(9, 12), (12, 15)]))
            self.assertEqual((counts(cage), len(cage.bodies()), len(picks["edges"])), ((15, 22, 8), 1, 2))
            self.assertEqual({float(cage.points[p][0]) for e in picks["edges"] for p in e}, {6.0})

    def test_a_multiple_makes_t_points(self):
        pair = both(fc.sheet(10, 10, (2, 4)), moved(fc.sheet(10, 10, (2, 2)), (11, 0, 0)))
        first = [(2, 5), (5, 8), (8, 11), (11, 14)]
        cage = self.sound(fm.merge_edge(pair, first, [(15, 18), (18, 21)]))[0]
        self.assertEqual((len(cage.points), len(cage.tees)), (15 + 9 - 3, 2))
        self.assertEqual(len(cage.rim()), (12 - 4) + (8 - 2))

    def test_two_tubes_close(self):
        pair = both(tube([10, 10]), moved(tube([10, 10]), (0, 0, 7)))
        rims = [[e for e in level(pair, 2, z)] for z in (5, 7)]
        cage = self.sound(fm.merge_edge(pair, *rims))[0]
        self.assertEqual((len(cage.points), len(cage.rim())), (24, 16))

    def test_refused(self):
        box = fc.box(10, 10, 10)
        e = sorted(box.edges())
        self.refused("rim", fm.merge_edge, box, e[:1], e[1:2])
        pair = both(fc.sheet(10, 10, (2, 3)), moved(fc.sheet(10, 10), (11, 0, 0)))
        self.refused("multiple", fm.merge_edge, pair, [(2, 5), (5, 8), (8, 11)], [(12, 15), (15, 18)])


class Bridge(Case):
    def setUp(self):
        self.two = both(fc.box(20, 20, 20), moved(fc.box(20, 20, 20), (60, 0, 0)))
        self.sides = [{"faces": side(self.two, 0, x)} for x in (10, 50)]

    def test_two_boxes(self):
        """52 points less the two middles of the faces that go; 48 faces less 8 and 8 for each step;
        each step further on adds a ring of 8 points."""
        for steps in (1, 3):
            cage, picks = self.sound(fm.bridge(self.two, *self.sides, steps))
            self.assertEqual((len(cage.points), len(cage.faces)), (50 + 8 * (steps - 1), 40 + 8 * steps))
            self.assertEqual((len(picks["faces"]), len(cage.bodies()), cage.is_closed()), (8 * steps, 1, True))
            self.assertEqual(len(cage.edges()), len(cage.points) + len(cage.faces) - 2)  # (Euler)
        rings = {round(float(x), 9) for x in cage.points[-16:, 0]}
        self.assertEqual(rings, {23.333333333, 36.666666667})

    def test_through_one_body(self):
        """A tunnel through a box of 3 x 3 x 1: a ring, so points - edges + faces = 0."""
        box = fc.box(30, 30, 10, (3, 3, 1))
        middle = [[n for n in side(box, 2, z) if abs(box.points[list(box.faces[n])].mean(axis=0)[:2]).max() < 1]
                  for z in (5, -5)]  # fmt: skip
        cage = self.sound(fm.bridge(box, {"faces": middle[0]}, {"faces": middle[1]}))[0]
        self.assertEqual((counts(cage), cage.is_closed()), ((32, 64, 32), True))
        self.assertLess(fs.Refined(cage, 2).volume(), fs.Refined(box, 2).volume())

    def test_twist_turns_and_comes_back(self):
        """A whole turn over 4 steps: half way round the ring stands on its head."""
        plain = fm.bridge(self.two, *self.sides, 4)[0]
        cage = self.sound(fm.bridge(self.two, *self.sides, 4, 1))[0]
        half = slice(50 + 8, 50 + 16)
        a, b = plain.points[half] - (30, 0, 0), cage.points[half] - (30, 0, 0)
        self.assertLess(abs(a + b).max(), 1e-9)
        self.assertLess(abs(plain.points[:50] - cage.points[:50]).max(), 1e-12)

    def test_along_a_curve(self):
        turn = np.linspace(math.pi, 0, 60)
        curve = np.stack([30 + 20 * np.cos(turn), 0 * turn, 20 * np.sin(turn)], axis=1)
        cage = self.sound(fm.bridge(self.two, *self.sides, 6, curve=curve))[0]
        top = cage.points[50 + 16 : 50 + 24].mean(axis=0)
        self.assertLess(np.linalg.norm(top - (30, 0, 20)), 0.05)

    def test_rims_and_a_multiple(self):
        """A tube of 8 to one of 4: every second point of the seam is a T point."""
        pair = both(tube([10, 10]), moved(tube([8, 8], 4), (0, 0, 20)))
        rims = [{"edges": level(pair, 2, z)} for z in (5, 20)]
        for one, two in (rims, rims[::-1]):
            cage = self.sound(fm.bridge(pair, one, two, 2))[0]
            self.assertEqual((len(cage.faces), len(cage.tees), len(cage.rim())), (12 + 16, 4, 12))

    def test_two_sheets_that_face_apart(self):
        one, two = fc.sheet(10, 10), moved(fc.sheet(10, 10), (0, 0, 8))
        flipped = fc.Cage(two.points, [f[::-1] for f in two.faces])
        for other in (two, flipped):
            pair = both(one, other)
            rims = [{"edges": [e for e in pair.rim() if pair.points[e[0]][2] == z]} for z in (0, 8)]
            cage = self.sound(fm.bridge(pair, *rims))[0]
            self.assertTrue(cage.is_closed())
            seam = [e for e in cage.edges() if abs(np.diff(cage.points[list(e), 2])[0]) > 1]
            self.assertEqual({round(float(np.ptp(cage.points[list(e)], axis=0)[:2].max()), 9)
                              for e in seam}, {0.0})  # straight up, not twisted  # fmt: skip

    def test_refused(self):
        box = fc.box(20, 20, 20)
        self.refused("touch each other", fm.bridge, box, {"faces": side(box, 0, 10)}, {"faces": side(box, 1, 10)})
        self.refused("share a face", fm.bridge, box, {"faces": [0]}, {"faces": [0]})
        self.refused("faces or edges", fm.bridge, box, {}, {"faces": [0]})
        self.refused("whole number", fm.bridge, self.two, *self.sides, 1.5)


class BridgeLikeAHandle(Case):
    """Two faces that look the same way (the ends of two spouts): a straight bridge between them is flat."""

    def setUp(self):
        from fission180 import form_script

        edits = [{"do": "cylinder", "diameter": 70, "height": 160, "diameter_faces": 8, "height_faces": 6}]
        edits += [{"do": "pull_out", "pick": {"faces": [[33, 13, z]]}, "by": [25, 0, 0]} for z in (120, 40)]
        self.edits, self.run = edits, form_script.run

    def bridged(self, faces):
        near = {"side_%s" % side: {"faces": {"near": [60, 13, z], "count": 1}} for side, z in (("one", 120), ("two", 40))}
        return self.run(fc.Cage([], []), self.edits + [dict(near, do="bridge", faces=faces)])

    def test_bends_round(self):
        from fission180 import form_check

        for faces in (3, 4, 8):
            cage, said = self.bridged(faces)
            self.assertEqual(form_check.crossings(cage), [], faces)
            self.assertGreater(cage.points[:, 0].max(), 85.0)  # (out from the two ends, at 58)
            self.assertNotIn("flat", said[-1])

    def test_too_few_faces_is_said(self):
        _cage, said = self.bridged(1)
        self.assertIn("Give it 3 faces or more", said[-1])


class FillHole(Case):
    def setUp(self):
        box = fc.box(20, 20, 20)
        self.box, self.open = box, fm.delete(box, side(box, 2, 10))[0]

    def test_the_hole_of_a_box(self):
        self.assertEqual((len(self.open.points), len(self.open.rim())), (25, 8))
        edge = self.open.rim()[0]
        cage, picks = self.sound(fm.fill_hole(self.open, edge))
        self.assertEqual((counts(cage), len(picks["faces"])), ((26, 48, 24), 4))
        self.assertAlmostEqual(fs.Refined(cage, 2).volume(), fs.Refined(self.box, 2).volume())
        cage, picks = self.sound(fm.fill_hole(self.open, edge, "star"))
        self.assertEqual((counts(cage), len(picks["faces"])), ((25, 44, 21), 1))
        cage, picks = self.sound(fm.fill_hole(self.open, edge, "collapse"))
        self.assertEqual((counts(cage), len(picks["faces"]), cage.is_closed()), ((26, 52, 28), 8, True))
        cage, picks = self.sound(fm.fill_hole(self.open, edge, "collapse", weld=False))
        self.assertEqual((len(cage.points), len(cage.rim())), (33, 8))

    def test_fewest_star_points(self):
        """Out of a 4 x 5 sheet a block of 2 x 3 faces: the grid that was there comes back, with no
        star point at all."""
        sheet = fc.sheet(40, 50, (4, 5))
        cage = self.sound(fm.erase_and_fill(sheet, [5, 6, 9, 10, 13, 14]))[0]
        self.assertEqual(counts(cage), counts(sheet))
        self.assertLess(abs(np.sort(cage.points, axis=0) - np.sort(sheet.points, axis=0)).max(), 1e-9)

    def test_an_odd_hole(self):
        """5 edges: one triangle, one four-cornered face."""
        ring = tube([10, 10], 5)
        cage, picks = self.sound(fm.fill_hole(ring, level(ring, 2, 5)[0]))
        self.assertEqual(sorted(len(cage.faces[n]) for n in picks["faces"]), [3, 4])

    def test_creases_stay_when_asked(self):
        rim = self.open.rim()
        self.open.creases.update(rim)
        for keep in (True, False):
            cage = self.sound(fm.fill_hole(self.open, rim[0], keep_creases=keep))[0]
            self.assertEqual(len(cage.creases), 8 if keep else 0)

    def test_refused(self):
        self.refused("rim", fm.fill_hole, self.box, sorted(self.box.edges())[0])
        self.refused("nothing to fill", fm.fill_hole, fc.sheet(5, 5, (1, 1)), (0, 1))
        self.refused("reach the rim", fm.erase_and_fill, fc.sheet(20, 20), [0])


class Weld(Case):
    def test_three_ways(self):
        pair = both(fc.sheet(10, 10), moved(fc.sheet(10, 10), (12, 0, 0)))  # rims at 5 and 7
        for mode, x in (("vertex", 7.0), ("midpoint", 6.0)):
            cage, picks = self.sound(fm.weld_vertices(pair, [2, 9], mode))
            self.assertEqual(len(cage.points), 17)
            self.assertEqual(cage.points[picks["points"][0]].tolist(), [x, -5, 0])
        cage, picks = self.sound(fm.weld_vertices(pair, range(18), "tolerance", 2.1))
        self.assertEqual((counts(cage), len(picks["points"])), ((15, 22, 8), 3))
        self.refused("larger tolerance", fm.weld_vertices, pair, range(18), "tolerance", 1.9)

    def test_an_edge_becomes_a_point(self):
        """The two faces beside it become triangles."""
        cage = self.sound(fm.weld_vertices(fc.sheet(40, 40, (4, 4)), [11, 12], "midpoint"))[0]
        self.assertEqual((counts(cage), sum(len(f) == 3 for f in cage.faces)), ((24, 39, 16), 2))

    def test_refused(self):
        self.refused("across a face", fm.weld_vertices, fc.sheet(40, 40, (4, 4)), [6, 12])
        self.refused("two points", fm.weld_vertices, fc.sheet(40, 40, (4, 4)), [6, 7, 8])

    def test_unweld(self):
        """A box opened all round: two bodies, the 8 points of the line twice; one edge alone cannot
        open; two in a row make a slit of four edges."""
        box = fc.box(20, 20, 20)
        ring = level(box, 2, 0)
        cage, picks = self.sound(fm.unweld_edges(box, ring))
        self.assertEqual((len(cage.points), len(cage.bodies()), len(picks["edges"])), (34, 2, 16))
        self.refused("by itself", fm.unweld_edges, box, ring[:1])
        chain = [e for e in ring if ring[0][0] in e]
        cage, picks = self.sound(fm.unweld_edges(box, chain))
        self.assertEqual((len(cage.points), len(cage.rim()), len(picks["edges"])), (27, 4, 4))
        back = self.sound(fm.weld_vertices(cage, range(27), "tolerance", 1e-6))[0]
        self.assertEqual(counts(back), counts(box))


class Delete(Case):
    def test_faces(self):
        cage = self.sound(fm.delete(fc.sheet(30, 30, (3, 3)), [4]))[0]
        self.assertEqual((counts(cage), len(cage.rim())), ((16, 24, 8), 16))

    def test_a_whole_line_leaves_no_trace(self):
        sheet = fc.sheet(30, 30, (3, 3))
        cage = self.sound(fm.delete(sheet, edges=[(4, 5), (5, 6), (6, 7)]))[0]
        self.assertEqual((counts(cage), cage.tees), ((12, 17, 6), {}))

    def test_one_edge_leaves_t_points(self):
        cage = self.sound(fm.delete(fc.sheet(30, 30, (3, 3)), edges=[(5, 6)]))[0]
        self.assertEqual((len(cage.faces), cage.tees), (8, {5: (1, 9), 6: (2, 10)}))

    def test_insert_and_delete_again(self):
        box = fc.box(20, 20, 20)
        cage, picks = fm.insert_edge(box, level(box, 2, 0), 0.5)
        back = self.sound(fm.delete(cage, edges=picks["edges"]))[0]
        self.assertEqual((back.to_text() == box.to_text(), counts(back)), (False, counts(box)))
        self.assertAlmostEqual(fs.Refined(back, 2).volume(), fs.Refined(box, 2).volume())

    def test_refused(self):
        self.refused("Nothing would be left", fm.delete, fc.sheet(5, 5), range(4))
        self.refused("Pick faces", fm.delete, fc.sheet(5, 5))


class Crease(Case):
    def test_crease_and_back(self):
        box = fc.box(20, 10, 6)
        cage = self.sound(fm.crease(box, box.edges()))[0]
        self.assertAlmostEqual(fs.Refined(cage, 2).volume(), 1200, places=6)
        self.assertEqual(fm.uncrease(cage, box.edges())[0].to_text(), box.to_text())
        self.assertFalse(box.creases)
        self.refused("creased", fm.uncrease, box, box.edges())

    def test_points_only_at_outside_corners(self):
        sheet = fc.sheet(10, 10)
        self.assertEqual(self.sound(fm.crease(sheet, points=[0]))[0].corners, {0})
        self.refused("outside corner", fm.crease, sheet, points=[4])

    def test_the_whole_side_across_a_t_point(self):
        cage = fm.insert_edge(fc.sheet(40, 40, (4, 4)), [(11, 12)], 0.5)[0]
        p = at(cage, -10, 5, 0)
        made = self.sound(fm.crease(cage, [(11, 16)]))[0]
        self.assertEqual(made.creases, {(11, 16), (11, p), (16, p)})


class Bevel(Case):
    def test_the_top_of_a_box(self):
        """8 edges round the top: each point there becomes two; 8 more faces for each segment."""
        box = fc.box(20, 20, 20)
        top = [e for e in level(box, 2, 10) if at(box, 0, 0, 10) not in e]
        for n in (1, 2, 3):
            cage, picks = self.sound(fm.bevel_edge(box, top, 0.5, n))
            self.assertEqual((len(cage.points), len(cage.faces)), (26 + 8 * n, 24 + 8 * n))
            self.assertEqual((len(picks["faces"]), cage.tees, cage.is_closed()), (8 * n, {}, True))

    def test_a_sharp_cube(self):
        """A cube of 10 mm, all edges sharp, bevelled 2 mm wide: 12 edges lose 2 x 2 / 2 x 6 mm3 each
        (144), 8 corners 2 x 2 x 2 less the pyramid 8 / 6 that stays: 1000 - 144 - 53.33 = 802.67."""
        cube = fc.box(10, 10, 10, (1, 1, 1))
        cube.creases |= set(cube.edges())
        cage, picks = self.sound(fm.bevel_edge(cube, cube.edges(), 0.2))
        self.assertEqual((counts(cage), len(picks["faces"])), ((24, 48, 26), 12))
        self.assertAlmostEqual(fs.Refined(cage, 2).volume(), 1000 - 144 - 8 * (8 - 8 / 6), places=6)

    def test_a_line_that_ends_inside(self):
        """Two new points beside each end of the edge, each a T point of the face beyond."""
        cage = self.sound(fm.bevel_edge(fc.sheet(40, 40, (4, 4)), [(11, 12)], 0.5))[0]
        self.assertEqual((len(cage.points), len(cage.faces), len(cage.tees)), (29, 17, 4))

    def test_refused(self):
        self.refused("one side only", fm.bevel_edge, fc.sheet(5, 5), [(0, 1)])
        cube = fc.box(10, 10, 10, (1, 1, 1))
        self.refused("below 0.5", fm.bevel_edge, cube, cube.edges(), 0.5)


class Moves(Case):
    def test_slide(self):
        sheet = fc.sheet(40, 40, (4, 4))
        line = [(i, i + 1) for i in range(10, 14)]
        ys = [self.sound(fm.slide_edge(sheet, line, t))[0].points[10:15, 1] for t in (0.25, -0.25)]
        self.assertEqual([y.tolist() for y in ys], [[2.5] * 5, [-2.5] * 5])
        self.assertTrue((fm.slide_edge(sheet, line, 0.25)[0].points[:, 0] == sheet.points[:, 0]).all())

    def test_the_arrow_ends_where_the_line_goes(self):
        """The arrow of Slide Edge stands on the line (its middle, on the surface) and its tip where the value
        puts the line, on both sides of it, though the rows are not alike; Bevel Edge's on one of its lines."""
        sheet = fc.sheet(40, 40, (4, 4))
        sheet.points[:, 1] = np.where(sheet.points[:, 1] > 15, 30, sheet.points[:, 1])  # rows 10, 10, 10, 20 high
        line = [(i, i + 1) for i in range(15, 19)]  # y = 10, the next one at 30
        for at in (0.25, -0.25, 0.6):
            (_x, y, _z), way, long = fm.beside(sheet, line, at < 0)
            self.assertAlmostEqual(np.linalg.norm(way), 1)
            tip = way[1] * long * at
            self.assertAlmostEqual(fm.slide_edge(sheet, line, at)[0].points[15, 1], 10 + tip)
            self.assertAlmostEqual(tip, 20 * at if at > 0 else 10 * at)
            self.assertGreater(y, 9)
        tool = fm.ft.TOOLS["BevelEdge"]
        way, long = tool.options[0].handle(sheet, {"edges": line}, tool.defaults(), None)[1:]
        made = fm.bevel_edge(sheet, line, 0.5)[0]
        self.assertIn(round(10 + way[1] * long * 0.5, 6), np.round(made.points[:, 1], 6).tolist())
        self.assertIsNone(fm.beside(fc.Cage([[0, 0, 0], [1, 0, 0], [1, 0, 0], [0, 0, 0]], [(0, 1, 2, 3)]), [(0, 1)]))

    def test_frozen_stays(self):
        sheet = fc.sheet(40, 40, (4, 4))
        line = [(i, i + 1) for i in range(10, 14)]
        held = self.sound(fm.freeze(sheet, points=[12]))[0]
        self.assertEqual(fm.slide_edge(held, line, 0.25)[0].points[10:15, 1].tolist(), [2.5, 2.5, 0, 2.5, 2.5])
        self.assertEqual(fm.unfreeze(held, points=[12])[0].frozen, set())
        everything = fm.freeze(sheet, faces=range(16))[0]
        self.refused("frozen", fm.slide_edge, everything, line, 0.25)

    def test_freeze_keeps_the_surface(self):
        """The points round a frozen face stay too, so its surface does whatever else is moved."""
        sheet = fc.sheet(60, 60, (6, 6))
        held = fm.freeze(sheet, faces=[14])[0]
        self.assertEqual(len(held.frozen), 16)
        rough = fb.moved(held, {p: held.points[p] + (0, 0, 9) for p in range(len(held.points))})
        made = fs.Refined(rough, 3)
        self.assertLess(abs(made.points[made.quads[made.source == 14]][..., 2]).max(), 1e-12)

    def test_smooth(self):
        """One point 9 mm up between four at 0, a rate of 1/3: 6 mm; its neighbours, 0 between 9 and
        three at 0, go to a third of 2.25."""
        sheet = fc.sheet(60, 60, (6, 6))
        sheet.points[24, 2] = 9
        cage = self.sound(fm.smooth(sheet, range(36), 1 / 3))[0]
        self.assertAlmostEqual(cage.points[24, 2], 6)
        self.assertAlmostEqual(cage.points[25, 2], 0.75)
        self.assertLess(abs(cage.points[[0, 6, 42, 48]] - sheet.points[[0, 6, 42, 48]]).max(), 1e-12)

    def test_flatten(self):
        sheet = fc.sheet(40, 40, (4, 4))
        sheet.points[:, 2] = np.random.default_rng(3).normal(size=25)
        some = [6, 7, 8, 11, 12, 13]
        cage = self.sound(fm.flatten(sheet, some, "plane", ((0, 0, 2), (0, 0, 5))))[0]
        self.assertLess(abs(cage.points[some, 2] - 2).max(), 1e-12)
        cage = self.sound(fm.flatten(sheet, some, "parallel", ((0, 0, 2), (0, 0, 1))))[0]
        self.assertLess(abs(cage.points[some, 2] - sheet.points[some, 2].mean()).max(), 1e-12)
        cage = self.sound(fm.flatten(sheet, some))[0]
        size = np.linalg.svd(cage.points[some] - cage.points[some].mean(axis=0), compute_uv=False)
        self.assertLess(size[2], 1e-9)
        cage = self.sound(fm.flatten(sheet, some, "plane", ((0, 0, 2), (0, 0, 1)), "surface"))[0]
        self.assertLess(abs(fs.Refined(cage, 1).points[some, 2] - 2).max(), 1e-9)
        self.refused("at least 4 points", fm.flatten, sheet, [1, 2, 3])
        self.refused("one line", fm.flatten, fc.sheet(40, 40, (4, 4)), [0, 1, 2, 3])
        self.refused("Select a plane", fm.flatten, sheet, [1], "plane")

    def test_straighten(self):
        sheet = fc.sheet(40, 40, (4, 4))
        sheet.points[:, 2] = np.random.default_rng(3).normal(size=25)
        cage = self.sound(fm.straighten(sheet, [10, 11, 12, 13], "points", ((0, 3, 1), (9, 3, 1))))[0]
        self.assertLess(abs(cage.points[10:14, 1:] - (3, 1)).max(), 1e-12)
        self.assertEqual(cage.points[10:14, 0].tolist(), [-20, -10, 0, 10])
        cage = self.sound(fm.straighten(sheet, [10, 11, 12, 13]))[0]
        size = np.linalg.svd(cage.points[10:14] - cage.points[10:14].mean(axis=0), compute_uv=False)
        self.assertLess(size[1], 1e-9)
        self.refused("no direction", fm.straighten, sheet, [1], "points", ((1, 1, 1), (1, 1, 1)))

    def test_cylindrify(self):
        """An uneven tube: the surface above all its points is one distance from one axis."""
        rough = tube([10, 10.8, 9.4, 10.5, 10])
        rough.points += np.random.default_rng(5).normal(size=rough.points.shape) * 0.3
        cage, picks = self.sound(fm.cylindrify(rough, range(32)))
        self.assertLess(_uneven(fs.Refined(cage, 1).points[:40]), 1e-5)
        self.assertGreater(_uneven(fs.Refined(rough, 1).points[:40]), 0.5)
        self.assertEqual(len(fm.cylindrify(rough, [9], True)[1]["faces"]), 8)
        self.refused("flat", fm.cylindrify, fc.sheet(40, 40, (4, 4)), [0, 1])

    def test_pull(self):
        floor = fm.Triangles([(-99, -99, 25), (99, -99, 25), (99, 99, 25), (-99, 99, 25)], [(0, 1, 2), (0, 2, 3)])
        box = fc.box(20, 20, 20, (3, 3, 3))
        top = [p for p in range(len(box.points)) if box.points[p][2] == 10]
        cage = self.sound(fm.pull(box, top, floor, "control"))[0]
        self.assertEqual({float(z) for z in cage.points[top, 2]}, {25.0})
        cage = self.sound(fm.pull(box, top, [floor], "surface"))[0]
        self.assertLess(abs(fs.Refined(cage, 1).points[top, 2] - 25).max(), 1e-9)
        self.refused("Select a body", fm.pull, box, top, [])

    def test_interpolate(self):
        box = fc.box(20, 20, 20, (3, 3, 3))
        cage = self.sound(fm.interpolate(box))[0]
        self.assertLess(abs(fs.Refined(cage, 1).points[: len(box.points)] - box.points).max(), 1e-9)
        cage = self.sound(fm.interpolate(box, "surface"))[0]
        self.assertLess(abs(fs.Refined(box, 1).points[: len(box.points)] - cage.points).max(), 1e-12)


def _uneven(places):
    """How much the distances of the places from the axis that fits best differ: directions close to
    Z are tried, then ever closer to the best one."""
    middle, best = places - places.mean(axis=0), (math.inf, 0.0, 0.0)
    for reach in 0.2 / 4.0 ** np.arange(12):
        _best, x0, y0 = best
        for a in x0 + np.linspace(-reach, reach, 9):
            for b in y0 + np.linspace(-reach, reach, 9):
                w = np.array([a, b, 1.0]) / math.sqrt(a * a + b * b + 1)
                u = np.cross(w, (0, 1, 0)) / np.linalg.norm(np.cross(w, (0, 1, 0)))
                x, y = middle @ u, middle @ np.cross(w, u)
                fit = np.linalg.lstsq(np.stack([2 * x, 2 * y, np.ones(len(x))], axis=1),
                                      x * x + y * y, rcond=None)[0]  # fmt: skip
                best = min(best, (float(np.ptp(np.hypot(x - fit[0], y - fit[1]))), a, b))
    return best[0]


class Match(Case):
    def setUp(self):
        self.tube = tube([10, 10, 10, 10, 10])
        self.rim = level(self.tube, 2, 20)
        turn = np.linspace(0, 2 * math.pi, 401)
        self.circle = np.stack([12 * np.cos(turn), 12 * np.sin(turn), 0 * turn + 25], axis=1)
        self.floor = fm.Triangles([(-99, -99, 25), (99, -99, 25), (99, 99, 25), (-99, 99, 25)],
                                  [(0, 1, 2), (0, 2, 3)])  # fmt: skip

    def seam(self, cage):
        made = fs.Refined(cage, 3)
        return made.points[sorted({p for e in self.rim for p in made.lines[e]})]

    def test_a_circle(self):
        """8 points of a cubic B-spline hold a circle to about a thousandth of its radius."""
        for flip in (False, True):
            cage, picks = self.sound(fm.match(self.tube, self.rim, self.circle, flip=flip))
            places = self.seam(cage)
            self.assertLess(abs(np.hypot(places[:, 0], places[:, 1]) - 12).max(), 0.02)
            self.assertLess(abs(places[:, 2] - 25).max(), 1e-9)
            self.assertEqual(picks["edges"], sorted(self.rim))
        self.assertTrue((cage.points[:32] == self.tube.points[:32]).all())

    def test_tangent_to_a_face(self):
        """Against a flat face the row beside the rim lies in it, all of it on the same side."""
        for way in ("G1", "G2"):
            cage = self.sound(fm.match(self.tube, self.rim, self.circle, way, self.floor))[0]
            self.assertLess(abs(cage.points[24:32, 2] - 25).max(), 1e-9)
            far = np.hypot(cage.points[24:32, 0], cage.points[24:32, 1])
            other = fm.match(self.tube, self.rim, self.circle, way, self.floor, alternate=True)[0]
            far_other = np.hypot(other.points[24:32, 0], other.points[24:32, 1])
            self.assertTrue((far > 12).all() != (far_other > 12).all())

    def test_an_open_line(self):
        sheet = fc.sheet(40, 40, (4, 4))
        curve = [(-25, -30, 4), (25, -30, 4)]
        line = [(i, i + 1) for i in range(4)]
        cage = self.sound(fm.match(sheet, line, curve))[0]
        self.assertLess(abs(fs.Refined(cage, 1).points[:5] - [(x, -30, 4) for x in
                            (-25, -12.5, 0, 12.5, 25)]).max(), 1e-9)  # fmt: skip

    def test_refused(self):
        self.refused("needs a face", fm.match, self.tube, self.rim, self.circle, "G1")
        self.refused("all the way round", fm.match, self.tube, self.rim, self.circle[:200])
        ball = np.array([(12 * math.cos(a) * math.sin(b), 12 * math.sin(a) * math.sin(b), 25 + 12 * math.cos(b))
                         for b in np.linspace(0.05, math.pi - 0.05, 40)
                         for a in np.linspace(0, 2 * math.pi, 60, endpoint=False)])  # fmt: skip
        sides = [t for k in range(39) for i in range(60) for t in (
            (k * 60 + i, k * 60 + (i + 1) % 60, k * 60 + 60 + i),
            (k * 60 + (i + 1) % 60, k * 60 + 60 + (i + 1) % 60, k * 60 + 60 + i))]  # fmt: skip
        self.refused("curved across", fm.match, self.tube, self.rim, self.circle, "G2",
                     fm.Triangles(ball, sides))  # fmt: skip


class Thicken(Case):
    def test_a_plate(self):
        """20 x 10 x 2 mm, sharp: the plate itself, both ways and along an axis."""
        sheet = fc.sheet(20, 10)
        for way in ((2,), (-2,), (2, "sharp", (0, 0, 3)), (2, "sharp", (0, 0, -1))):
            cage, picks = self.sound(fm.thicken(sheet, *way))
            self.assertEqual((counts(cage), cage.is_closed()), ((18, 32, 16), True))
            self.assertAlmostEqual(fs.Refined(cage, 2).volume(), 400, places=6)
            z = {float(z) for z in cage.points[[p for n in picks["faces"] for p in cage.faces[n]], 2]}
            self.assertEqual(z, {2.0 if way in ((2,), (2, "sharp", (0, 0, 3))) else -2.0})

    def test_soft_and_none(self):
        soft = self.sound(fm.thicken(fc.sheet(20, 10), 2, "soft"))[0]
        self.assertEqual((soft.creases, soft.is_closed()), (set(), True))
        self.assertLess(fs.Refined(soft, 2).volume(), 400)
        none = self.sound(fm.thicken(fc.sheet(20, 10), 2, "none"))[0]
        self.assertEqual((len(none.bodies()), none.is_closed()), (2, False))

    def test_a_closed_body_becomes_hollow(self):
        box = fc.box(20, 20, 20)
        full = fs.Refined(box, 2).volume()
        for way in (2, -2):
            cage = self.sound(fm.thicken(box, way))[0]
            self.assertEqual((len(cage.bodies()), cage.is_closed()), (2, True))
            inner, outer = sorted(fs.Refined(box.copy(p), 2).volume() for p in (cage.points[:26], cage.points[26:]))
            self.assertAlmostEqual(fs.Refined(cage, 2).volume(), outer - inner, places=6)
            self.assertAlmostEqual(outer if way < 0 else inner, full, places=6)

    def test_the_distance_at_each_point(self):
        ball = fc.box(20, 20, 20, (3, 3, 3))
        cage = fm.thicken(ball, 1.5)[0]
        n = len(ball.points)
        self.assertLess(abs(np.linalg.norm(cage.points[n:] - cage.points[:n], axis=1) - 1.5).max(), 1e-12)

    def test_refused(self):
        self.refused("must not be 0", fm.thicken, fc.sheet(20, 10), 0)
        self.refused("lies along", fm.thicken, fc.sheet(20, 10), 2, "sharp", (1, 0, 0))
        self.refused("closed body", fm.thicken, fc.box(5, 5, 5), 2, "sharp", (1, 0, 0))


class TPoints(Case):
    def test_moved_past_each_other(self):
        """Two T points on one side keep their order when one is moved past the other."""
        cage = fm.subdivide(fc.sheet(40, 40, (4, 4)), [5], 3, 3)[0]
        side_, on = next((s, p) for s, p in cage.split_sides().items() if len(p) == 2)
        far = cage.points.copy()
        far[on[0]] = cage.points[on[1]] * 1.5 - cage.points[on[0]] * 0.5
        self.assertEqual(cage.copy(far).split_sides()[side_], on)
        self.sound((cage.copy(far), fb.picked()))


class Local(Case):
    """What a tool does to one edge or face stays there."""

    def test_far_away_nothing_moves(self):
        """A box of 8 x 8 x 8 faces, 2.5 mm each: four faces and more away from the change the surface
        stays where it was. (Bevel's end is a face of six corners: its sides once pulled whole rows
        round the box along, half a face far.)"""
        box = fc.box(20, 20, 20, (8, 8, 8))
        before = fs.Refined(box, 1).points[: len(box.points)]
        e = (at(box, 0, 0, 10), at(box, 2.5, 0, 10))
        middle = box.points[list(e)].mean(axis=0)
        far = np.linalg.norm(box.points - middle, axis=1) > 10
        for made in (fm.bevel_edge(box, [e], 0.5), fm.bevel_edge(box, [e], 0.5, 2), fm.bevel_edge(box, [e], 0.3, 3),
                     fm.insert_edge(box, [e], 0.5), fm.subdivide(box, box.edges()[fc.edge(*e)][:1])):  # fmt: skip
            cage, picks = self.sound(made)
            self.assertTrue(cage.tees)
            moved_ = np.linalg.norm(fs.Refined(cage, 1).points[: len(before)] - before, axis=1)
            # (one subdivided face: its lines run on both ways round the box and cross on the far side,
            # where form_knots leaves 0.021 mm; hunt-reports/modify.md, for A)
            self.assertLess(moved_[far].max(), 0.022 if len(picks["faces"]) == 4 else 1e-9)
            self.assertGreater(moved_.max(), 0.05)

    def test_lines_without_an_end(self):
        """A form found by the hammer whose T points' lines went round its star points for ever: it is drawn
        all the same, at once."""
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "form_endless_lines.json")
        with open(path, encoding="utf8") as file:
            cage = fc.Cage.from_text(file.read())
        self.assertEqual(fb.unsound(cage), [])
        began = time.perf_counter()
        made = fs.Refined(cage, 1)
        self.assertLess(time.perf_counter() - began, 5.0)
        self.assertTrue(np.isfinite(made.points).all())
        self.assertEqual(set(made.lines), set(cage.edges()))


class Entries(Case):
    """The FORM tab's entries of MODIFY, run as the dialog runs them."""

    def run_tool(self, key, cage, boxes, **values):
        from fission180 import form_tools as ft

        new, after = ft.TOOLS[key](cage, boxes, values)
        return self.sound((new, {k: after[k] for k in ("points", "edges", "faces")}))

    def test_all_are_there(self):
        from fission180 import form_tools as ft

        keys = [key for key, group, *_rest in ft.ENTRIES if group == "MODIFY" and key not in ft.OWN]
        self.assertEqual([k for k in keys if k not in ft.TOOLS], [])
        self.assertTrue(all(ft.TOOLS[k].run.__module__ == "fission180.form_modify" for k in keys))

    def test_defaults(self):
        box = fc.box(20, 20, 20)
        self.assertEqual(counts(self.run_tool("InsertEdge", box, {"edges": level(box, 2, 0)})[0]), (34, 64, 32))
        self.assertEqual(len(self.run_tool("Subdivide", box, {"faces": [0]})[1]["faces"]), 4)
        open_box = self.run_tool("Delete", box, {"faces": side(box, 2, 10)})[0]
        self.assertEqual(counts(self.run_tool("FillHole", open_box, {"edges": open_box.rim()})[0]), (26, 48, 24))
        cage = self.run_tool("SlideEdge", box, {"edges": level(box, 2, 0)})[0]
        self.assertEqual(cage.to_text(), box.to_text())
        two = both(box, moved(box, (60, 0, 0)))
        sides = {name: {"faces": side(two, 0, x)} for name, x in (("side one", 10), ("side two", 50))}
        self.assertEqual(len(self.run_tool("Bridge", two, sides, faces=2)[0].bodies()), 1)

    def test_thicken_one_of_two_bodies(self):
        pair = both(fc.box(20, 20, 20), moved(fc.sheet(20, 10), (60, 0, 0)))
        plate = pair.bodies()[1]
        cage, picks = self.run_tool("Thicken", pair, {"bodies": [plate]})
        self.assertEqual((len(cage.bodies()), cage.is_closed()), (2, True))
        self.assertEqual({float(z) for n in picks["faces"] for z in cage.points[list(cage.faces[n]), 2]}, {2.0})

    def test_places_of_insert_point(self):
        """Without the order of the clicks: from an edge over a point to the next edge."""
        sheet = fc.sheet(40, 40, (4, 4))
        picks = {"edges": [(6, 11), (8, 13)], "points": [7]}
        places = fm.places_in_order(sheet, picks)
        self.assertEqual({places[0], places[2]}, {((6, 11), 0.5), ((8, 13), 0.5)})
        self.assertEqual(places[1][0][int(places[1][1])], 7)
        clicked = [("edges", (8, 13), 0.25), ("points", 7, 0), ("edges", (6, 11), 0.5)]
        self.assertEqual(fm.places_in_order(sheet, picks, clicked)[0], ((8, 13), 0.25))

    def test_curves_end_to_end(self):
        from fission180 import form_tools as ft

        one = ft.Outside("curves", points=[(0, 0, 0), (1, 0, 0)])
        two = ft.Outside("curves", points=[(1, 1, 0), (1, 0, 0)])
        three = ft.Outside("curves", points=[(1, 1, 0), (0, 0, 0)])
        line, closed = fm.line_through([one, two])
        self.assertEqual((len(line), closed), (3, False))
        line, closed = fm.line_through([one, two, three])
        self.assertEqual((len(line), closed, line[0].tolist() == line[-1].tolist()), (4, True, True))
        far = ft.Outside("curves", points=[(5, 5, 0), (6, 6, 0)])
        self.refused("hang together", fm.line_through, [one, far])


if __name__ == "__main__":
    unittest.main()
