# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of Fusion's Fillet options in fission180/fillet_core.py: Chord Length, the
Variable radius law and how an edge chain is cut at its radius points, a Variable set of
several edges (runs of connected edges, one radius at every corner: Luca's bug 6), Rule
Fillet's rounds / fillets, Distance and Angle as two distances, Full Round, Asymmetric's
Distance 1 face and its conic section (bug 7), and the settings."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import fillet_core as core  # noqa: E402


class ChordTests(unittest.TestCase):
    def test_box_edge(self):
        # 90 degree edge: the chord is the hypotenuse of the square of side R
        self.assertAlmostEqual(core.chord_radius(3.0, math.pi / 2), 3.0 / math.sqrt(2))

    def test_hexagon_edge(self):
        # 120 degree corner: the normals turn 60 degrees, the chord equals the radius
        self.assertAlmostEqual(core.chord_radius(3.0, math.radians(60)), 3.0)

    def test_round_trip(self):
        for turn in (0.3, 1.0, math.pi / 2, 2.5):
            r = core.chord_radius(2.0, turn)
            self.assertAlmostEqual(core.radius_chord(r, turn), 2.0)

    def test_sharper_corner_smaller_radius(self):
        # a sharp corner (normals turn a lot) needs less radius for the same chord
        self.assertLess(core.chord_radius(2.0, 2.5), core.chord_radius(2.0, 0.5))

    def test_refusals(self):
        with self.assertRaises(core.SetError):
            core.chord_radius(0.0, 1.0)
        with self.assertRaises(core.SetError):
            core.chord_radius(1.0, 0.0)


class VariableLawTests(unittest.TestCase):
    def test_points_sorted_with_ends(self):
        points = core.variable_points(1.0, 1.5, [(0.7, 2.0), (0.25, 3.0)])
        self.assertEqual(points, [(0.0, 1.0), (0.25, 3.0), (0.7, 2.0), (1.0, 1.5)])

    def test_law_is_straight_between_points(self):
        points = core.variable_points(1.0, 1.5, [(0.5, 3.0)])
        self.assertAlmostEqual(core.law(points, 0.0), 1.0)
        self.assertAlmostEqual(core.law(points, 0.25), 2.0)
        self.assertAlmostEqual(core.law(points, 0.5), 3.0)
        self.assertAlmostEqual(core.law(points, 0.75), 2.25)
        self.assertAlmostEqual(core.law(points, 1.0), 1.5)
        self.assertAlmostEqual(core.law(points, 2.0), 1.5)  # clamped

    def test_bad_points(self):
        with self.assertRaises(core.SetError):
            core.variable_points(1.0, 1.0, [(1.2, 2.0)])
        with self.assertRaises(core.SetError):
            core.variable_points(1.0, 1.0, [(0.5, 2.0), (0.5004, 3.0)])
        with self.assertRaises(core.SetError):
            core.variable_points(0.0, 1.0)
        with self.assertRaises(core.SetError) as caught:
            core.variable_points(1.0, 1.0, [(0.5, -1.0)])
        self.assertIn("position 0.5", str(caught.exception))
        with self.assertRaises(core.SetError):
            core.variable_points(1.0, 1.0, [(0.9999, 2.0)])

    def test_split_one_edge(self):
        points = core.variable_points(1.0, 1.5, [(0.5, 3.0)])
        cuts, pieces = core.split_plan([40.0], points)
        self.assertEqual(cuts, [(0, 0.5)])
        self.assertEqual(
            [(i, round(a, 6), round(b, 6), r0, r1) for i, a, b, r0, r1 in pieces],
            [(0, 0.0, 0.5, 1.0, 3.0), (0, 0.5, 1.0, 3.0, 1.5)],
        )

    def test_split_chain(self):
        # three edges 10, 20, 10: a point at 0.5 is inside the middle edge (at its half);
        # the ends of the edges get radii from the straight law
        points = core.variable_points(2.0, 2.0, [(0.5, 4.0)])
        cuts, pieces = core.split_plan([10.0, 20.0, 10.0], points)
        self.assertEqual(len(cuts), 1)
        self.assertEqual(cuts[0][0], 1)
        self.assertAlmostEqual(cuts[0][1], 0.5)
        self.assertEqual(len(pieces), 4)
        self.assertAlmostEqual(pieces[0][4], core.law(points, 0.25))  # end of the first edge
        self.assertAlmostEqual(pieces[1][4], 4.0)
        self.assertAlmostEqual(pieces[3][4], 2.0)

    def test_point_on_a_corner_needs_no_cut(self):
        points = core.variable_points(1.0, 1.0, [(0.5, 2.0)])
        cuts, pieces = core.split_plan([10.0, 10.0], points)
        self.assertEqual(cuts, [])
        self.assertEqual([round(p[4], 9) for p in pieces], [2.0, 1.0])

    def test_no_length(self):
        with self.assertRaises(core.SetError):
            core.split_plan([0.0], core.variable_points(1.0, 1.0))


class RuleTests(unittest.TestCase):
    def test_rounds_and_fillets(self):
        self.assertTrue(core.rule_keeps(True))
        self.assertTrue(core.rule_keeps(False))
        self.assertTrue(core.rule_keeps(True, rounds=True, fillets=False))
        self.assertFalse(core.rule_keeps(False, rounds=True, fillets=False))
        self.assertFalse(core.rule_keeps(True, rounds=False, fillets=True))

    def test_shared_edges(self):
        self.assertEqual(
            core.shared_edges(["Edge1", "Edge2", "Edge3", "Edge2"], ["Edge3", "Edge2"]),
            ["Edge2", "Edge3"],
        )


class ChamferTests(unittest.TestCase):
    def test_box_edge_is_tangent(self):
        # on a 90 degree edge the other leg is d tan(angle)
        self.assertAlmostEqual(
            core.angle_distance2(3.0, 30.0, math.pi / 2), 3.0 * math.tan(math.radians(30))
        )
        self.assertAlmostEqual(core.angle_distance2(2.0, 45.0, math.pi / 2), 2.0)

    def test_wider_corner(self):
        # 120 degree corner, 30 degrees: the triangle's third angle is 30, so d2 = d1
        self.assertAlmostEqual(core.angle_distance2(2.0, 30.0, math.radians(120)), 2.0)

    def test_angle_too_big(self):
        with self.assertRaises(core.SetError) as caught:
            core.angle_distance2(2.0, 95.0, math.pi / 2)
        self.assertIn("below 90", str(caught.exception))


class FullRoundTests(unittest.TestCase):
    def test_half_width(self):
        self.assertEqual(core.full_round_radius(4.0), 2.0)
        with self.assertRaises(core.SetError):
            core.full_round_radius(0.0)


class SpecTests(unittest.TestCase):
    def test_new_row_copies_sizes_not_picks(self):
        like = core.new_set("fillet")
        like.update(radius=3.0, count=4, points=[[0.5, 2.0]], radius_type="chord")
        row = core.new_set("fillet", like=like)
        self.assertEqual(row["radius"], 3.0)
        self.assertEqual(row["radius_type"], "chord")
        self.assertEqual(row["count"], 0)
        self.assertEqual(row["points"], [])

    def test_split_and_join_refs(self):
        spec = core.default_spec("fillet")
        spec["sets"] = [core.new_set(), core.new_set(), core.new_set()]
        flat, counts = core.join_refs([["Edge1", "Edge2"], [], ["Face3"]])
        for row, count in zip(spec["sets"], counts):
            row["count"] = count
        self.assertEqual(core.split_refs(spec, flat), [["Edge1", "Edge2"], [], ["Face3"]])

    def test_needs_step(self):
        spec = core.default_spec("fillet")
        self.assertFalse(core.needs_step(spec, [["Edge1"]]))
        spec["sets"].append(core.new_set())
        self.assertFalse(core.needs_step(spec, [["Edge1"], []]))  # an empty row adds nothing
        self.assertTrue(core.needs_step(spec, [["Edge1"], ["Edge2"]]))
        spec = core.default_spec("fillet")
        spec["sets"][0]["radius_type"] = "chord"
        self.assertTrue(core.needs_step(spec, [["Edge1"]]))
        spec = core.default_spec("fillet")
        spec["sets"][0]["tangent_chain"] = False
        self.assertTrue(core.needs_step(spec, [["Edge1"]]))
        spec = core.default_spec("fillet")
        spec["mode"] = "rule"
        self.assertTrue(core.needs_step(spec, [["Face1"]]))
        chamfer = core.default_spec("chamfer")
        chamfer["sets"].append(core.new_set("chamfer"))
        self.assertFalse(core.needs_step(chamfer, [["Edge1"], []]))
        self.assertTrue(core.needs_step(chamfer, [["Edge1"], ["Edge2"]]))

    def test_round_trip_and_defaults(self):
        spec = core.default_spec("chamfer")
        spec["sets"][0]["chamfer_type"] = "angle"
        back = core.loads(core.dumps(spec), "chamfer")
        self.assertEqual(back["sets"][0]["chamfer_type"], "angle")
        old = core.loads('{"kind": "fillet", "sets": [{"count": 2}]}')
        self.assertEqual(old["sets"][0]["radius_type"], "constant")
        self.assertTrue(old["sets"][0]["tangent_chain"])
        self.assertEqual(core.loads("not json")["kind"], "fillet")

    def test_check_spec(self):
        core.check_spec(core.default_spec("fillet"))
        bad = core.default_spec("chamfer")
        bad["mode"] = "rule"
        with self.assertRaises(core.SetError):
            core.check_spec(bad)
        bad = core.default_spec("fillet")
        bad["sets"][0]["radius_type"] = "wavy"
        with self.assertRaises(core.SetError):
            core.check_spec(bad)


class SectionTests(unittest.TestCase):
    """The cross-section fillet_section.py sweeps along an edge the kernel cannot blend."""

    def test_chamfer_on_a_box_edge(self):
        found = core.section("chamfer", math.pi / 2, 3.0, 4.0)
        self.assertAlmostEqual(found["p1"][0], 3.0)
        self.assertAlmostEqual(found["p1"][1], 0.0)
        self.assertAlmostEqual(found["p2"][0], 0.0)
        self.assertAlmostEqual(found["p2"][1], 4.0)
        self.assertAlmostEqual(found["area"], 6.0)  # the 3-4 right triangle

    def test_the_tensegrity_corner(self):
        # the book's 20 mm chamfer in the arm's inner corner: the arm leans in an 8-15-17
        # triangle (61.93 degrees); the bevel's triangle is 20 * 20 * sin / 2, and over
        # the 6 mm edge that is 1058.82 mm3
        gamma = math.atan2(15.0, 8.0)
        found = core.section("chamfer", gamma, 20.0)
        self.assertAlmostEqual(found["area"] * 6.0, 0.5 * 400.0 * (15.0 / 17.0) * 6.0)
        self.assertAlmostEqual(math.hypot(*found["p2"]), 20.0)

    def test_fillet_on_a_box_edge(self):
        found = core.section("fillet", math.pi / 2, 2.0)
        self.assertAlmostEqual(found["p1"][0], 2.0)  # touches each face R from the corner
        self.assertAlmostEqual(found["p2"][1], 2.0)
        self.assertAlmostEqual(found["center"][0], 2.0)
        self.assertAlmostEqual(found["center"][1], 2.0)
        self.assertAlmostEqual(found["area"], 4.0 - math.pi)  # the square less the quarter disc
        # the arc's point nearest the corner is R from the centre, on the diagonal
        middle, center = found["middle"], found["center"]
        self.assertAlmostEqual(math.hypot(middle[0] - center[0], middle[1] - center[1]), 2.0)
        self.assertAlmostEqual(middle[0], middle[1])

    def test_fillet_in_a_sharp_and_a_wide_corner(self):
        for degrees in (30.0, 61.93, 118.07, 150.0):
            gamma = math.radians(degrees)
            found = core.section("fillet", gamma, 5.0)
            reach = 5.0 / math.tan(gamma / 2)
            self.assertAlmostEqual(found["p1"][0], reach)
            self.assertAlmostEqual(math.hypot(*found["p2"]), reach)
            # tangent to both faces: the centre is R from each
            cx, cy = found["center"]
            self.assertAlmostEqual(cy, 5.0)
            across = (-math.sin(gamma), math.cos(gamma))
            self.assertAlmostEqual(abs(cx * across[0] + cy * across[1]), 5.0)
            self.assertGreater(found["area"], 0.0)
        # a sharper corner needs more room along the faces for the same radius
        sharp = core.section("fillet", math.radians(30), 5.0)["p1"][0]
        wide = core.section("fillet", math.radians(150), 5.0)["p1"][0]
        self.assertGreater(sharp, wide)

    def test_refusals(self):
        for bad in (0.0, math.pi, -1.0):
            with self.assertRaises(core.SetError):
                core.section("chamfer", bad, 1.0)
        with self.assertRaises(core.SetError):
            core.section("fillet", 1.0, 0.0)
        with self.assertRaises(core.SetError):
            core.section("chamfer", 1.0, 1.0, -2.0)


class RunTests(unittest.TestCase):
    """A Variable set of several edges (Luca's bug 6): connected edges are one run."""

    def test_triangle_top_is_one_loop(self):
        # the three top edges of a triangular prism, each running its own way: a, b, c
        found = core.runs([("a", "b", 10.0), ("c", "b", 10.0), ("c", "a", 10.0)])
        self.assertEqual(len(found), 1)
        run = found[0]
        self.assertTrue(run["closed"])
        self.assertEqual(run["edges"], [(0, False), (1, True), (2, False)])
        self.assertEqual(run["vertices"], ["a", "b", "c", "a"])
        self.assertEqual([round(x, 9) for x in run["bounds"]], [0.0, 0.333333333, 0.666666667, 1])

    def test_open_chain_starts_behind_the_first_picked_edge(self):
        # picked: the middle edge first (q -> r), then p -> q; r -> s from the tangent chain
        found = core.runs([("q", "r", 5.0), ("p", "q", 5.0), ("r", "s", 10.0)])
        self.assertEqual(len(found), 1)
        run = found[0]
        self.assertFalse(run["closed"])
        self.assertEqual(run["vertices"], ["p", "q", "r", "s"])
        self.assertEqual(run["edges"], [(1, False), (0, False), (2, False)])
        self.assertEqual(run["bounds"], [0.0, 0.25, 0.5, 1.0])

    def test_first_edge_reversed_way_round(self):
        # the run follows the first picked edge's own direction even when the others
        # are picked the other way: d -> e, then f -> e
        found = core.runs([("d", "e", 1.0), ("f", "e", 3.0)])
        self.assertEqual(found[0]["vertices"], ["d", "e", "f"])
        self.assertEqual(found[0]["edges"], [(0, False), (1, True)])

    def test_separate_edges_are_runs_of_their_own(self):
        found = core.runs([("a", "b", 4.0), ("c", "d", 6.0)])
        self.assertEqual(len(found), 2)
        self.assertEqual([r["vertices"] for r in found], [["a", "b"], ["c", "d"]])

    def test_a_circle_is_a_loop_of_one(self):
        found = core.runs([("o", "o", 6.28)])
        self.assertTrue(found[0]["closed"])
        self.assertEqual(found[0]["vertices"], ["o", "o"])

    def test_a_fork_cuts_runs(self):
        # three edges at a box corner k
        found = core.runs([("k", "x", 1.0), ("k", "y", 1.0), ("k", "z", 1.0)])
        self.assertEqual(len(found), 3)
        self.assertTrue(all(not r["closed"] for r in found))

    def test_no_length(self):
        with self.assertRaises(core.SetError):
            core.runs([("a", "b", 0.0)])


class RunLawTests(unittest.TestCase):
    def test_one_radius_at_every_corner(self):
        found = core.runs([("a", "b", 10.0), ("b", "c", 10.0)])
        laws = core.run_laws(1.0, 3.0, [], found)
        self.assertEqual(len(laws), 1)
        self.assertAlmostEqual(core.law(laws[0], 0.5), 2.0)  # the shared corner b
        self.assertAlmostEqual(core.vertex_radius(found, laws, "b"), 2.0)
        self.assertAlmostEqual(core.vertex_radius(found, laws, "c"), 3.0)

    def test_a_loop_meets_start_and_end_at_its_start(self):
        found = core.runs([("a", "b", 10.0), ("c", "b", 10.0), ("c", "a", 10.0)])
        law = core.run_laws(1.0, 3.0, [], found)[0]
        self.assertAlmostEqual(core.law(law, 0.0), 1.0)
        self.assertAlmostEqual(core.law(law, 1.0 / 3.0), 5.0 / 3.0)
        self.assertAlmostEqual(core.law(law, 2.0 / 3.0), 7.0 / 3.0)
        self.assertAlmostEqual(core.law(law, 1.0), 3.0)

    def test_a_smooth_loop_needs_one_radius_where_it_closes(self):
        found = core.runs([("o", "o", 6.28)])
        with self.assertRaises(core.SetError) as caught:
            core.run_laws(1.0, 3.0, [], found, smooth={"o"})
        self.assertIn("Start and End Radius must be the same", str(caught.exception))
        law = core.run_laws(2.0, 2.0, [[0.5, 4.0]], found, smooth={"o"})[0]
        self.assertAlmostEqual(core.law(law, 0.5), 4.0)

    def test_points_belong_to_their_run(self):
        found = core.runs([("a", "b", 4.0), ("c", "d", 6.0)])
        laws = core.run_laws(1.0, 1.0, [[0.5, 2.0], [0.25, 3.0, 1]], found)
        self.assertAlmostEqual(core.law(laws[0], 0.5), 2.0)
        self.assertAlmostEqual(core.law(laws[0], 0.25), 1.5)
        self.assertAlmostEqual(core.law(laws[1], 0.25), 3.0)
        self.assertEqual(core.point_run([0.5, 2.0]), 0)
        self.assertEqual(core.point_run([0.5, 2.0, 1]), 1)
        self.assertEqual(core.run_points([[0.5, 2.0], [0.25, 3.0, 1]], 1), [(0.25, 3.0)])

    def test_a_fork_has_one_radius(self):
        # three edges at a box corner k, each from k: the first run sets k's radius (Start),
        # the others start there with it and end with End
        found = core.runs([("k", "x", 1.0), ("y", "k", 1.0), ("k", "z", 1.0)])
        laws = core.run_laws(1.0, 2.0, [], found)
        at_k = []
        for run, law in zip(found, laws):
            index = run["vertices"].index("k")
            at_k.append(core.law(law, run["bounds"][index]))
        self.assertEqual([round(r, 9) for r in at_k], [1.0, 1.0, 1.0])

    def test_bad_point(self):
        found = core.runs([("a", "b", 4.0)])
        with self.assertRaises(core.SetError):
            core.run_laws(1.0, 1.0, [[1.5, 2.0]], found)


class SetsWithoutAnEdgeTests(unittest.TestCase):
    """A Variable set goes on without an edge that is gone: the others keep the radii they had."""

    @staticmethod
    def radii(found, laws):
        """{edge: its radii at 0, 0.3, 0.55 and 1 of its own length}."""
        out = {}
        for run, law in zip(found, laws):
            for at, (i, reverse) in enumerate(run["edges"]):
                a, b = run["bounds"][at], run["bounds"][at + 1]
                a, b = (b, a) if reverse else (a, b)
                out[i] = [core.law(law, a + f * (b - a)) for f in (0.0, 0.3, 0.55, 1.0)]
        return out

    def left(self, edges, picked, gone, points=(), start=1.0, end=4.0):
        """(the radii before, after) of the edges that stay. `picked`: the first ones were picked."""
        found = core.runs(edges)
        note = core.runs_note(found, picked)
        before = self.radii(found, core.run_laws(start, end, points, found))
        stay = [i for i in range(len(edges)) if i not in gone]
        fewer = core.runs([edges[i] for i in stay])
        kept = {now: note["picks"][i] for now, i in enumerate(stay) if i < picked}
        after = self.radii(*core.laws_kept(start, end, points, note, kept, fewer))
        return {i: before[i] for i in stay}, {i: after[now] for now, i in enumerate(stay)}

    def same(self, before, after, told=""):
        for i in before:
            for x, y in zip(before[i], after[i]):
                self.assertAlmostEqual(
                    x, y, 6, "edge %s %s: %s %s" % (i, told, before[i], after[i])
                )

    def test_the_middle_of_three(self):
        # 80 + 50 + 80 long from 1 to 4 mm: 1 + 3 * 80 / 210 and 1 + 3 * 130 / 210 at the corners
        before, after = self.left([("a", "b", 80), ("c", "b", 50), ("c", "d", 80)], 3, {1})
        self.same(before, after)
        self.assertAlmostEqual(after[0][3], 1 + 3 * 80 / 210.0)
        self.assertAlmostEqual(after[2][0], 1 + 3 * 130 / 210.0)
        self.assertAlmostEqual(after[2][3], 4.0)

    def test_a_radius_point_stays_on_its_run(self):
        edges = [("a", "b", 10), ("c", "d", 10), ("e", "f", 10)]
        before, after = self.left(edges, 3, {0}, [[0.4, 2.5, 1], [0.6, 3.5, 2]])
        self.same(before, after)

    def test_any_net_of_edges(self):
        import random

        rng, tried = random.Random(180), 0
        for _ in range(400):
            corners = "abcdefg"[: rng.randint(3, 7)]
            edges = []
            for _edge in range(rng.randint(2, 7)):
                a, b = rng.sample(corners, 2)
                if {a, b} not in [{x, y} for x, y, _length in edges]:
                    edges.append((a, b, rng.choice((5.0, 8.0, 20.0, 31.0))))
            found = core.runs(edges)
            points = []
            for run in range(len(found)):
                if rng.random() < 0.4:
                    points.append([rng.choice((0.21, 0.5, 0.83)), rng.uniform(0.5, 6), run])
            gone = set(rng.sample(range(len(edges)), rng.randint(0, len(edges) - 1)))
            before, after = self.left(edges, len(edges), gone, points)
            self.same(before, after, (edges, gone, points))
            tried += 1
        self.assertGreater(tried, 300)

    def test_a_loop(self):
        ring = [("a", "b", 5), ("b", "c", 8), ("c", "d", 5), ("d", "a", 8)]
        for gone in ({0}, {1}, {2}, {3}, {1, 3}, set()):
            before, after = self.left(ring, 4, gone, [[0.4, 2.0]])
            self.same(before, after, gone)

    def test_the_edges_that_go_on_smoothly_too(self):
        # picked: 0, 1 and 2; 3 and 4 follow on smoothly from 0, 5 from 2; 1 stands apart and goes
        edges = [
            ("b", "c", 10),
            ("x", "y", 7),
            ("e", "f", 9),
            ("a", "b", 4),
            ("c", "d", 6),
            ("f", "g", 5),
        ]
        before, after = self.left(edges, 3, {1}, [[0.33, 2.0], [0.7, 0.8, 2]])
        self.same(before, after)
        # and round a smooth loop with one edge of two gone and in its place another one, of any length
        found = core.runs([("a", "b", 10), ("c", "d", 10), ("b", "c", 3), ("d", "a", 3)])
        note = core.runs_note(found, 2)
        fewer = core.runs([("a", "b", 10), ("b", "c", 3), ("d", "a", 3), ("c", "d", 12)])
        kept = {0: note["picks"][0]}
        now = core.laws_kept(2.0, 2.0, [[0.2, 5.0]], note, kept, fewer, {"a"})
        self.assertAlmostEqual(now[1][0][0][1], now[1][0][-1][1])
        now = self.radii(*now)
        was = self.radii(found, core.run_laws(2.0, 2.0, [[0.2, 5.0]], found, {"a"}))
        self.same({0: was[0]}, now)

    def test_a_dialog_makes_it_a_new_set(self):
        # runs 0, 1, 2; the second edge is gone: the point of run 2 is on run 1 now, the one of run 1 goes
        found = core.runs([("a", "b", 10), ("c", "d", 10), ("e", "f", 10)])
        note = core.runs_note(found, 3)
        points = [[0.5, 2.0], [0.4, 3.0, 1], [0.6, 4.0, 2]]
        fewer = core.runs([("a", "b", 10), ("e", "f", 10)])
        self.assertEqual(core.points_anew(points, note, [0, 2], fewer), [[0, 0], [2, 1]])


class AsymmetricSideTests(unittest.TestCase):
    """Which face of each edge of an Asymmetric set gets Distance 1."""

    def test_round_a_triangle_top_all_on_the_top(self):
        edges = [("a", "b", ("top", "s1")), ("b", "c", ("s2", "top")), ("c", "a", ("top", "s3"))]
        self.assertEqual(core.d1_faces(edges, lambda i: edges[i][2][0]), ["top"] * 3)

    def test_or_all_on_the_sides(self):
        edges = [("a", "b", ("top", "s1")), ("b", "c", ("s2", "top")), ("c", "a", ("top", "s3"))]
        self.assertEqual(core.d1_faces(edges, lambda i: "s1"), ["s1", "s2", "s3"])

    def test_separate_edges_on_one_face(self):
        # the front and back top edges of a box: both on the top (the back edge's own
        # reference face is its side)
        edges = [("a", "b", ("top", "front")), ("c", "d", ("back", "top"))]
        self.assertEqual(core.d1_faces(edges, lambda i: edges[i][2][0]), ["top", "top"])
        # Distance 1 on the front: the back edge has Distance 2 on the top too
        self.assertEqual(
            core.d1_faces(edges, lambda i: "front" if i == 0 else "back"), ["front", "back"]
        )

    def test_a_set_without_its_first_edge_goes_on_as_it_was(self):
        edges = [
            ("a", "b", ("front", "top")),
            ("d", "c", ("back", "top")),
            ("c", "e", ("back", "left")),
        ]
        self.assertEqual(core.d1_faces(edges[1:], lambda i: edges[i + 1][2][0]), ["back", "back"])
        kept = core.d1_faces(edges[1:], lambda i: edges[i + 1][2][0], {0: "top"})
        self.assertEqual(kept, ["top", "left"])

    def test_nothing_shared(self):
        edges = [("a", "b", ("f1", "f2")), ("c", "d", ("f3", "f4"))]
        self.assertEqual(core.d1_faces(edges, lambda i: edges[i][2][1]), ["f2", "f4"])


class ConicTests(unittest.TestCase):
    """Asymmetric's cross-section (fillet_core.conic)."""

    def test_box_edge_is_a_quarter_ellipse(self):
        found = core.conic(math.pi / 2, 2.0, 4.0)
        self.assertEqual(found["p1"], (2.0, 0.0))
        self.assertAlmostEqual(found["p2"][0], 0.0)
        self.assertAlmostEqual(found["p2"][1], 4.0)
        self.assertAlmostEqual(found["area"], (1.0 - math.pi / 4.0) * 8.0)
        ellipse = core.conic_ellipse(math.pi / 2, 2.0, 4.0)
        self.assertAlmostEqual(ellipse["center"][0], 2.0)
        self.assertAlmostEqual(ellipse["center"][1], 4.0)
        self.assertAlmostEqual(ellipse["a"], 4.0)
        self.assertAlmostEqual(ellipse["b"], 2.0)
        # every point of the curve is on that ellipse, the middle too
        for t in (0.0, 0.2, 0.5, 0.9, 1.0):
            x, y = core.conic_point(found["p1"], found["p2"], found["weight"], t)
            self.assertAlmostEqual(((x - 2.0) / 2.0) ** 2 + ((y - 4.0) / 4.0) ** 2, 1.0)

    def test_equal_distances_are_the_round(self):
        for degrees in (40.0, 90.0, 135.0):
            gamma = math.radians(degrees)
            d = 3.0
            found = core.conic(gamma, d, d)
            fillet = core.section("fillet", gamma, d * math.tan(gamma / 2.0))
            for key in ("p1", "p2", "middle"):
                self.assertAlmostEqual(found[key][0], fillet[key][0])
                self.assertAlmostEqual(found[key][1], fillet[key][1])
            self.assertAlmostEqual(found["area"], fillet["area"])
            ellipse = core.conic_ellipse(gamma, d, d)
            self.assertAlmostEqual(ellipse["a"], ellipse["b"])

    def test_any_angle_tangent_on_the_ellipse(self):
        for degrees in (50.0, 70.0, 120.0):
            gamma = math.radians(degrees)
            found = core.conic(gamma, 2.0, 5.0)
            e = core.conic_ellipse(gamma, 2.0, 5.0)
            (cx, cy), (mx, my), a, b = e["center"], e["major"], e["a"], e["b"]

            def on(point):
                dx, dy = point[0] - cx, point[1] - cy
                u, v = dx * mx + dy * my, -dx * my + dy * mx
                return (u / a) ** 2 + (v / b) ** 2

            for t in (0.0, 0.3, 0.5, 0.8, 1.0):
                self.assertAlmostEqual(
                    on(core.conic_point(found["p1"], found["p2"], found["weight"], t)), 1.0
                )
            self.assertAlmostEqual(math.hypot(*found["p2"]), 5.0)
            # tangent to face 1 at p1: the curve leaves p1 toward the corner along face 1
            near = core.conic_point(found["p1"], found["p2"], found["weight"], 1e-6)
            self.assertLess(abs(near[1]) / abs(near[0] - found["p1"][0]), 1e-4)
            # the area by the shoelace formula of many points of the curve
            pts = [(0.0, 0.0)] + [
                core.conic_point(found["p1"], found["p2"], found["weight"], k / 2000.0)
                for k in range(2001)
            ]
            area = 0.5 * abs(
                sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
            )
            self.assertAlmostEqual(area, found["area"], places=5)

    def test_section_kind_conic(self):
        found = core.section("conic", math.pi / 2, 1.0, 2.0)
        self.assertAlmostEqual(found["area"], (1.0 - math.pi / 4.0) * 2.0)
        with self.assertRaises(core.SetError):
            core.conic(math.pi / 2, 0.0, 1.0)

    def test_asymmetric_settings(self):
        row = core.new_set("fillet")
        self.assertEqual((row["distance"], row["distance2"], row["flip"]), (1.0, 1.0, False))
        spec = core.default_spec("fillet")
        spec["sets"][0]["radius_type"] = "asymmetric"
        self.assertTrue(core.needs_step(spec))
        core.check_spec(spec)


if __name__ == "__main__":
    unittest.main()
