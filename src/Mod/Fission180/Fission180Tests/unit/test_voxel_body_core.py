# SPDX-License-Identifier: LGPL-2.1-or-later
"""From cubes back to a smooth body (fission180/voxel_body_core.py); no FreeCAD, but SciPy: where the plain python3 has
none, headless/voxel_body_check.py runs these in FreeCAD's own (case "unit"). What is right comes from formulas: the
volume of a ball, a ring and a slanted bar, and how far the surface is from them. "No crossing triangles" is said by
crossings.py, which knows nothing of how the mesh was made."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    import numpy as np
    from scipy import ndimage

    from fission180 import mesh_boolean_core, voxelize_core
    from fission180 import voxel_body_core as vb
    from fission180.voxel_core import Grid, Stopped, VoxelError
    from Fission180Tests.headless.crossings import crossing
    from Fission180Tests.unit.test_voxelize_core import ball, both, box, tube, volume
except ImportError:  # pragma: no cover
    np = None


def rod(q, a, b, r):
    """How far outside a round rod from a to b the points q are."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    t = np.clip((q - a) @ (b - a) / ((b - a) @ (b - a)), 0.0, 1.0)
    return np.linalg.norm(q - a - t[..., None] * (b - a), axis=-1) - r


def bracket(h=2.0, soft=0.0):
    """An L-shaped bracket with two bolt holes in its back and one in its foot, and a density of rods between them:
    (grid, density, (points, triangles), [the holes' faces], known cubes)."""
    p, f = mesh_boolean_core.boolean(*box((0, 0, 0), (80, 40, 80)), *box((14, -1, 14), (81, 41, 81)), "Cut")
    for y in (10, 30):
        c, g = tube(4, 20, n=48)
        p, f = mesh_boolean_core.boolean(p, f, np.column_stack([c[:, 2] - 3, c[:, 0] + y, c[:, 1] + 62]), g, "Cut")
    c, g = tube(6, 20, n=48)
    p, f = mesh_boolean_core.boolean(p, f, c + np.array([60, 20, -3]), g, "Cut")
    m = p[f]
    holes = [(p, f[(np.hypot(m[:, :, 1] - y, m[:, :, 2] - 62) < 4.01).all(axis=1) & (np.ptp(m[:, :, 0], axis=1) > 1)])
             for y in (10, 30)]
    holes.append((p, f[(np.hypot(m[:, :, 0] - 60, m[:, :, 1] - 20) < 6.01).all(axis=1) & (np.ptp(m[:, :, 2], axis=1) > 1)]))
    grid, filled = voxelize_core.voxelize(p, f, h)
    known, q = filled >= 0.5, grid.centers()
    rods = [((7, 10, 62), (7, 8, 7), 5), ((7, 30, 62), (7, 32, 7), 5), ((7, 8, 7), (60, 14, 7), 5),
            ((7, 32, 7), (60, 26, 7), 5), ((7, 10, 40), (30, 14, 7), 4), ((7, 30, 40), (30, 26, 7), 4),
            ((7, 10, 62), (7, 30, 62), 5), ((7, 10, 30), (7, 30, 45), 3.5)]
    d = np.min([rod(q, *r) for r in rods], axis=0)
    for y in (10, 30):
        d = np.minimum(d, np.hypot(q[..., 1] - y, q[..., 2] - 62) - 8)
    d = np.minimum(d, np.hypot(q[..., 0] - 60, q[..., 1] - 20) - 11)
    density = np.clip(0.5 - d / (soft * h), 0, 1) if soft else (d < 0).astype(float)
    return grid, np.where(known, density, 0.0), (p, f), holes, known


@unittest.skipIf(np is None, "needs numpy and scipy")
class Body(unittest.TestCase):
    def made(self, far, size, h=1.0, volume=None, soft=0.0, **more):
        """The body of "inside where far(q) < 0" in a box, checked for what every body must be."""
        inside = box((0, 0, 0), size)
        grid = Grid((0, 0, 0), h, [round(s / h) for s in size])
        d = far(grid.centers())
        density = np.clip(0.5 - d / (soft * h), 0.0, 1.0) if soft else (d < 0).astype(float)
        p, t, facts = vb.body(grid, density, inside, volume=volume, **more)
        self.sound(p, t, facts, inside)
        on_box = ((p < 1e-6) | (p > np.array(size) - 1e-6)).any(axis=1)
        return p, t, facts, far(p[~on_box])

    def sound(self, p, t, facts, inside, pieces=1):
        self.assertTrue(facts["watertight"] and mesh_boolean_core.is_closed(t))
        self.assertEqual(facts["pieces"], pieces)
        self.assertEqual(crossing(p, t), [])
        self.assertAlmostEqual(volume(p, t) / facts["volume"], 1.0, places=9)
        self.assertAlmostEqual(facts["volume"] / facts["asked"], 1.0, delta=0.01)
        lo, hi = inside[0].min(axis=0), inside[0].max(axis=0)
        self.assertTrue((p >= lo - 1e-3).all() and (p <= hi + 1e-3).all())
        out = vb.printable(p, t)
        self.assertEqual([w for w in out["problems"] if "pieces" not in w], [])

    def test_no_stairs_on_a_slanted_bar(self):
        way = np.array([-1.0 / 12, 0, 1]) / math.hypot(1, 1.0 / 12)  # one cube up every twelve
        far = lambda q: np.abs((q - np.array([40, 0, 10])) @ way) - 3.2  # noqa: E731
        p, t, facts, off = self.made(far, (80, 12, 20))
        # (steps: 0.29 of a cube off on average, and half a cube at the most. By area: there are more corners where the
        # surface bends)
        q = p[t]
        middle, area = q.mean(axis=1), np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1)
        free = ((middle > 1e-6) & (middle < np.array([80, 12, 20]) - 1e-6)).all(axis=1)
        self.assertLess(math.sqrt((area * far(middle) ** 2)[free].sum() / area[free].sum()), 0.12)
        self.assertLess(np.abs(off).max(), 0.35)
        self.assertAlmostEqual(facts["thinnest"], 6.4, delta=0.7)

    def test_ball_and_ring(self):
        want = 4.0 / 3.0 * math.pi * 1000
        p, t, facts, off = self.made(lambda q: np.linalg.norm(q - 15.3, axis=-1) - 10, (30, 30, 30), volume=want)
        self.assertAlmostEqual(facts["volume"] / want, 1.0, delta=0.01)
        self.assertLess(np.abs(off).max(), 0.2)

        def ring(q):
            c = q - np.array([20.2, 20.1, 8.3])
            return np.hypot(np.hypot(c[..., 0], c[..., 1]) - 13, c[..., 2]) - 4

        for soft in (0.0, 1.5):
            p, t, facts, off = self.made(ring, (40, 40, 16), volume=2 * math.pi**2 * 13 * 16, soft=soft)
            self.assertLess(np.abs(off).max(), 0.4)
            self.assertEqual(len(np.unique(t)) - len(t) // 2, 0)  # (Euler: one hole through it)
            self.assertAlmostEqual(facts["thinnest"], 8.0, delta=0.8)

    def test_thin_rods_stay(self):
        ends = [((3, 10, 3), (37, 10, 30)), ((3, 10, 30), (37, 10, 3)), ((3, 10, 3), (3, 10, 30)), ((37, 10, 3), (37, 10, 30))]
        for r in (1.1, 0.9):
            p, t, facts, off = self.made(lambda q: np.min([rod(q, a, b, r) for a, b in ends], axis=0), (40, 20, 34))
            # (four rods, a cross between two posts: two openings on each side of the crossing, joined up)
            self.assertEqual(len(np.unique(t)) - len(t) // 2, 2 - 2 * 2)
            self.assertGreater(facts["thinnest"], 0.8)

    def test_a_bracket_with_bolt_holes(self):
        for soft in (0.0, 1.0):
            grid, density, inside, holes, known = bracket(soft=soft)
            p, t, facts = vb.body(grid, density, inside, holes, known=known)
            self.sound(p, t, facts, inside)
            self.assertLess(facts["keep_deviation"], 0.02)
            self.assertGreater(facts["thinnest"], 3.0)
            # the bolt holes, measured on the mesh: every corner of them lies on the circle
            q = p[(np.hypot(p[:, 0] - 60, p[:, 1] - 20) < 6.5) & (p[:, 2] < 14.1)]
            self.assertGreater(len(q), 40)
            self.assertLess(np.abs(np.hypot(q[:, 0] - 60, q[:, 1] - 20) - 6.0).max(), 0.02)
            # sharp edges of the original: the corner lines of the holes are there, on the plane
            self.assertTrue((np.abs(p[:, 2] - 14.0) < 1e-6).sum() > 40)

    def test_the_volume_asked_for(self):
        grid, density, inside, holes, known = bracket()
        for part in (0.9, 1.15):
            asked = part * float(density.sum()) * grid.cell_volume
            p, t, facts = vb.body(grid, density, inside, holes, known=known, volume=asked)
            self.sound(p, t, facts, inside)
            self.assertAlmostEqual(facts["volume"] / asked, 1.0, delta=0.01)

    def test_a_volume_to_keep(self):
        """A bush (a ring with its hole) in a plate, joined by one arm: all of the bush, exactly."""
        plate = box((0, 0, 0), (60, 30, 10))
        c, g = tube(8, 10, n=64, holes=5)
        bush = c + np.array([45, 15, 0]), g
        hole, hg = tube(5, 12, n=64)
        inside = mesh_boolean_core.boolean(*plate, hole + np.array([45, 15, -1]), hg, "Cut")
        grid, filled = voxelize_core.voxelize(*inside, 1.0)
        density = ((rod(grid.centers(), (0, 15, 5), (45, 15, 5), 3.4) < 0) & (filled >= 0.5)).astype(float)
        p, t, facts = vb.body(grid, density, inside, [bush])
        self.sound(p, t, facts, inside)
        r = np.hypot(p[:, 0] - 45, p[:, 1] - 15)
        self.assertGreaterEqual(r.min(), 5.0 * math.cos(math.pi / 64) - 0.002)
        # (on the far side of the bush nothing sticks out of it)
        self.assertLess(r[p[:, 0] > 46].max(), 8.02)
        self.assertGreater(facts["volume"], volume(*bush) + 0.8 * math.pi * 3.4**2 * 37)

    def test_crumbs_bubbles_and_two_bodies(self):
        size, grid = (40, 20, 20), Grid((0, 0, 0), 1.0, (40, 20, 20))
        q = grid.centers()
        density = (np.linalg.norm(q - np.array([10, 10, 10]), axis=-1) < 7).astype(float)
        density[30:32, 5:7, 5:7] = 1.0  # a crumb
        density[10, 10, 10] = 0.0  # a bubble
        p, t, facts = vb.body(grid, density, box((0, 0, 0), size), volume=4.0 / 3.0 * math.pi * 343)
        self.sound(p, t, facts, box((0, 0, 0), size))
        self.assertEqual(facts["hollows"], 0)
        self.assertGreater(facts["dropped"], 4.0)
        # two bodies, each with a face to keep: both stay, and it says so
        inside = both(box((0, 0, 0), (12, 20, 20)), box((20, 0, 0), (40, 20, 20)))
        full = voxelize_core.fill(grid, *inside)
        ends = [(inside[0], inside[1][:2]), (inside[0], inside[1][14:16])]
        p, t, facts = vb.body(grid, full, inside, ends)
        self.sound(p, t, facts, inside, pieces=2)
        self.assertTrue(facts["notes"])
        self.assertAlmostEqual(facts["volume"], 12 * 400 + 20 * 400, delta=5)

    def test_a_rule_holds_in_the_final_surface(self):
        class Below:  # (nothing above 6.5 of 12: as if a cutter had passed there)
            def apply(self, depth, grid, pad, held):
                self.seen = depth.shape, held.shape, pad
                z = np.arange(depth.shape[2]) + 0.5 - pad
                return np.minimum(depth, 6.5 - z)

        inside, grid, rule = box((0, 0, 0), (24, 12, 12)), Grid((0, 0, 0), 1.0, (24, 12, 12)), Below()
        p, t, facts = vb.body(grid, np.ones(grid.shape), inside, volume=24 * 12 * 6.5, rule=rule)
        self.assertEqual(rule.seen[0], rule.seen[1])
        self.assertAlmostEqual(p[:, 2].max(), 6.5, delta=0.05)
        self.assertAlmostEqual(facts["volume"] / (24 * 12 * 6.5), 1.0, delta=0.01)

    def test_no_side_passes_just_beside_an_edge(self):
        round_ = np.array([(8.0 * i / 6 + 2.0, k) for i in range(16) for k in range(24)])
        turn = (round_[:, 1] + 0.5 * (np.arange(16).repeat(24) % 2)) * math.pi / 12
        p = np.column_stack([round_[:, 0], 6 + 5.5 * np.cos(turn), 6 + 5.5 * np.sin(turn)])
        t = []
        for i in range(15):
            for k in range(24):
                u, v, w, x = (i * 24 + k, i * 24 + (k + 1) % 24, i * 24 + 24 + k, i * 24 + 24 + (k + 1) % 24)
                t += [(u, v, w), (v, x, w)] if i % 2 == 0 else [(u, v, x), (u, x, w)]
        p = np.vstack([p, (2, 6, 6), (22, 6, 6)])
        t += [(384, (k + 1) % 24, k) for k in range(24)] + [(385, 360 + k, 360 + (k + 1) % 24) for k in range(24)]
        t = np.array(t)
        self.assertGreater(vb._volume(p, t), 0)
        sides = np.unique(np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1), axis=0)
        # six blocks, each with an edge that goes through the surface 0.02 beside the middle of a side
        tri, normal = [], vb.normals(p, t)
        for u, v in sides[[100, 250, 400, 550, 700, 850]]:
            along, out = (p[v] - p[u]) / np.linalg.norm(p[v] - p[u]), normal[u] + normal[v]
            out /= np.linalg.norm(out)
            off = np.cross(along, out)
            q, f = box((0, 0, -0.5), (1, 1, 0.5))
            frame = np.array([(off + along) / 2**0.5, (off - along) / 2**0.5, out])
            tri.append(((p[u] + p[v]) / 2 + 0.02 * off + np.asarray(q, dtype=float) @ frame)[np.asarray(f)])
        tri = np.vstack(tri)
        a, b = vb._edges_of(tri)
        self.assertGreaterEqual((vb._beside(p, sides, a, b, 0.05)[3] < 0.05).sum(), 6)
        out = vb.clear_of_edges(p, t, tri, 0.08)
        self.assertLessEqual((vb._beside(out, sides, a, b, 0.05)[3] < 0.05).sum(), 0)
        self.assertFalse(vb.crosses(out, t))
        self.assertLess(np.linalg.norm(out - p, axis=1).max(), 0.5)

    def test_thicker_with_its_opening(self):
        """More material than the density has (a search for a stronger part): it grows where there is room and the opening stays,
        until there is no other place; then it may close, and that is said. (Round 3 of Generative Design, 2026-12-24: a
        body refused, others up to 18 % too light.)"""
        size, grid = (28, 20, 8), Grid((0, 0, 0), 1.0, (28, 20, 8))
        density = np.zeros(grid.shape)
        density[4:24] = 1.0
        density[11:17, 5:15] = 0.0
        for asked, closed in ((3400, 0), (4300, 0), (4476, None)):
            p, t, facts = vb.body(grid, density, box((0, 0, 0), size), volume=asked)
            self.sound(p, t, facts, box((0, 0, 0), size))
            if closed is None:
                self.assertEqual(any("grew shut" in note for note in facts["notes"]), facts["closed"] > 0)
            else:
                self.assertEqual(facts["closed"], closed)
                self.assertEqual(len(np.unique(t)) - len(t) // 2, 0)  # (Euler: one hole through it)

    def test_no_rib_is_lost(self):
        """A bar with diagonal ribs two cubes wide between two chords (Shape Optimization, cut through, 2026-12-24: the ribs
        ended in a gap before the chords), and that a rib that would go missing is seen and brought back."""
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "ribs_body.npz")
        with np.load(path) as data:
            density, known, grid = data["density"] / 1000.0, data["known"], None
            grid = Grid(data["origin"], float(data["step"]), density.shape)
        inside, old = box((0, 0, 0), (100, 20, 40)), (vb._thickness, vb._lost, vb.SLIM)
        wide = lambda field: np.maximum(ndimage.maximum_filter(field, 5, mode="nearest"), 0.05)  # noqa: E731
        for way in (old, (wide, lambda first, out: 0.0 * out, 1.0)):  # (the second is what lost them)
            vb._thickness, vb._lost, vb.SLIM = way
            try:
                p, t, facts = vb.body(grid, density, inside, known=known)
            finally:
                vb._thickness, vb._lost, vb.SLIM = old
            self.assertEqual(facts["mended"] > 0, way is not old)
            self.assertEqual(facts["dropped"], 0)
            self.assertGreater(facts["thinnest"], 0.5 * grid.step)  # (its end plate is one cube: half of it may go)
            self.assertAlmostEqual(facts["volume"] / facts["asked"], 1.0, delta=0.01)
            own = voxelize_core.fill(grid, p, t) >= 0.5
            self.assertEqual(vb._euler(own[:, 4:5, :]), vb._euler(density[:, 4:5, :] >= 0.5))

    def test_a_narrow_gap_stays_a_gap(self):
        """A slit two cubes wide, and more volume asked for than the density has: the walls do not close on one another."""
        inside, grid = box((0, 0, 0), (24, 16, 12)), Grid((0, 0, 0), 1.0, (24, 16, 12))
        x, y, z = np.meshgrid(*[np.arange(n) + 0.5 for n in grid.shape], indexing="ij")
        density = ((np.abs(x - 12) > 1) | (z > 8)) & (np.abs(y - 8) < 5)
        p, t, facts = vb.body(grid, density.astype(float), inside, volume=density.sum() * 1.06)
        self.assertAlmostEqual(facts["volume"], density.sum() * 1.06, delta=0.01 * density.sum())
        walls = p[(np.abs(p[:, 0] - 12) < 2) & (np.abs(p[:, 1] - 8) < 3) & (p[:, 2] < 6)]
        self.assertGreater(len(walls), 10)
        self.assertGreater(np.abs(walls[:, 0] - 12).min(), 0.3)

    def test_a_big_hollow_stays_and_is_told(self):
        grid = Grid((0, 0, 0), 1.0, (20, 20, 20))
        density = (np.linalg.norm(grid.centers() - 10, axis=-1) > 6).astype(float)
        inside = box((0, 0, 0), (20, 20, 20))
        p, t, facts = vb.body(grid, density, inside)
        self.sound(p, t, facts, inside)
        self.assertEqual(facts["hollows"], 1)
        self.assertAlmostEqual(facts["volume"], 8000 - 4.0 / 3.0 * math.pi * 216, delta=80)

    def test_all_of_the_body(self):
        p, f = tube(10, 8, holes=4)
        grid, filled = voxelize_core.voxelize(p, f, 0.9)
        q, t, facts = vb.body(grid, (filled >= 0.5).astype(float), (p, f), volume=volume(p, f))
        self.assertAlmostEqual(volume(q, t) / volume(p, f), 1.0, delta=0.002)

    def test_what_cannot_be(self):
        grid, inside = Grid((0, 0, 0), 1.0, (10, 10, 10)), box((0, 0, 0), (10, 10, 10))
        full = np.ones(grid.shape)
        for call in (
            lambda: vb.body(grid, 0 * full, inside), lambda: vb.body(grid, full[:5], inside),
            lambda: vb.body(grid, full, (inside[0], inside[1][:-1])), lambda: vb.body(grid, full, inside, volume=5000.0),
        ):
            with self.assertRaises(VoxelError):
                call()
        with self.assertRaises(Stopped):
            vb.body(grid, full, inside, progress=lambda part, words: part < 0.2)


@unittest.skipIf(np is None, "needs numpy and scipy")
class LastResort(unittest.TestCase):
    """What voxel_solid tries before it refuses a body whose facets go through one another."""

    def work(self, density, size):
        grid = Grid((0, 0, 0), 1.0, size)
        return vb.Work(grid, density, box((0, 0, 0), size), [], vb.SMOOTH, None, None, None)

    def test_finer_cubes_keep_to_what_is_round_them(self):
        rough = np.random.default_rng(4).normal(size=(4, 3, 5)).astype(np.float32)
        low, high = vb._between(rough)
        self.assertEqual(low.shape, (7, 5, 9))
        self.assertTrue((low[::2, ::2, ::2] == rough).all() and (high[::2, ::2, ::2] == rough).all())
        self.assertEqual(low[1, 2, 4], min(rough[0, 1, 2], rough[1, 1, 2]))
        self.assertEqual(high[3, 1, 5], rough[1:3, 0:2, 2:4].max())

    def test_no_holes_from_a_jump(self):
        # a slanted rib two cubes thick, a little deep, and at once 1.7 outside beside it: the smooth curve through that swings
        rng = np.random.default_rng(2)
        field = np.full([n + 2 * vb.PAD for n in (20, 12, 12)], -1.7)
        for x in range(4, 24):
            y = 8 + (x - 4) // 4
            field[x, y : y + 2, 4:16] = rng.uniform(0.03, 0.25, (2, 12))
        self.assertEqual(2 * vb._euler(field > 0), 2)
        work = self.work(np.ones((20, 12, 12)), (20, 12, 12))
        rough, calm = work.surface(field.copy()), work.calmer().surface(field.copy())
        euler = [len(np.unique(t)) - len(t) // 2 for _p, t in (rough, calm)]
        self.assertEqual(euler[0], -2)  # (two holes nobody asked for)
        self.assertEqual(euler[1], 2)

    def test_a_slit_is_rounded_off_and_nothing_else(self):
        density = np.zeros((24, 12, 10))
        density[2:22, 2:10, 2:8] = 1.0
        work = self.work(density, (24, 12, 10))
        _p, _t, facts = work.run(None)
        soft = work.eased([[5.0, 6.0, 5.0]])
        self.assertIsNone(work.soft)
        self.assertEqual(soft.soft.max(), 1.0)
        x = np.argwhere(soft.soft > 0) - vb.PAD + 0.5
        self.assertLess(np.linalg.norm(x - [5.0, 6.0, 5.0], axis=1).max(), vb.EASED)
        _p, _t, again = soft.run(None)
        self.assertAlmostEqual(again["volume"] / facts["volume"], 1.0, delta=0.02)
        self.assertFalse(work.grew and not soft.grew)

    def test_where_it_crosses(self):
        p, t = box((0, 0, 0), (4, 4, 4))
        q, u = box((3, 1, 1), (4, 2, 2))
        both, tris = np.vstack([p, q]), np.vstack([t, np.asarray(u) + len(p)])
        self.assertEqual(len(vb.crossings(p, t)), 0)
        found = vb.crossings(both, tris)
        self.assertGreater(len(found), 0)
        self.assertTrue(vb.crosses(both, tris))


@unittest.skipIf(np is None, "needs numpy and scipy")
class Fillets(unittest.TestCase):
    """Inside corners of the free surface, filled up to a ball."""

    def bent(self, volumes=(), hole=False):
        """An L of two plates 4 cubes thick with a sharp inside corner, all of it well inside its original: (Work, field)."""
        size = (24, 20, 20)
        work = vb.Work(
            Grid((0, 0, 0), 1.0, size), np.ones(size), box((0, 0, 0), size), list(volumes), vb.SMOOTH, None, None, None)
        at = np.stack(np.meshgrid(*[np.arange(n + 2 * vb.PAD) - vb.PAD + 0.5 for n in size], indexing="ij"), axis=-1)
        flat, up = (np.minimum(at - lo, np.array(hi) - at).min(axis=-1) for lo, hi in (((2, 2, 2), (22, 18, 6)), ((2, 2, 2), (6, 18, 18))))
        field = np.maximum(flat, up)
        if hole:  # (through the flat plate, 1.8 cubes wide, right beside the corner)
            field = np.minimum(field, np.hypot(at[..., 0] - 7.5, at[..., 1] - 10.0) - 0.9)
        return work, np.clip(field, -3.0, 3.0)

    def test_the_corner_is_filled_and_nothing_is_cut(self):
        work, field = self.bent()
        out = [vb._signed(np.array([[6 + a, 10.0, 6 + a] for a in (0.1, 0.4, 0.8)]), *work.surface(field.copy(), r)) for r in (0.0, 1.5)]
        self.assertLess(out[0][1], 0.0)  # (0.57 cubes out of the corner: empty before)
        self.assertGreater(out[1][1], 0.0)
        self.assertLess(out[1][2], 0.0)  # (and no more than the ball leaves)
        plain, filled = (vb._volume(*work.surface(field.copy(), r)) for r in (0.0, 1.5))
        self.assertGreater(filled, plain)
        self.assertLess(filled, 1.01 * plain)
        fine = np.pad(field, 1, mode="edge").astype(np.float32)
        self.assertTrue((work._fillets(fine, 1, 1.5) >= fine).all())

    def test_a_narrow_opening_stays_open(self):
        work, field = self.bent(hole=True)
        for radius in (0.0, 1.0, 2.0):
            p, t = work.surface(field.copy(), radius)
            self.assertEqual(len(np.unique(t)) - len(t) // 2, 0, radius)  # (one hole through it)

    def test_against_a_volume_to_keep(self):
        # a block that stands on the flat plate, 4 cubes from the other one
        block = box((12, 6, 5), (16, 14, 14))
        work, field = self.bent([block])
        out = [vb._signed(np.array([[11.7, 10.0, 6.3]]), *work.surface(field.copy(), r))[0] for r in (0.0, 1.5)]
        self.assertLess(out[0], 0.0)
        self.assertGreater(out[1], 0.0)


@unittest.skipIf(np is None, "needs numpy and scipy")
class Measured(unittest.TestCase):
    def test_how_thin(self):
        for (p, f), want in ((box((0, 0, 0), (10, 10, 2)), 2.0), (tube(10, 8, holes=8.5, n=128), 1.5), (tube(2, 30), 4.0)):
            self.assertAlmostEqual(vb.thinnest(p, f, 0.5)[0], want, delta=0.02 * want)
        # (nothing thin: a cube; and a wedge, whose edge is an edge and no wall)
        wedge = np.array([[0, 0, 0], [20, 0, 0], [20, 0, 3], [0, 8, 0], [20, 8, 0], [20, 8, 3.0]])
        sides = np.array([(0, 1, 2), (3, 5, 4), (0, 4, 1), (0, 3, 4), (1, 5, 2), (1, 4, 5), (2, 3, 0), (2, 5, 3)])
        self.assertAlmostEqual(volume(wedge, sides), 240.0)
        for p, f in (box((0, 0, 0), (10, 10, 10)), (wedge, sides)):
            self.assertIsNone(vb.thinnest(p, f, 0.5)[0])

    def test_what_a_printer_minds(self):
        p, f = box((0, 0, 0), (10, 10, 10))
        self.assertEqual(vb.printable(p, f)["overhang"], 0.0)
        s = math.sqrt(0.5)
        on_edge = p @ np.array([[s, 0, s], [0, 1, 0], [-s, 0, s]])
        self.assertAlmostEqual(vb.printable(on_edge, f, angle=46)["overhang"], 1.0 / 3.0)
        self.assertEqual(vb.printable(on_edge, f, angle=44)["overhang"], 0.0)
        two = vb.printable(*both(ball(5.0, n=16), ball(5.0, n=16, middle=(6, 0, 0))))
        self.assertTrue(two["crossing"] and two["pieces"] == 2 and len(two["problems"]) == 2)
        self.assertFalse(vb.printable(p, f[:-1])["closed"])
        self.assertTrue(vb.printable(*box((0, 0, 0), (10, 10, 0.5)), wall=0.8)["problems"])


if __name__ == "__main__":
    unittest.main()
