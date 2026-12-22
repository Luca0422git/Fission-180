# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_pick: what is under the mouse, in a box, and picks out of picks. Runs without FreeCAD."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_pick as fp  # noqa: E402


def picture(cage, hidden=()):
    """The cage itself drawn (Display Mode Box)."""
    tris, source = [], []
    for number, face in enumerate(cage.faces):
        for i in range(1, len(face) - 1):
            tris.append((face[0], face[i], face[i + 1]))
            source.append(number)
    edges = list(cage.edges())
    return fp.Picture(cage.points, tris, source, range(len(cage.points)), edges,
                      [list(e) for e in edges], hidden, cage)  # fmt: skip


# straight down Z on a window 200 x 200 that shows 20 mm: 10 pixels a millimetre, (0, 0) at (100, 100);
# a place higher up is nearer (depth -z / 100)
DOWN = fp.Camera([[0.1, 0, 0, 0], [0, 0.1, 0, 0], [0, 0, -0.01, 0], [0, 0, 0, 1]], 200, 200)


class Rows(unittest.TestCase):
    def setUp(self):
        self.cage = fc.box(10, 10, 10)  # (2 x 2 x 2 faces)

    def face(self, *place):
        mid = [self.cage.points[list(f)].mean(0) for f in self.cage.faces]
        return int(np.argmin(np.linalg.norm(np.array(mid) - np.array(place), axis=1)))

    def test_a_row_goes_round_the_box(self):
        row = fp.face_row(self.cage, self.face(-2.5, 2.5, 5), self.face(2.5, 2.5, 5))
        self.assertEqual(len(row), 8)
        self.assertTrue(all(self.cage.points[list(self.cage.faces[n])].mean(0)[1] == 2.5 for n in row))

    def test_faces_apart_are_no_row(self):
        one = self.face(-2.5, 2.5, 5)
        self.assertEqual(fp.face_row(self.cage, one, self.face(2.5, -2.5, 5)), [])
        self.assertEqual(fp.face_row(self.cage, one, one), [])

    def test_an_open_sheet_ends_at_its_rim(self):
        lid = [f for f in self.cage.faces if (self.cage.points[list(f)][:, 2] == 5).all()]
        self.cage = fc.Cage(self.cage.points, lid)
        self.assertEqual(len(fp.face_row(self.cage, self.face(-2.5, 2.5, 5), self.face(2.5, 2.5, 5))), 2)

    def test_loop_grow_takes_one_more_at_each_end(self):
        start = fp.loop(self.cage, next(e for e in self.cage.edges()
                                        if all(self.cage.points[p][0] == 0 for p in e)))  # fmt: skip
        self.assertEqual(len(start), 8)
        self.assertEqual(set(fp.loop_grow(self.cage, start[3])), set(start[2:5]))


class Under(unittest.TestCase):
    def setUp(self):
        self.cage = fc.box(10, 10, 10)
        self.pic = picture(self.cage)

    def point(self, *place):
        return int(np.argmin(np.linalg.norm(self.cage.points - np.array(place), axis=1)))

    def test_point_edge_face_and_nothing(self):
        middle, side = self.point(0, 0, 5), self.point(5, 0, 5)
        self.assertEqual(fp.at(self.pic, DOWN, (103, 98)), ("points", middle))
        self.assertEqual(fp.at(self.pic, DOWN, (125, 104)), ("edges", fc.edge(middle, side)))
        kind, face = fp.at(self.pic, DOWN, (125, 125))
        self.assertEqual(kind, "faces")
        np.testing.assert_allclose(self.cage.points[list(self.cage.faces[face])].mean(0), (2.5, 2.5, 5))
        self.assertIsNone(fp.at(self.pic, DOWN, (190, 190)))
        # asked for faces only: the face, though a point is as near
        self.assertEqual(fp.at(self.pic, DOWN, (103, 98), ("faces",))[0], "faces")

    def test_what_is_behind_waits_for_through(self):
        # the point in the middle of the box's floor, from a cage whose lid has no point there
        cage = fc.box(10, 10, 10, (1, 1, 1))
        cage = fc.Cage(np.r_[cage.points, [[0, 0, -4], [1, 0, -4], [0, 1, -4]]],
                       cage.faces + [(8, 9, 10)])  # fmt: skip
        pic = picture(cage)
        self.assertEqual(fp.at(pic, DOWN, (100, 100), ("points",)), None)
        self.assertEqual(fp.at(pic, DOWN, (100, 100), ("points",), through=True), ("points", 8))

    def test_hidden_faces_are_not_there(self):
        self.assertIsNone(fp.at(picture(self.cage, range(24)), DOWN, (125, 125)))

    def test_box(self):
        # round the quarter x > 0, y > 0 seen from above, a little larger
        around = [(95, 95), (155, 95), (155, 155), (95, 155)]
        seen = fp.inside(self.pic, DOWN, around)
        self.assertEqual((len(seen["points"]), len(seen["edges"]), len(seen["faces"])), (4, 4, 1))
        crossing = fp.inside(self.pic, DOWN, around, crossing=True, kinds=("faces",))
        self.assertEqual(len(crossing["faces"]), 4)
        through = fp.inside(self.pic, DOWN, around, through=True)
        # the column: 4 points x 3 heights less the box's middle; 4 upright faces and lid and floor
        self.assertEqual((len(through["points"]), len(through["faces"])), (11, 6))
        small = fp.inside(self.pic, DOWN, [(120, 120), (124, 120), (124, 124), (120, 124)], True)
        self.assertEqual((small["points"], small["edges"], len(small["faces"])), ([], [], 1))


class Spread(unittest.TestCase):
    def test_loop_and_ring_of_a_box(self):
        cage = fc.box(12, 12, 12, (4, 4, 4))
        at = {tuple(p): i for i, p in enumerate(cage.points.round(6).tolist())}
        e = fc.edge(at[(0, 0, 6)], at[(3, 0, 6)])
        self.assertEqual(len(fp.loop(cage, e)), 16)  # right round the box
        self.assertEqual({round(cage.points[p][1], 6) for x in fp.loop(cage, e) for p in x}, {0.0})
        self.assertEqual(len(fp.ring(cage, e)), 16)  # and across it, the other way round
        self.assertEqual(fp.loop(cage, (0, 999)), [])

    def test_a_loop_ends_at_a_star_point(self):
        cage = fc.box(12, 12, 12, (2, 2, 2))
        at = {tuple(p): i for i, p in enumerate(cage.points.round(6).tolist())}
        e = fc.edge(at[(6, 6, 0)], at[(6, 6, 6)])  # an upright edge: between two corners
        self.assertEqual(len(fp.loop(cage, e)), 2)

    def test_the_rim_of_a_sheet_and_a_row(self):
        cage = fc.sheet(30, 20, (3, 2))
        self.assertEqual(len(fp.loop(cage, (0, 1))), 10)  # the whole rim
        self.assertEqual(fp.loop(cage, (1, 5)), [(1, 5), (5, 9)])
        self.assertEqual(sorted(fp.ring(cage, (1, 5))), [(0, 4), (1, 5), (2, 6), (3, 7)])

    def test_grow_shrink_invert_next(self):
        cage = fc.sheet(50, 50, (5, 5))
        more = fp.grow(cage, {"faces": [12]})
        self.assertEqual(more["faces"], [6, 7, 8, 11, 12, 13, 16, 17, 18])
        self.assertEqual(fp.shrink(cage, more)["faces"], [12])
        self.assertEqual(len(fp.invert(cage, more, fp.KINDS)["faces"]), 16)
        self.assertEqual(len(fp.invert(cage, {}, ("points",), range(20))["points"]), 12)
        point = fp.grow(cage, {"points": [14]})["points"]
        self.assertEqual((point, fp.shrink(cage, {"points": point})["points"]), ([8, 13, 14, 15, 20], [14]))
        moved = fp.after(cage, {"faces": [12]})["faces"]
        self.assertEqual((moved, fp.after(cage, {"faces": moved}, True)["faces"]), ([17], [12]))
        self.assertEqual(fp.points_of(cage, {"faces": [0], "points": [30]}), [0, 1, 6, 7, 30])


if __name__ == "__main__":
    unittest.main()
