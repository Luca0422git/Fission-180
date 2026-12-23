# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling's rules (cooling_core.py), without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from fission180 import cooling_core as cool  # noqa: E402
from fission180 import simulation_core as core  # noqa: E402
from fission180 import simulation_studies_core as rules  # noqa: E402


def result(highest=60.0, limit=85.0, converged=True, missing=0.001, unsure=2.0):
    state = cool.part_state(highest, limit, unsure)
    return {
        "converged": converged,
        "words": "The solver's own words.",
        "parts": [{"label": "U1", "highest": highest, "limit": limit, "unsure": unsure, "state": state}],
        "fans": [],
        "vents": [],
        "balance": {"made": 5.0, "by_air": 4.0, "by_radiation": 1.0, "missing": missing},
    }


class Items(unittest.TestCase):
    def test_every_kind_is_complete(self):
        for kind, info in cool.KINDS.items():
            self.assertIs(core.LOADS[kind], info)
            self.assertIn(("load", kind), cool.ICONS)
            self.assertTrue(cool.NOTES[kind])
            self.assertEqual(cool.problems(kind, info["options"]), [], kind)
            self.assertTrue(cool.describe(kind, info["options"]).startswith(info["title"]))
            for key, _label, family, _tip in cool.VALUES[kind]:
                self.assertIn(key, info["options"])
                from fission180.simulation_setup_core import QUANTITIES

                self.assertIn(family, QUANTITIES)

    def test_values_that_do_not_count_are_not_asked(self):
        fan = dict(cool.KINDS["fan"]["options"])
        self.assertEqual([r[0] for r in cool.shown_values("fan", fan)], ["flow"])
        fan["given"] = "curve"
        self.assertEqual([r[0] for r in cool.shown_values("fan", fan)], ["free_flow", "stall"])
        self.assertTrue(cool.problems("fan", dict(fan, stall=0.0)))
        self.assertTrue(cool.problems("fan", dict(fan, given="data")))
        heat = cool.KINDS["part_heat"]["options"]
        self.assertEqual([r[0] for r in cool.shown_values("part_heat", heat)], ["power"])
        self.assertFalse(cool.problems("part_heat", dict(heat, limit=-400.0)))
        self.assertTrue(cool.problems("part_heat", dict(heat, limited=True, limit=-400.0)))
        self.assertTrue(cool.problems("part_heat", dict(heat, power=float("nan"))))


class Air(unittest.TestCase):
    def test_settings_fall_back(self):
        self.assertEqual(cool.air_settings(None), cool.AIR)
        found = cool.air_settings({"room": 40, "grid": "huge", "down": [0, 0, 0], "natural": 1, "x": 2})
        self.assertEqual((found["room"], found["grid"], found["down"], found["natural"]), (40.0, "normal", [0, 0, -1], True))
        self.assertEqual(cool.air_settings({"down": [0, -2, 0]})["down"], [0, -1, 0])

    def test_wrong_settings_are_said(self):
        self.assertEqual(cool.air_problems({"room": 30.0, "down": [1, 0, 0]}), [])
        for wrong in ({"room": 900}, {"grid": "x"}, {"stands": "wall"}, {"down": [0, 0]}, {"down": "up"}, {"radiation": 1}, {"a": 1}):
            self.assertEqual(len(cool.air_problems(wrong)), 1, wrong)

    def test_standard_atmosphere(self):
        self.assertAlmostEqual(cool.air_pressure(0), 101325.0)
        self.assertAlmostEqual(cool.air_pressure(1000), 89875.0, delta=15)  # (ISO 2533's table: 89 875 Pa)


class Board(unittest.TestCase):
    def test_layers_side_by_side_and_behind_each_other(self):
        # by hand: 1.6 mm, one full 35 um layer: 0.0219 x 390 + 0.978 x 0.8 along
        along, through = cool.board_conductivity({"layers": 1, "copper": 35.0, "coverage": 100.0}, 1.6)
        self.assertAlmostEqual(along, 0.035 / 1.6 * 390.0 + (1 - 0.035 / 1.6) * 0.8, places=6)
        self.assertAlmostEqual(through, 0.3067, places=3)

    def test_more_copper_carries_more(self):
        few = cool.board_conductivity({"layers": 2, "copper": 35.0, "coverage": 50.0}, 1.6)
        many = cool.board_conductivity({"layers": 8, "copper": 35.0, "coverage": 80.0}, 1.6)
        self.assertGreater(many[0], 5 * few[0])
        self.assertLess(many[1], 0.4)

    def test_metals_shine(self):
        self.assertEqual(cool.emissivity_of("Aluminum-6061-T6", 167.0), 0.1)
        self.assertEqual(cool.emissivity_of("Aluminium (black anodized)", 167.0), 0.8)
        self.assertEqual(cool.emissivity_of("ABS-Generic", 0.2), 0.9)


class Verdict(unittest.TestCase):
    def test_states(self):
        self.assertEqual(cool.part_state(90, 85), "over")
        self.assertEqual(cool.part_state(80, 85), "close")
        self.assertEqual(cool.part_state(70, 85, unsure=20), "close")
        self.assertEqual(cool.part_state(70, 85, unsure=2), "ok")
        self.assertEqual(cool.part_state(70, None), "none")

    def test_not_settled_is_never_fine(self):
        for bad in (result(converged=False), result(missing=0.2)):
            self.assertEqual(cool.state_of(bad), "below")
            self.assertEqual(cool.sentences(bad)[0], cool.NOT_SETTLED)
            self.assertIn("not to be trusted", cool.short_headline({"cooling": bad})[1])

    def test_words(self):
        self.assertIn("5 °C over its limit of 85 °C", cool.sentences(result(90.0))[0])
        self.assertIn("close", cool.sentences(result(80.0))[0])
        self.assertIn("stays cool enough", cool.sentences(result(60.0))[0])
        self.assertIn("No part has a highest temperature", " ".join(cool.sentences(result(60.0, None))))
        self.assertIn("80 % and radiation 20 %", " ".join(cool.sentences(result())))
        self.assertEqual([cool.state_of(result(t)) for t in (90, 80, 60)], ["below", "meets", "above"])
        self.assertEqual(cool.state_of(result(60.0, None)), "none")


class StudyType(unittest.TestCase):
    KIND = cool.KIND

    def test_what_it_refuses(self):
        self.assertIn("Airflow", rules.refuses(self.KIND, "Fission180_SimGravity"))
        for name in ("Settings", "StudyMaterials", "Precheck", "Solve", "Cooling", "Airflow", "JobStatus"):
            self.assertEqual(rules.refuses(self.KIND, "Fission180_Sim" + name), "", name)
        self.assertTrue(rules.refused_item(self.KIND, "constraint", None))
        self.assertTrue(rules.refused_item(self.KIND, "load", "thermal"))
        self.assertEqual(rules.refused_item(self.KIND, "load", cool.FAMILY), "")
        for other in ("static_stress", "thermal"):
            self.assertEqual(rules.refused_item(other, "load", cool.FAMILY), cool.FAMILIES[cool.FAMILY])

    def test_its_results(self):
        self.assertEqual(rules.result_keys(self.KIND), ["temperature"])
        self.assertEqual(rules.default_result(self.KIND), "temperature")
        self.assertTrue(rules.has_heat(self.KIND))
        self.assertFalse(rules.has_safety(self.KIND))
        self.assertEqual(rules.material_problems(self.KIND, "ABS", {"conductivity": 0.2}), [])
        self.assertTrue(rules.material_problems(self.KIND, "Wood", {"conductivity": None}))
        self.assertEqual(rules.LIMITS_OF[self.KIND], cool.LIMITS)


if __name__ == "__main__":
    unittest.main()
