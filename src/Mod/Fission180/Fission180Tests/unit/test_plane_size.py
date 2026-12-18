# SPDX-License-Identifier: LGPL-2.1-or-later
"""A construction plane made on a face is drawn about the size of that face
(fission180/plane_size.py: the square round the face's outline, in the plane's own frame).
Plain Python: plane_size imports FreeCAD only inside its functions."""

import unittest

from fission180 import plane_size as ps


class Square(unittest.TestCase):
    def test_round_a_face_with_a_margin(self):
        # a 20 x 20 face from (60, 50): a tenth of its side round it
        box = ps.rect([(60, 50), (80, 50), (80, 70), (60, 70)])
        self.assertEqual(box, (58.0, 82.0, 48.0, 72.0))

    def test_not_round_the_plane_origin(self):
        # FreeCAD's square takes in the plane's origin (0, 0); this one does not
        box = ps.rect([(100, 100), (110, 104)])
        self.assertGreater(box[0], 90.0)
        self.assertGreater(box[2], 90.0)

    def test_margin_of_the_larger_side_and_at_least_a_millimetre(self):
        self.assertEqual(ps.rect([(0, 0), (100, 4)]), (-10.0, 110.0, -10.0, 14.0))
        self.assertEqual(ps.rect([(0, 0), (4, 2)]), (-1.0, 5.0, -1.0, 3.0))

    def test_a_point_or_a_line_still_gets_a_square_to_click(self):
        x0, x1, y0, y1 = ps.rect([(5, 5)])
        self.assertGreaterEqual(x1 - x0, ps.MIN_SIDE)
        self.assertGreaterEqual(y1 - y0, ps.MIN_SIDE)
        self.assertAlmostEqual((x0 + x1) / 2, 5.0)
        x0, x1, y0, y1 = ps.rect([(0, 3), (10, 3)], min_margin=0.0, margin=0.0)
        self.assertAlmostEqual(y1 - y0, ps.MIN_SIDE)
        self.assertAlmostEqual(x1 - x0, 10.0)

    def test_nothing(self):
        self.assertIsNone(ps.rect([]))
        self.assertIsNone(ps.square([]))

    def test_picks_lying_on_the_plane_give_their_square(self):
        # a face seen square onto the plane: as rect()
        face = [(60, 50, 0), (80, 50, 0), (80, 70, 0), (60, 70, 0)]
        self.assertEqual(ps.square(face), ps.rect(face))
        # an offset plane: the face 5 below it, the same
        below = [(x, y, -5.0) for x, y, _z in face]
        self.assertEqual(ps.square(below), ps.rect(face))

    def test_a_path_crossing_the_plane_gives_a_square_half_its_length(self):
        # Plane Along Path at x = 10 of a 40 mm line: the line seen end-on is a dot at
        # (y -20, z 0) of the plane; drawn 2 mm wide it could not be clicked (CI 2026-12-18)
        path = [(-20.0, 0.0, z) for z in (-10.0, 0.0, 30.0)]
        x0, x1, y0, y1 = ps.square(path)
        self.assertAlmostEqual(x1 - x0, 20.0)
        self.assertAlmostEqual(y1 - y0, 20.0)
        self.assertAlmostEqual((x0 + x1) / 2, -20.0)
        self.assertAlmostEqual((y0 + y1) / 2, 0.0)

    def test_corners_in_freecads_order(self):
        # ViewProviderDatumPlane: (+,+), (-,+), (-,-), (+,-)
        self.assertEqual(
            ps.corners((1.0, 2.0, 3.0, 4.0)),
            [(2.0, 4.0, 0.0), (1.0, 4.0, 0.0), (1.0, 3.0, 0.0), (2.0, 3.0, 0.0)],
        )


if __name__ == "__main__":
    unittest.main()
