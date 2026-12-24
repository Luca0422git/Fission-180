# SPDX-License-Identifier: LGPL-2.1-or-later
"""The round cutter's rule on a depth field (fission180/generative_mill.py), against plane geometry."""

import math
import pickle
import unittest

try:
    import numpy as np
    import scipy.ndimage  # noqa: F401
except ImportError:
    np = None

if np is not None:
    from fission180 import generative_mill, voxel_core
    from Fission180Tests.unit.test_generative_core import box

STEP, PAD = 0.5, 2


def grid(*size):
    return voxel_core.Grid((0, 0, 0), STEP, [int(round(s / STEP)) for s in size])


def middles(g):
    n = [c + 2 * PAD for c in g.shape]
    return np.meshgrid(*[(np.arange(c) - PAD + 0.5) * STEP for c in n], indexing="ij")


def plate(g, hole):
    """A plate that fills the grid's box, less `hole`(x, y, z) (a distance to its wall, positive in the hole, mm)."""
    x, y, z = middles(g)
    size = [c * STEP for c in g.shape]
    wall = np.min([x, size[0] - x, y, size[1] - y, z, size[2] - z], axis=0)
    return np.minimum(wall, -hole(x, y, z)) / STEP


def air(g, depth):
    """mm2 of air in the middle layer's inside."""
    layer = depth[PAD:-PAD, PAD:-PAD, depth.shape[2] // 2]
    return float(np.clip(0.5 - layer, 0, 1).sum() * STEP * STEP)


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class Cutter(unittest.TestCase):
    def square(self, x, y, _z):
        return 6.0 - np.maximum(np.abs(x - 15), np.abs(y - 15))  # 12 x 12

    def test_square_pocket_gets_round_corners(self):
        g = grid(30, 30, 8)
        rule = generative_mill.Rule(["+z", "-z"], 6.0)
        out = rule.apply(plate(g, self.square), g, PAD)
        self.assertAlmostEqual(air(g, out), 144 - (4 - math.pi) * 9, delta=1.0)

    def test_round_hole_as_wide_as_needed_stays(self):
        g = grid(30, 30, 8)
        rule = generative_mill.Rule(["+z"], 6.0)
        before = plate(g, lambda x, y, z: 5.0 - np.hypot(x - 15, y - 15))
        self.assertAlmostEqual(air(g, rule.apply(before, g, PAD)), math.pi * 25, delta=1.5)

    def test_a_slot_narrower_than_the_tool_is_filled(self):
        g = grid(30, 30, 8)
        slot = lambda x, y, z: np.minimum(2.0 - np.abs(x - 15), 10.0 - np.abs(y - 15))  # noqa: E731
        self.assertGreater(air(g, plate(g, slot)), 75)
        self.assertLess(air(g, generative_mill.Rule(["+z"], 6.0).apply(plate(g, slot), g, PAD)), 0.5)
        self.assertGreater(air(g, generative_mill.Rule(["+z"], 3.0).apply(plate(g, slot), g, PAD)), 70)

    def test_an_undercut_is_filled_where_no_way_reaches(self):
        g = grid(30, 30, 12)
        # (a slot across the plate, open at the sides, with 3 mm of material above and below)
        slot = lambda x, y, z: np.minimum(8.0 - np.abs(y - 15), 3.0 - np.abs(z - 6))  # noqa: E731
        one = plate(g, slot)
        self.assertLess(air(g, generative_mill.Rule(["+z", "-z"], 4.0).apply(one, g, PAD)), 0.5)
        self.assertGreater(air(g, generative_mill.Rule(["+z", "+x"], 4.0).apply(one, g, PAD)), 0.95 * air(g, one))

    def test_an_avoided_box_is_free_and_can_be_cut_round(self):
        g = grid(30, 30, 8)
        rule = generative_mill.Rule(["+z"], 6.0, avoid=[box(9, 9, -5, 21, 21, 15)])
        out = rule.apply(plate(g, self.square), g, PAD)
        side = 12 + 2 * generative_mill.ROUND * 3.0
        self.assertAlmostEqual(air(g, out), side**2 - (4 - math.pi) * 9, delta=2.0)
        x, y, z = middles(g)
        inside = (np.maximum(np.abs(x - 15), np.abs(y - 15)) < 5.6) & (np.abs(z - 4) < 3.9)
        self.assertLessEqual(out[inside].max(), 0.1)
        self.assertTrue(np.allclose(rule.apply(out, g, PAD), out, atol=0.35))  # (kept once, it stays)

    def test_avoided_and_narrower_than_the_tool(self):
        g = grid(30, 30, 8)
        rule = generative_mill.Rule(["+z"], 6.0, avoid=[box(14, 9, -5, 16, 21, 15)])
        out = rule.apply(plate(g, lambda x, y, z: np.minimum(1.0 - np.abs(x - 15), 6.0 - np.abs(y - 15))), g, PAD)
        self.assertGreater(air(g, out), 6 * 12)
        self.assertLess(air(g, out), 8.2 * 18.2)

    def test_kept_bodies_shade_but_are_not_changed(self):
        g = grid(30, 30, 8)
        x, y, z = middles(g)
        held = ((np.abs(x - 15) < 5) & (z > 5) & (z < 8)).astype(float)
        nothing = np.full(x.shape, -5.0)
        out = generative_mill.Rule(["+z"], 4.0).apply(nothing, g, PAD, held)
        self.assertGreater(out[(np.abs(x - 15) < 4) & (np.abs(y - 15) < 10) & (z < 4) & (z > 0)].min(), 0)
        self.assertLess(out[np.abs(x - 15) > 7].max(), 0)

    def test_no_skin_on_a_kept_body(self):
        g = grid(20, 12, 8)
        held = np.zeros([n + 2 * PAD for n in g.shape])
        held[PAD + 5 : PAD + 12, PAD + 2 : PAD + 10, PAD + 2 : PAD + 6] = 1.0
        held[PAD + 12, PAD + 2 : PAD + 10, PAD + 2 : PAD + 6] = 0.03  # (its face is a little inside this cube)
        depth = np.where(held > 0.5, 2.0, -0.3)
        depth[PAD : PAD + 5] = 1.5  # (what grew on its other side)
        for rule in (generative_mill.Rule([], 0.0), generative_mill.Rule(["+z", "-z"], 4.0)):
            out = rule.apply(depth, g, PAD, held)
            line = out[:, PAD + 6, PAD + 4]
            self.assertGreater(line[PAD + 11], 0)
            self.assertLess(line[PAD + 11] / (line[PAD + 11] - line[PAD + 12]), 0.3)  # (the surface runs inside the body)
            self.assertGreater(min(line[PAD : PAD + 11]), 0.05)  # (joined to what grew there)

    def test_the_corner_beside_a_kept_body_is_rounded(self):
        """A kept block and a plate that grew against it: the corner between them is rounded by about 2.5 cubes, on a collar of half a cube, and
        nothing else moves."""
        g = grid(20, 12, 16)
        shape = [n + 2 * PAD for n in g.shape]
        held = np.zeros(shape)
        held[: PAD + 8] = 1.0
        z = np.arange(shape[2]) + 0.5
        depth = np.broadcast_to(PAD + 6.0 - z, shape).copy()  # (up to z = 6)
        out = generative_mill.blended(depth, held)
        more = np.maximum(np.minimum(out, 0.5), -0.5) - np.maximum(np.minimum(depth, 0.5), -0.5)
        filled = more[PAD + 8 :, PAD + 6, :].sum()  # (cubes, for each layer)
        self.assertLess(filled, (1 - np.pi / 4) * 3.0**2 + 0.6 * (1.5 + 2.5 / 2) + 0.2)
        self.assertGreater(filled, (1 - np.pi / 4) * 2.2**2)
        self.assertEqual(float(abs(out - depth)[PAD + 12 :].max()), 0.0)
        self.assertLess(float(out[PAD + 8 :, :, PAD + 6 + 6 :].max()), -0.5)

    def test_no_groove_along_a_kept_bodys_edge(self):
        """A rib as wide as the kept body that ends a hair inside its edge: the surface goes on over the edge, and runs out flat on the
        body's own face (2026-12-24: 151 to 841 MPa in that groove, where the rib had 100)."""
        for short in (-0.3, 0.05, 0.2, 0.4):
            shape = [32, 24, 28]
            held = np.zeros(shape)
            held[:14, :, :12] = 1.0
            z = np.arange(shape[2]) + 0.5
            depth = np.broadcast_to(12.0 - short - z, shape).copy()
            depth[:9] = np.where(z < 12, depth[:9], -2.0)
            out = generative_mill.Rule([], 0.0).apply(depth, grid(20, 12, 16), PAD, held)
            ends = []
            for x in range(6, 20):
                line = out[x, 12]
                k = int(np.flatnonzero(line > 0).max())
                ends.append(k + 0.5 + line[k] / (line[k] - line[k + 1]))
            at = 14 - 6  # (the first cube outside)
            self.assertGreater(min(ends[at - 1 : at + 1]), 12.03, short)  # (over the edge, on both sides of it)
            self.assertLess(ends[0], 12.02, short)  # (farther along the face the body is as it was)
            if short > 0:
                self.assertLess(max(abs(np.diff(ends[: at + 2]))), 0.6, short)  # (nowhere steeper than 30 degrees)

    def test_no_undercut_along_the_seam(self):
        """The same corner, the kept block's face partway through a cube: what grew on it is nowhere narrower at the face than a
        cube outside, where the body's own (smoothed) field stepped back (2026-12-24: 0.78 found where 3.2 was estimated)."""
        for share in (0.3, 0.5, 0.8, 1.0):
            shape = [32, 24, 28]
            held = np.zeros(shape)
            held[:14] = 1.0
            held[14] = share
            z = np.arange(shape[2]) + 0.5
            depth = np.broadcast_to(12.0 - z, shape).copy()
            depth[:15] -= 0.8  # (inside the body the field is only smoothed cubes)
            out = generative_mill.Rule([], 0.0).apply(depth, grid(20, 12, 16), PAD, held)

            def ends(x):  # (where the surface is, along z)
                line = out[x, 12]
                k = int(np.flatnonzero(line > 0).max())
                return k + 0.5 + line[k] / (line[k] - line[k + 1])

            outside = 15 if share > 0.5 else 14
            self.assertGreater(ends(outside), 12.0 + 0.2, share)
            self.assertGreaterEqual(ends(outside - 1), ends(outside) - 1e-6, share)

    def test_a_cut_part_has_one_outline(self):
        g = grid(30, 30, 8)
        field = plate(g, self.square) + 0.3 * np.random.default_rng(1).normal(size=[c + 2 * PAD for c in g.shape])
        held = np.zeros(field.shape)
        held[:20, :20, : PAD + 6] = 1.0
        field[:20, :20, : PAD + 6] = -9.0  # (only guessed inside a kept body)
        out = pickle.loads(pickle.dumps(generative_mill.Outline("z"))).apply(field, g, PAD, held)
        self.assertEqual(out.shape, field.shape)
        self.assertEqual(float(np.ptp(out, axis=2).max()), 0.0)
        self.assertAlmostEqual(air(g, out), 144, delta=6)

    def test_a_cut_part_stays_clear_all_through(self):
        """An avoided body that takes only a part of the sheet's thickness."""
        g = grid(30, 30, 8)
        field = np.where(plate(g, lambda x, y, z: -9.0 + 0 * x) > 0, 2.0, -2.0)
        out = generative_mill.Outline("z", [box(10, 10, -1, 20, 20, 3)]).apply(field, g, PAD, np.zeros(field.shape))
        self.assertEqual(float(np.ptp(out, axis=2).max()), 0.0)
        self.assertGreater(air(g, out), 100)
        self.assertLess(air(g, out), 121)

    def test_depth_and_pickle(self):
        g = grid(30, 30, 12)
        rule = pickle.loads(pickle.dumps(generative_mill.Rule(["+z"], 6.0, 5.0)))
        out = rule.apply(plate(g, self.square), g, PAD)
        self.assertLess(out[PAD + 30, PAD + 30, -PAD - 3], 0)  # (1 mm below the top)
        self.assertGreater(out[PAD + 30, PAD + 30, PAD + 3], 0)


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class Line(unittest.TestCase):
    """A cut part's outline as arcs and straight pieces."""

    def flower(self, n=300):
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        far = 12 + 3 * np.cos(5 * a)
        return np.stack([far * np.cos(a), far * np.sin(a)], axis=1)

    def test_a_slice_of_a_closed_mesh_is_its_closed_lines(self):
        p = np.array([(x, y, z) for x in (0, 4) for y in (0, 3) for z in (0, 2)], float)
        t = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
        both = np.vstack([p, p + (10, 0, 0)])
        lines = generative_mill.sliced(both, np.vstack([t, t + 8]), 2, 0.7)
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertTrue(np.allclose(line[:, 2], 0.7))
            x, y = line[:, 0], line[:, 1]
            self.assertAlmostEqual(abs(0.5 * (x * np.roll(y, -1) - y * np.roll(x, -1)).sum()), 12.0)

    def test_arcs_stay_near_and_join_without_a_corner(self):
        ring = generative_mill.evenly(self.flower(), 0.5)
        for near in (0.05, 0.2):
            pieces = generative_mill.arcs(ring, near)
            self.assertLess(len(pieces), len(ring) / 2)
            self.assertLess(generative_mill._off(pieces, ring), near + 0.03)  # (0.03: what smoothing the line takes)
            for (a, middle, b), (c, other, d) in zip(pieces, pieces[1:] + pieces[:1]):
                self.assertTrue(np.allclose(b, c))
                self.assertGreater(float(self.end(a, middle, b) @ -self.end(d, other, c)), 0.99)

    @staticmethod
    def end(a, middle, b):
        """The way an arc goes at its end b."""
        if middle is None:
            return (b - a) / np.linalg.norm(b - a)
        chord, high = b - a, middle - 0.5 * (a + b)
        half = 2.0 * np.arctan2(2.0 * np.linalg.norm(high), np.linalg.norm(chord))
        out = chord / np.linalg.norm(chord) * np.cos(half) - high / np.linalg.norm(high) * np.sin(half)
        return out / np.linalg.norm(out)

    def test_a_crumb_is_no_line_and_a_nudge_is_local(self):
        self.assertEqual(generative_mill.arcs(generative_mill.evenly(0.05 * self.flower(), 0.5), 0.05), [])
        ring = generative_mill.evenly(self.flower(), 0.5)
        moved = np.linalg.norm(generative_mill.shifted(ring, ring[:1], 0.2, 2.0) - ring, axis=1)
        self.assertAlmostEqual(moved[0], 0.2)
        self.assertEqual(moved[len(ring) // 2], 0.0)


if __name__ == "__main__":
    unittest.main()
