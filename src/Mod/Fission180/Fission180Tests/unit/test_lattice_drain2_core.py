# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volumetric Lattice's Drain Holes: the walls and the skin beside them stay whole; two lattices, bodies with a hollow
(more of test_lattice_blend_drain_core.py, which says how it is measured)."""

import math
import unittest

import numpy as np

from fission180 import lattice_core as core
from fission180 import lattice_drain_core as draining
from Fission180Tests.unit import test_lattice_blend_drain_core as first
from Fission180Tests.unit.test_lattice_core import box, turned

BOX = first.BOX
hollow = first.hollow


class DrainWalls(first.Drained):
    def test_the_skin_beside_a_hole_stays(self):
        """A wide hole into a pipe at the side took the skin there with it: 0.22 mm of 1.5 were left. One wider than
        the pipes (3.5 mm) would take their walls: none is made, and that is told."""
        pattern = core.Pattern("2.5D X-Cell", (6.0,) * 3)
        _p, _f, facts = core.make(*box(*BOX), pattern, core.Even(0.3), 1.5, "Low", drain=draining.Drain(4.5))
        self.assertEqual((facts["holes"], facts["why"]), (0, {"narrow": facts["spaces"]}))
        p, _f, facts = core.make(*box(*BOX), pattern, core.Even(0.3), 1.5, "Low", drain=draining.Drain(3.0))
        self.assertGreater(facts["holes"], 5)
        x, y, z = p.T
        side = np.minimum.reduce([x, BOX[0] - x, y, BOX[1] - y])
        within = (side > 0.02) & (z > 0.02) & (z < BOX[2] - 0.02)  # (neither on the box's sides nor its ends)
        self.assertGreater(side[within].min(), 0.85 * 1.5)

    def beside(self, points, faces, holes):
        """(the thinnest wall to another empty space, the thinnest skin past the first space it comes to) beside
        the holes, from points all over the mesh as it was before them."""
        of, held = draining.shells(points, faces)
        out = core.samples(points, faces[(held > 0)[of]], 0.2)[0]
        some = np.flatnonzero((held < 0)[of])
        inner, on = core.samples(points, faces[some], 0.15)
        whose = of[some][on]
        walls, skins = [], []
        for hole in holes:
            z = (inner - hole.start) @ hole.way
            wide = np.linalg.norm(inner - hole.start - z[:, None] * hole.way, axis=1)
            first = np.where((wide < 0.4 * hole.radius) & (z > 0), z, np.inf).argmin()
            others = whose != whose[first]
            walls.append(np.hypot(np.maximum(wide - hole.radius, 0), np.maximum(z - hole.length, 0))[others].min())
            begin = z[first]
            z = (out - hole.start) @ hole.way
            wide = np.linalg.norm(out - hole.start - z[:, None] * hole.way, axis=1)
            skins.append(np.hypot(np.maximum(wide - hole.radius, 0),
                                  np.maximum(np.maximum(begin - z, z - hole.length), 0)).min())
        return min(walls), min(skins)

    def test_a_crowded_plate_keeps_its_walls(self):
        """Pipes side by side, the plate askew: 0.1 mm to the next pipe and 0.84 mm of skin were left (2026-12-23)."""
        points, faces = box(34.0, 28.0, 9.0)
        c, s = math.cos(math.radians(25.0)), math.sin(math.radians(25.0))
        points = points @ np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
        pattern = core.Pattern("2.5D X-Cell", (6.0,) * 3)
        p, f, facts = core.make(points, faces, pattern, core.Even(0.3), 1.2, "Low")
        drain = draining.Drain(2.0)
        drain.skin, drain.wall = 1.2, core.thick(pattern, core.Even(0.3), False, facts["step"])[0]
        drain.strict = True
        q, g, holes, found = draining.drained(p, f, drain, 6.0, facts["step"], 0.127)
        self.clean(q, g)
        self.assertGreater(len(holes), 0.6 * found["spaces"])
        self.assertEqual(found["left"], int((draining.shells(q, g)[1] < 0).sum()))
        self.assertEqual(found["thin"], 0)
        thinnest, skin = self.beside(p, f, holes)
        self.assertGreater(thinnest, 0.85 * drain.wall)
        self.assertGreater(skin, 0.85 * 1.2)

    def test_two_gyroids_are_drained_as_one_is(self):
        """Four empty spaces are not pipes side by side: a rule for pipes left three of them closed."""
        points, faces = box(20.0, 20.0, 20.0)
        two, both = np.concatenate([points, points + (30.0, 0, 0)]), np.concatenate([faces, faces + 8])
        self.drained(two, both, "Gyroid", draining.Drain(3.0), cell=7.0, spaces=4)
        _p, _f, facts = core.make(two, both, core.Pattern("Gyroid", (7.0,) * 3), core.Even(0.3), 1.2, "Medium",
                                  drain=draining.Drain(3.0))
        self.assertEqual((facts["holes"], facts["left"]), (4, 0))

    def test_up_is_told(self):
        """Holes from below, whichever way that is; the body turned as well."""
        points, faces = box(*BOX)
        _p, _f, facts = self.drained(points, faces, "Cross", draining.Drain(2.0, up=(0, 0, -1)))
        self.assertAlmostEqual(facts["holes_at"][0][2], 16.0, delta=0.3)
        _p, _f, facts = self.drained(turned(points, 5), faces, "Gyroid", draining.Drain(2.0))
        self.assertEqual((facts["holes"], facts["left"]), (2, 0))

    def test_the_hollow_of_a_body_with_a_blend(self):
        for blend in (0.0, 0.5):
            _p, _f, facts = self.drained(*hollow(), "Gyroid", draining.Drain(2.5), spaces=2, fill=core.fill_hollows,
                                         blend=blend)
            self.assertEqual((facts["holes"], facts["left"]), (2, 0))

    def test_two_bodies_and_an_open_face(self):
        points, faces = box(14, 14, 14)
        q, g = box(14, 14, 14, at=(17, 0, 0))
        both = np.concatenate([points, q]), np.concatenate([faces, g + 8])
        _p, _f, facts = self.drained(*both, "Gyroid", draining.Drain(2.0), spaces=4)
        self.assertEqual((facts["holes"], facts["left"]), (4, 0))
        skinned = np.ones(len(faces), dtype=bool)
        skinned[2:4] = False
        _p, _f, facts = self.drained(points, faces, "Gyroid", draining.Drain(2.0), spaces=0, skinned=skinned)
        self.assertEqual((facts["holes"], facts["left"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
