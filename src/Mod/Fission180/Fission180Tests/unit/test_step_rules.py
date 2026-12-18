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
NEWER_RULES = {"sf_auto_cut_other_body": 2}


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


if __name__ == "__main__":
    unittest.main()
