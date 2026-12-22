# SPDX-License-Identifier: LGPL-2.1-or-later
"""The step language's rules (fission180/ai/ops/step_rules.py): a step that does not say
follows rules 1 and builds what it always built; the AI tools' calls are marked with the
newest; a golden model asks for newer rules only when it is new (Fission180Tests/golden/
schema.py, runner.py). Runs without FreeCAD."""

import glob
import json
import os
import sys
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, MODULE)

from fission180.ai.ops import step_rules  # noqa: E402
from Fission180Tests.golden import schema  # noqa: E402

MODELS = os.path.join(MODULE, "Fission180Tests", "golden", "models")
# Golden models written for newer rules (each new one is listed here on purpose: a model
# made before must never be switched to newer rules, it would build something else).
NEWER_RULES = {"sf_auto_cut_other_body": 2, "sf_front_plane_rules6": 6}


class RulesOfAStep(unittest.TestCase):
    def test_a_step_that_does_not_say_follows_rules_1(self):
        self.assertEqual(step_rules.of({"op": "sf_revolve"}), 1)
        self.assertEqual(step_rules.of({}), 1)
        self.assertEqual(step_rules.of(None), 1)
        self.assertFalse(step_rules.auto_into({"op": "sf_primitive"}))

    def test_rules_2_looks_at_every_body(self):
        self.assertEqual(step_rules.of({"rules": 2}), 2)
        self.assertTrue(step_rules.auto_into({"rules": 2}))
        self.assertTrue(step_rules.auto_into({"rules": "2"}))  # (read leniently)

    def test_unreadable_rules_are_rules_1(self):
        for value in ("x", [2], 0, -3):
            self.assertEqual(step_rules.of({"rules": value}), 1, value)

    def test_an_ai_call_gets_the_newest_rules_once(self):
        step = {"op": "sf_primitive", "id": "b1"}
        marked = step_rules.with_rules(step)
        self.assertEqual(marked["rules"], step_rules.RULES)
        self.assertNotIn("rules", step)  # (a copy)
        self.assertEqual(step_rules.with_rules({"op": "x", "rules": 1})["rules"], 1)
        self.assertGreaterEqual(step_rules.RULES, step_rules.AUTO_INTO)


class Rules6FrontPlaneAway(unittest.TestCase):
    """Rules 6: on the Front plane (XZ) a plus goes to +Y, away from the viewer, as the
    dialogs count; rules 1 to 5 keep FreeCAD's normal of XZ, -Y (5 is reserved)."""

    def test_rules_6_counts_the_front_plane_away(self):
        self.assertGreaterEqual(step_rules.RULES, 6)
        self.assertEqual(step_rules.FRONT_AWAY, 6)
        self.assertTrue(step_rules.front({"rules": 6}))
        for rules in (5, 4, 3):
            self.assertFalse(step_rules.front({"rules": rules}))
        self.assertFalse(step_rules.front({}))

    def test_an_offset_from_xz_goes_away_only_with_rules_6(self):
        self.assertEqual(step_rules.offset_along({"rules": 6}, "XZ", 5), -5.0)
        self.assertEqual(step_rules.offset_along({"rules": 4}, "XZ", 5), 5.0)
        self.assertEqual(step_rules.offset_along({}, "XZ", 5), 5.0)
        self.assertEqual(step_rules.offset_along({"rules": 6}, "XY", 5), 5.0)


class Rules4StayInTheirComponent(unittest.TestCase):
    """Rules 4: a Join (by itself or given) joins only bodies of the component the step works
    in; a Cut by itself of another component's part it lies mostly inside stays (Extrude's
    row 1b). The bodies here are names; their component is looked up in COMPONENT."""

    COMPONENT = {"wheel": "Wheel", "plate": "Base", "base_lid": "Base", "hub": "Wheel"}

    def setUp(self):
        self._same = step_rules.same_component
        step_rules.same_component = lambda body, home: (
            self.COMPONENT[body] == self.COMPONENT[home]
        )

    def tearDown(self):
        step_rules.same_component = self._same

    def test_rules_4_stays_in_its_component(self):
        self.assertGreaterEqual(step_rules.RULES, step_rules.OWN_COMPONENT)
        self.assertEqual(step_rules.OWN_COMPONENT, 4)
        self.assertTrue(step_rules.own_component({"rules": 4}))
        self.assertFalse(step_rules.own_component({"rules": 3}))
        self.assertFalse(step_rules.own_component({}))

    def test_a_join_with_another_components_body_only_is_a_new_body(self):
        found = ("join", [], ["plate"])
        self.assertEqual(
            step_rules.in_component(found, "wheel", {"rules": 4}), ("new_body", [], [])
        )

    def test_a_join_keeps_the_bodies_of_its_own_component(self):
        found = ("join", [], ["plate", "hub"])
        self.assertEqual(
            step_rules.in_component(found, "wheel", {"rules": 4}), ("join", [], ["hub"])
        )

    def test_a_cut_of_another_components_part_stays(self):
        found = ("cut", ["plate"], [])
        self.assertEqual(step_rules.in_component(found, "wheel", {"rules": 4}), found)

    def test_older_steps_join_what_they_joined(self):
        found = ("join", [], ["plate"])
        for step in ({"rules": 3}, {"rules": 2}, {}):
            self.assertEqual(step_rules.in_component(found, "wheel", step), found, step)
        self.assertEqual(step_rules.in_component(found, None, {"rules": 4}), found)


class Rules7ExtrudeActsOnWhatItReaches(unittest.TestCase):
    """Rules 7: an extrude's join, cut or intersect with no bodies given acts on the bodies it
    reaches, as the Extrude dialog (the 2026-12-20 report: a Join into body B made a new body
    while body A was active). Built and checked in FreeCAD by
    Fission180Tests/headless/auto_operation_check.ai_extrude_bodies."""

    def test_rules_7_acts_on_what_it_reaches(self):
        self.assertGreaterEqual(step_rules.RULES, 7)
        self.assertEqual(step_rules.TOUCHED, 7)
        self.assertTrue(step_rules.touched({"rules": 7}))
        for step in ({"rules": 6}, {"rules": 1}, {}):
            self.assertFalse(step_rules.touched(step), step)

    def test_older_steps_and_given_bodies_are_left_alone(self):
        for step, options in (
            ({"rules": 6}, {"operation": "join"}),
            ({"rules": 7}, {"operation": "new_body"}),
            ({"rules": 7}, {"operation": "join", "bodies": "auto"}),
        ):
            before = dict(options)
            step_rules.extrude_bodies(None, step, None, options)
            self.assertEqual(options, before, step)


class Rules8PathsGoRoundCorners(unittest.TestCase):
    """Rules 8: a sweep's or pipe's path given as one curve of a sketch chains round sharp corners
    (built in FreeCAD by Fission180Tests/headless/path_corners_check.py)."""

    def test_rules_8_are_there(self):
        self.assertGreaterEqual(step_rules.RULES, step_rules.CORNERS)
        self.assertEqual(step_rules.CORNERS, 8)
        self.assertTrue(step_rules.chains_corners({"rules": 8}))
        for step in ({"rules": 7}, {"rules": 1}, {}):
            self.assertFalse(step_rules.chains_corners(step), step)


class GoldenModelsKeepTheirRules(unittest.TestCase):
    def test_the_schema_knows_the_newest_rules(self):
        self.assertEqual(schema.RULES_MAX, step_rules.RULES)

    def test_only_new_models_ask_for_newer_rules(self):
        found = {}
        for path in glob.glob(os.path.join(MODELS, "*.json")):
            with open(path, encoding="utf-8") as handle:
                model = json.load(handle)
            rules = {model.get("rules", 1)} | {s.get("rules", 1) for s in model["steps"]}
            if rules != {1}:
                found[model["id"]] = max(rules)
        self.assertEqual(found, NEWER_RULES)

    def test_the_schema_refuses_bad_rules(self):
        with open(os.path.join(MODELS, "sf_auto_cut_other_body.json"), encoding="utf-8") as h:
            model = json.load(h)
        schema.validate(model)
        for bad in (0, step_rules.RULES + 1, "2", True, 2.0):
            with self.assertRaises(Exception, msg=repr(bad)):
                schema.validate(dict(model, rules=bad))
        step = dict(model["steps"][0], rules=2)
        schema.validate(dict(model, steps=[step] + model["steps"][1:]))


class Rules9ClosedLoftsAreSmooth(unittest.TestCase):
    def test_from_rules_9_on(self):
        self.assertFalse(step_rules.closes_smoothly({"op": "sf_loft"}))
        self.assertFalse(step_rules.closes_smoothly({"op": "sf_loft", "rules": 8}))
        self.assertTrue(step_rules.closes_smoothly({"op": "sf_loft", "rules": 9}))


class Rules10ShorterRailsEndSquare(unittest.TestCase):
    """Rules 10: a sweep whose rail ends before the path stops square to the path there (built in
    FreeCAD by Fission180Tests/headless/surface_shapes_check.py)."""

    def test_from_rules_10_on(self):
        for rules, wanted in ((None, "full"), (9, "full"), (10, "perpendicular")):
            step = {"op": "sf_sweep"} if rules is None else {"op": "sf_sweep", "rules": rules}
            self.assertEqual(step_rules.rail_extent(step), wanted, step)


class Rules11FlangesGoAwayFromTheFront(unittest.TestCase):
    """Rules 11: a flange of a sketch on the Front plane goes to +Y, as an extrude of it (built
    in FreeCAD by Fission180Tests/headless/sheet_metal_tab_check.py)."""

    def test_from_rules_11_on(self):
        self.assertFalse(step_rules.flange_front({"op": "sf_flange"}))
        self.assertFalse(step_rules.flange_front({"op": "sf_flange", "rules": 10}))
        self.assertTrue(step_rules.flange_front({"op": "sf_flange", "rules": 11}))


class Rules12RailsFollowedExactly(unittest.TestCase):
    """Rules 12: a loft along one or two rails is built with Fission 180's own skin (built in
    FreeCAD by Fission180Tests/headless/loft_surface_parity_check.py)."""

    def test_from_rules_12_on(self):
        for rules, wanted in ((None, False), (11, False), (12, True)):
            step = {"op": "sf_loft"} if rules is None else {"op": "sf_loft", "rules": rules}
            self.assertEqual(step_rules.fine_rails(step), wanted, step)

    def test_rules_12_is_the_newest(self):
        self.assertEqual(step_rules.RULES, 12)


if __name__ == "__main__":
    unittest.main()
