# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_own.py without FreeCAD: the shared rules asked of a type's own rules."""

import inspect
import types
import unittest

from fission180 import simulation_own as own
from fission180 import simulation_setup_core as score
from fission180 import simulation_studies_core as rules


class TestAnswers(unittest.TestCase):
    def setUp(self):
        self.found = dict(own._FOUND)

    def tearDown(self):
        own._FOUND.clear()
        own._FOUND.update(self.found)

    def _pretend(self, **functions):
        own._FOUND["cooling_core"] = types.SimpleNamespace(**functions)

    def test_a_types_own_rules_answer(self):
        self._pretend(refuses=lambda command: "no " + command)
        self.assertEqual(rules.refuses("electronics_cooling", "x"), "no x")

    def test_a_types_own_rules_take_what_the_shared_ones_are_asked_with(self):
        """A question that got another argument in simulation_studies_core.py broke Electronics Cooling's dialog once."""
        for kind in own.MODULES:
            module = own.rules_of(kind)
            for name in own.ANSWERS:
                if getattr(module, name, None) is not None:
                    asked = list(inspect.signature(getattr(rules, name).shared).parameters)[1:]
                    self.assertGreaterEqual(len(inspect.signature(getattr(module, name)).parameters), len(asked), (kind, name))

    def test_the_other_types_items_are_refused(self):
        """In a study with a solver of its own: what belongs to the event, molding and cooling studies or to Shape Optimization."""
        for kind, theirs in (("shape_optimization", ()), ("electronics_cooling", ("cooling",))):
            for category, table in (("load", score.core.LOADS), ("constraint", score.core.CONSTRAINTS)):
                for item, info in table.items():
                    if info.get("family") in ("motion", "start", "molding", "cooling", "thermal"):
                        self.assertEqual(bool(rules.refused_item(kind, category, info["family"], item)), info["family"] not in theirs, (kind, item))
            for name in ("PrescribedTranslation", "LinearVelocity", "RigidBodies", "DropTest", "InjectionLocations", "ProcessSettings", "ThermalLoads"):
                self.assertTrue(rules.refuses(kind, "Fission180_Sim" + name), (kind, name))
        self.assertTrue(rules.refuses("shape_optimization", "Fission180_SimCooling"))
        self.assertTrue(rules.refuses("electronics_cooling", "Fission180_SimShapeCriteria"))
        self.assertFalse(rules.refuses("shape_optimization", "Fission180_SimShapeCriteria"))
        self.assertFalse(rules.refuses("electronics_cooling", "Fission180_SimCooling"))

    def test_the_shared_rules_answer_the_rest(self):
        self._pretend()
        self.assertEqual(rules.refuses("static_stress", "Fission180_SimLoads"), "")
        self.assertEqual(rules.refuses("thermal", "Fission180_SimLoads"), rules.NO_FORCES)
        self.assertEqual(rules.refuses("electronics_cooling", "Fission180_SimLoads"), "")

    def test_an_item_of_ours_is_refused_elsewhere(self):
        self._pretend(FAMILIES={"cooling": "for the other study"})
        self.assertEqual(
            rules.refused_item("static_stress", "load", "cooling"), "for the other study"
        )
        self.assertEqual(rules.refused_item("electronics_cooling", "load", "cooling"), "")

    def test_stages_with_their_own_words(self):
        rows = score.stage_rows("b", "running", [("a", "First"), ("b", "Second"), ("c", "Third")])
        self.assertEqual(
            rows, [("a", "First", "done"), ("b", "Second", "running"), ("c", "Third", "waiting")]
        )


class TestTheBackgroundsErrors(unittest.TestCase):
    """What the background thread raises comes back in the stage that waits for it. (OwnJob's poll needs a design; its turns
    do not.)"""

    def _job(self, steps):
        job = own.OwnJob.__new__(own.OwnJob)
        job.state, job.stage, job.STAGES = "running", "one", (("one", "One"),)
        job._cancel, job._failed, job._thread, job.given = False, None, None, None
        job._steps, job.ended = steps(job), []
        job._stop = lambda state, message: (setattr(job, "state", state), job.ended.append(state))
        return job

    def _run(self, job):
        while job.state == "running":
            job._turn()
            if job._thread is not None:
                job._thread.join()

    def test_a_stage_can_catch_it_and_go_on(self):
        def fail():
            raise ValueError("no such shape")

        def steps(job):
            try:
                yield job.background(fail)
            except ValueError as exc:
                job.said = str(exc)
            yield job.background(lambda: 7)
            job.after = job.given

        job = self._job(steps)
        self._run(job)
        self.assertEqual((job.said, job.after, job.ended), ("no such shape", 7, ["done"]))

    def test_what_it_does_not_catch_goes_out(self):
        closed = []

        def fail():
            raise MemoryError()

        def steps(job):
            try:
                yield job.background(fail)
            finally:
                closed.append(True)

        job = self._job(steps)
        with self.assertRaises(MemoryError):
            self._run(job)
        self.assertEqual((closed, job.ended), ([True], []))


if __name__ == "__main__":
    unittest.main()
