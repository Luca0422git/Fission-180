# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_nonlinear_core: load curves, what materials do past their yield point, how far a solve
came, and the sentences."""

import math
import unittest

import numpy as np

from fission180 import simulation_core as core
from fission180 import simulation_nonlinear_core as nl
from fission180 import simulation_studies_core as rules

STAINLESS = {
    "youngs_mpa": 200000.0,
    "poisson": 0.3,
    "density": 7900.0,
    "yield_mpa": 190.0,
    "ultimate_mpa": 500.0,
    "ultimate_strain": 0.4,
}
PLAIN = {k: v for k, v in STAINLESS.items() if k != "ultimate_strain"}


class Curves(unittest.TestCase):
    def test_what_is_wrong_with_a_table(self):
        self.assertEqual(nl.curve_problem([[0, 0], [1, 1]]), "")
        for rows, word in (
            ([[0, 0]], "two rows"),
            ([], "two rows"),
            ([[0, 0], ["a", 1]], "two numbers"),
            ([[0, 0], [1]], "two numbers"),
            ([[0, 0], [0.5, 1], [0.5, 0]], "go up"),
            ([[-1, 0], [1, 1]], "starts at"),
            ([[0, 0], [1, float("inf")]], "infinite"),
            ([[0, 0], [1, 0]], "0 all the time"),
            ([[2, 0], [3, 1]], "after the study ends"),
            ([[k, k] for k in range(60)], "at most"),
        ):
            self.assertIn(word, nl.curve_problem(rows), rows)

    def test_share_between_and_outside_the_points(self):
        self.assertEqual([nl.share_at(nl.UNLOAD, t) for t in (-1, 0, 0.25, 0.5, 0.75, 1, 9)], [0, 0, 0.5, 1, 0.5, 0, 0])
        self.assertEqual(nl.share_at([[0.2, 3], [0.4, 5]], 0), 3)

    def test_a_load_turned_round_grows(self):
        down = ((0.0, 0.0), (1.0, -1.0))
        self.assertFalse(nl.falls(down, 0.2, 0.4))
        self.assertTrue(nl.falls(nl.UNLOAD, 0.5, 0.75))
        self.assertFalse(nl.falls(nl.UNLOAD, 0.0, 0.5))

    def test_a_bad_table_is_the_even_ramp(self):
        self.assertEqual(nl.curve_points("table", [[0, 0]]), nl.RAMP)
        self.assertEqual(nl.curve_points("table", [[0, 0], [1, 2]]), ((0.0, 0.0), (1.0, 2.0)))
        self.assertEqual(nl.curve_points("unload"), nl.UNLOAD)

    def test_results_at_even_steps_and_at_every_corner(self):
        self.assertEqual(nl.result_times(4), [0, 0.25, 0.5, 0.75, 1])
        self.assertEqual(nl.result_times(2, [((0, 0), (0.3, 1), (1, 0))]), [0, 0.3, 0.5, 1])
        self.assertEqual(len(nl.result_times(5000)), nl.MOST_RESULTS + 1)
        self.assertEqual(nl.result_times(0), [0, 1])

    def test_one_direction_of_a_node_on_two_curves_gets_their_sum(self):
        # (CalculiX refuses two *CLOAD of one direction with different amplitudes)
        before, step = nl.load_cards(
            [("A", nl.RAMP, {1: [2, 0, 0], 2: [0, 1, 0]}), ("B", nl.UNLOAD, {1: [4, 0, 3]})]
        )
        text = "\n".join(before + step)
        self.assertEqual(nl.amplitudes(text), {"SFOWN1": [(0, 0), (0.5, 5), (1, 2)]})
        self.assertIn("*CLOAD,AMPLITUDE=SFOWN1\n1,1,1", text)
        self.assertIn("*CLOAD,AMPLITUDE=A\n2,2,1", text)
        self.assertIn("*CLOAD,AMPLITUDE=B\n1,3,3", text)

    def test_loads_of_one_amplitude_are_read_back(self):
        text = "*NODE\n1,0,0,0\n*CLOAD,AMPLITUDE=A\n1,1,5\n*CLOAD,AMPLITUDE=B\n1,1,7\n*CLOAD\n1,2,1\n"
        self.assertEqual(core.inp_loads_at(text, {1}, "B"), {1: [7, 0, 0]})
        self.assertEqual(core.inp_loads_at(text, {1}), {1: [12, 1, 0]})


class Materials(unittest.TestCase):
    def test_from_the_card(self):
        self.assertEqual(nl.model_of(STAINLESS), "plastic")
        self.assertEqual(nl.model_of(dict(PLAIN, yield_mpa=None)), "elastic")
        self.assertEqual(nl.model_of({"youngs_mpa": 5.0, "poisson": 0.49, "yield_mpa": 20.0}), "neo_hooke")
        self.assertEqual(nl.model_of(STAINLESS, {"model": "elastic"}), "elastic")
        self.assertEqual(nl.model_of(STAINLESS, {"model": "nonsense"}), "plastic")

    def test_hardening_ends_at_the_true_strength(self):
        tangent, known = nl.hardening(STAINLESS)
        self.assertTrue(known)
        slope = nl.plastic_slope(200000.0, tangent)
        top = 500.0 * 1.4
        self.assertAlmostEqual(190 + slope * (math.log(1.4) - top / 200000), top, 6)
        self.assertEqual(nl.hardening(PLAIN), (0.0, False))
        self.assertEqual(nl.hardening(dict(STAINLESS, ultimate_mpa=100.0)), (0.0, False))

    def test_what_is_said_when_the_card_does_not_know(self):
        self.assertIn("never stronger", nl.behaviour("Steel", PLAIN)["said"])
        self.assertIn("gets stronger", nl.behaviour("Steel", STAINLESS)["said"])

    def test_what_breaks_before_it_yields_is_told(self):
        abs_card = {"youngs_mpa": 2300.0, "poisson": 0.37, "yield_mpa": 44.1, "ultimate_mpa": 38.8}
        made = nl.behaviour("ABS", abs_card)
        self.assertEqual("elastic", made["model"])
        self.assertIn("breaks at 38.8 MPa", made["said"])
        self.assertEqual("", nl.behaviour("ABS", abs_card, {"model": "elastic"})["said"])

    def test_what_yields_has_its_curve(self):
        flat = nl.behaviour("Steel", PLAIN, {"model": "plastic", "numbers": {"yield": 200.0, "tangent": 0.0}})
        self.assertEqual([(200.0, 0.0)], flat["curve"])
        table = nl.behaviour("Steel", PLAIN, {"model": "curve", "table": [[200, 0], [300, 0.1]]})
        self.assertEqual([(200.0, 0.0), (300.0, 0.1)], table["curve"])
        self.assertNotIn("curve", nl.behaviour("Steel", PLAIN, {"model": "elastic"}))

    def test_stress_at_the_nodes_stays_on_the_curve(self):
        stress = np.array([[300.0, 0, 0, 0, 0, 0], [150.0, 0, 0, 0, 0, 0], [300.0, 0, 0, 0, 0, 0]])
        kept = nl.within_curve(stress, np.array([200.0, 200.0, np.nan]))
        # (von Mises 300 -> 200, the mean stress stays 100)
        np.testing.assert_allclose(kept[0], [100 + 400 / 3, 100 - 200 / 3, 100 - 200 / 3, 0, 0, 0])
        np.testing.assert_allclose(kept[1:], stress[1:])

    def test_how_far_a_face_turned(self):
        points = np.array([[0.0, 0, 0], [3, 0, 0], [0, 2, 0], [1, 1, 1]])
        c, s = math.cos(0.3), math.sin(0.3)
        turned = points @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) + 5.0
        self.assertAlmostEqual(math.degrees(0.3), nl.turned_by(points, turned), 6)

    def test_a_rubber_is_as_stiff_as_its_card_at_small_strains(self):
        c10, d1 = nl.rubber_numbers({"youngs_mpa": 3.0, "poisson": 0.49})
        shear, bulk = 2 * c10, 2 / d1
        self.assertAlmostEqual(9 * bulk * shear / (3 * bulk + shear), 3.0)

    def test_what_is_refused(self):
        for choice, word in (
            ({"model": "plastic", "numbers": {"tangent": 200000.0}}, "less than"),
            ({"model": "plastic", "numbers": {"tangent": -1.0}}, "less than"),
            ({"model": "plastic", "numbers": {"yield": -5.0}}, "no yield strength"),
            ({"model": "plastic", "numbers": {"yield": 0.0}}, "no yield strength"),
            ({"model": "curve"}, "needs rows"),
            ({"model": "curve", "table": [[200, 0.1]]}, "starts at plastic strain 0"),
            ({"model": "curve", "table": [[200, 0], [210, 0]]}, "goes up"),
            ({"model": "curve", "table": [[0, 0], [210, 1]]}, "above 0"),
            ({"model": "curve", "table": [[300, 0], [210, 1]]}, "never falls"),
            ({"model": "mooney"}, "type C10"),
            ({"model": "mooney", "numbers": {"c10": 0.1, "c01": -0.2}}, "above 0"),
            ({"model": "neo_hooke", "numbers": {"c10": 1.0, "d1": 0.0}}, "D1"),
        ):
            self.assertIn(word, nl.material_problem("Steel", STAINLESS, choice), choice)
        self.assertEqual(nl.material_problem("Steel", STAINLESS), "")
        self.assertIn("type one", nl.material_problem("Glass", dict(PLAIN, yield_mpa=None), {"model": "plastic"}))

    def test_cards(self):
        cards = nl.behaviour("S", PLAIN, {"model": "plastic", "numbers": {"yield": 250.0, "tangent": 2000.0}})["cards"]
        self.assertIn("*PLASTIC\n250,0.\n", cards)
        last = [float(x) for x in cards.strip().splitlines()[-1].split(",")]
        self.assertAlmostEqual((last[0] - 250) / last[1], 200000 * 2000 / 198000.0, 6)
        rubber = nl.behaviour("R", PLAIN, {"model": "mooney", "numbers": {"c10": 0.4, "c01": 0.1, "d1": 0.002}})
        self.assertEqual(rubber["cards"], "*HYPERELASTIC,MOONEY-RIVLIN\n0.4,0.1,0.002\n")
        self.assertIsNone(rubber["yield"])


STA = """ SUMMARY OF C0NVERGENCE INFORMATION
  STEP   INC     ATT  ITRS     TOT TIME     STEP TIME      INC TIME
     1      1     1      3  0.500000E-01  0.500000E-01  0.500000E-01
     1      2     1      9  0.250000E+00  0.250000E+00  0.200000E+00
     1      3     1U    16  0.250000E+00  0.450000E+00  0.200000E+00
     1      3     2      5  0.300000E+00  0.300000E+00  0.500000E-01
"""


class Progress(unittest.TestCase):
    def test_an_attempt_that_failed_does_not_count(self):
        self.assertEqual(nl.progress(STA), (0.3, 3))
        self.assertEqual(nl.progress(STA.rsplit("\n", 2)[0]), (0.25, 2))
        self.assertEqual(nl.progress(""), (0.0, 0))

    def test_the_result_set_of_the_failed_attempt_is_left_out(self):
        self.assertEqual(nl.kept_moments([0.1, 0.2, 0.25], [0, 0.1, 0.2, 0.3], 0.21), [(0, 0.1), (1, 0.2)])

    def test_totals_over_time(self):
        text = (
            " total force (fx,fy,fz) for set SFPIN9 and time  0.5000000E+00\n\n"
            "        1.0E+00  2.0E+00 -3.0E+00\n\n"
            " total force (fx,fy,fz) for set SFPIN9 and time  0.1000000E+01\n\n        4.0  5.0  6.0\n"
        )
        self.assertEqual(nl.reactions_over(text), {"SFPIN9": [(0.5, (1, 2, -3)), (1.0, (4, 5, 6))]})


def _moments(*rows):
    names = ("seconds", "share", "displacement", "von_mises", "plastic")
    return [dict(zip(names, row), label=nl.moment_label(nl.NONLINEAR, dict(zip(names, row)))) for row in rows]


class Sentences(unittest.TestCase):
    def test_nothing_yields(self):
        done = {"moments": _moments((0, 0, 0, 0, 0), (1, 1, 2.0, 100.0, 0)), "reached": 1.0, "end": 1.0, "can_yield": True}
        text = " ".join(nl.sentences(nl.NONLINEAR, done))
        self.assertIn("Nothing yields: the highest stress is 100 MPa", text)
        self.assertEqual(nl.short(nl.NONLINEAR, done)[0], "above")

    def test_past_the_yield_strength_in_a_body_told_to_stay_elastic(self):
        rows = _moments((0, 0, 0, 0, 0), (1, 1, 2.0, 291.0, 0))
        rows[-1]["safety"] = 0.71
        done = {"moments": rows, "reached": 1.0, "end": 1.0, "can_yield": True, "safety_basis": "yield"}
        text = " ".join(nl.sentences(nl.NONLINEAR, done))
        self.assertNotIn("Nothing yields", text)
        self.assertIn("291 MPa: past the yield strength", text)
        self.assertEqual(nl.short(nl.NONLINEAR, done), ("meets", "Past the yield strength"))
        done["safety_basis"] = "ultimate"  # (the factor is about breaking, not yielding)
        self.assertIn("Nothing yields", " ".join(nl.sentences(nl.NONLINEAR, done)))

    def test_a_force_that_jumps_is_never_in_blue(self):
        rows = _moments((0, 0, 0, 0, 0), (1, 1, 2.0, 100.0, 0))
        done = {"moments": rows, "reached": 1.0, "end": 1.0, "can_yield": True, "strayed": [[1, "Push"]]}
        self.assertEqual(nl.short(nl.QUASI, done)[0], "meets")
        self.assertIn("the force of Push jumps", " ".join(nl.sentences(nl.QUASI, done)))
        self.assertEqual(nl.short(nl.QUASI, dict(done, strayed=[])), ("above", "Nothing yields"))

    def test_past_the_yield_strength_where_no_body_can_yield(self):
        """Every body told to stay elastic, or the only other one rigid: it is said all the same."""
        rows = _moments((0, 0, 0, 0, 0), (1, 1, 2.0, 291.0, 0))
        rows[-1]["safety"] = 0.71
        done = {"moments": rows, "reached": 1.0, "end": 1.0, "can_yield": False, "safety_basis": "yield"}
        for kind in (nl.NONLINEAR, nl.QUASI):
            self.assertIn("291 MPa: past the yield strength", " ".join(nl.sentences(kind, done)))
            self.assertEqual(nl.short(kind, done), ("meets", "Past the yield strength"))
        rows[-1]["safety"] = 1.5
        self.assertNotIn("yield", " ".join(nl.sentences(nl.QUASI, done)))
        self.assertEqual(nl.short(nl.QUASI, done)[0], "none")

    def test_it_stopped_early(self):
        done = {"moments": _moments((0, 0, 0, 0, 0), (0.5, 0.5, 2.0, 250.0, 0.02)), "reached": 0.83, "end": 1.0}
        done.update(can_yield=True, yields_at=0.5)
        text = " ".join(nl.sentences(nl.NONLINEAR, done))
        self.assertIn("only up to 83 %", text)
        self.assertIn("gives way", text)
        self.assertEqual(nl.short(nl.NONLINEAR, done), ("below", "Followed only to 83 %"))

    def test_what_stays_with_the_load_off(self):
        rows = _moments((0, 0, 0, 0, 0), (0.5, 1, 2.0, 250.0, 0.01), (1, 0, 0.5, 40.0, 0.01))
        rows[-1]["off"] = True
        done = {"moments": rows, "reached": 1.0, "end": 1.0, "can_yield": True, "yields_at": 0.5}
        text = " ".join(nl.sentences(nl.NONLINEAR, done))
        self.assertIn("With the load off, 0.5 mm of the movement stays", text)
        self.assertIn("at most 1 % of permanent strain", text)

    def test_the_moments_names(self):
        label = lambda **row: nl.moment_label(nl.NONLINEAR, row)
        self.assertEqual(label(seconds=0.0), "Start")
        self.assertEqual(label(seconds=0.4, share=0.4), "40 % of the load")
        self.assertEqual(label(seconds=0.8, share=0.4, falling=True), "Back to 40 %")
        self.assertEqual(label(seconds=1.0, share=0.0, falling=True), "Load off")


class Crushed(unittest.TestCase):
    """A solver's false balance: a mesh element squashed to nothing."""

    def left(self, move):
        import numpy as np

        xyz = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [0, 0, 2]], dtype=float)
        moved = np.array([move(*p) for p in xyz], dtype=float) - xyz
        return float(nl.volumes_left(xyz, moved, np.array([[0, 1, 2, 3]]))[0])

    def test_what_is_left_of_a_volume(self):
        self.assertAlmostEqual(self.left(lambda x, y, z: (x + 5, y, z)), 1.0)
        self.assertAlmostEqual(self.left(lambda x, y, z: (-y, x, z)), 1.0)  # a quarter turn
        self.assertAlmostEqual(self.left(lambda x, y, z: (x, y, 0.01 * z)), 0.01)
        self.assertAlmostEqual(self.left(lambda x, y, z: (x, y, -z)), -1.0)  # inside out

    def test_rubber_and_yielded_steel_keep_theirs(self):
        thin = 1 / math.sqrt(2.0)
        got = self.left(lambda x, y, z: (2 * x, thin * y, thin * z))  # twice as long
        self.assertGreater(got, nl.LEAST_VOLUME)
        self.assertAlmostEqual(got, 1.0)

    def test_it_is_said_in_place_of_the_usual_reason(self):
        rows = [
            {"seconds": s, "share": s, "falling": False, "displacement": d, "von_mises": 1, "plastic": 0}
            for s, d in ((0.0, 0.0), (0.5, 1.0), (1.0, 2.0))
        ]
        done = {"moments": rows, "reached": 1.0, "end": 2.0, "contact": True, "crushed": True}
        text = " ".join(nl.sentences(nl.QUASI, done))
        self.assertIn("The results stop at step 1", text)
        self.assertNotIn("lost its contact", text)
        done["crushed"] = False
        self.assertIn("lost its contact", " ".join(nl.sentences(nl.QUASI, done)))


class Settings(unittest.TestCase):
    def test_new_settings_do_not_age_old_studies(self):
        for key in ("steps", "load_curve", "load_table"):
            self.assertIn(key, rules.NEW_SETTINGS)
            self.assertIn(key, core.DEFAULT_SETTINGS)

    def test_what_a_file_can_hold(self):
        found = core.settings({"steps": 10**9, "load_curve": "zigzag", "load_table": [[1, 2, 3], "x"]})
        self.assertEqual((found["steps"], found["load_curve"]), (1000, "ramp"))
        self.assertEqual(found["load_table"], core.DEFAULT_SETTINGS["load_table"])

    def test_results(self):
        for kind in nl.STEPPED:
            self.assertIn("plastic_strain", rules.result_keys(kind))
            self.assertIn("step by step", rules.no_adaptive(kind))
        self.assertNotIn("plastic_strain", rules.result_keys("static_stress"))



class Thrown(unittest.TestCase):
    ROW = "     1     1     %d     3      222  %s  0.7017E+01  0.0000E+00  0.0000E+00\n"

    def test_a_part_that_flies_off(self):
        lost = "".join(self.ROW % (k, "0.2497E+42") for k in (1, 2, 3))
        self.assertTrue(nl.flew_off("  STEP   INC  ATT   ITER\n  (#)     (%)\n" + lost))

    def test_all_tries_count_together(self):
        two = "".join(self.ROW % (k, "0.3478E+38") for k in (3, 4))
        self.assertFalse(nl.flew_off(two))
        self.assertTrue(nl.flew_off(two, self.ROW % (3, "0.3478E+38")))
        self.assertFalse(nl.flew_off(two, self.ROW % (3, "0.1E+07")))
        got_on = "     1     2     1     1        0  0.1E+02  0.1E+01  0.0E+00  0.0E+00\n"
        self.assertFalse(nl.flew_off(two, two + got_on))

    def test_a_hard_start_is_not_that(self):
        self.assertFalse(nl.flew_off(""))
        self.assertFalse(nl.flew_off("".join(self.ROW % (k, "0.3164E+08") for k in range(1, 6))))
        self.assertFalse(nl.flew_off("".join(self.ROW % (k, "0.2497E+42") for k in (1, 2))))
        later = "".join(self.ROW % (k, "0.2497E+42") for k in (1, 2, 3))
        later += (self.ROW % (1, "0.1E+02")).replace("     1     1     1", "     1     2     1")
        self.assertFalse(nl.flew_off(later))


if __name__ == "__main__":
    unittest.main()
