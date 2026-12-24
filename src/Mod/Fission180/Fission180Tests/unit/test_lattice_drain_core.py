# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volumetric Lattice's Drain Holes: every empty space gets one, round and as wide as asked (more of
test_lattice_blend_drain_core.py, which says how it is measured)."""

import math
import unittest

import numpy as np

from fission180 import lattice_core as core
from fission180 import lattice_drain_core as draining
from Fission180Tests.unit import test_lattice_blend_drain_core as first
from Fission180Tests.unit.test_lattice_core import ball, box

BOX = first.BOX


class Drain(first.Drained):
    def test_every_cell_shape_gets_its_holes(self):
        """A gyroid and its kin have two empty spaces, struts one; each gets a hole and none stays closed."""
        for shape in core.SHAPES:
            if shape == "2.5D X-Cell":
                continue
            many = 2 if core.is_walls(shape) else 1
            for points, faces in (box(*BOX), ball(11.0, 14)):
                _p, _f, facts = self.drained(points, faces, shape, draining.Drain(2.5), spaces=many)
                self.assertEqual((facts["holes"], facts["left"], facts["why"]), (many, 0, {}), shape)

    def test_standing_walls_have_many_spaces(self):
        """The 2.5D X-Cell's are pipes along z: each has a hole from below, but the slim ones at the skin."""
        _p, _f, facts = self.drained(*box(*BOX), "2.5D X-Cell", draining.Drain(2.5))
        self.assertGreater(facts["spaces"], 20)
        self.assertLessEqual(facts["holes"] + facts["left"], facts["spaces"])  # (one hole may open two)
        self.assertEqual(facts["why"], {"narrow": facts["left"]})
        self.assertLess(facts["left"], 0.4 * facts["spaces"])

    def test_a_hole_that_cannot_be_cut_is_left_out(self):
        """One hole that came out unclean made the whole lattice fail."""
        points, faces = box(*BOX)
        pattern = core.Pattern("Gyroid", (6.0,) * 3)
        real, bad = draining._bored, []

        def bored(kept, faces_, holes, *more):
            bad.append(holes[0]) if not bad else None
            if bad[0] in holes:
                raise draining.Unclean(range(len(holes)))
            return real(kept, faces_, holes, *more)

        draining._bored = bored
        try:
            q, g, facts = core.make(points, faces, pattern, core.Even(0.3), 1.2, "Low", drain=draining.Drain(2.0))
        finally:
            draining._bored = real
        self.clean(q, g)
        self.assertEqual(facts["left"], int((draining.shells(q, g)[1] < 0).sum()))
        self.assertGreaterEqual(facts["holes"], 1)
        self.assertEqual(sum(facts["why"].values()), facts["left"])

    def test_the_holes_are_round_and_as_wide_as_asked(self):
        p, f, facts = self.drained(*box(*BOX), "Gyroid", draining.Drain(3.0))
        # the bottom face: what is left of it
        t = p[f][(p[f][:, :, 2] < 1e-6).all(axis=1)]
        area = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum()
        self.assertAlmostEqual(BOX[0] * BOX[1] - area, 2 * math.pi * 1.5**2, delta=0.01)
        self.assertGreater(facts["bored"], 2 * math.pi * 1.5**2 * 1.2)
        self.assertLess(facts["bored"], 2 * math.pi * 1.5**2 * 3.0)

    def test_in_the_picked_faces_near_a_point(self):
        points, faces = box(*BOX)
        near = (24.0, 6.0, 11.0)
        _p, _f, facts = self.drained(points, faces, "Schwarz D", draining.Drain(2.0, (points, faces[6:8]), near))
        self.assertEqual((facts["holes"], facts["left"]), (2, 0))
        for at in facts["holes_at"]:
            self.assertAlmostEqual(at[0], 24.0, delta=1e-6)
            self.assertLess(math.dist(at, near), 6.0)

    def test_why_not(self):
        points, faces = box(*BOX)
        _p, _f, facts = self.drained(points, faces, "Gyroid", draining.Drain(30.0))
        self.assertEqual((facts["holes"], facts["left"], facts["why"]), (0, 2, {"narrow": 2}))
        for wrong in (0.0, -1.0, float("nan")):
            with self.assertRaisesRegex(core.LatticeError, "diameter"):
                draining.Drain(wrong)

    def test_the_quick_look_shows_where(self):
        p, f, facts = core.make(*box(*BOX), core.Pattern("Gyroid", (6.0,) * 3), core.Even(0.3), 1.2, "Draft",
                                look=True, drain=draining.Drain(2.5))
        self.assertEqual((facts["holes"], facts["left"]), (2, 0))
        self.assertLess(p[:, 2].min(), 0.0)  # (the tubes stand out of the body)


if __name__ == "__main__":
    unittest.main()
