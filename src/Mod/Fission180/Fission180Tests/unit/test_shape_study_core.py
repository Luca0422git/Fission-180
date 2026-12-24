# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization's rules (shape_study_core.py): criteria, cubes, forces on them, the verdict, what is kept."""

import math
import unittest

from fission180 import shape_study_core as score
from fission180 import simulation_core as core
from fission180 import simulation_studies_core as rules

try:
    import numpy as np
    import scipy.spatial  # noqa: F401
except ImportError:
    np = None


class Criteria(unittest.TestCase):
    def test_wrong_values_fall_back(self):
        out = score.options({"goal": "fast", "percent": 400, "safety": "x", "ways": ["up"], "mirror": [1], "new": 3})
        self.assertEqual((out["goal"], out["percent"], out["safety"]), ("stiff", 100.0, 2.0))
        self.assertEqual(out["ways"], ["+z", "-z"])
        self.assertEqual(out["mirror"], [True, False, False])
        self.assertNotIn("new", out)
        self.assertEqual(score.options("not json"), score.options({}))
        self.assertEqual(score.options({"safety": 20.0})["safety"], core.SAFETY_CAP)  # (a check counts no further)

    def test_target_weight(self):
        opts = score.options({"target": "mass", "mass": 0.05})
        self.assertAlmostEqual(score.share(opts, 0.2), 0.25)
        self.assertEqual(score.problems(opts, 0.2), [])
        self.assertIn("not less", score.problems(opts, 0.05)[0])
        self.assertIn("Type the target", score.problems(score.options({"target": "mass"}))[0])

    def test_words(self):
        self.assertEqual(score.words(score.options({})), "Stiffest at 30 % of the weight")
        self.assertEqual(score.words(score.options({"movement": 0.5})), "Stiffest at 30 % of the weight, moving 0.5 mm at most")
        text = score.words(score.options({"goal": "light", "movement": 0.5, "make": "print", "mirror": [True, False, True]}))
        self.assertEqual(text, "Lightest with a safety factor of 2, moving 0.5 mm at most, 3D printed without supports, "
                               "same on both sides in X and Z")

    def test_cubes(self):
        opts = score.options({})
        h = score.cube_size(100 * 20 * 10, (100, 20, 10), opts)
        self.assertAlmostEqual(10 / h, round(10 / h))
        self.assertLess(abs(100 * 200 / h**3 / 60000 - 1), 0.25)
        thin = score.cube_size(20000, (100, 20, 10), score.options({"thinnest": 1.2}))
        self.assertLessEqual(thin, 0.4 + 1e-9)
        big = score.cube_size(1, (1000, 1000, 1000), opts)  # (a part that hardly fills its box)
        self.assertLess(1e9 / big**3, score.MOST_CUBES * 1.05)
        self.assertEqual(score.too_coarse(20000, 5000, 1.0), "")
        self.assertIn("thin", score.too_coarse(20000, 20000, 1.0))


class Verdict(unittest.TestCase):
    def test_what_nobody_can_judge_is_never_green(self):
        fine = {"safety": 9.0, "surely": 9.0, "movement": 0.1, "cases": [], "notes": []}
        self.assertEqual(score.verdict(fine, 2.0)[0], score.GOOD)
        place = {"at": [1.0, 2.0, 3.0], "safety": 1.9}
        state, text = score.verdict(score.together([fine, dict(fine, unjudged=place)], 2.0), 2.0)
        self.assertEqual((state, score.tone({"state": state, "text": text})), (score.UNKNOWN, "amber"))
        self.assertIn("at 1, 2, 3 mm", text)
        weak = dict(fine, surely=1.5, safety=1.5, unjudged=place)
        self.assertEqual(score.verdict(weak, 2.0)[0], score.WEAK)
        self.assertEqual(score.tone({"state": score.WEAK, "text": score.verdict(weak, 2.0)[1], "new": weak}), "red")
        # (twice the highest single point there would still do: no doubt, and no word about it)
        self.assertEqual(score.verdict(dict(fine, unjudged=dict(place, safety=2.1)), 2.0), score.verdict(fine, 2.0))

    def test_a_miss_never_reads_like_a_pass(self):
        for value, wanted, text in ((1.996, 2.0, "1.99"), (1.0996, 1.1, "1.09"), (1.9999999, 2.0, "2"), (2.004, 2.0, "2"), (2.355, 2.0, "2.35"), (0.9996, 1.0, "0.999"),
                                    (1.735, 2.0, "1.73"), (15.0, 2.0, "15"), (1.7, 2.0, "1.7"), (1.996, None, "2")):
            self.assertEqual(score.shown(value, wanted), text, (value, wanted))
        found = {"safety": 1.996, "surely": 2.318, "movement": 0.1, "open": "why"}
        self.assertIn("somewhere between 1.99 and 2.32, wanted 2", score.verdict(found, 2.0)[1])
        self.assertIn("1.99", score.together([dict(found), dict(found, safety=2.04)], 2.0)["notes"][0])

    def test_states(self):
        self.assertEqual(score.verdict({"safety": 2.5, "movement": 1}, 2)[0], "good")
        self.assertIn("Too weak", score.verdict({"safety": 0.8}, 2)[1])
        self.assertIn("Weaker than you asked", score.verdict({"safety": 1.8}, 2)[1])
        for safety, said in ((1.97, "1.97"), (1.9996, "1.99")):  # (never "safety factor 2, wanted 2")
            self.assertIn("safety factor %s, wanted 2." % said, score.verdict({"safety": safety}, 2)[1])
        self.assertIn("moves too far", score.verdict({"safety": 3, "movement": 1.0}, 2, 0.5)[1])
        self.assertEqual(score.verdict(None, 2)[0], "unknown")
        self.assertEqual(score.verdict({"safety": None}, 2)[0], "unknown")

    @unittest.skipIf(np is None, "needs NumPy and SciPy")
    def test_the_least_that_can_carry(self):
        from fission180 import voxel_core as vc

        grid = vc.Grid((0, 0, 0), 1.0, (20, 6, 6))
        solid = np.ones(grid.shape, bool)
        keep = np.zeros(grid.shape, bool)
        keep[0] = keep[-1] = True
        n = np.arange(grid.node_count).reshape(grid.node_shape)
        end = n[-1].ravel()
        case = vc.Case("", 1.0, end, np.tile((0, 0, 1.0), (len(end), 1)), n[0].ravel())
        problem = vc.Problem(grid, solid, keep, e=1.0, nu=0.3, density=1.0, yield_=1.0, cases=[case])
        # both ends (36 each) and a rib of 2 x 2 through what is between (18 cubes and the step onto the far end)
        self.assertAlmostEqual(score.least_share(problem), (72 + 4 * 19) / 720)
        self.assertAlmostEqual(score.least_share(problem, 3.0), (72 + 9 * 19) / 720)
        self.assertIn("at least 21 %", score.too_little(0.1, score.least_share(problem), 1.0, "medium"))

    def test_a_pass_on_one_mesh_needs_twice(self):
        """A bar with a slot whose corners of 1.6 mm the first mesh hardly saw: 3.76, 3.05 and 2.93 of 3 (2026-12-24)."""
        def answers(*numbers):
            return [{"safety": n, "movement": 0.1, "cases": [{"safety": n, "rough": False, "long": False, "least": None}]} for n in numbers]

        meshes = (3.762, 3.052, 2.927)
        self.assertEqual([score.once_more(answers(*meshes[:n]), 3.0) for n in (1, 2, 3)], [True, True, False])
        self.assertEqual(score.verdict(score.together(answers(*meshes), 3.0), 3.0)[0], score.WEAK)
        self.assertNotEqual(score.verdict(score.together(answers(*meshes[:1]), 3.0, 0.0, "No room."), 3.0)[0], score.GOOD)
        self.assertTrue(score.once_more(answers(5.99), 3.0))
        self.assertFalse(score.once_more(answers(6.01), 3.0))
        self.assertFalse(score.once_more(answers(5.9, 5.7), 3.0))  # (the two agree)

    def test_a_finer_mesh_that_is_still_too_coarse(self):
        def answer(safety, rough):
            return {"safety": safety, "movement": 0.1, "rough": rough, "long": rough}

        # elements too long at the crease with the highest stress: under 1.5 times a pass is looked at again, on the second mesh too
        self.assertTrue(score.once_more([answer(2.9, True)], 2.0))
        self.assertFalse(score.once_more([answer(4.1, False)], 2.0))
        self.assertTrue(score.once_more([answer(2.9, True), answer(2.85, True)], 2.0))
        self.assertFalse(score.once_more([answer(2.9, True), answer(2.85, False)], 2.0))
        self.assertFalse(score.once_more([answer(2.9, True), answer(2.85, True), answer(2.84, True)], 2.0))
        done = score.together([answer(2.9, True), answer(2.85, True), answer(2.84, True)], 2.0)
        self.assertEqual(score.verdict(done, 2.0)[0], "unknown")
        self.assertIn("stayed too long", score.verdict(done, 2.0)[1])
        self.assertEqual(score.verdict(score.together([answer(2.9, True), answer(2.85, False)], 2.0), 2.0)[0], "good")
        # a bracket, 2026-12-24: the held edge decides and has settled; long elements in another load case that passes by more than 1.5 times
        rim = [{"safety": s, "movement": 0.1, "rough": True, "cases": [{"safety": s, "rough": near, "long": False}, {"safety": 3.09, "rough": True, "long": True}]}
               for s, near in ((2.27, False), (2.043, True), (2.04, True))]
        self.assertFalse(score.once_more(rim[:2], 2.4))
        self.assertEqual(score.verdict(score.together(rim, 2.0), 2.0)[0], "good")
        self.assertTrue(score.once_more([dict(rim[0], cases=[{"safety": 2.6, "rough": True, "long": False}])], 2.0))
        self.assertFalse(score.once_more([dict(rim[0], safety=4.1, cases=[{"safety": 4.1, "rough": False, "long": False}, {"safety": 4.1, "rough": True}])], 2.0))
        self.assertEqual(score.verdict(score.together([answer(3.3, True), answer(3.2, True)], 2.0), 2.0)[0], "good")

    def test_a_sharp_corner_of_the_part_itself(self):
        def answer(safety, sharp=None):
            return {"safety": safety, "movement": 0.1, "sharp": sharp and {"safety": sharp, "at": [20, 11, 20]}}

        state, text = score.verdict(answer(2.9, 2.9), 2.0)
        self.assertEqual(state, "unknown")
        for word in ("sharp inside corner of the part itself (at 20, 11, 20 mm)", "no final value", "A fillet"):
            self.assertIn(word, text)
        self.assertEqual(score.verdict(score.together([answer(2.91, 2.91), answer(2.88, 2.88)], 2.0), 2.0)[0], "unknown")  # (also when two agree)
        self.assertEqual(score.verdict(score.together([answer(2.5, 2.6), answer(2.45)], 2.0), 2.0)[0], "unknown")
        self.assertEqual(score.verdict(answer(3.01, 3.01), 2.0)[0], "good")
        self.assertEqual(score.verdict(answer(1.9, 1.9), 2.0)[0], "weak")
        self.assertEqual(score.verdict(answer(2.1, 3.2), 2.0)[0], "good")  # (the number comes from somewhere else)
        # a corner that a body to be kept free cut into the part
        cut = dict(answer(2.6), cut={"safety": 2.9, "at": [75, 43, 55.6]})
        state, text = score.verdict(cut, 2.0)
        self.assertEqual(state, "unknown")
        self.assertIn("a sharp inside corner (at 75, 43, 55.6 mm), cut into the part by a body to be kept free", text)
        self.assertIn("(safety factor 2.9 there with this mesh, wanted 2)", text)
        self.assertIn("put a fillet on the body to be kept free", text)
        self.assertEqual(score.verdict(dict(cut, cut={"safety": 3.1, "at": [75, 43, 55.6]}), 2.0)[0], "good")
        self.assertEqual(score.verdict(score.together([cut, dict(answer(2.5), cut={"safety": 3.1, "at": None})], 2.0), 2.0)[0], "unknown")  # (the lower one stands)
        self.assertEqual(len(score.at_cut(dict(answer(2.6), cut={"safety": 3.8, "at": None}))), 1)
        self.assertEqual(score.at_cut(dict(answer(2.6), cut={"safety": 4.0, "at": None})), [])
        # a corner where the new skin runs into a round face: nobody's own corner, and other words
        met = dict(answer(2.6), round={"safety": 2.9, "at": [15, 0, 5]})
        state, text = score.verdict(met, 2.0)
        self.assertEqual((state, score.tone({"state": state, "text": text})), ("unknown", "amber"))
        self.assertIn("where the new skin runs into a round face (at 15, 0, 5 mm)", text)
        self.assertNotIn("part itself", text)
        self.assertIn("Let more material stay, or put a fillet on that corner", text)
        self.assertEqual(score.verdict(dict(met, round={"safety": 3.1, "at": None}), 2.0)[0], "good")
        self.assertEqual(score.verdict(score.together([met, dict(answer(2.5), round=None)], 2.0), 2.0)[0], "unknown")  # (the lower one stands)
        self.assertEqual(score.not_twice(score.at_met(met), text), [])  # (said once)
        self.assertEqual(len(score.at_met(dict(met, round={"safety": 3.8, "at": None}))), 1)
        self.assertEqual(score.at_met(dict(met, round={"safety": 4.0, "at": None})), [])
        note = score.at_corner([20, 11, 20])
        self.assertEqual(score.not_twice(["x", note], score.verdict(answer(2.9, 2.9), 2.0)[1]), ["x"])  # (said once)
        self.assertEqual(score.not_twice(["x", note], score.verdict(answer(3.1, 3.1), 2.0)[1]), ["x", note])
        coarse = dict(answer(2.6), own={"safety": 2.95, "at": [20, 11, 20]})
        self.assertIn("may be the weakest place (safety factor 2.95 there with this mesh, wanted 2)", score.verdict(coarse, 2.0)[1])
        self.assertEqual(score.verdict(coarse, 2.0)[0], "unknown")
        self.assertEqual(score.verdict(dict(coarse, own={"safety": 3.05, "at": [20, 11, 20]}), 2.0)[0], "good")
        self.assertEqual(score.verdict(score.together([coarse, answer(2.5)], 2.0), 2.0)[0], "unknown")  # (the lowest that a mesh saw stands)
        self.assertFalse(score.once_more([answer(2.4, 2.4)], 2.0))  # (another mesh would settle nothing)

    def test_the_check_and_the_estimate_disagree(self):
        near = {"safety": 9.15, "movement": 0.0228}
        self.assertEqual(score.disagree(near, {"safety": 9.16, "movement": 0.0237}), "")
        self.assertEqual(score.disagree(near, {"safety": None, "movement": 0.0237}), "")
        self.assertFalse(score.damaged(near, {"safety": 9.16, "movement": 0.0237}))
        cut, fine = {"safety": 0.23, "movement": 1.254}, {"safety": 3.0, "movement": 0.07}
        self.assertTrue(score.damaged(cut, fine))
        self.assertIn("movement 1.25 mm, estimated 0.07 mm", score.disagree(cut, fine))
        # an L bracket's sharp inside corner, 2026-12-23: the same movement, less than half the safety factor
        corner = {"safety": 1.85, "movement": 0.0551, "at": [20.0, 10.98, 20.0]}
        said = score.disagree(corner, {"safety": 4.19, "movement": 0.0554})
        self.assertFalse(score.damaged(corner, {"safety": 4.19, "movement": 0.0554}))
        self.assertIn("at 20, 11, 20", said)
        self.assertNotIn("cut through", said)
        self.assertNotIn("fillet", said)
        sharp = score.disagree(corner, {"safety": 4.19, "movement": 0.0554}, True)
        self.assertIn("sharp inside corner of the part itself (at 20, 11, 20 mm): the stress there has no final value, every finer mesh finds a higher one. A fillet", sharp)
        self.assertEqual(score.disagree({"safety": 15.0, "movement": 1}, {"safety": 60.0, "movement": 1}), "")
        self.assertIn("stronger", score.disagree({"safety": 9, "movement": 1}, {"safety": 3, "movement": 1}))
        # the careful bound of a crease is no part of the estimate: the number without it is compared
        thin = {"safety": 0.933, "surely": 1.827, "movement": 1, "at": [95.3, 9.69, 25.4]}
        self.assertEqual(score.disagree(thin, {"safety": 2.14, "movement": 1}), "")
        said = score.disagree(dict(thin, surely=1.0), {"safety": 2.14, "movement": 1})
        self.assertIn("(safety factor 1, estimated 2.14). The check counts.", said)
        self.assertEqual(score.finer(score.options({"detail": "coarse"})), "medium")
        self.assertIsNone(score.finer(score.options({"detail": "fine"})))
        self.assertEqual(score.advice(0.12, {"safety": 0.2}, {"safety": 15}, 2, detail="medium")["detail"], "medium")

    def test_a_rib_thinner_than_promised_is_said(self):
        self.assertIn("only 0.93 mm (at 53.6, 19.5, 31.2 mm)", score.too_thin(0.932, (53.615, 19.534, 31.203), 5.0))
        self.assertEqual(score.too_thin(4.0, (0, 0, 0), 5.0), "")
        self.assertEqual(score.too_thin(None, (0, 0, 0), 5.0), "")

    def test_a_crease_that_the_mesh_cannot_see(self):
        """Free5's 40.52 g: 2.315 at one corner, and 1.579 on the next mesh at another whose elements had been too long (2026-12-24)."""
        def answer(least, safety=2.6):
            return {"safety": safety, "movement": 0.1, "cases": [{"safety": safety, "rough": False, "least": least}, {"safety": safety, "rough": False, "least": None}]}

        self.assertTrue(score.once_more([answer(3.75, 4.1)], 2.0))  # (elements too long show 0.54 of the stress at least: 3.8 may be 2.05)
        self.assertFalse(score.once_more([answer(3.85, 4.1)], 2.0))
        self.assertFalse(score.once_more([answer(None, 4.1)], 2.0))
        # (the second mesh still cannot see one: a third)
        self.assertTrue(score.once_more([answer(2.95), answer(2.95)], 2.0))
        self.assertFalse(score.once_more([answer(2.95), answer(None)], 2.0))
        # (nothing but such a crease is left after the last planned one: a fourth for it alone, and then no more)
        self.assertTrue(score.once_more([answer(2.95)] * 3, 2.0))
        self.assertFalse(score.once_more([answer(2.95)] * 4, 2.0))
        self.assertEqual(score.verdict(score.together([answer(2.95)] * 3 + [answer(None)], 2.0), 2.0)[0], score.GOOD)
        for failed, end in ((None, "to rule it out."), ("no room.", "to rule it out: no room.")):
            state, text = score.verdict(score.together([answer(2.95)] * 4, 2.0, 0.0, failed), 2.0)
            self.assertEqual((state, text), (score.UNKNOWN, "The check is settled at safety factor 2.6 (wanted 2), but a small inside corner "
                                             "elsewhere is still measured too coarsely " + end))
            self.assertEqual(score.tone({"state": state, "text": text}), "amber")
        # (what else is not settled is no reason for it: still falling, a mean from long elements, a corner the person drew, too weak on one)
        falling = [dict(answer(2.95), safety=s, cases=[{"safety": s, "least": 2.95}]) for s in (2.6, 2.3, 2.05)]
        rough = [dict(answer(2.95), cases=[{"safety": 2.6, "long": True, "rough": True, "least": 2.95}])] * 3
        own = [dict(answer(2.95), own={"safety": 2.7, "at": (0.0, 0.0, 0.0)}), answer(2.95), answer(2.95)]
        once = [dict(answer(2.95), safety=1.9), answer(2.95), answer(2.95)]
        for name, answers in (("falling", falling), ("rough", rough), ("own", own), ("once too weak", once)):
            with self.subTest(name):
                self.assertFalse(score.once_more(answers, 2.0))
                self.assertNotEqual(score.verdict(score.together(answers, 2.0), 2.0)[0], score.GOOD)

    def test_a_crease_beside_the_limit(self):
        """Free6's, on three meshes: 3.781, 3.810 and 3.799 where 1.9 x 2 decides (2026-12-24)."""
        def answer(least, safety=2.6):
            return {"safety": safety, "movement": 0.1, "cases": [{"safety": safety, "rough": False, "least": least}]}

        for least, decides in ((1.88, True), (1.95, False), (2.1, False)):
            self.assertEqual(score.once_more([answer(2.0 * least, 4.1)], 2.0), decides, least)
            self.assertEqual(score.once_more([answer(2.0 * least)] * 3, 2.0), decides, least)
            self.assertLess(least, score.WATCH)  # (all of them get shorter elements on a next mesh)
        self.assertEqual(score.verdict(score.together([answer(2.95), answer(None)], 2.0), 2.0)[0], score.GOOD)

    def test_between_two_numbers_from_a_coarse_mesh(self):
        """Free5's: 1.80 with its factor, 2.53 by the mean, elements of 2.23 mm; finer, the mean itself fails (2026-12-24)."""
        def answer(rough, surely=2.53):
            return {"safety": 1.8, "surely": surely, "open": "two faces of the new skin meet there", "movement": 0.1, "cases": [{"safety": 1.8, "rough": rough, "least": None}]}

        self.assertEqual(score.verdict(answer(True), 2.0)[0], score.UNKNOWN)
        self.assertTrue(score.once_more([answer(True)], 2.0))
        self.assertFalse(score.once_more([answer(False)], 2.0))
        self.assertFalse(score.once_more([answer(True, 1.9)], 2.0))  # (a miss stays a miss)
        self.assertFalse(score.once_more([answer(True), answer(True)], 2.0))
        # (still too long at the very place whose number it is: a third mesh, no fourth. A bracket's: 1.10, then between 0.88 and 1.11)
        long = dict(answer(True), cases=[{"safety": 1.8, "rough": True, "long": True, "least": None}])
        self.assertEqual([score.once_more([answer(True)] + [long] * n, 2.0) for n in (1, 2, 3)], [True, False, False])
        self.assertEqual(score.verdict(score.together([answer(True), long, long], 2.0), 2.0)[0], score.UNKNOWN)

    # (degrees a crease turns, its wider face against the thickness, how many times its mean the true stress was at most), 2026-12-24: elements
    # shorter than 0.3 of the narrower face; against the round one of the same area, single corners against the one through the corner
    MEASURED = {
        "arcs": ((5, 0.04, 0.984), (10, 0.03, 0.947), (10, 0.09, 0.951), (10, 0.17, 0.944), (15, 0.05, 0.946), (15, 0.13, 0.923),
            (15, 0.26, 0.941), (22.5, 0.22, 0.885), (22.5, 0.43, 0.92), (22.5, 0.78, 0.967), (25, 0.09, 0.945), (25, 0.22, 0.968),
            (25, 0.43, 0.979), (30, 0.83, 1.06), (31.2, 0.78, 1.033), (35, 0.78, 1.092), (40, 0.14, 0.868), (40, 0.34, 1.012),
            (40, 0.68, 1.108), (45, 0.15, 0.838), (45, 0.38, 0.87), (45, 0.46, 0.892), (45, 0.77, 1.102), (50, 0.68, 1.197),
            (60, 0.2, 0.914), (60, 0.5, 0.934), (60, 1, 1.038), (61.2, 0.86, 1.539), (62.5, 0.23, 1.336), (62.5, 0.34, 1.337),
            (62.5, 0.57, 1.42), (62.5, 0.92, 1.544), (65, 0.26, 1.303), (65, 0.39, 1.336), (65, 0.54, 0.964), (65, 0.77, 1.488),
            (65, 0.86, 1.04), (65, 0.9, 1.554), (67.5, 0.28, 1.375), (67.5, 0.42, 1.418), (67.5, 0.71, 1.533), (67.5, 0.85, 1.62),
            (67.5, 0.99, 1.695), (70, 0.23, 0.966), (70, 0.34, 0.969), (70, 0.69, 1.024), (70, 0.92, 1.062), (90, 0.71, 1.277),
            (90, 0.99, 1.301)),
        "holes": ((30, 0.26, 0.96), (36, 0.8, 1.074), (40, 0.34, 1.048), (45, 0.38, 1.067), (45, 0.61, 1.103), (45, 0.77, 1.15), (60, 0.3, 1.4),
            (60, 0.5, 1.354), (60, 0.8, 1.438), (60, 1.3, 1.591), (72, 0.35, 1.924), (72, 0.59, 1.937), (72, 0.82, 2.036),
            (72, 0.94, 2.066), (90, 0.28, 1.817), (90, 0.42, 1.858), (90, 0.71, 1.873), (90, 0.85, 1.903), (90, 0.99, 1.906),
            (90, 1.41, 1.986)),
        "alone": ((45, 0.15, 0.873), (45, 0.2, 0.969), (45, 0.24, 1.186), (45, 0.38, 0.86), (45, 0.5, 1.005), (45, 0.61, 1.268),
            (45, 0.77, 0.962), (45, 1, 1.094), (45, 1.22, 1.462), (60, 0.2, 0.994), (60, 0.24, 0.982), (60, 0.28, 1.117),
            (60, 0.5, 1.059), (60, 0.61, 1.017), (60, 0.71, 1.232), (60, 1, 1.142), (60, 1.22, 1.129), (60, 1.41, 1.463),
            (75, 0.24, 1.037), (75, 0.28, 1.139), (75, 0.32, 1.157), (75, 0.61, 1.111), (75, 0.71, 1.144), (75, 0.79, 1.266),
            (75, 1.22, 1.227), (75, 1.41, 1.348), (75, 1.59, 1.514), (90, 0.28, 1.189), (90, 0.32, 1.206), (90, 0.35, 1.272),
            (90, 0.42, 1.183), (90, 0.71, 1.277), (90, 0.79, 1.257), (90, 0.85, 1.262), (90, 0.87, 1.42), (90, 0.99, 1.301),
            (90, 1.41, 1.437), (90, 1.59, 1.473), (90, 1.73, 1.748)),
    }

    def test_what_a_crease_counts_with(self):
        for name, points in self.MEASURED.items():
            for turn, wide, needed in points:
                self.assertGreaterEqual(score.times(turn, wide), needed, (name, turn, wide))
                if name == "alone":
                    self.assertGreaterEqual(score.times(turn, wide, True), needed, (name, turn, wide))
        self.assertEqual([round(score.times(t), 3) for t in (8, 30, 45, 60, 72, 90)], [1.0, 1.0, 1.2, 1.45, 2.0, 2.0])
        self.assertEqual([round(score.times(t, 9.0, True), 3) for t in (30, 45, 60, 75, 90, 150)], [1.0, 1.5, 1.5, 1.55, 1.75, 1.75])
        for turn in range(1, 180):  # (no step: a body a little heavier gets no other number)
            for wide in (0.0, 0.7, 2.0):
                for alone in (False, True):
                    self.assertLessEqual(score.times(turn, wide, True), score.times(turn, wide))
                    self.assertTrue(0.0 <= score.times(turn + 1.0, wide, alone) - score.times(turn, wide, alone) < 0.05, (turn, wide, alone))

    def test_a_load_case_that_falls_behind_a_steady_one(self):
        def answer(*values):
            return {"safety": min(values), "movement": 0.1, "cases": [{"id": str(k), "safety": v, "movement": 0.1} for k, v in enumerate(values)]}

        two = [answer(2.2, 3.4), answer(2.19, 2.2)]
        self.assertTrue(score.once_more(two, 2.0))
        said = score.verdict(score.together(two, 2.0), 2.0)
        self.assertEqual(said[0], "unknown")
        self.assertIn("(the last time by 55 %)", said[1])
        self.assertEqual(score.verdict(score.together(two + [answer(2.18, 1.5)], 2.0), 2.0)[0], "weak")
        self.assertEqual(score.verdict(score.together(two + [answer(2.18, 2.19)], 2.0), 2.0)[0], "good")
        self.assertFalse(score.once_more([answer(2.2, 9.0), answer(2.19, 5.0)], 2.0))  # (it could fall as much again)

    def test_too_weak_is_said_by_what_is_certain(self):
        def said(safety, surely, movement=0.0):
            return score.verdict({"safety": safety, "surely": surely, "open": "a doubt", "movement": 0.1}, 2.0, movement)

        self.assertEqual(said(0.899, 1.735), ("weak", "Weaker than you asked for: the safety factor is between 0.899 and 1.73, wanted 2."))
        self.assertEqual(said(0.4, 0.9)[1], "Too weak: it bends for good or breaks under these loads (safety factor 0.9).")
        self.assertEqual(said(1.5, 1.5), ("weak", "Weaker than you asked for: safety factor 1.5, wanted 2."))
        self.assertEqual(said(1.5, 2.2)[0], "unknown")
        self.assertIn("moves too far", said(1.5, 2.2, 0.05)[1])
        self.assertEqual(score.outcome({"state": "weak", "new": {"safety": 1.5, "surely": 2.2}, "wanted": 2.0}), score.MOVES)

    def _loop(self, answers, original=None, **opts):
        """"Lightest" with made-up answers for its tries: (the asks, the number of the kept one, the rows)."""
        opts, asked, rows = dict({"safety": 2.0, "movement": 0.0}, **opts), [1.0], []
        for part, found in answers:
            rows.append({"part": part, "found": found, "asked": asked[-1], "allowed": 0.0})
            more = score.next_try(rows, original or {"safety": 9.0, "movement": 0.02}, opts)
            if more is None:
                break
            asked.append(asked[-1] * more[0])
        return asked, score.best_try(rows, opts), rows

    def test_the_lightest_that_jumps(self):
        def answer(safety, surely=None, **more):
            return dict({"safety": safety, "surely": surely or safety, "open": "a doubt" if surely else "", "movement": 0.05}, **more)

        # numbers that jump from shape to shape: more than three tries, each asked for more than what was missing
        asked, best, rows = self._loop([(0.2, answer(1.7)), (0.22, answer(1.9, 2.3)), (0.24, answer(1.88, 2.33)), (0.27, answer(2.2)), (0.3, answer(3.0))])
        self.assertEqual((len(rows), best), (4, 3))
        times = 1.0
        for got, more in zip(asked, (1.0, 2 / 1.7 * 1.05, 2 / 1.9 * 1.05, 2 / 1.88 * 1.05)):  # (only its careful margin missed: no further than that)
            times *= more
            self.assertAlmostEqual(got, times)
        # none does: five at most, and the one nearest to it stays, not the last
        _asked, best, rows = self._loop([(0.2, answer(1.7)), (0.22, answer(1.95)), (0.24, answer(1.8)), (0.25, answer(1.7)), (0.26, answer(1.75)), (0.3, answer(2.4))])
        self.assertEqual((len(rows), best), (5, 1))
        said = score.none_enough(5, 0.22, answer(1.95), {"safety": 9.0}, {"safety": 2.0, "movement": 0.0})
        self.assertEqual(said, "This is the best of 5 tries. Most likely enough: the stiffest part at 30 % of the weight or a safety factor of 2.3 typed in "
                               "Shape Criteria.")
        self.assertEqual(score.none_enough(5, 0.98, answer(1.95), {"safety": 2.1}, {"safety": 2.0, "movement": 0.0}), "This is the best of 5 tries.")
        self.assertNotIn("typed", score.none_enough(3, 0.22, answer(1.2), {"safety": 9.0}, {"safety": 2.0, "movement": 0.0}))
        # far too weak after three: no more, unless only a bound stands in the way
        self.assertEqual(len(self._loop([(0.2, answer(s)) for s in (0.9, 1.0, 1.2, 1.3)])[2]), 3)
        self.assertEqual(len(self._loop([(0.2, answer(1.2, 2.4))] * 5)[2]), 5)
        # a pass that nobody could check, or that still got worse: another shape; a sharp corner of the part itself: no shape cures it
        self.assertEqual(self._loop([(0.2, answer(2.4, once="too long")), (0.21, answer(2.5))])[1:][0], 1)
        self.assertEqual(self._loop([(0.2, answer(2.2, rising="8")), (0.21, answer(2.3))])[1:][0], 1)
        self.assertEqual(len(self._loop([(0.2, answer(2.4, sharp={"safety": 2.4, "at": [1, 2, 3]}))] * 3)[2]), 1)
        # the first that is strong enough, the original too weak, no answer at all: no other try
        self.assertEqual(len(self._loop([(0.2, answer(2.1))] * 3)[2]), 1)
        self.assertEqual(len(self._loop([(0.2, answer(1.5))] * 3, {"safety": 1.8, "movement": 0.02})[2]), 1)
        self.assertEqual(self._loop([(0.2, None)] * 3)[1], 0)
        self.assertEqual(self._loop([(0.2, answer(1.9)), (0.25, None)])[1], 0)
        # too far: the movement decides which one is nearest
        near = self._loop([(0.2, answer(3.0, movement=0.08)), (0.25, answer(2.5, movement=0.06)), (0.27, answer(2.6, movement=0.055)), (0.3, answer(2.6, movement=0.07)),
                           (0.3, answer(2.6, movement=0.07))], movement=0.05)
        self.assertEqual((near[1], len(near[2])), (2, 5))

    def test_the_same_body_once_more(self):
        opts, whole = {"safety": 2.0, "movement": 0.0}, {"safety": 9.0, "movement": 0.02}

        def row(part, safety, asked, same=False):
            return {"part": part, "found": {"safety": safety, "surely": safety, "open": "", "movement": 0.05}, "asked": asked, "allowed": 0.0, "same": same}

        weak, best = row(0.2, 1.5, 1.0), row(0.4, 4.0, 1.5)
        self.assertIsNotNone(score.next_try([weak, best], whole, opts))
        self.assertIsNone(score.next_try([weak, best, row(0.4, 4.0, 1.2, True)], whole, opts))  # (no lighter one is to be had)
        self.assertGreater(score.next_try([weak, row(0.2, 1.5, 1.5, True)], whole, opts)[0], 1.3)  # (asked for clearly more, once)
        self.assertIsNone(score.next_try([weak, row(0.2, 1.5, 1.5, True), row(0.2, 1.5, 2.2, True)], whole, opts))

    def test_the_lightest_leaves_no_wide_gap(self):
        def answer(safety, surely=None):
            return {"safety": safety, "surely": surely or safety, "open": "a doubt" if surely else "", "movement": 0.05}

        # a cantilever, 24 December 2026: 27.9 % just missed, 39.4 % had more than twice what was asked
        start = [(0.178, answer(1.5)), (0.254, answer(1.73, 2.03)), (0.279, answer(1.85, 3.06)), (0.394, answer(4.51))]
        asked, best, rows = self._loop(start + [(0.31, answer(2.3))] * 3)
        self.assertEqual((len(rows), best), (5, 4))
        self.assertTrue(asked[2] < asked[4] < asked[3], asked)
        self.assertLess(math.log(asked[4] / asked[2]), 0.5 * math.log(asked[3] / asked[2]))  # (nearer to the one that nearly held)
        # it does not hold either: between that one and the heavy one, and then no more
        asked, best, rows = self._loop(start + [(0.30, answer(1.9)), (0.33, answer(1.95)), (0.34, answer(2.2))])
        self.assertEqual((len(rows), best), (6, 3))
        self.assertTrue(asked[4] < asked[5] < asked[3], asked)
        asked, best, rows = self._loop(start + [(0.30, answer(1.9)), (0.33, answer(2.2))] * 2)
        self.assertEqual((len(rows), best), (6, 5))
        # nothing to win: not much heavier than the one that missed, or not much to spare
        self.assertEqual(len(self._loop([(0.2, answer(1.7)), (0.24, answer(3.4)), (0.21, answer(2.1))])[2]), 2)
        self.assertEqual(len(self._loop([(0.2, answer(1.7)), (0.3, answer(2.9)), (0.21, answer(2.1))])[2]), 2)
        self.assertEqual(len(self._loop([(0.2, answer(4.0)), (0.1, answer(2.1))])[2]), 1)

    def test_a_narrow_pass_is_checked_again(self):
        first = {"safety": 2.0015, "movement": 0.0517, "notes": ["a"], "element": 0.0}
        self.assertTrue(score.near_limit(first, 2.0))
        self.assertFalse(score.near_limit(dict(first, safety=1.9), 2.0))  # (too weak already)
        self.assertTrue(score.near_limit(dict(first, safety=3.9), 2.0))
        self.assertFalse(score.near_limit(dict(first, safety=4.1), 2.0))
        self.assertTrue(score.near_limit(dict(first, safety=4.1), 2.0, 0.052))
        self.assertFalse(score.near_limit(None, 2.0))
        both = score.together([first, {"safety": 1.804, "movement": 0.0515, "notes": ["b"], "element": 2.5}], 2.0)
        self.assertEqual((both["safety"], both["movement"], both["element"]), (1.804, 0.0517, 2.5))
        self.assertIn("2, and 1.8 with a finer mesh", both["notes"][0])
        self.assertEqual(score.verdict(both, 2.0)[0], score.WEAK)
        self.assertEqual(score.together([first, dict(first, safety=2.3)], 2.0)["safety"], 2.0015)
        said = score.in_units("The ribs are 5 mm thick (at 20, 25.4, -20 mm); elements of 5 and 3 mm; 35 %, 120 N mm.", "in", 25.4)
        self.assertEqual(said, "The ribs are 0.197 in thick (at 0.787, 1, -0.787 in); elements of 0.197 and 0.118 in; 35 %, 120 N mm.")
        self.assertEqual(score.hollow(0), "")
        self.assertIn("a closed hollow inside", score.hollow(1))
        self.assertIn("2 closed hollows inside", score.hollow(2))
        state, text = score.verdict(dict(first, once="No mesh."), 2.0)  # (the second check failed: no green)
        self.assertEqual(state, score.UNKNOWN)
        self.assertEqual(text, "Close to the limit: safety factor 2, wanted 2, and it could not be checked on a finer mesh: No mesh.")
        self.assertEqual(score.tone({"state": state, "text": text}), "amber")
        self.assertEqual(score.tone({"state": state, "text": "The check does not agree"}), "red")
        self.assertEqual(score.verdict(dict(first, safety=1.5, once=""), 2.0)[0], score.WEAK)

    def test_a_narrow_pass_has_to_settle(self):
        def mesh(safety, movement=0.05):
            return {"safety": safety, "movement": movement, "notes": ["m%g" % safety]}

        self.assertFalse(score.once_more([mesh(4.1)], 2.0))  # (plenty of room: one mesh)
        self.assertFalse(score.once_more([mesh(1.9)], 2.0))
        self.assertTrue(score.once_more([mesh(2.4)], 2.0))
        self.assertFalse(score.once_more([mesh(2.4), mesh(2.3)], 2.0))  # (4 % worse, 15 % left)
        self.assertFalse(score.once_more([mesh(2.1), mesh(2.2)], 2.0))
        self.assertFalse(score.once_more([mesh(2.4), mesh(1.99)], 2.0))
        rising = [mesh(2.43), mesh(2.19)]  # (11 % worse, 9.5 % left)
        self.assertTrue(score.once_more(rising, 2.0))
        # the third mesh settles it: green, the lowest counts
        out = score.together(rising + [mesh(2.17)], 2.0)
        self.assertEqual((out["safety"], score.verdict(out, 2.0)[0]), (2.17, score.GOOD))
        self.assertIn("made 3 times, each time with a finer mesh: safety factor 2.43, 2.19 and 2.17. The lowest one counts.", out["notes"][0])
        # it goes on rising: no pass, amber, with the reason
        out = score.together(rising + [mesh(2.05)], 2.0)
        state, text = score.verdict(out, 2.0)
        self.assertEqual((state, score.tone({"state": state, "text": text})), (score.UNKNOWN, "amber"))
        self.assertEqual(text, "Close to the limit: safety factor 2.05, wanted 2, and it still got worse with every finer mesh (the last time by 6.8 %).")
        self.assertFalse(score.once_more(rising + [mesh(2.05)], 2.0))  # (three meshes at most)
        # too weak on the third: too weak
        self.assertEqual(score.verdict(score.together(rising + [mesh(1.97)], 2.0), 2.0)[0], score.WEAK)
        # no third mesh: amber, with its reason
        state, text = score.verdict(score.together(rising, 2.0, failed="It did not get finer."), 2.0)
        self.assertEqual((state, text), (score.UNKNOWN, "Close to the limit: safety factor 2.19, wanted 2, and it could not be checked on a finer mesh: It did not get finer."))
        # elements too long for the crease it comes from: checked again from further away
        self.assertTrue(score.once_more([dict(mesh(2.9), rough=True)], 2.0))
        self.assertFalse(score.once_more([dict(mesh(4.1), rough=True)], 2.0))
        # the number has no settled value there: a narrow pass is none, a wide one is
        steep = dict(mesh(1.7), surely=3.4, open="an inside corner of 100 degrees")
        state, text = score.verdict(score.together([steep], 2.0), 2.0)
        self.assertEqual((state, score.tone({"state": state, "text": text})), (score.UNKNOWN, "amber"))
        self.assertEqual(text, "Close to the limit: the safety factor is somewhere between 1.7 and 3.4, wanted 2. The stress there has no "
                         "settled value: an inside corner of 100 degrees.")
        self.assertEqual(score.verdict(dict(steep, safety=2.1), 2.0)[0], score.GOOD)  # (even the careful number passes)
        self.assertEqual(score.verdict(dict(steep, surely=1.9), 2.0)[0], score.WEAK)
        self.assertTrue(score.only_by_a_bound(steep, 2.0))
        for other, wanted, movement in ((dict(steep, safety=2.1), 2.0, 0.0), (dict(steep, surely=1.9), 2.0, 0.0), (mesh(1.7), 2.0, 0.0), (steep, 2.0, 1e-6)):
            self.assertFalse(score.only_by_a_bound(other, wanted, movement))
        crease = {"safety": 1.7, "at": [1, 2, 3], "stress": 120.0, "peak": 246.0, "open": ""}
        self.assertEqual(score.at_crease({"safety": 1.7, "cases": [crease]}), [
            "The highest stress is in a crease between two flat faces of the new skin (at 1, 2, 3 mm). One point there says 246 MPa, but the finer "
            "the mesh, the higher that number: the shape is rounder than its flat faces. So the mean around that place counts, 120 MPa. That is cautious: up "
            "to a quarter too high."])
        self.assertIn("a careful number, 120 MPa. A fillet there helps.", score.at_crease({"safety": 1.7, "cases": [dict(crease, open="an inside corner of 100 degrees")]})[0])
        self.assertEqual(score.at_crease({"safety": 1.7, "cases": [dict(crease, peak=None)]}), [])
        # a corner that an avoided body cut: that body is rounded, not the skin; and it is said once
        avoided = {"safety": 1.7, "cases": [dict(crease, open="an inside corner of 90 degrees", cut=True)], "cut": {"safety": 1.8, "at": None}}
        said = score.at_crease(avoided) + score.at_cut(avoided)
        self.assertEqual(len(said), 1)
        self.assertIn("that a body to be kept free, or the edge of the space, cut into the part", said[0])
        self.assertIn(score.CUT_FILLET, said[0])
        # the same for a limit on the movement
        self.assertTrue(score.once_more([mesh(5, 0.0480), mesh(5, 0.0492)], 2.0, 0.05))
        self.assertFalse(score.once_more([mesh(5, 0.0480), mesh(5, 0.0481)], 2.0, 0.05))

    def test_a_weight_between(self):
        weak, good = {"part": 0.35, "safety": 1.53, "movement": 0.07}, {"part": 0.55, "safety": 3.8, "movement": 0.04}
        said = score.between([weak], 0.55, good, 2.0)
        self.assertEqual(said, {"percent": 45, "text": "Try 45 % of the weight: 35 % was too little, 55 % is stronger than it has to be."})
        self.assertEqual(score.between([good], 0.35, weak, 2.0), said)  # (the other way round)
        self.assertIsNone(score.between([], 0.55, good, 2.0))
        self.assertIsNone(score.between([weak], 0.45, {"safety": 2.4, "movement": 0.05}, 2.0))  # (that is what was asked for)
        self.assertIsNone(score.between([weak, {"part": 0.45, "safety": 2.4, "movement": 0.05}], 0.55, good, 2.0))
        self.assertIsNone(score.between([dict(weak, part=0.52)], 0.55, good, 2.0))  # (nothing between)
        self.assertEqual(score.between([weak], 0.55, good, 2.0, movement=0.06), said["percent"] and said)
        self.assertIsNone(score.between([weak], 0.55, None, 2.0))

    def test_advice(self):
        self.assertEqual(score.advice(0.3, {"safety": 1.5}, {"safety": 5}, 2)["percent"], 45)
        self.assertEqual(score.advice(0.3, {"safety": 1.99}, {"safety": 5}, 2)["percent"], 35)
        self.assertIsNone(score.advice(0.3, {"safety": 1.5}, {"safety": 1.7}, 2)["percent"])
        self.assertIsNone(score.advice(0.95, {"safety": 1.0}, {"safety": 2.1}, 2)["percent"])
        # 2.51 at 72 %, 5.52 whole, 4 wanted: something in between does it
        self.assertEqual(score.advice(0.72, {"safety": 2.51}, {"safety": 5.52}, 4)["percent"], 90)
        far = score.advice(0.35, {"safety": 9, "movement": 0.02}, {"safety": 15, "movement": 0.002}, 2, movement=0.01)
        self.assertEqual(far["percent"], 80)  # (twice as far as allowed: about twice the material)
        far = score.advice(0.35, {"safety": 9, "movement": 0.02}, {"safety": 15, "movement": 0.002}, 2, movement=0.005)
        self.assertEqual(far["percent"], 60)  # (between the two known: 1 / 0.02, 1 / 0.002)
        far = score.advice(0.35, {"safety": 9, "movement": 0.02}, {"safety": 15, "movement": 0.004}, 2, movement=0.003)
        self.assertIn("moves too far as it is (0.004 mm, allowed 0.003 mm)", far["text"])
        self.assertIn("stiffest", score.advice(0.3, {"safety": 1.5}, {"safety": 5}, 2, "light")["text"])

    def test_headlines(self):
        self.assertEqual(rules.headline("shape_optimization", {}), ("none", "", []))
        done = {"shape": {"state": "weak", "text": "Weaker.", "part": 0.3, "new": {"mass": 0.03, "safety": 1.5},
                          "original": {"mass": 0.1}, "advice": {"text": "Try again."}}}
        state, head, rest = rules.headline("shape_optimization", done)
        self.assertEqual((state, head, rest[-1]), ("below", "Weaker.", "Try again."))
        self.assertIn("too weak", rules.short_headline("shape_optimization", done)[1])
        self.assertIn("(30 g of 100 g)", rest[0])
        done["shape"].update(wanted=1.5, imperial=True)  # (strong enough, so it is the movement)
        self.assertTrue(rules.short_headline("shape_optimization", done)[1].endswith("safety factor 1.5, but it moves too far"))
        self.assertIn("(1.06 oz of 3.53 oz)", rules.headline("shape_optimization", done)[2][0])
        done["shape"].update(state="unknown")
        state, text = rules.short_headline("shape_optimization", done)
        self.assertEqual(state, "doubt")
        self.assertTrue(text.endswith("do not rely on it yet"))


class Items(unittest.TestCase):
    def test_region(self):
        self.assertEqual(core.check("preserve", "region", {}, [("faces", "plane")]), [])
        self.assertIn("Box, Cylinder", core.check("preserve", "region", {}, [("edges", None)])[0])
        self.assertEqual(core.check("preserve", "region", {"shape": "sphere"}, [("vertices", None)]), [])
        self.assertTrue(core.check("preserve", "region", {"depth": -1.0}, [("faces", "plane")]))
        self.assertIn("3 mm deep", core.describe("preserve", "region", {"depth": 3.0}))

    def test_only_here(self):
        self.assertTrue(rules.refused_item("static_stress", "preserve", "preserve"))
        self.assertEqual(rules.refused_item("shape_optimization", "preserve", "preserve"), "")
        self.assertTrue(rules.refuses("shape_optimization", "Fission180_SimBoltConnector"))
        self.assertEqual(rules.refuses("shape_optimization", "Fission180_SimLoads"), "")


@unittest.skipIf(np is None, "needs SciPy")
class Cubes(unittest.TestCase):
    def setUp(self):
        from fission180 import voxel_core

        self.grid = voxel_core.Grid((0, 0, 0), 1.0, (10, 6, 4))
        self.solid = np.ones(self.grid.shape, bool)

    def test_forces_keep_sum_and_moment(self):
        rng = np.random.default_rng(1)
        points = np.column_stack([np.full(50, 10.0), rng.uniform(0, 6, 50), rng.uniform(0, 4, 50)])
        forces = rng.normal(size=(50, 3))
        nodes, out = score.Snapper(self.grid, self.solid).forces(points, forces)
        places = self.grid.nodes()[nodes]
        np.testing.assert_allclose(out.sum(0), forces.sum(0), atol=1e-9)
        np.testing.assert_allclose(np.cross(places, out).sum(0), np.cross(points, forces).sum(0), atol=1e-9)
        self.assertTrue((places[:, 0] >= 9).all())

    def test_a_split_triangle_keeps_its_area(self):
        middles, areas, normals = score.split_triangles([(0, 0, 0), (6, 0, 0), (0, 4, 0)], [(0, 1, 2)], 1.0)
        self.assertAlmostEqual(areas.sum(), 12.0)
        np.testing.assert_allclose((middles * areas[:, None]).sum(0) / 12.0, (2, 4 / 3.0, 0), atol=1e-9)
        np.testing.assert_allclose(normals, np.tile((0, 0, 1.0), (len(normals), 1)))

    def test_regions(self):
        ball = {"shape": "sphere", "centre": (5, 3, 2), "radius": 2.0}
        self.assertAlmostEqual(score.cells_in(self.grid, self.solid, ball).sum(), 32, delta=4)
        tube = {"shape": "cylinder", "centre": (5, 3, 2), "axes": np.eye(3), "radius": 1.5, "length": 2.0}
        cells = np.argwhere(score.cells_in(self.grid, self.solid, tube))
        self.assertEqual(set(cells[:, 2]), {1, 2})
        near = score.cells_near(self.grid, self.solid, [(0, y + 0.5, z + 0.5) for y in range(6) for z in range(4)], 2.0)
        self.assertEqual(near.sum(), 2 * 6 * 4)
        thin = score.cells_near(self.grid, self.solid, [(0, y + 0.5, z + 0.5) for y in range(6) for z in range(4)], 0.1)
        self.assertEqual(np.argwhere(thin)[:, 0].max(), 0)
        self.assertEqual(thin.sum(), 6 * 4)

    def test_a_region_smaller_than_a_cube_still_keeps_one(self):
        rng = np.random.default_rng(2)
        for _i in range(200):
            turn = np.linalg.qr(rng.normal(size=(3, 3)))[0]
            centre = rng.uniform((1, 1, 1), (9, 5, 3))
            for small in ({"shape": "sphere", "radius": 0.01}, {"shape": "cylinder", "radius": 0.01, "length": 0.01},
                          {"shape": "box", "sizes": [0.01, 0.01, 0.01]}):
                region, grown = score.at_least_a_cube(dict(small, centre=centre, axes=turn), 1.0)
                self.assertTrue(grown)
                self.assertTrue(score.cells_in(self.grid, self.solid, region).any(), region)
        same, grown = score.at_least_a_cube({"shape": "box", "centre": (5, 3, 2), "axes": np.eye(3), "sizes": [3.0, 3.0, 1.0]}, 1.0)
        self.assertEqual((same["sizes"], grown), ([3.0, 3.0, 1.0], False))

    def test_kept_mesh(self):
        points = np.array([(0, 0, 0), (1.5, 0, 0), (0, -2.25, 0), (0, 0, 1000.1234)])
        triangles = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2)]
        p, t, stress = score.unpack_mesh(score.pack_mesh(points, triangles, [1, 2, 3, 400]))
        np.testing.assert_allclose(p, points, atol=1e-4)
        np.testing.assert_array_equal(t, triangles)
        np.testing.assert_allclose(stress, [1, 2, 3, 400])
        with self.assertRaises(core.SimulationError):
            score.unpack_mesh("1:abc")


class Tools(unittest.TestCase):
    def test_the_ai_tools_know_the_same_words(self):
        from fission180 import simulation_core
        from fission180.ai.catalog import shape_tools as tools

        self.assertEqual((tools.KIND, tools.GOALS, tools.MAKES, tools.SIDES, tools.DETAILS),
                         (score.KIND, score.GOALS, score.MAKES, score.SIDES, tuple(score.DETAILS)))
        self.assertEqual(set(tools.shape()["properties"]) - {"mass_g"}, set(score.DEFAULTS) - {"mass", "target"})
        for key in tools.shape()["properties"]:
            self.assertIn(key, tools.SHORT)
        self.assertIn(tools.KIND, [row[0] for row in simulation_core.STUDY_TYPES])

    def test_claude_is_offered_it_when_people_are(self):
        import os

        from fission180 import simulation_core
        from fission180.ai import catalog
        from fission180.ai.catalog import shape_tools as tools

        if os.environ.get("FISSION180_TRY_SHAPE"):
            self.skipTest("switched on for its own checks")
        on = simulation_core.study_type_available(tools.KIND)
        self.assertEqual(tools.READY, on)
        for name in ("preserve_region", "create_optimized_body"):
            self.assertEqual(name in [t["name"] for t in catalog.TOOLS], on, name)
        self.assertEqual([t["name"] for t in catalog.TOOLS if tools.KIND in str(t)] != [], on)

    def test_a_wrong_criterion_is_refused(self):
        from fission180.ai import catalog
        from fission180.ai.catalog import shape_tools

        problems = []
        shape_tools.check_shape({"shape": {"percent": 400}}, problems)
        self.assertTrue(problems)
        if not shape_tools.READY:
            self.skipTest("study_settings has no shape while the study is grey")
        self.assertEqual(catalog.validate("study_settings", {"shape": {"percent": 35, "mirror": ["y"], "cube": 2.5}}), [])
        for wrong in ({"percent": 400}, {"weight": 3}, {"make": "cast"}, {"mirror": ["up"]}, {"safety": "high"}):
            self.assertTrue(catalog.validate("study_settings", {"shape": wrong}), wrong)


if __name__ == "__main__":
    unittest.main()
