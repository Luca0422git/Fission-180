# SPDX-License-Identifier: LGPL-2.1-or-later
"""The numbers behind Volumetric Lattice (fission180/lattice_core.py and lattice_cut_core.py).

Known from elsewhere: the area and the Euler number of one cell of the three minimal surfaces (Schoen's
gyroid 3.0915 and -8, Schwarz P 2.3451 and -4, Schwarz D 3.8377 and -16), so by the tube formula a wall
of thickness w round one fills A w + (pi / 6) chi w^3 of a cell of size 1; three round rods of radius r
through a cell of size 1 fill 3 pi r^2 - 8 sqrt(2) r^3 (Steinmetz' solid of three cylinders). "Nothing
crossing" is said by headless/crossings.py, which works with whole numbers and knows no lattice."""

import math
import subprocess
import sys
import time
import unittest

import numpy as np

from fission180 import lattice_core as core
from fission180 import lattice_cut_core as cutting
from Fission180Tests.headless.crossings import crossing

SURFACES = {"Gyroid": (3.0915, -8), "Schwarz P": (2.3451, -4), "Schwarz D": (3.8377, -16)}


def box(a, b, c, at=(0.0, 0.0, 0.0)):
    points = np.array([(x, y, z) for z in (0, c) for y in (0, b) for x in (0, a)], dtype=float) + at
    sides = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (1, 3, 7, 5), (3, 2, 6, 7), (2, 0, 4, 6)]
    faces = [t for i, j, k, m in sides for t in ((i, j, k), (i, k, m))]
    return points, np.array(faces)


def turned(points, seed=3):
    q, _ = np.linalg.qr(np.random.RandomState(seed).normal(size=(3, 3)))
    return points @ (q * np.sign(np.linalg.det(q))).T


def ball(radius, n=20):
    points = [(0.0, 0.0, radius)]
    for k in range(1, n):
        t = math.pi * k / n
        points += [(radius * math.sin(t) * math.cos(math.pi * j / n),
                    radius * math.sin(t) * math.sin(math.pi * j / n), radius * math.cos(t))
                   for j in range(2 * n)]
    points.append((0.0, 0.0, -radius))
    m, last, faces = 2 * n, len(points) - 1, []

    def at(k, j):
        return 1 + (k - 1) * m + j % m

    for j in range(m):
        faces += [(0, at(1, j), at(1, j + 1)), (last, at(n - 1, j + 1), at(n - 1, j))]
        for k in range(1, n - 1):
            faces += [(at(k, j), at(k + 1, j), at(k + 1, j + 1)), (at(k, j), at(k + 1, j + 1), at(k, j + 1))]
    return np.array(points), np.array(faces)


def volume(points, faces):
    a, b, c = (np.asarray(points, dtype=float)[faces[:, k]] for k in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def is_closed(faces):
    """Each edge is there as often one way as the other, and no way twice."""
    size = int(faces.max()) + 1
    a, b = faces.reshape(-1).astype(np.int64), faces[:, (1, 2, 0)].reshape(-1).astype(np.int64)
    there, back = np.sort(a * size + b), np.sort(b * size + a)
    return np.array_equal(there, back) and not np.any(there[1:] == there[:-1])


def through(points, faces, at, way):
    """How far it is from each point `at` along `way` to the first face, brought about by every face."""
    a, b, c = (points[faces[:, k]] for k in range(3))
    e, g = b - a, c - a
    out = np.full(len(at), np.inf)
    for n, (p, d) in enumerate(zip(at, way)):
        h = np.cross(d, g)
        det = np.einsum("ij,ij->i", e, h)
        with np.errstate(all="ignore"):
            s = p - a
            u = np.einsum("ij,ij->i", s, h) / det
            q = np.cross(s, e)
            v = q @ d / det
            t = np.einsum("ij,ij->i", g, q) / det
            hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4)
        if hit.any():
            out[n] = t[hit].min()
    return out


class Surfaces(unittest.TestCase):
    def test_marching_cubes_closes_every_pattern(self):
        rng = np.random.RandomState(1)
        for _ in range(20):
            field = rng.uniform(-1, 1, (9, 10, 11)).astype(np.float32)
            field[[0, -1]] = field[:, [0, -1]] = -1
            field[:, :, [0, -1]] = -1
            march = core.Marcher(11, 10)
            for layer in field:
                march.layer(layer)
            points, faces = march.result()
            self.assertTrue(is_closed(faces))
            self.assertGreater(volume(points, faces), 0)

    def test_a_ball_of_marching_cubes(self):
        n = 40
        x = np.arange(n) - 19.6
        march = core.Marcher(n, n)
        for z in x:
            march.layer((15.0 - np.sqrt(x[None, :] ** 2 + x[:, None] ** 2 + z**2)).astype(np.float32))
        points, faces = march.result()
        self.assertAlmostEqual(volume(points, faces) / (4 / 3 * math.pi * 15**3), 1.0, delta=0.004)


class Skin(unittest.TestCase):
    """How thick the wall round the lattice really is, by the formulas of the planes and the cylinder."""

    def plate(self, a, b, c, radius, n=96):
        """A plate with a round hole, its flat faces cut into long thin triangles from the corners, as CAD
        programs do it."""
        turn = 2 * np.pi * np.arange(n) / n
        ring = np.stack([a / 2 + radius * np.cos(turn), b / 2 + radius * np.sin(turn)], axis=1)
        flat = np.concatenate([ring, [(a, b), (0, b), (0, 0), (a, 0)]])
        near = n + (np.arange(n) * 4 // n)  # (which corner each piece of the ring is joined to)
        rim = [(k, near[k], (k + 1) % n) for k in range(n)]
        rim += [((k + 1) % n, near[k], near[(k + 1) % n]) for k in range(n) if near[k] != near[(k + 1) % n]]
        rim, m = np.array(rim), len(flat)
        sides = []
        for ring_, way in ((np.arange(n), 1), (np.arange(n, n + 4), -1)):
            for i, j in zip(ring_, np.roll(ring_, -1)):
                i, j = (i, j) if way > 0 else (j, i)
                sides += [(i, m + j, j), (i, m + i, m + j)]
        points = np.concatenate([np.c_[flat, np.zeros(m)], np.c_[flat, np.full(m, float(c))]])
        faces = np.concatenate([rim[:, ::-1], rim + m, np.array(sides)])
        return points, faces if volume(points, faces) > 0 else faces[:, ::-1]

    def test_a_plate_with_a_hole(self):
        """The sharp ends of long thin triangles were not looked at: the lattice came out through the
        skin of 0.5 mm, and left 0.25 of 1.2 (2026-12-23)."""
        a, b, c, r = 90.0, 70.0, 10.0, 12.0
        points, faces = self.plate(a, b, c, r)
        self.assertAlmostEqual(volume(points, faces) / (c * (a * b - 48 * r * r * math.sin(2 * math.pi / 96))), 1, 9)
        for skin in (1.2, 0.5):
            p, _f, _facts = core.make(points, faces, core.Pattern("Gyroid", (6.0,) * 3), core.Even(0.3), skin, "Low")
            x, y, z = p[len(points):].T
            deep = np.minimum.reduce([x, a - x, y, b - y, z, c - z, np.hypot(x - a / 2, y - b / 2) - r])
            self.assertGreater(deep.min(), 0.85 * skin)

    def test_samples_leave_no_gap(self):
        rng = np.random.RandomState(3)
        for k in range(300):
            t = rng.rand(3, 3) * 10
            if k % 2:  # a long thin one
                t[2] = t[0] + (t[1] - t[0]) * rng.choice([0.02, 0.5, 0.98]) + rng.normal(size=3) * 0.05
            q, _on = core.samples(t, np.array([[0, 1, 2]]), 0.8)
            some = np.concatenate([rng.dirichlet((1, 1, 1), 100) @ t, t])
            gap = np.sqrt(((some[:, None] - q[None]) ** 2).sum(axis=2)).min(axis=1).max()
            self.assertLess(gap, 1.5 * 0.8)


class Solidity(unittest.TestCase):
    def test_walls_against_the_tube_formula(self):
        for shape, (area, chi) in SURFACES.items():
            levels = core.Levels(core.Pattern(shape, (1.0,) * 3), 1.0 / 40)
            for wall in (0.04, 0.08, 0.12):
                want = area * wall + math.pi / 6 * chi * wall**3
                self.assertAlmostEqual(float(levels.share_of(wall / 2)) / want, 1.0, delta=0.03, msg=shape)

    def test_struts_by_hand(self):
        levels = core.Levels(core.Pattern("Cross", (1.0,) * 3), 1.0 / 60)
        for radius in (0.08, 0.15, 0.22):
            want = 3 * math.pi * radius**2 - 8 * math.sqrt(2) * radius**3
            self.assertAlmostEqual(float(levels.share_of(radius)) / want, 1.0, delta=0.02)

    def test_level_and_share_are_each_others_inverse(self):
        for shape in core.SHAPES:
            levels = core.Levels(core.Pattern(shape, (6.0,) * 3), 0.5)
            for share in (0.1, 0.3, 0.6):
                self.assertAlmostEqual(float(levels.share_of(levels.level_of(share))), share, delta=0.005)

    def test_what_is_asked_comes_out(self):
        """Within 2 points, with a skin and without: the volume of the mesh against the box's."""
        points, faces = box(18, 15, 16)
        for shape in core.SHAPES:
            for skin in (1.0, 0.0):
                p, f, _facts = core.make(points, faces, core.Pattern(shape, (6.0,) * 3), core.Even(0.3),
                                         skin, "Low")
                room = (18 - 2 * skin) * (15 - 2 * skin) * (16 - 2 * skin)
                share = 1 - (18 * 15 * 16 - volume(p, f)) / room
                self.assertAlmostEqual(share, 0.3, delta=0.02, msg="%s, skin %g" % (shape, skin))
                self.assertTrue(is_closed(f), shape)

    def test_the_walls_are_as_thick_as_asked(self):
        """From faces in the middle of the block straight through the wall to its other side."""
        points, faces = box(18, 18, 18)
        rng = np.random.RandomState(5)
        for shape in ("Gyroid", "Schwarz P", "Schwarz D", "2.5D X-Cell"):
            p, f, _facts = core.make(points, faces, core.Pattern(shape, (6.0,) * 3), core.Even(0.8), 1.2,
                                     "Medium", True)
            p = p.astype(float)
            middle = p[f].mean(axis=1)
            some = np.flatnonzero((np.abs(middle - 9) < 4).all(axis=1))
            some = rng.choice(some, 150, replace=False)
            n = np.cross(p[f[some, 1]] - p[f[some, 0]], p[f[some, 2]] - p[f[some, 0]])
            n /= np.linalg.norm(n, axis=1)[:, None]
            thick = through(p, f, middle[some], -n)
            # (as right as Medium is: 0.05 mm on each side)
            self.assertAlmostEqual(float(np.median(thick)), 0.8, delta=0.1, msg=shape)

    def test_the_struts_are_as_thick_as_asked(self):
        """A Cross' rod cut across between two nodes: its area is that of circles of the asked diameter,
        as right as High is: 0.025 mm on each side."""
        points, faces = box(24, 24, 24)
        p, f, _facts = core.make(points, faces, core.Pattern("Cross", (8.0,) * 3), core.Even(1.6), 0.0,
                                 "High", True)
        t, at = p.astype(float)[f], 8.0  # (the nodes are at 4, 12 and 20)
        ends = []
        for k in range(3):
            a, b = t[:, k], t[:, (k + 1) % 3]
            up, down = (a[:, 2] < at) & (b[:, 2] >= at), (a[:, 2] >= at) & (b[:, 2] < at)
            q = a + (b - a) * ((at - a[:, 2]) / np.where(up | down, b[:, 2] - a[:, 2], 1))[:, None]
            ends.append((up, down, q[:, :2]))
        start = sum(np.where(up[:, None], q, 0) for up, _down, q in ends)
        end = sum(np.where(down[:, None], q, 0) for _up, down, q in ends)
        area = abs(np.sum(start[:, 0] * end[:, 1] - start[:, 1] * end[:, 0])) / 2
        self.assertAlmostEqual(2 * math.sqrt(area / 9 / math.pi), 1.6, delta=0.051)  # nine rods


class Closed(unittest.TestCase):
    def check(self, points, faces, name):
        self.assertTrue(is_closed(faces), name)
        self.assertEqual(crossing(points, faces), [], name + ": it crosses itself")

    def test_nothing_crosses(self):
        points, faces = box(9, 8, 7)
        for n, shape in enumerate(core.SHAPES):
            pattern = core.Pattern(shape, (6.0,) * 3)
            for skin in (1.0, 0.0):
                p, f, _facts = core.make(turned(points, n), faces, pattern, core.Even(0.3), skin, "Draft")
                self.check(p, f, "%s, skin %g" % (shape, skin))

    def test_a_round_body(self):
        points, faces = ball(8.0)
        whole = volume(points, faces)
        p, f, facts = core.make(points, faces, core.Pattern("Gyroid", (5.0,) * 3), core.Even(0.3), 0.0, "Low")
        self.check(p, f, "ball")
        self.assertAlmostEqual(volume(p, f) / whole, 0.3, delta=0.01)
        self.assertLessEqual(float(np.linalg.norm(p, axis=1).max()), 8.0 + 1e-5)

    def test_sharp_edges_stay_sharp(self):
        """Without a skin: no point outside the box, and the lattice's own points on its edges."""
        points, faces = box(12, 12, 12)
        p, f, _facts = core.make(points, faces, core.Pattern("Gyroid", (6.0,) * 3), core.Even(0.4), 0.0, "Low")
        self.assertGreater(p.min(), -1e-9)
        self.assertLess(p.max(), 12 + 1e-9)
        on = (np.abs(p) < 1e-9) | (np.abs(p - 12) < 1e-9)
        edges = p[on.sum(axis=1) >= 2]
        self.assertGreater(len(edges), 40)
        # each flat face of the box has the lattice's share of it, in its plane
        t = p[f]
        for axis in range(3):
            for side in (0.0, 12.0):
                flat = t[(np.abs(t[:, :, axis] - side) < 1e-9).all(axis=1)]
                n = np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])[:, axis]
                self.assertTrue(np.all(n > 0) if side else np.all(n < 0))
                self.assertAlmostEqual(abs(n.sum()) / 2 / 144, 0.4, delta=0.12)

    def test_an_open_face(self):
        points, faces = box(20, 16, 12)
        top = (points[faces][:, :, 2] == 12).all(axis=1)
        p, f, facts = core.make(points, faces, core.Pattern("Schwarz P", (5.0,) * 3), core.Even(0.25), 1.0,
                                "Low", skinned=~top)
        self.check(p, f, "open at the top")
        self.assertAlmostEqual(volume(p, f), 3840 - 0.75 * 18 * 14 * 11, delta=60)
        t = p[f]
        area = [np.linalg.norm(np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), axis=1).sum() / 2 for x in (
            t[(np.abs(t[:, :, 2] - z) < 1e-9).all(axis=1)] for z in (0.0, 12.0))]
        self.assertAlmostEqual(area[0], 320.0, places=6)  # the closed bottom is whole
        self.assertLess(area[1], 320 - 0.5 * 18 * 14)  # the top is open
        self.assertGreater(area[1], 320 - 18 * 14)  # but for the wall's rim
        self.assertEqual(facts["pieces"], 1)

    def test_the_quick_look_is_the_lattice_alone(self):
        points, faces = box(20, 20, 20)
        p, f, _facts = core.make(points, faces, core.Pattern("Gyroid", (6.0,) * 3), core.Even(0.3), 1.5,
                                 "Draft", look=True)
        shown = p[f].mean(axis=1)
        self.assertGreater(len(f), 1000)
        self.assertGreater(shown.min(), 1.5)
        self.assertLess(shown.max(), 18.5)


    def test_the_quick_look_at_a_big_lattice_is_a_slice(self):
        points, faces = box(100, 80, 60)
        thin_up = core.Along(0.2, 0.5, (0, 0, 1), 0, 60)
        p, f, facts = core.make(points, faces, core.Pattern("Gyroid", (5.0,) * 3), thin_up, 2.0, "Draft",
                                look=True)
        self.assertTrue(facts["slice"])
        self.assertTrue(100000 < len(f) < 1.3 * core.LOOK, len(f))
        low, high = p.min(axis=0), p.max(axis=0)
        self.assertTrue(np.all(low >= 2.0 - 1e-6) and np.all(high <= np.array([98, 78, 58]) + 1e-6), (low, high))
        self.assertAlmostEqual(float((high - low)[1]), 5.0, delta=1.5)  # one cell thick
        self.assertTrue(np.all((high - low)[[0, 2]] > [93, 53]))  # and shows how the density changes
        # it is the lattice: the walls take up what was asked for, at both ends
        for z, want in ((7.5, 0.2375), (52.5, 0.4625)):
            mine = p[np.abs(p[:, 2] - z) < 1.0]
            half = np.abs(core.Pattern("Gyroid", (5.0,) * 3).at(mine[:, 0], mine[:, 1], mine[:, 2])[0])
            level = float(core.Levels(core.Pattern("Gyroid", (5.0,) * 3), 0.2).level_of(want))
            self.assertAlmostEqual(float(np.median(half)), level, delta=0.06)
        # too big for one slice: only its middle
        p, f, _facts = core.make(*box(140, 140, 50), core.Pattern("Gyroid", (4.5,) * 3), core.Even(0.3), 2.0,
                                 "Draft", look=True)
        self.assertLess(len(f), 1.3 * core.LOOK)
        self.assertTrue(np.all(np.abs(p.mean(axis=0) - [70, 70, 25]) < 1.0))


class Flat(unittest.TestCase):
    def test_a_triangle_too_flat_for_a_file_goes(self):
        """A box whose top has a corner a hair beside the middle of its diagonal: the flat triangle there
        goes, everything else stays."""
        from fission180 import lattice_cut_core as cutting

        points, faces = box(20, 20, 20)
        top = [i for i, f in enumerate(faces) if np.all(points[f][:, 2] == 20)]
        ends = sorted(set(faces[top[0]]) & set(faces[top[1]]))
        middle = points[ends].mean(axis=0) + np.array([3e-7, 0, 0])
        a, b = ends
        for turn in range(3):  # (the flat one, and two on its side of the diagonal)
            f = np.roll(faces[top[0]], turn)
            if {f[0], f[1]} == {a, b}:
                break
        new = [(f[0], f[1], 8), (f[1], f[2], 8), (f[2], f[0], 8)]
        dirty = np.concatenate([np.delete(faces, top[0], axis=0), np.array(new)])
        points = np.concatenate([points, [middle]])
        height = cutting._way(*(points[dirty[:, k]] for k in range(3)))[1]
        self.assertEqual(int((height < 1e-5).sum()), 1)
        found, seen = cutting.without_flat(points, dirty, len(dirty), 1e-5)
        height = cutting._way(*(points[found[:, k]] for k in range(3)))[1]
        self.assertGreater(height.min(), 1.0)
        self.assertEqual(len(found), len(dirty))
        self.assertTrue(set(seen.tolist()) >= {int(a), int(b), 8})
        sides = {(x, y) for t in found.tolist() for x, y in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))}
        self.assertEqual(len(sides), 3 * len(found))
        self.assertTrue(all((y, x) in sides for x, y in sides))  # closed, one way round
        self.assertAlmostEqual(core._volume(points, found), 8000.0, delta=0.001)


class TheCheckItself(unittest.TestCase):
    def test_crossings_are_found(self):
        """Two boxes: apart, touching, one through the other; and a triangle folded onto its neighbour."""
        one, faces = box(2, 2, 2)
        for at, some in (((3, 0, 0), False), ((2, 0.5, 0.5), True), ((1, 0.3, 0.4), True),
                         ((0.5, 0.5, 0.5), False)):
            other, _f = box(2, 2, 2) if at[0] != 0.5 else box(1, 1, 1)
            points = np.concatenate([one, other + np.array(at)])
            self.assertEqual(bool(crossing(points, np.concatenate([faces, faces + 8]))), some, at)
        flap = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0.2, 0.3, 0)], dtype=float)
        self.assertTrue(crossing(flap, np.array([(0, 1, 2), (1, 0, 3)])))
        self.assertFalse(crossing(flap, np.array([(0, 1, 3), (1, 2, 3), (2, 0, 3)])))


class Hollow(unittest.TestCase):
    def test_a_shelled_box_is_filled(self):
        outer, faces = box(20, 18, 16)
        inner, _f = box(16, 14, 12, (2, 2, 2))
        points = np.concatenate([outer, inner])
        faces = np.concatenate([faces, faces[:, ::-1] + 8])
        for shape in ("Gyroid", "Cross"):
            p, f, facts = core.fill_hollows(points, faces, core.Pattern(shape, (6.0,) * 3), core.Even(0.3), "Low")
            self.assertTrue(is_closed(f))
            self.assertEqual(crossing(p, f), [])
            want = 20 * 18 * 16 - 0.7 * 16 * 14 * 12
            self.assertAlmostEqual(volume(p, f) / want, 1.0, delta=0.01)
            self.assertAlmostEqual(facts["share"], 0.3, delta=0.02)
        with self.assertRaises(core.LatticeError) as said:
            core.fill_hollows(outer, box(20, 18, 16)[1], core.Pattern("Gyroid", (6.0,) * 3), core.Even(0.3))
        self.assertIn("no closed hollow", str(said.exception))


class Graded(unittest.TestCase):
    grid = core.Grid(np.zeros(3), 1.0, np.array([31, 31, 31]))

    def test_along(self):
        density = core.Along(0.5, 0.1, (0, 0, 1), 0.0, 30.0)
        self.assertAlmostEqual(float(np.max(density.layer(self.grid, 0))), 0.5)
        self.assertAlmostEqual(float(np.max(density.layer(self.grid, 15))), 0.3)
        self.assertAlmostEqual(float(np.min(density.layer(self.grid, 30))), 0.1)

    def test_between_faces_is_the_same_between_two_flat_ones(self):
        points, faces = box(30, 30, 30)
        t = points[faces]
        one, other = (faces[(t[:, :, 2] == z).all(axis=1)] for z in (0, 30))
        density = core.between_faces((points, one), (points, other), 0.5, 0.1, np.zeros(3), np.full(3, 30.0))
        for k in (0, 10, 20, 30):
            self.assertLess(np.abs(density.layer(self.grid, k) - (0.5 - 0.4 * k / 30)).max(), 0.01)

    def test_from_the_skin_inward(self):
        points, faces = box(30, 30, 30)
        layer = core.by_depth(points, faces, 0.6, 0.2, 10.0, 2.0).layer(self.grid, 15)
        for x, want in ((1, 0.6), (7, 0.4), (15, 0.2)):
            self.assertAlmostEqual(float(layer[15, x]), want, delta=0.012)


class Refused(unittest.TestCase):
    def make(self, size=(20, 20, 20), cell=6.0, density=0.3, skin=1.0, thickness=False, refinement="Low"):
        points, faces = box(*size)
        return core.make(points, faces, core.Pattern("Gyroid", (cell,) * 3), core.Even(density), skin,
                         refinement, thickness)

    def test_in_words(self):
        for values, words in (
            (dict(skin=10.5), "no room"), (dict(density=0.0), "solidity"), (dict(density=1.0), "solidity"),
            (dict(density=0.0, thickness=True), "thickness"), (dict(cell=0.4), "million"),
            (dict(refinement="Finest"), "refinement"), (dict(density=8.0, thickness=True), "left empty"),
        ):
            with self.assertRaises(core.LatticeError) as said:
                self.make(**values)
            self.assertIn(words, str(said.exception), values)

    def test_a_bad_cell(self):
        with self.assertRaises(core.LatticeError):
            core.Pattern("Honeycomb of Bees", (6.0,) * 3)
        for size in ((0.0, 6, 6), (-1.0, 6, 6), (math.nan, 6, 6)):
            with self.assertRaises(core.LatticeError):
                core.Pattern("Gyroid", size)


class TooMuch(unittest.TestCase):
    def test_a_thin_rod_askew_is_refused_before_it_starts(self):
        """Few triangles, but its box is nearly empty and the grid goes through all of it: 100 GB."""
        points, faces = box(8, 8, 600)
        points = turned(points)
        began = time.perf_counter()
        with self.assertRaisesRegex(core.LatticeError, "GB of memory"):
            core.make(points, faces, core.Pattern("Octet", (6.0,) * 3), core.Even(0.1), 0.0)
        self.assertLess(time.perf_counter() - began, 5.0)

    def test_a_frame_has_more_surface_than_its_box(self):
        area = 2 * (400 * 400 - 380 * 380) + 4 * 400 * 400 + 4 * 380 * 400
        pattern = core.Pattern("Cross", (20.0,) * 3)
        found = core.estimate(pattern, "Low", 0.3, 0.3, False, 0.0, 6.24e6, (400, 400, 400), 1.0, area=area)[1]
        self.assertLess(abs(found / 2448992 - 1), 0.4)  # (what it came to)

    def test_the_count_told_before(self):
        """Within a factor of 1.5 of what comes out: flat, round and slanted, with and without a skin."""
        for name, (points, faces) in (("box", box(20, 16, 12)), ("askew", (turned(box(20, 16, 12)[0]), box(1, 1, 1)[1])),
                                      ("ball", ball(9.0, 16))):
            for shape in ("Gyroid", "Octet"):
                for skin in (0.0, 1.0):
                    pattern = core.Pattern(shape, (5.0,) * 3)
                    _p, f, _facts = core.make(points, faces, pattern, core.Even(0.3), skin, "Low")
                    told = core.estimate(pattern, "Low", 0.3, 0.3, False, skin, volume(points, faces),
                                         np.ptp(points, axis=0), 0.0 if skin else 1.0,
                                         area=core._areas(points, faces).sum())[1]
                    self.assertLess(max(told / len(f), len(f) / told), 1.5, (name, shape, skin, told, len(f)))

    def test_the_count_told_before_a_blend(self):
        """A blend thins the walls, which needs a finer grid: it was told 2 to 5 times too low."""
        outer, room = box(24, 20, 16), box(20, 16, 12, (2, 2, 2))
        hollow = np.concatenate([outer[0], room[0]]), np.concatenate([outer[1], room[1][:, ::-1] + 8])
        for name, (points, faces) in (("box", outer), ("ball", ball(12.0, 16)), ("hollow", room)):
            for shape, blend in (("Gyroid", 0.6), ("Gyroid", 1.2), ("Octet", 1.2)):
                pattern, inner = core.Pattern(shape, (6.0,) * 3), name == "hollow"
                if inner:
                    _p, f, _facts = core.fill_hollows(*hollow, pattern, core.Even(0.3), "Low", blend=blend)
                else:
                    _p, f, _facts = core.make(points, faces, pattern, core.Even(0.3), 1.2, "Low", blend=blend)
                skin, sides = 0.0 if inner else 1.2, np.ptp(points, axis=0)
                body = volume(points, faces), core._areas(points, faces).sum()
                part = core.part_left(pattern, 0.3, 0.3, skin, blend, *body, points.min(axis=0), sides, inner)
                told = core.estimate(pattern, "Low", 0.3, 0.3, False, skin, body[0], sides, float(inner), inner,
                                     body[1], blend=blend, part=part)[1]
                self.assertLess(max(told / len(f), len(f) / told), 1.5, (name, shape, blend, told, len(f)))

    def test_lumps(self):
        a, f = box(5, 5, 5)
        b, g = box(5, 5, 5, (9, 0, 0))
        inner, h = box(2, 2, 2, (1, 1, 1))
        self.assertEqual(core.lumps(np.concatenate([a, b, inner]), np.concatenate([f, g + 8, h[:, ::-1] + 16])), 2)


class Tidy(unittest.TestCase):
    def test_no_shortest_edges_are_left_where_they_can_go(self):
        points, faces = turned(box(12, 12, 12)[0]), box(12, 12, 12)[1]
        p, f, facts = core.make(points, faces, core.Pattern("Gyroid", (6.0,) * 3), core.Even(0.3), 0.0, "Low")
        edges = np.linalg.norm(p[f] - p[f[:, (1, 2, 0)]], axis=2)
        self.assertLess((edges < cutting.SHORT * facts["step"]).mean(), 0.0005)

    def test_faces_folded_on_each_other_are_seen(self):
        """A flap of no thickness is what bringing points together can leave."""
        points = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 1, 1e-7), (0, -1, 0)], dtype=float)
        f = np.array([[0, 1, 2], [0, 1, 2]])
        g = np.array([[1, 0, 3], [1, 0, 4]])
        self.assertEqual(cutting._folded(points, f, g).tolist(), [True, False])


class Alone(unittest.TestCase):
    def test_it_needs_numpy_alone(self):
        """So it works on the Quest too, which has no SciPy."""
        script = (
            "import sys\n"
            "class No:\n"
            "    def find_spec(self, name, path=None, target=None):\n"
            "        if name.split('.')[0] in ('scipy', 'vtk', 'vtkmodules'):\n"
            "            raise ImportError(name)\n"
            "sys.meta_path.insert(0, No())\n"
            "from Fission180Tests.unit.test_lattice_core import box, core\n"
            "points, faces = box(12, 12, 12)\n"
            "for skin in (1.0, 0.0):\n"
            "    p, f, _ = core.make(points, faces, core.Pattern('Gyroid', (6.0,) * 3), core.Even(0.3), skin, 'Draft')\n"
            "    print(len(f) > 1000)\n")
        done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120)
        self.assertEqual(done.stdout.split(), ["True", "True"], done.stderr[-1500:])


if __name__ == "__main__":
    unittest.main()
