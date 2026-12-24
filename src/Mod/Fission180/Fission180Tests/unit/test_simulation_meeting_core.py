# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_meeting_core: curved faces that slide along each other."""


import math
import types
import unittest

from fission180 import simulation_io as sio
from fission180 import simulation_meeting_core as meeting
from fission180 import simulation_nonlinear_core as nl


class Surfaces(unittest.TestCase):
    def _error(self, half, middle=True):
        """Of an element face with corners `half` radians to both sides on a cylinder of radius 5."""
        on = lambda angle, z: (5 * math.sin(angle), z, 5 * math.cos(angle))
        points = [on(-half, 0), on(half, 0), on(0, 2)]
        if middle:
            points += [on(0, 0), on(half / 2, 1), on(-half / 2, 1)]

        def nearest(p):
            r = math.hypot(p[0], p[2])
            return (p[0] * 5 / r, p[1], p[2] * 5 / r)

        return meeting.face_error(points, nearest)

    def test_how_far_an_element_is_off_a_round_face(self):
        off, longest = self._error(0.3)
        # (a parabola through three points of the circle: r (1 - cos a)^2 / 8 at most)
        self.assertAlmostEqual(5 * (1 - math.cos(0.3)) ** 2 / 8, off, delta=0.1 * off)
        self.assertAlmostEqual(10 * math.sin(0.3), longest)
        self.assertGreater(self._error(0.3, middle=False)[0], 100 * off)  # (straight edges)
        self.assertLess(self._error(0.15)[0], off / 15)

    def test_what_a_sliding_face_says(self):
        row = {"label": "A and B", "type": "sliding", "radius": 5.0, "off": 3e-5, "edge": 1.2}
        row["youngs"] = [2e5, 2e5]
        self.assertEqual((False, "", 0.0), meeting.slid(row, 0.4))  # (under 5 degrees)
        wrong, text, stress = meeting.slid(row, 2.5)
        self.assertFalse(wrong)
        self.assertAlmostEqual(10.2, stress)
        self.assertIn("up to about 10 MPa", text)
        self.assertIn("0.6 mm", text)  # (a fifth of the radius it has already)
        wrong, text, _stress = meeting.slid(dict(row, off=3e-4, edge=4.0), 2.5)
        self.assertTrue(wrong)
        self.assertIn("no result", text)
        self.assertIn("1 mm or less", text)
        self.assertFalse(meeting.slid(dict(row, type="separation", off=3e-4), 2.5)[0])

    def test_what_was_measured_at_other_sizes(self):
        # (steel shafts turned by 30 degrees: radius, off / edge, longest edge, MPa seen, refused, size named;
        # the edges at radius 5 are those at radius 1, five times)
        for radius, off, edge, seen, refused, size in (
            (1.0, 2.46e-5, 0.271, 5.34, False, "0.14 mm"),
            (5.0, 2.46e-5, 1.355, 7.97, False, "0.68 mm"),
            (25.0, 2.76e-5, 7.41, 9.55, False, "3.7 mm"),
            (25.0, 5.23e-5, 8.85, 37.8, True, "5 mm or less"),
            (5.0, 1.44e-4, 2.99, 75.0, True, "1 mm or less"),
        ):
            row = {"label": "", "type": "sliding", "radius": radius, "off": off, "edge": edge, "youngs": [2e5, 2e5]}
            wrong, text, stress = meeting.slid(row, 0.5 * radius)
            self.assertEqual(refused, wrong)
            self.assertIn(size, text)
            self.assertTrue(seen / 2 < stress < 2 * seen, (radius, stress, seen))

    def _at_a_hole(self, below):
        """An element at the edge of a hole in a cylinder: its middle node 6 lies on the cylinder, but aside."""

        def on(turn, z):
            return (5.0 * math.cos(turn), 5.0 * math.sin(turn), z)

        nodes = {1: on(0.0, 0.0), 2: on(0.25, 0.0), 3: on(0.1, 1.2), 8: below}
        nodes.update({4: on(0.125, 0.0), 5: on(0.175, 0.6), 6: on(0.02, 0.6)})
        for n, a in ((11, 1), (12, 2), (13, 3)):
            nodes[n] = tuple((p + q) / 2 for p, q in zip(nodes[a], below))
        # (corners 1 2 3 and the one below, then the middles of 1-2 2-3 3-1 1-4 2-4 3-4)
        mesh = types.SimpleNamespace(
            nodes=nodes, faces={7: (1, 2, 3, 4, 5, 6)}, volumes={1: (1, 3, 2, 8, 6, 5, 4, 11, 13, 12)}
        )
        face = {"centre": (0.0, 0.0, 3.0), "axis": (0.0, 0.0, 1.0), "radius": 5.0, "elements": [7, 99]}
        return mesh, face, lambda: meeting.worst(mesh, [mesh.faces[7]], lambda p: meeting.on_round(p, face))[0]

    def test_middle_nodes_that_follow_a_hole(self):
        mesh, face, off = self._at_a_hole((4.0, 0.5, 0.5))
        self.assertGreater(off(), 5 * meeting.COARSE)
        self.assertEqual((1, 0), meeting.fit(mesh, [face]))
        self.assertLess(off(), meeting.COARSE)
        self.assertAlmostEqual(0.05, math.atan2(mesh.nodes[6][1], mesh.nodes[6][0]), 4)
        self.assertAlmostEqual(5.0, math.hypot(*mesh.nodes[6][:2]))
        self.assertEqual((0, 0), meeting.fit(mesh, [face]))

    def test_a_middle_node_stays_where_its_element_would_turn_inside_out(self):
        mesh, face, off = self._at_a_hole((4.0, 0.5, 0.5))
        place, before, shapes = mesh.nodes[6], off(), iter(([-0.2], [0.5]))
        real, meeting._shapes = meeting._shapes, lambda _nodes, _volumes: next(shapes)
        try:
            self.assertEqual((0, 1), meeting.fit(mesh, [face]))
        finally:
            meeting._shapes = real
        self.assertEqual((place, before), (mesh.nodes[6], off()))

    def test_another_mesh_where_an_element_stays_straight(self):
        mesh, face, _off = self._at_a_hole((4.0, 0.5, 0.5))
        meeting.fit(mesh, [face])
        self.assertEqual(1.0, meeting.again(mesh, face))
        mesh.nodes[4] = tuple((p + q) / 2 for p, q in zip(mesh.nodes[1], mesh.nodes[2]))  # (a straight edge)
        self.assertEqual(meeting.OTHER, meeting.again(mesh, face))

    def test_how_much_smaller(self):
        self.assertEqual(1.0, meeting.smaller(None))
        self.assertEqual(1.0, meeting.smaller(0.8 * meeting.COARSE))
        self.assertAlmostEqual(0.85, meeting.smaller(1.14 * meeting.COARSE), 2)  # (a shaft of radius 1.5, 6 long)
        self.assertEqual(0.6, meeting.smaller(50 * meeting.COARSE))

    def test_how_long_it_takes(self):
        self.assertEqual("5 minutes", meeting.how_long(126))
        self.assertEqual("30 minutes", meeting.how_long(628))
        self.assertEqual("2 hours", meeting.how_long(1000))
        # (2 hours were told for it: it had come 45 % of the way after 2.3)
        self.assertEqual("6 hours", meeting.how_long(1475))
        # (no mesh is made again that would grow past all measure)
        self.assertEqual(1.0, meeting.smaller(50 * meeting.COARSE, 40000))

    def test_next_to_a_ball(self):
        ball = {"centre": (1.0, 0.0, 0.0), "axis": None, "radius": 2.0}
        self.assertEqual((1.0, 2.0, 0.0), meeting.on_round((1.0, 7.0, 0.0), ball))

    def test_two_materials(self):
        row = {"label": "", "type": "sliding", "radius": 5.0, "off": 2.46e-5, "edge": 1.2, "youngs": [2300.0, 2e5]}
        self.assertAlmostEqual(0.25, meeting.slid(row, 2.5)[2], 2)
        self.assertAlmostEqual(3.4, meeting.slid(dict(row, type="separation"), 2.5)[2], 1)
        self.assertAlmostEqual(0.1, meeting.softer([2e5, 2e5]))
        self.assertAlmostEqual(0.00115, meeting.softer([2300.0, 2e5]))

    def test_a_softer_contact_on_a_curved_face(self):
        contact = {"type": "sliding", "label": "", "a_faces": [(1, 1)], "b_faces": [(2, 1)], "pairs": []}
        contact.update(friction=0.0, share=0.1)
        lines, _nonlinear = sio.contact_cards([contact], 1.0e6, bends=True)
        self.assertIn("200000,1e+09,0.05", lines)


class TestInside(unittest.TestCase):
    def setUp(self):
        import numpy as np

        self.np = np
        # (a cube of side 2 at the origin: six tetrahedra round the diagonal, twelve triangles)
        c = np.array([[x, y, z] for x in (0, 2) for y in (0, 2) for z in (0, 2)], dtype=float)
        ways = ((4, 6), (6, 2), (2, 3), (3, 1), (1, 5), (5, 4))
        self.corners = np.array([[c[0], c[a], c[b], c[7]] for a, b in ways])
        self.skin = np.array([[c[0], c[a], c[b]] for a, b in ways] + [[c[7], c[a], c[b]] for a, b in ways])

    def deep(self, *points):
        return meeting.deepest(self.np.array(points, dtype=float), self.corners, self.skin)[0]

    def test_how_deep_a_point_lies_in_a_body(self):
        self.assertAlmostEqual(self.deep((0.3, 0.9, 1.1)), 0.3)
        self.assertAlmostEqual(self.deep((1.2, 0.7, 1.75), (3, 1, 1)), 0.25)
        self.assertAlmostEqual(self.deep((0.1, 0.9, 1.1), (0.9, 1.0, 1.05)), 0.9)

    def test_the_share_goes_by_the_face_next_to_it(self):
        deep, share = meeting.deepest(self.np.array([[0.3, 0.9, 1.1]]), self.corners, self.skin)
        self.assertAlmostEqual(share, 0.3 / 8**0.5)

    def test_what_is_outside_or_only_touches(self):
        self.assertEqual(self.deep((3, 1, 1), (-0.1, 1, 1)), 0.0)
        self.assertLess(self.deep((2.0, 0.9, 1.1)), 1e-9)


class TestStrays(unittest.TestCase):
    """A force that jumps and comes back. The numbers are the solver's."""

    def _found(self, rows):
        return [(t, label) for t, label, _s in meeting.strays([(t, {"Push": (f, 0, 0)}) for t, f in rows])]

    def test_a_wrong_moment_of_a_hook_is_named(self):
        """The first try of a hook with an undercut of 0.6 mm: 0.042 N is right at 1.3 mm. Its largest force: 0.45."""
        along = [0, 0, 0.0065, 0.1172, 0.049, 0.1154, 0.1549, 0.2038, 0.2435, 0.2908, 0.3361, 0.2618, 0.2054]
        across = [0, 0, 0.0061, 0.0444, 0.0698, 0.1067, 0.1428, 0.1809, 0.2192, 0.2596, 0.3009, 0.3265, 0.3406]
        rows = [(1.0 + 0.1 * k, {"Push": (x, y, 0)}) for k, (x, y) in enumerate(zip(along, across))]
        found = meeting.strays(rows)
        self.assertEqual([(round(t, 6), label) for t, label, _share in found], [(1.3, "Push")])
        self.assertAlmostEqual(found[0][2], 0.151, delta=0.005)

    def test_a_dent_while_the_force_climbs(self):
        """The same hook with finer elements on its nose, on the way out: 0.156 N at 4.8 mm, 0.244 is right."""
        along = [0, 0.0821, 0.1643, 0.1561, 0.3229, 0.3882, 0.4032, 0.3089, 0.234, 0.1713, 0.1187, 0.1133]
        across = [0, 0.0449, 0.0936, 0.1491, 0.1846, 0.2285, 0.2753, 0.3226, 0.3527, 0.3718, 0.3787, 0.3791]
        found = meeting.strays([(k, {"Push": (x, y, 0)}) for k, (x, y) in enumerate(zip(along, across))])
        self.assertEqual([(t, label) for t, label, _share in found], [(3, "Push")])

    def test_a_force_that_begins_and_one_that_ends(self):
        self.assertEqual(self._found([(0, 0), (1, 0), (2, 16.4), (3, 12.7), (4, 40), (5, 70)]), [])
        self.assertEqual(self._found([(0, 70), (1, 40), (2, 12.7), (3, 13), (4, 0), (5, 0)]), [])

    def test_the_ring_with_a_whole_element_in_one_increment(self):
        rows = [(0, 0), (3, 21.9), (6, 33.0), (9, 67.2), (12, 55.2), (15, 64.8), (18, 71.3), (20, 74.0)]
        self.assertEqual(self._found(rows), [(9, "Push")])

    def test_a_peak_that_is_climbed_to_and_a_jump_that_stays_are_none(self):
        """The same hook, right: over the crest, down, and the friction that turns round."""
        rows = [(1.6, 0.1569), (1.7, 0.2007), (1.8, 0.2459), (1.9, 0.291), (2.0, 0.333), (2.1, 0.2616)]
        rows += [(2.2, 0.2132), (2.3, 0.1285), (2.4, 0.1226), (2.5, 0.1235), (2.6, -0.12), (2.7, -0.121)]
        self.assertEqual(self._found(rows), [])

    def test_nothing_that_pushes(self):
        self.assertEqual(self._found([(0, 0), (1, 0), (2, 0)]), [])
        self.assertEqual(meeting.strays([]), [])


class TestMissed(unittest.TestCase):
    """Parts that were to meet and did not: said first, and never "Nothing yields" in blue."""

    def done(self, missed, **more):
        rows = [{"seconds": 0.0, "displacement": 0.0, "von_mises": 0.0, "plastic": 0.0, "safety": None}]
        rows.append({"seconds": 1e-3, "displacement": 4.4, "von_mises": 1e-6, "plastic": 0.0, "safety": 15.0})
        return dict({"moments": rows, "end": 1e-3, "reached": 1e-3, "can_yield": True, "missed": missed}, **more)

    def test_which_parts_never_met(self):
        two, pair = ["Part", "Floor"], [("Part", "Floor", "separation")]
        self.assertEqual({"why": "never", "bodies": [["Part"], ["Floor"]]}, meeting.missed(two, pair, []))
        self.assertIsNone(meeting.missed(two, pair, [("Part", "Floor")]))
        self.assertIsNone(meeting.missed(["Part"], [], []))
        self.assertIsNone(meeting.missed(two, [("Part", "Floor", "bonded")], []))
        self.assertEqual("off", meeting.missed(two, [("Part", "Floor", "no_contact")], [])["why"])
        self.assertEqual("rigid", meeting.missed(two, pair, [], {"Part", "Floor"})["why"])

    def test_two_halves_that_rest_on_each_other_and_never_land(self):
        names = ["Lid", "Box", "Floor"]
        pairs = [("Lid", "Box", "separation"), ("Lid", "Floor", "separation"), ("Box", "Floor", "separation")]
        found = meeting.missed(names, pairs, [("Lid", "Box")])
        self.assertEqual({"why": "apart", "bodies": [["Lid", "Box"], ["Floor"]]}, found)
        self.assertIn("Lid, Box and Floor never touched", meeting.missed_sentence(found, True))
        # (what the person told not to touch is no miss)
        pairs = [("Lid", "Box", "separation"), ("Lid", "Floor", "no_contact"), ("Box", "Floor", "no_contact")]
        self.assertIsNone(meeting.missed(names, pairs, [("Lid", "Box")]))

    def test_it_is_said_first_and_not_in_blue(self):
        for why in ("never", "apart", "off", "rigid", "alone"):
            done = self.done({"why": why, "bodies": [["Part"], ["Floor"]]})
            for kind in ("event", "quasi_static"):
                state, few = nl.short(kind, done)
                self.assertEqual("meets", state)
                self.assertNotIn("yield", few)
                self.assertIn("Part and Floor", nl.sentences(kind, done)[0])
                self.assertNotIn("Nothing yields", " ".join(nl.sentences(kind, done)))
        self.assertIn("Nothing was hit", nl.sentences("event", self.done({"why": "never", "bodies": [["A"], ["B"]]}))[0])
        self.assertEqual(("above", "Nothing yields"), nl.short("event", self.done(None)))

    def test_a_solve_the_person_stopped_says_both(self):
        done = self.done({"why": "never", "bodies": [["A"], ["B"]]}, reached=5e-4, stopped=True)
        said = nl.sentences("quasi_static", done)
        self.assertIn("You stopped the solve", said[0])
        self.assertIn("Nothing touched", said[1])

    def test_a_solve_that_stopped_says_both(self):
        done = self.done({"why": "never", "bodies": [["A"], ["B"]]}, reached=5e-4)
        self.assertEqual("below", nl.short("event", done)[0])
        self.assertIn("Nothing was hit", nl.sentences("event", done)[1])
        self.assertIn("Drop Test with no floor chosen", " ".join(nl.sentences("event", done)))
        self.assertNotIn("Drop Test", " ".join(nl.sentences("event", dict(done, reached=done["end"]))))



class TestWay(unittest.TestCase):
    """When a part comes to the others, worked out before the solve."""

    BOX, FLOOR = (0, 0, 500, 20, 20, 520), (-40, -40, -10, 60, 60, 0)

    def time(self, speed, pull, longest=10.0, floor=FLOOR):
        gap = lambda way: meeting.boxes_apart(self.BOX, floor, way)  # noqa: E731
        return meeting.meeting_time(gap, speed, pull, longest, 0.01)

    def test_a_fall(self):
        self.assertAlmostEqual((2 * 500 / 9806.65) ** 0.5, self.time((0, 0, 0), (0, 0, -9806.65)), 4)
        self.assertAlmostEqual(0.1, self.time((0, 0, -5000), (0, 0, 0)), 4)

    def test_thrown_up_it_comes_back(self):
        v, g = 4000.0, 9806.65
        self.assertAlmostEqual((v + (v * v + 2 * g * 500) ** 0.5) / g, self.time((0, 0, v), (0, 0, -g)), 3)

    def test_what_never_comes(self):
        self.assertIsNone(self.time((0, 0, 4000), (0, 0, 0)))
        self.assertIsNone(self.time((0, 0, 0), (0, 0, 0)))
        self.assertIsNone(self.time((0, 0, 0), (0, 0, -9806.65), floor=(200, 0, -10, 300, 100, 0)))
        self.assertIsNone(self.time((0, 0, -5000), (0, 0, 0), longest=0.05))

    def test_what_cannot_be_told(self):
        self.assertIs(False, meeting.meeting_time(lambda way: None, (1, 0, 0), (0, 0, 0), 1.0, 0.01))
        self.assertIs(False, meeting.meeting_time(lambda way: 0.02, (1e3, 0, 0), (0, 0, 0), 10.0, 0.01))


if __name__ == "__main__":
    unittest.main()
