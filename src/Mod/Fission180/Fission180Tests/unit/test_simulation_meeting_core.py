# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_meeting_core: curved faces that slide along each other."""


import math
import unittest

from fission180 import simulation_io as sio
from fission180 import simulation_meeting_core as meeting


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
        self.assertIn("0.5 mm", text)  # (a fifth of the radius it has already)
        wrong, text, _stress = meeting.slid(dict(row, off=3e-4, edge=4.0), 2.5)
        self.assertTrue(wrong)
        self.assertIn("no result", text)
        self.assertIn("1 mm or less", text)
        self.assertFalse(meeting.slid(dict(row, type="separation", off=3e-4), 2.5)[0])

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


if __name__ == "__main__":
    unittest.main()
