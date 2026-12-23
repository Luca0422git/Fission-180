# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of a study solved for every configuration (fission180/simulation_configurations_core.py):
the worst load case, the worst row, what the answer says, the CSV text. Pure Python."""

import csv
import io
import unittest

from fission180 import simulation_configurations_core as core


def row(name, mass=1.0, fresh=True, state="done", **more):
    keys = {k: more.pop(k) for k in list(more) if k in core.COLUMNS}
    out = {"id": name.lower(), "name": name, "state": state, "fresh": fresh, "mass": mass, "numbers": keys}
    return dict(out, **more)


def shown(key, value):
    return "%g%s" % (value, {"mass": " kg", "hz": " Hz", "hot": " °C"}.get(key, ""))


def answer(kind, rows, target):
    return " ".join(core.answer(kind, rows, target, shown))


BEAMS = [
    row("Thin", 1.0, safety=0.8, stress=300.0, movement=2.0),
    row("Middle", 2.0, safety=3.0, stress=90.0, movement=0.5),
    row("Thick", 3.0, safety=9.0, stress=30.0, movement=0.1),
]


class Numbers(unittest.TestCase):
    def test_worst_load_case(self):
        cases = [
            ("Light", {"stats": {"safety": {"min": 4}, "von_mises": {"max": 50}, "displacement": {"max": 3}}}),
            ("Heavy", {"stats": {"safety": {"min": 2}, "von_mises": {"max": 99}, "displacement": {"max": 1}}}),
        ]
        found, case, note = core.numbers("static_stress", cases)
        self.assertEqual(found, {"safety": 2.0, "stress": 99.0, "movement": 3.0})
        self.assertEqual((case, note), ("Heavy", ""))

    def test_no_strength_known(self):
        found, case, _note = core.numbers("static_stress", [("", {"stats": {"von_mises": {"max": 5}}})])
        self.assertEqual((found["safety"], found["stress"], case), (None, 5.0, ""))

    def test_rigid_motions_are_no_vibration(self):
        modes = [{"rigid": True, "hz": 0.001}, {"rigid": False, "hz": 80.0}]
        self.assertEqual(core.numbers("modal", [("", {"modes": modes})])[0], {"hz": 80.0})
        self.assertEqual(core.numbers("modal", [("", {"modes": modes[:1]})])[2], "no vibration found")
        self.assertEqual(core.numbers("modal", [("", {})])[0], {"hz": None})

    def test_a_part_that_buckles_has_no_frequency(self):
        found, _case, note = core.numbers("modal", [("", {"modes": [{"buckled": True, "hz": 9.0}]})])
        self.assertEqual((found["hz"], note), (0.0, "buckles under its loads"))

    def test_nothing_solved(self):
        self.assertEqual(core.numbers("buckling", [("", {})])[0], {"factor": None})
        self.assertEqual(core.numbers("thermal", [("", {})])[0], {"hot": None, "cold": None})


class Worst(unittest.TestCase):
    def test_each_column(self):
        found = core.worst("static_stress", BEAMS)
        self.assertEqual(found, {None: ["thin"], "safety": ["thin"], "stress": ["thin"], "movement": ["thin"]})

    def test_out_of_date_and_failed_rows_do_not_count(self):
        rows = [dict(BEAMS[0], fresh=False), row("Bad", state="failed"), BEAMS[1], BEAMS[2]]
        self.assertEqual(core.worst("static_stress", rows)[None], ["middle"])

    def test_not_known_yet_counts(self):
        self.assertEqual(core.worst("static_stress", [dict(b, fresh=None) for b in BEAMS])[None], ["thin"])

    def test_alike_and_alone(self):
        self.assertEqual(core.worst("modal", [row("A", hz=5.0), row("B", hz=5.0)])[None], [])
        self.assertEqual(core.worst("modal", [row("A", hz=5.0)])[None], [])
        self.assertEqual(core.worst("modal", [])[None], [])

    def test_without_a_strength_the_stress_decides(self):
        rows = [row("A", safety=None, stress=5.0), row("B", safety=None, stress=9.0)]
        self.assertEqual(core.worst("static_stress", rows)[None], ["b"])
        self.assertIn("no strength", answer("static_stress", rows, 3.0))

    def test_hottest_is_the_worst(self):
        self.assertEqual(core.worst("thermal", [row("A", hot=50, cold=1), row("B", hot=90, cold=2)])[None], ["b"])


class Answer(unittest.TestCase):
    def test_the_lightest_that_is_strong_enough(self):
        said = answer("static_stress", BEAMS, 3.0)
        self.assertIn("Middle, Thick reach a safety factor of 3; the lightest of them is Middle (2 kg).", said)
        self.assertIn("Too weak: Thin (0.8).", said)
        self.assertIn("bends for good: Thin", said)

    def test_the_lightest_is_not_guessed_without_every_mass(self):
        rows = [BEAMS[1], dict(BEAMS[2], mass=None)]
        self.assertNotIn("lightest", answer("static_stress", rows, 3.0))

    def test_none_is_strong_enough(self):
        self.assertIn("None reaches a safety factor of 10: the nearest is Thick with 9.",
                      answer("static_stress", BEAMS, 10.0))

    def test_none_is_said_of_those_that_are_known(self):
        rows = [dict(BEAMS[0]), BEAMS[1], dict(BEAMS[2], fresh=False)]
        self.assertIn("None of Thin, Middle reaches a safety factor of 5: the nearest is Middle with 3.",
                      answer("static_stress", rows, 5.0))
        self.assertIn("Middle does not reach a safety factor of 5: it has 3.",
                      answer("static_stress", rows[1:], 5.0))

    def test_a_doubtful_row_is_never_good_enough(self):
        rows = [dict(BEAMS[1], doubt="it moves far"), BEAMS[2]]
        said = answer("static_stress", rows, 3.0)
        self.assertIn("Thick reaches a safety factor of 3.", said)
        self.assertIn("Not to be trusted yet: Middle.", said)
        self.assertIsNone(core.reaches("static_stress", rows[0], 3.0))

    def test_out_of_date_rows_are_no_answer(self):
        said = answer("static_stress", [dict(b, fresh=False) for b in BEAMS], 3.0)
        self.assertIn("Every result is out of date", said)
        said = answer("static_stress", [dict(BEAMS[1], fresh=False), BEAMS[2]], 3.0)
        self.assertIn("Thick reaches", said)
        self.assertIn("Out of date: Middle.", said)

    def test_heat_goes_the_other_way(self):
        rows = [row("Small", 1.0, hot=120.0, cold=20), row("Big", 4.0, hot=60.0, cold=20)]
        said = answer("thermal", rows, 80.0)
        self.assertIn("Big stays below 80 °C.", said)
        self.assertIn("Too hot: Small (120 °C).", said)

    def test_nothing_asked(self):
        rows = [row("A", hz=50.0), row("B", hz=70.0)]
        self.assertEqual(answer("modal", rows, None), "The lowest frequency has A: 50 Hz.")

    def test_nothing_solved(self):
        self.assertEqual(core.answer("modal", [{"id": "a", "name": "A"}], None, shown), [])
        self.assertEqual(answer("modal", [row("A", state="failed")], None), "None could be solved.")


class Target(unittest.TestCase):
    def test_what_can_be_asked(self):
        self.assertEqual(core.checked_target("static_stress", 2), 2.0)
        self.assertIsNone(core.checked_target("modal", None))
        self.assertEqual(core.checked_target("thermal", -40), -40.0)
        for kind, wrong in (("modal", 0), ("static_stress", -1), ("thermal", float("nan")), ("buckling", float("inf"))):
            with self.assertRaises(ValueError):
                core.checked_target(kind, wrong)


class Table(unittest.TestCase):
    def test_csv(self):
        rows = [
            dict(BEAMS[0], name="=HYPERLINK(1)", values={"c1": "5 mm"}),
            row("Bad, one", state="failed", why='it says "no"'),
            {"id": "x", "name": "New", "fresh": None},
        ]
        text = core.csv_text("static_stress", rows, {"mass": "kg", "pressure": "MPa", "length": "mm"},
                             lambda key, value: "%g" % value, [("c1", "deep")])
        read = list(csv.reader(io.StringIO(text)))
        self.assertEqual(read[0], ["Configuration", "deep", "Mass (kg)", "Safety Factor", "Largest Stress (MPa)",
                                   "Largest Movement (mm)", "Status"])
        self.assertEqual(read[1], ["'=HYPERLINK(1)", "5 mm", "1", "0.8", "300", "2", "Solved"])
        self.assertEqual(read[2], ["Bad, one", "", "", "", "", "", 'Could not be solved: it says "no"'])
        self.assertEqual(read[3][-1], "Not solved")

    def test_a_negative_number_stays_a_number(self):
        self.assertEqual(core.plain("-5"), "-5")
        self.assertEqual(core.plain("-Flat"), "'-Flat")
        self.assertEqual(core.plain("two\nlines"), "two lines")

    def test_every_type_has_its_columns(self):
        for kind in core.KEYS:
            self.assertEqual(len(core.headers(kind, {})), 2 + len(core.keys(kind)))
            self.assertIn(core.wish(kind)[0], core.keys(kind))


if __name__ == "__main__":
    unittest.main()
