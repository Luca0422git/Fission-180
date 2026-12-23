# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_brush: the Sculpt brushes against shapes whose sums are known: a ball, a flat sheet, a mirrored box.
Runs without FreeCAD."""
import os
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_brush as br  # noqa: E402
from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_check, form_script, form_subdiv as fs  # noqa: E402

R = 20.0
NONE = fc.Cage([], [])


def made(*edits):
    return form_script.run(NONE, list(edits))[0]


def ball(span=8):
    return made({"do": "quadball", "diameter": 2 * R, "span_faces": span})


def surface(cage, levels=3):
    return fs.Refined(cage, levels).points


def height(cage, x, y, z=100.0):
    """The surface's highest place over (x, y), from its small triangles alone."""
    fine = fs.Refined(cage, 3)
    a, b, c = (np.concatenate([fine.points[fine.quads[:, k]] for k in ks]) for ks in ((0, 0), (1, 2), (2, 3)))
    d = (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]
    d = np.where(abs(d) < 1e-15, np.nan, d)
    px, py = x - a[:, 0], y - a[:, 1]
    u = (px * (c - a)[:, 1] - py * (c - a)[:, 0]) / d
    v = ((b - a)[:, 0] * py - (b - a)[:, 1] * px) / d
    on = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
    return float(np.max((a[:, 2] + u * (b - a)[:, 2] + v * (c - a)[:, 2])[on]))


class OnABall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ball = ball()
        cls.clay = br.Clay(cls.ball)

    def test_inflate_swells_by_a_tenth_of_the_ring(self):
        out = br.run(self.ball, "inflate", [[0, 0, R]], 16, 100)[0]
        self.assertAlmostEqual(height(out, 0, 0) - height(self.ball, 0, 0), 1.6, delta=0.03)
        half = br.run(self.ball, "inflate", [[0, 0, R]], 16, 50)[0]
        self.assertAlmostEqual(height(half, 0, 0) - height(self.ball, 0, 0), 0.8, delta=0.02)
        back = br.run(self.ball, "inflate", [[0, 0, R]], 16, 100, turned=True)[0]
        self.assertAlmostEqual(height(back, 0, 0) - height(self.ball, 0, 0), -1.6, delta=0.03)

    def test_a_stroke_all_over_is_a_larger_ball(self):
        # a ring so wide that every place is within a hair of the line gives the same height everywhere
        turn = np.linspace(0, 60 * np.pi, 700)
        up = np.linspace(-1, 1, 700)
        flat = np.sqrt(1 - up**2)
        path = R * np.stack([flat * np.cos(turn), flat * np.sin(turn), up], 1)
        out = br.run(self.ball, "inflate", path, 14, 100)[0]
        size = np.linalg.norm(surface(out), axis=1)
        self.assertAlmostEqual(size.mean(), R + 1.4, delta=0.04)
        self.assertAlmostEqual(fs.Refined(out, 3).volume(), 4 / 3 * np.pi * (R + 1.4) ** 3, delta=400)

    def test_what_lies_outside_the_ring_stays(self):
        before, there = surface(self.ball), np.linalg.norm(surface(self.ball) - [0, 0, R], axis=1)
        for kind in ("inflate", "flatten", "pinch", "smooth"):
            out = surface(br.run(self.ball, kind, [[0, 0, R]], 16, 100)[0])
            gone = np.linalg.norm(out - before, axis=1)
            self.assertLess(gone[there > 8 * 1.6].max(), 0.02, kind)

    def test_grab_takes_the_place_exactly_along(self):
        for way in ([1, 2, 5], [0, 0, -4], [-6, 0, 0]):
            place = self.clay.foot([3, 2, R])
            out = br.run(self.ball, "grab", [place[0]], 16, by=way)[0]
            now = self.clay.fine.places(out.points)[place[1]]
            np.testing.assert_allclose((now * place[2][:, None]).sum(0) - place[0], way, atol=1e-9)

    def test_smooth_leaves_a_ball_and_takes_a_bump(self):
        out = br.run(self.ball, "smooth", [[0, 0, R]], 20, 100, times=20)[0]
        self.assertLess(abs(height(out, 0, 0) - height(self.ball, 0, 0)), 0.05)
        rough = self.ball.copy(self.ball.points * (1 + 0.03 * np.random.default_rng(1).standard_normal(len(self.ball.points)))[:, None])
        turn = np.linspace(0, 24 * np.pi, 400)
        up = np.linspace(-1, 1, 400)
        path = R * np.stack([np.sqrt(1 - up**2) * np.cos(turn), np.sqrt(1 - up**2) * np.sin(turn), up], 1)
        calm = br.run(rough, "smooth", path, 16, 50)[0]
        self.assertLess(np.linalg.norm(calm.points, axis=1).std(), 0.35 * np.linalg.norm(rough.points, axis=1).std())

    def test_flatten_makes_a_level_place(self):
        out = br.run(self.ball, "flatten", [[0, 0, R]], 24, 100)[0]
        heights = [height(out, x, y) for x, y in ((0, 0), (2, 0), (-2, 1), (0, -2.5))]
        self.assertLess(np.ptp(heights), 0.05)  # (the ball falls 0.16 mm there)
        self.assertLess(max(heights), R - 0.3)
        self.assertGreater(np.ptp([height(self.ball, x, 0) for x in (0, 2.5)]), 0.14)

    def test_flatten_wider_than_the_ball_levels_its_top_only(self):
        out = br.run(self.ball, "flatten", [[0, 0, R]], 90, 100)[0]
        self.assertEqual(form_check.note(out), "")
        below = self.clay.spots[:, 2] < 0
        np.testing.assert_array_equal(out.points[below], self.ball.points[below])
        self.assertLess(height(out, 0, 0), R - 1)

    def test_pinch_draws_to_the_line_and_never_folds(self):
        out = br.run(self.ball, "pinch", [[-6, 0, 19], [6, 0, 19]], 16, 100, times=5)[0]
        self.assertEqual(form_check.note(out), "")
        near = (abs(self.clay.spots[:, 0]) < 5) & (self.clay.spots[:, 2] > 15) & (abs(self.clay.spots[:, 1]) < 5)
        now = br.Clay(out).spots
        self.assertLess(abs(now[near, 1]).mean(), 0.7 * abs(self.clay.spots[near, 1]).mean())
        self.assertGreater(abs(br.Clay(br.run(self.ball, "pinch", [[-6, 0, 19], [6, 0, 19]], 16, 100, turned=True)[0]).spots[near, 1]).mean(),
                           abs(self.clay.spots[near, 1]).mean())  # fmt: skip


class HowTheMouseWent(unittest.TestCase):
    def test_many_events_or_few_are_the_same(self):
        clay = br.Clay(fc.box(100, 60, 40, (12, 8, 6)))
        outs = []
        for many in (3, 60):
            stroke = br.Stroke(clay, br.INFLATE, 25, 80, clay.foot([-30, 0, 20]))
            for x in np.linspace(-30, 30, many)[1:]:
                for foot in clay.between(stroke.last, clay.foot([x, 0, 20]), 3):
                    stroke.to(foot)
            outs.append(stroke.points)
        self.assertLess(abs(outs[0] - outs[1]).max(), 0.02)

    def test_over_the_same_place_twice_is_once(self):
        cage = fc.box(100, 60, 40, (12, 8, 6))
        once = br.run(cage, "inflate", [[-20, 0, 20], [20, 0, 20]], 25, 80)[0]
        twice = br.run(cage, "inflate", [[-20, 0, 20], [20, 0, 20], [-20, 0, 20]], 25, 80)[0]
        self.assertLess(abs(once.points - twice.points).max(), 0.02)

    def test_lifted_between_two_places_nothing_moves_there(self):
        clay = br.Clay(fc.box(100, 60, 40, (12, 8, 6)))
        stroke = br.Stroke(clay, br.INFLATE, 20, 100, clay.foot([-35, 0, 20]))
        stroke.to(clay.foot([35, 0, 20]), lifted=True)
        middle = np.argmin(np.linalg.norm(clay.spots - [0, 0, 20], axis=1))
        ends = [np.argmin(np.linalg.norm(clay.spots - [x, 0, 20], axis=1)) for x in (-35, 35)]
        gone = np.linalg.norm(stroke.points - clay.cage.points, axis=1)
        self.assertLess(gone[middle], 1e-9)
        self.assertGreater(min(gone[ends]), 1.0)


class WhatIsKept(unittest.TestCase):
    def test_both_sides_of_a_mirror(self):
        cage = made({"do": "box", "length": 80, "width": 50, "height": 30, "length_faces": 8, "width_faces": 6,
                     "height_faces": 4, "symmetry": "mirror", "length_symmetry": False, "width_symmetry": True})  # fmt: skip
        flip = np.array([1, -1, 1.0])
        cage = br.run(cage, "grab", [[0, 14, 30]], 26, by=[0, 4, 8])[0]  # (else there is nothing to even out)
        for kind, by in (("inflate", None), ("grab", [2, 3, 6]), ("smooth", None), ("flatten", None), ("pinch", None)):
            for y in (12.0, 3.0, 0.0):  # (far from the mirror, over it, on it)
                out = br.run(cage, kind, [[5, y, 30]], 26, 100, by=by)[0]
                spots = {tuple(p) for p in np.round(out.points, 6).tolist()}
                other = {tuple(p) for p in (np.round(out.points * flip, 6) + 0.0).tolist()}
                self.assertEqual({tuple(np.array(p) + 0.0) for p in spots}, other, (kind, y))
                self.assertFalse(out.problems())
                self.assertGreater(abs(out.points - cage.points).max(), 0.01, (kind, y))

    def test_round_an_axis(self):
        cage = made({"do": "cylinder", "diameter": 60, "height": 40, "diameter_faces": 12, "height_faces": 6,
                     "symmetry": "circular", "symmetric_faces": 6})  # fmt: skip
        out = br.run(cage, "inflate", [[30, 0, 20]], 32, 100)[0]
        gone = np.linalg.norm(out.points - cage.points, axis=1)
        turn = np.arctan2(cage.points[:, 1], cage.points[:, 0])
        each = [gone[(abs((turn - k * np.pi / 3 + np.pi) % (2 * np.pi) - np.pi) < 0.1)].max() for k in range(6)]
        self.assertGreater(min(each), 1.0)
        self.assertLess(np.ptp(each), 1e-9)

    def test_frozen_stays_and_creases_stay_creases(self):
        cage = fc.box(80, 50, 30, (8, 6, 4))
        cage.creases = {e for e in cage.edges() if all(abs(cage.points[p][2] - 15) < 1e-9 for p in e)
                        and all(abs(abs(cage.points[p][1]) - 25) < 1e-9 for p in e)}  # fmt: skip
        top = [i for i, p in enumerate(cage.points) if abs(p[2] - 15) < 1e-9 and p[0] > 15]
        cage.frozen = set(top)
        for kind, by in (("inflate", None), ("grab", [0, 0, 6]), ("smooth", None), ("flatten", None), ("pinch", None)):
            out = br.run(cage, kind, [[8, 10, 15], [8, 24, 14]][: 1 if by else 2], 30, 100, by=by)[0]
            np.testing.assert_array_equal(out.points[top], cage.points[top])
            self.assertEqual((out.creases, out.frozen, out.faces), (cage.creases, cage.frozen, cage.faces))

    def test_smooth_moves_a_crease_only_along_itself(self):
        cage = fc.box(80, 50, 30, (8, 6, 4))
        line = [i for i, p in enumerate(cage.points) if abs(p[2] - 15) < 1e-9 and abs(p[1] - 25) < 1e-9]
        cage.creases = {e for e in cage.edges() if e[0] in line and e[1] in line}
        out = br.run(cage, "smooth", [[-30, 25, 15], [30, 25, 15]], 30, 100, times=10)[0]
        np.testing.assert_allclose(out.points[line][:, 1:], cage.points[line][:, 1:], atol=1e-9)

    def test_the_back_of_a_thin_wall_stays(self):
        cage = fc.box(80, 60, 4, (10, 8, 1))
        out = br.run(cage, "inflate", [[0, 0, 2]], 30, 100)[0]
        self.assertAlmostEqual(height(out, 0, 0) - height(cage, 0, 0), 3.0, delta=0.1)
        below = cage.points[:, 2] < 0
        np.testing.assert_array_equal(out.points[below], cage.points[below])

    def test_the_cage_given_is_not_touched(self):
        cage = ball(4)
        before = cage.to_text()
        br.run(cage, "grab", [[0, 0, R]], 40, by=[0, 0, 5])
        self.assertEqual(cage.to_text(), before)


class TooCoarse(unittest.TestCase):
    def test_it_says_so_and_how_large(self):
        cage = fc.box(40, 40, 40, (2, 2, 2))
        with self.assertRaises(fc.FormError) as said:
            br.run(cage, "inflate", [[5, 5, 20]], 10)
        self.assertIn("mm wide", str(said.exception))
        size = float(str(said.exception).split("make it ")[1].split(" mm")[0])
        br.run(cage, "inflate", [[5, 5, 20]], size)  # (what it names is enough)

    def test_refine_here_keeps_the_shape(self):
        cage = fc.box(40, 40, 40, (2, 2, 2))
        fine, said = br.refine(cage, [5, 5, 20], 10)
        self.assertFalse(fine.problems())
        self.assertIn("faces more", said)
        one, two = fs.Refined(cage, 5).volume(), fs.Refined(fine, 3).volume()
        self.assertLess(abs(one - two) / one, 2e-3)
        br.run(fine, "inflate", [[5, 5, 20]], 10)
        out, said = br.run(cage, "inflate", [[5, 5, 20]], 10, finer=True)
        self.assertIn("faces more", said)
        self.assertGreater(len(out.faces), 24)

    def test_nothing_there_and_wrong_numbers(self):
        cage = ball(4)
        for bad in (dict(path=[[0, 0, 80]]), dict(size=0), dict(size=-5), dict(size=float("nan")), dict(strength=0),
                    dict(strength=140), dict(path=[]), dict(kind="paint"), dict(by=[0, 0, 1])):  # fmt: skip
            given = dict(dict(kind="inflate", path=[[0, 0, R]], size=30, strength=50), **bad)
            with self.assertRaises(fc.FormError, msg=str(bad)):
                br.run(cage, **given)
        with self.assertRaises(fc.FormError):
            br.run(cage, "grab", [[0, 0, R]], 30)


class Quick(unittest.TestCase):
    """One step of a stroke on 2,040 faces, with the picture's numbers: under 50 ms (the processor's time)."""

    def test_two_thousand_faces(self):
        from fission180 import form_look

        cage = fc.box(100, 60, 40, (24, 18, 14))
        look = form_look.Look(cage)
        clay = br.Clay(cage, look.fine)
        for kind in br.KINDS:
            stroke = br.Stroke(clay, kind, 40, 80, clay.foot([-30, 0, 20]))
            best = []
            for k in range(1, 13):
                foot = clay.foot([-30 + 5 * k, 0, 20])
                begin = time.process_time()
                stroke.pull([0, 0, k]) if kind == br.GRAB else stroke.to(foot)
                look.move(stroke.points)
                look.normals()
                best.append(time.process_time() - begin)
            self.assertLess(sorted(best)[6], 0.05, kind)


if __name__ == "__main__":
    unittest.main()
