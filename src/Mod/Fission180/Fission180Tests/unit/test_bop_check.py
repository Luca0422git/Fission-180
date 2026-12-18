# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180/bop_check.py: OpenCASCADE's check of booleans runs for minutes on a modeled
thread with one face per flank (its self-intersection test on a face of many turns: the
Pizza Cutter's bracket hung, 2026-12-18), so such a shape gets the plain check. Stand-ins, no
FreeCAD."""

import unittest

from fission180 import bop_check


class Surface:
    def __init__(self, kind="BSplineSurface", u=1, v=11):
        self.__class__ = type(kind, (Surface,), {})
        self.UDegree, self.VDegree = u, v


class Face:
    def __init__(self, surface, turns):
        self.Surface = surface
        self.ParameterRange = (0.0, 1.0, 0.0, float(turns))


class Shape:
    def __init__(self, faces):
        self.Faces = faces
        self.asked = []

    def check(self, bop=False):
        self.asked.append(bop)


class BopCheck(unittest.TestCase):
    def test_a_one_face_thread_gets_the_plain_check(self):
        shape = Shape([Face(Surface("Plane"), 1), Face(Surface(), 12)])
        bop_check.bop_check(shape)
        self.assertEqual(shape.asked, [False])

    def test_other_shapes_get_the_check_of_booleans(self):
        for faces in (
            [Face(Surface("Plane"), 1)],
            [Face(Surface(), 1)],  # one turn: a thread with one face per turn
            [Face(Surface(u=3, v=3), 12)],  # another spline
        ):
            shape = Shape(faces)
            bop_check.bop_check(shape)
            self.assertEqual(shape.asked, [True])

    def test_a_shape_without_faces_is_checked(self):
        class Bare:
            asked = []

            def check(self, bop=False):
                self.asked.append(bop)

        bare = Bare()
        bop_check.bop_check(bare)
        self.assertEqual(bare.asked, [True])

    def test_what_the_check_finds_is_raised(self):
        class Dirty(Shape):
            def check(self, bop=False):
                raise ValueError("an edge does not lie on its face")

        with self.assertRaises(ValueError):
            bop_check.bop_check(Dirty([Face(Surface(), 12)]))


if __name__ == "__main__":
    unittest.main()
