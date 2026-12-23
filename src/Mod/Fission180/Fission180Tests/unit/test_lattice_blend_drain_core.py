# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volumetric Lattice's Blend Distance and Drain Holes in numbers (fission180/lattice_blend_core.py and
lattice_drain_core.py).

Known from elsewhere: a corner rounded by a ball of radius r is r from the ball's middle everywhere; what a corner
between a round strut and a flat skin holds (Pappus); which empty spaces are closed is asked of headless/flood.py,
which floods the finished mesh and knows no lattice; "nothing crossing" is said by headless/crossings.py."""

import math
import unittest

import numpy as np

from fission180 import lattice_core as core
from fission180 import lattice_drain_core as draining
from Fission180Tests.headless.crossings import crossing
from Fission180Tests.headless.flood import closed_spaces
from Fission180Tests.unit import test_lattice_core
from Fission180Tests.unit.test_lattice_core import ball, box, is_closed, turned, volume

BOX = (24.0, 20.0, 16.0)


def hollow(size=BOX, wall=2.0):
    p, f = box(*size)
    q, g = box(*(s - 2 * wall for s in size), at=(wall,) * 3)
    return np.concatenate([p, q]), np.concatenate([f, g[:, ::-1] + len(p)])


class Lattices(unittest.TestCase):
    def clean(self, p, f, name=""):
        self.assertTrue(is_closed(f), "%s: open" % name)
        kept = p.astype(np.float32).astype(float)
        self.assertEqual(len(crossing(kept, f)), 0, "%s: triangles cross" % name)
        return kept

    def shut(self, p, f, cell, blend=0.0, pitch=0.1):
        """How many empty spaces are closed (a pocket of less than a fiftieth of a cell, with a blend a tenth,
        does not count)."""
        return len([v for v in closed_spaces(p, f, pitch) if v > (0.1 if blend else 0.02) * cell**3])


class Blend(Lattices):
    def test_the_corner_is_as_round_as_asked(self):
        """Struts of radius 1, 8 mm apart, that end square on a skin: every point of the mesh in their corners."""
        for r in (0.6, 1.0, 1.4):
            p, f, facts = core.make(*box(18, 18, 18), core.Pattern("Cross", (8.0,) * 3, (1.0,) * 3), core.Even(2.0),
                                    1.0, "Medium", thickness=True, blend=r)
            self.clean(p, f, "blend %g" % r)
            out = np.hypot(*((p[:, :2] - 1.0) % 8.0 - 4.0).T)
            up = p[:, 2] - 1.0
            corner = (up > 1e-4) & (up < r) & (out < 1 + r)
            far = np.hypot(out[corner] - 1 - r, up[corner] - r)
            self.assertGreater(corner.sum(), 60)
            self.assertLess(abs(far - r).max(), 0.055, "blend %g: %.3f to %.3f" % (r, far.min(), far.max()))
            self.assertEqual(facts["part"], 1.0)  # (a thickness that is typed stays)

    def test_the_solidity_stays_as_asked(self):
        points, faces = box(*BOX)
        room = 21.0 * 17.0 * 13.0
        for shape in core.SHAPES:
            pattern = core.Pattern(shape, (6.0,) * 3)
            p, f, facts = core.make(points, faces, pattern, core.Even(0.3), 1.5, "Low", blend=0.7)
            self.clean(p, f, shape)
            share = 1.0 - (np.prod(BOX) - volume(p, f)) / room
            self.assertAlmostEqual(share, 0.3, delta=0.006, msg=shape)
            self.assertLess(facts["part"], 1.0, shape)
            thick = core.thick(pattern, core.Even(0.3), False, facts["step"], facts["part"])[0]
            self.assertLess(thick, core.thick(pattern, core.Even(0.3), False, facts["step"])[0], shape)

    def test_in_the_hollow_of_a_body_and_with_an_open_face(self):
        pattern = core.Pattern("Gyroid", (6.0,) * 3)
        points, faces = hollow()
        p, f, facts = core.fill_hollows(points, faces, pattern, core.Even(0.3), "Low", blend=0.6)
        self.clean(p, f, "hollow")
        room = 20.0 * 16 * 12
        self.assertAlmostEqual(1.0 - (np.prod(BOX) - volume(p, f)) / room, 0.3, delta=0.006)
        points, faces = box(*BOX)
        skinned = np.ones(len(faces), dtype=bool)
        skinned[2:4] = False  # (the top)
        p, f, facts = core.make(points, faces, pattern, core.Even(0.3), 1.5, "Low", skinned=skinned, blend=0.6)
        self.clean(p, f, "open")
        room = 21.0 * 17 * 14.5
        self.assertAlmostEqual(1.0 - (np.prod(BOX) - volume(p, f)) / room, 0.3, delta=0.008)

    def test_no_pockets_are_cut_off_in_the_corners(self):
        """Rounding closes narrow ways into the corners of the skin: what is behind them is filled, not left."""
        for shape in ("Gyroid", "Schwarz D"):
            for size in (BOX, (30.0, 24.0, 18.0)):
                p, f, facts = core.make(*box(*size), core.Pattern(shape, (6.0,) * 3), core.Even(0.3), 1.0, "Low",
                                        blend=0.8)
                self.assertEqual(facts["spaces"], 2, shape)
                self.assertEqual(self.shut(p, f, 6.0, 0.8), 2, shape)

    def test_the_skin_of_a_plate_with_a_hole(self):
        """Long thin triangles: a tenth to a fifth of the skin was left there, with a blend and drain holes too
        (2026-12-23). How thick it is, by the formulas of the plate's planes and its cylinder."""
        a, b, c, r = 90.0, 70.0, 12.0, 12.0
        points, faces = test_lattice_core.Skin.plate(None, a, b, c, r)
        p, f, facts = core.make(points, faces, core.Pattern("Gyroid", (10.0,) * 3), core.Even(0.3), 1.2, "Low",
                                blend=1.0, drain=draining.Drain(3.0))
        self.assertEqual((facts["spaces"], facts["holes"], facts["left"]), (2, 2, 0))
        x, y, z = p.T
        deep = np.minimum.reduce([x, a - x, y, b - y, z, c - z, np.hypot(x - a / 2, y - b / 2) - r])
        aside = np.minimum.reduce([np.hypot(x - q[0], y - q[1]) for q in facts["holes_at"]])
        self.assertGreater(deep[(deep > 0.02) & (aside > 1.8)].min(), 0.85 * 1.2)

    def test_none_is_the_mesh_there_was(self):
        points, faces = box(*BOX)
        pattern = core.Pattern("Gyroid", (6.0,) * 3)
        a = core.make(points, faces, pattern, core.Even(0.3), 1.5, "Low")
        b = core.make(points, faces, pattern, core.Even(0.3), 1.5, "Low", blend=0.0)
        self.assertTrue(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]))
        # and without a skin there is nothing to run into
        a = core.make(points, faces, pattern, core.Even(0.3), 0.0, "Low")
        b = core.make(points, faces, pattern, core.Even(0.3), 0.0, "Low", blend=1.0)
        self.assertTrue(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]))

    def test_in_words(self):
        points, faces = box(*BOX)
        pattern = core.Pattern("Gyroid", (6.0,) * 3)
        for blend, words in ((-1.0, "Blend Distance"), (3.0, "Blend Distance smaller")):
            with self.assertRaisesRegex(core.LatticeError, words):
                core.make(points, faces, pattern, core.Even(0.15), 1.5, "Low", blend=blend)


class Drain(Lattices):
    def drained(self, points, faces, shape, drain, cell=6.0, spaces=None, fill=core.make, **more):
        """Made with and without the holes; which spaces are shut before and after, by flooding."""
        pattern = core.Pattern(shape, (cell,) * 3)
        extra = (1.2,) if fill is core.make else ()
        p, f, facts = fill(points, faces, pattern, core.Even(0.3), *extra, "Low", **more)
        blend = more.get("blend", 0.0)
        self.assertEqual(self.shut(p, f, cell, blend), facts["spaces"], shape)
        self.assertEqual(facts["left"], facts["spaces"])
        if spaces is not None:
            self.assertEqual(facts["spaces"], spaces, shape)
        q, g, facts = fill(points, faces, pattern, core.Even(0.3), *extra, "Low", drain=drain, **more)
        kept = self.clean(q, g, shape)
        self.assertEqual(self.shut(kept, g, cell, blend), facts["left"], shape)
        self.assertAlmostEqual(volume(p, f) - volume(q, g), facts["bored"], delta=0.01)
        return q, g, facts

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
