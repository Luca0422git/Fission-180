# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI's Nonlinear Static Stress studies without FreeCAD: what the tools take and refuse
(ai/catalog/simulate_tools.py), which study types they offer (ai/study_kinds.py), and how the moments
of a solve are answered (ai/actions/simulate_steps.py). In real FreeCAD:
headless/sim_nonlinear_ai_check.py."""

import contextlib
import importlib
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import simulation_core as core  # noqa: E402
from fission180 import simulation_nonlinear_core as nl  # noqa: E402
from fission180.ai import catalog, study_kinds  # noqa: E402

FORCE = {"kind": "force", "on": [{"face": {"normal": [1, 0, 0]}}], "magnitude": 5}


@contextlib.contextmanager
def switched_on(*kinds):
    kept = core.STUDY_TYPES
    core.STUDY_TYPES = tuple((k, t, ok or k in kinds) for k, t, ok in kept)
    try:
        yield
    finally:
        core.STUDY_TYPES = kept


def _steps():
    """ai/actions/simulate_steps.py with stand-ins for what needs FreeCAD."""
    package = types.ModuleType("fission180.ai.actions")
    package.__path__ = [os.path.join(ROOT, "fission180", "ai", "actions")]
    engine = types.ModuleType("fission180.simulation_nonlinear")
    engine.LEFT_OUT = ("rigid_connector", "bolt_connector")
    engine.end_of = lambda study: 1.0
    executor = types.ModuleType("fission180.ai.executor")
    executor.UserError = type("UserError", (Exception,), {})
    moves = types.ModuleType("fission180.simulation_motion")
    moves.rigid_names = lambda study: list(study.rigid)
    moves.pairs = lambda study: study.pairs
    stand_ins = {
        "fission180.ai.actions": package,
        "fission180.simulation_motion": moves,
        "fission180.simulation_nonlinear": engine,
        "fission180.ai.executor": executor,
    }
    name = "fission180.ai.actions.simulate_steps"
    with mock.patch.dict(sys.modules, stand_ins):
        sys.modules.pop(name, None)
        return importlib.import_module(name)


STEPS = _steps()


def _solved(plastic=0.0, reached=1.0, count=2, safety=2.5):
    """simulation.summary() of a solved study, as simulation_nonlinear makes it."""
    rows = []
    for k in range(count + 1):
        share = k / count
        rows.append(
            {
                "number": k,
                "seconds": share * reached,
                "share": share * reached,
                "falling": False,
                "off": False,
                "displacement": 10.0 * share,
                "von_mises": 100.0 * share,
                "plastic": plastic * share,
                "safety": safety if k else None,
                "reactions": {"Fixed 1": (0.0, 0.0, 5.0 * share)},
            }
        )
        rows[-1]["label"] = nl.moment_label(nl.NONLINEAR, rows[-1])
    return {
        "stepped": nl.NONLINEAR,
        "moments": rows,
        "moment": count,
        "reached": reached,
        "end": 1.0,
        "yields_at": 0.5 if plastic else None,
        "can_yield": True,
        "contact": False,
        "mesh": {},
    }


class WhatTheToolsTake(unittest.TestCase):
    def problems(self, tool, args):
        return " ".join(catalog.validate(tool, args))

    def test_a_curve_is_a_word_or_rows(self):
        for curve in ("ramp", "unload", "study", [[0, 0], [0.5, 1], [1, 0]]):
            self.assertEqual(self.problems("add_load", dict(FORCE, curve=curve)), "", curve)
        self.assertIn("ramp, unload, study", self.problems("add_load", dict(FORCE, curve="slowly")))
        self.assertIn("curve", self.problems("add_load", dict(FORCE, curve=[[0, 0], [0, 1]])))

    def test_an_items_curve_can_be_given_back_to_the_study(self):
        self.assertEqual(self.problems("edit_study_item", {"item": "Force 1", "curve": None}), "")

    def test_the_steps_and_the_curve_of_a_study(self):
        good = {"steps": 20, "load_curve": "unload"}
        self.assertEqual(self.problems("study_settings", good), "")
        self.assertNotEqual(self.problems("study_settings", {"steps": 0}), "")
        self.assertNotEqual(self.problems("study_settings", {"steps": 101}), "")
        self.assertIn("load_curve", self.problems("study_settings", {"load_curve": "study"}))

    def test_a_materials_behaviour(self):
        def problems(**behaviour):
            return self.problems("set_study_material", {"body": "Body", "behaviour": behaviour})

        self.assertEqual(problems(model="plastic", **{"yield": 250, "tangent": 2000}), "")
        self.assertEqual(problems(model="curve", table=[[250, 0], [300, 0.02]]), "")
        self.assertIn("one of", problems(model="jelly"))
        self.assertIn("table", problems(model="curve"))
        self.assertIn("not c10", problems(model="plastic", c10=1))
        self.assertIn("number", problems(model="plastic", tangent="stiff"))


class WhichStudies(unittest.TestCase):
    def test_a_type_is_offered_only_when_it_can_be_solved(self):
        with switched_on(nl.NONLINEAR):
            self.assertIn(nl.NONLINEAR, study_kinds.kinds())
            self.assertIn("nonlinear_static", study_kinds.long_text())
            self.assertIn("make a nonlinear_static study", study_kinds.beyond_static())
            self.assertIn("Nonlinear Static Stress", study_kinds.names())
        with mock.patch.object(
            core,
            "STUDY_TYPES",
            tuple((k, t, k == "static_stress" or k == "modal") for k, t, _ok in core.STUDY_TYPES),
        ):
            self.assertEqual(study_kinds.kinds(), ("static_stress", "modal"))
            self.assertNotIn("nonlinear", study_kinds.long_text() + study_kinds.short_text())
            self.assertNotIn("nonlinear", study_kinds.beyond_static())

    def test_every_type_with_steps_has_its_words(self):
        rows = {row[0] for row in study_kinds.ROWS}
        self.assertLessEqual(set(nl.STEPPED), rows)
        with switched_on(*nl.STEPPED, "injection_molding"):
            self.assertEqual(set(study_kinds.kinds()), rows)


class TheAnswers(unittest.TestCase):
    def test_a_part_that_springs_back(self):
        said = STEPS.verdict(_solved(), 2.0)
        self.assertIn("lowest safety factor on the way is 2.5", said)
        self.assertIn("meets 2", said)
        self.assertIn("below 3", STEPS.verdict(_solved(), 3.0))

    def test_a_part_that_yields_is_not_judged_by_its_safety_factor(self):
        said = STEPS.verdict(_solved(plastic=0.02, safety=1.01), 2.0)
        self.assertIn("safety factor says little", said)
        self.assertNotIn("meets", said)

    def test_a_solve_that_stopped_says_how_far_it_came(self):
        self.assertIn("80 % of the way", STEPS.verdict(_solved(reached=0.8), 2.0))

    def test_without_a_strength_there_is_no_safety_factor(self):
        self.assertIn("No safety factor", STEPS.verdict(_solved(safety=None), 2.0))

    def test_the_moments(self):
        rows = STEPS.moment_rows(_solved()["moments"])
        self.assertEqual([r["time"] for r in rows], [0, 0.5, 1])
        self.assertEqual(rows[1]["is"], "50 % of the load")
        self.assertEqual(rows[2]["reactions"], {"Fixed 1": [0, 0, 5]})
        self.assertNotIn("safety", rows[0])

    def test_many_moments_leave_out_the_reactions(self):
        rows = STEPS.moment_rows(_solved(count=40)["moments"])
        self.assertEqual(len(rows), 41)
        self.assertFalse(any("reactions" in r for r in rows))


class WhatIsRefused(unittest.TestCase):
    """Each with a sentence that says what to do."""

    def setUp(self):
        self.kind = nl.NONLINEAR
        self.study = types.SimpleNamespace(Label="Study 1", Name="Study", rigid=[], pairs=[])
        self.done = _solved(reached=0.8)
        sim = types.SimpleNamespace(
            study_data=lambda study: {"type": self.kind},
            summary=lambda study, case=None: self.done,
            shown_case=lambda study: "t1",
        )
        patch = mock.patch.object(STEPS, "_sim", lambda: sim)
        patch.start()
        self.addCleanup(patch.stop)

    def refused(self, call, *args):
        with self.assertRaises(STEPS.UserError) as caught:
            call(*args)
        return str(caught.exception)

    def test_one_part_of_the_strain(self):
        said = self.refused(STEPS.result_keys, self.study, ["exx"], STEPS.DEFAULT)
        self.assertIn("only the equivalent strain", said)
        self.assertEqual(STEPS.result_keys(self.study, None, STEPS.DEFAULT), list(STEPS.DEFAULT))

    def test_a_moment_that_is_not_there(self):
        rows = self.done["moments"]
        self.assertIn(
            "from 0 to 1", self.refused(STEPS.moment, self.study, None, {"time": 30}, rows)
        )
        self.assertIn("80 %", self.refused(STEPS.moment, self.study, None, {"time": 0.95}, rows))
        self.assertIn(
            "over_time", self.refused(STEPS.moment, self.study, None, {"reaches": 50}, rows)
        )
        self.assertEqual(STEPS.moment(self.study, None, {"time": 0.41}, rows), "t1")

    def test_a_curve_where_none_belongs(self):
        for category, kind, word in (
            ("constraint", "fixed", "only holds"),
            ("load", "linear_global", "load_curve"),
        ):
            self.assertIn(word, self.refused(STEPS.curve, self.study, category, kind, "unload"))
        self.assertEqual(
            STEPS.curve(self.study, "load", "force", "unload"), [[0, 0], [0.5, 1], [1, 0]]
        )
        self.assertIsNone(STEPS.curve(self.study, "load", "force", "study"))

    def test_the_other_studies_take_none_of_it(self):
        self.kind = "static_stress"
        self.assertIn(
            "Nonlinear Static Stress",
            self.refused(STEPS.curve, self.study, "load", "force", "unload"),
        )
        self.assertIn("spring back", self.refused(STEPS.choice, self.study, {"model": "elastic"}))

    def test_a_connector(self):
        self.assertIn(
            "contacts", self.refused(STEPS.refuse_item, self.study, "constraint", "bolt_connector")
        )
        STEPS.refuse_item(self.study, "constraint", "fixed")

    def test_a_movement_of_the_event_studies(self):
        said = self.refused(STEPS.refuse_item, self.study, "constraint", "prescribed_translation")
        self.assertIn("use kind displacement", said)

    def test_the_settings_of_the_other_kind(self):
        self.assertIn(
            "steps is its setting",
            self.refused(STEPS.refuse_settings, self.study, {"step_intervals": 5}),
        )
        self.assertIn(
            "contacts sets", self.refused(STEPS.refuse_settings, self.study, {"friction": 0.2})
        )
        STEPS.refuse_settings(self.study, {"steps": 5, "load_curve": "ramp"})
        self.kind = nl.QUASI
        self.assertIn(
            "step_intervals", self.refused(STEPS.refuse_settings, self.study, {"steps": 5})
        )
        self.assertIn(
            "contacts changes one pair",
            self.refused(STEPS.refuse_settings, self.study, {"contact_type": "bonded"}),
        )
        STEPS.refuse_settings(self.study, {"step_intervals": 5, "friction": 0.2})


class PartsThatMeet(unittest.TestCase):
    """A Quasi-Static Event Simulation study."""

    def setUp(self):
        self.pin, self.plate, self.far = (
            types.SimpleNamespace(Name=n, Label=n) for n in ("Pin", "Plate", "Far")
        )
        met = {"type": "separation", "friction": 0.1}
        self.study = types.SimpleNamespace(
            Label="Press",
            Name="Study",
            rigid=["Pin"],
            pairs=[(self.pin, self.plate, met), (self.pin, self.far, met)],
        )
        sim = types.SimpleNamespace(
            study_data=lambda study: {"type": nl.QUASI},
            _contact_data=lambda study: ([(self.pin, self.plate, "bonded")], [], []),
        )
        patch = mock.patch.object(STEPS, "_sim", lambda: sim)
        patch.start()
        self.addCleanup(patch.stop)

    def choose(self, *args):
        return STEPS.pair_choice(self.study, *args)

    def test_a_pair(self):
        self.assertEqual(self.choose(self.pin, self.plate, "bonded", None, None), "bonded")
        self.assertEqual(self.choose(self.pin, self.far, "separation", 0.3, None), "separation")
        # (0 would be no friction at all: without a number the study's counts)
        self.assertIsNone(self.choose(self.pin, self.far, "separation", None, None))
        for asked, word in (
            (("bonded", None, None), "do not touch"),
            (("rough", None, None), "glued"),
        ):
            with self.assertRaises(STEPS.UserError) as caught:
                self.choose(self.pin, self.far, *asked)
            self.assertIn(word, str(caught.exception))

    def test_the_pairs_and_the_rigid_ones(self):
        self.study.rigid = ["Pin", "Far"]
        rows = STEPS.pairs(self.study)
        self.assertEqual((rows[0]["type"], rows[0]["friction"]), ("separation", 0.1))
        self.assertEqual(rows[1]["type"], "no_contact")
        self.assertIn("rigid", rows[1]["why"])

    def test_a_curve_counts_steps(self):
        kind = "prescribed_translation"
        self.assertEqual(
            STEPS.curve(self.study, "constraint", kind, "unload"), [[0, 0], [1, 1], [2, 0]]
        )
        own = [[0, 0], [1, 0], [2, 1]]
        self.assertEqual(STEPS.curve(self.study, "constraint", kind, own), own)
        self.assertIsNone(STEPS.curve(self.study, "constraint", kind, None))
        with self.assertRaises(STEPS.UserError):
            STEPS.curve(self.study, "constraint", kind, [[0, 0], [30, 1]])

    def test_the_force_it_takes(self):
        done = _solved(count=4)
        done.update(stepped=nl.QUASI, end=2.0)
        for r, force in zip(done["moments"], (0, 20, 35, 5, -8)):
            r.update(seconds=2.0 * r["seconds"], reactions={"Push": (0.0, 0.0, float(force))})
            r["label"] = nl.moment_label(nl.QUASI, r)
        row = STEPS.forces(done["moments"])["Push"]
        self.assertEqual((row["largest"], row["at"], row["xyz"]), (35, "Step 1", [0, 0, 35]))
        self.assertEqual(row["over_the_moments"], [0, 20, 35, 5, 8])
        self.assertIn("The largest force it takes: Push 35 N (step 1).", STEPS.verdict(done, 2.0))
        self.assertNotIn("share", STEPS.moment_rows(done["moments"], share=False)[0])


class AnEvent(unittest.TestCase):
    """An Event Simulation study."""

    def setUp(self):
        self.kind = nl.EVENT
        self.study = types.SimpleNamespace(Label="Drop", Name="Study", rigid=["Floor"], pairs=[])
        sim = types.SimpleNamespace(study_data=lambda study: {"type": self.kind})
        patch = mock.patch.object(STEPS, "_sim", lambda: sim)
        patch.start()
        self.addCleanup(patch.stop)

    def refused(self, call, *args):
        with self.assertRaises(STEPS.UserError) as caught:
            call(*args)
        return str(caught.exception)

    def test_its_settings(self):
        asked = {"event_duration": 0.002, "event_intervals": 30, "event_damping": [5, 0], "friction": 0.3}
        STEPS.refuse_settings(self.study, asked)
        made = STEPS.settings_change(self.study, asked)
        self.assertEqual(
            made,
            {
                "event_duration": 0.002,
                "event_intervals": 30,
                "rayleigh": True,
                "rayleigh_alpha": 5.0,
                "rayleigh_beta": 0.0,
                "friction": 0.3,
            },
        )
        row = STEPS.settings_row(dict(core.settings(), **made), nl.EVENT)
        self.assertEqual({k: row[k] for k in asked}, {**asked, "event_damping": [5.0, 0.0]})
        self.assertFalse(STEPS.settings_change(self.study, {"event_damping": [0, 0]})["rayleigh"])

    def test_the_settings_of_the_others(self):
        refuse = STEPS.refuse_settings
        self.assertIn("event_intervals", self.refused(refuse, self.study, {"steps": 5}))
        self.assertIn("event_intervals", self.refused(refuse, self.study, {"step_intervals": 5}))
        self.kind = nl.QUASI
        self.assertIn("Event Simulation", self.refused(refuse, self.study, {"event_duration": 1}))

    def test_the_speed_at_the_start(self):
        speed = STEPS.start_speed
        self.assertEqual(speed("linear_velocity", {"vector": [0, 0, -4429]}), {"vector": [0, 0, -4429]})
        self.assertEqual(
            speed("linear_velocity", {"vector": [0, 0, 2], "magnitude": 300, "flip": True}),
            {"vector": [0, 0, -300]},
        )
        self.assertEqual(
            speed("angular_velocity", {"options": {"velocity": 5, "axis": [1, 0, 0]}}),
            {"velocity": 5.0, "axis": [1.0, 0.0, 0.0]},
        )
        self.assertFalse(STEPS.takes_curve("load", "linear_velocity"))
        opts = {"velocity": 3}
        STEPS.refuse_speed(self.study, opts)
        self.assertEqual(opts["by"], "velocity")

    def done(self):
        done = _solved(count=4)
        done.update(
            stepped=nl.EVENT,
            end=0.002,
            reached=0.002,
            forces={"Hold": [[0, 0, 0, 0], [0.0005, 0, 0, -80], [0.001, 0, 0, 0], [0.002, 0, 0, 0]]},
            peak={"label": "Hold", "force": 90.0, "seconds": 0.0004},
            energy={"rows": [], "drift": 0.0, "at": 0.0},
        )
        for r in done["moments"]:
            r["seconds"] *= 0.002
            r["label"] = nl.moment_label(nl.EVENT, r)
        return done

    def test_the_force_of_the_hit(self):
        row = STEPS.event_forces(self.done())["Hold"]
        # (the highest is of every step of the solver, not only of the rows kept)
        self.assertEqual((row["largest"], row["time"], row["at"]), (90, 0.0004, "400 µs"))
        self.assertEqual(row["over_time"][1], [0.0005, 80])

    def test_the_verdict(self):
        done = self.done()
        hit = STEPS.impact_core.hit(done["forces"]["Hold"])
        said = STEPS.verdict(done, 2.0, {"Floor": hit})
        self.assertIn("highest force on Hold is 90 N, at 400 µs", said)
        self.assertIn("Floor is touched for", said)
        self.assertEqual(said.count("90 N"), 1)
        self.assertIn("NOTHING TOUCHES Floor", STEPS.verdict(done, 2.0, {"Floor": None}))
        self.assertNotIn("too high", said)
        early = dict(done, peak={"label": "Hold", "force": 90.0, "seconds": 0.00005})
        self.assertIn("a third too high", STEPS.verdict(early, 2.0, {"Floor": hit}))
        # (an event cut short is said once: by the engine, when it looked for it)
        short = dict(hit, ended=False)
        self.assertIn("Floor is still pushed on", STEPS.verdict(done, 2.0, {"Floor": short}))
        done["hits"] = {"Fixed 1": short}
        self.assertNotIn("Floor is still pushed on", STEPS.verdict(done, 2.0, {"Floor": short}))

    def test_parts_that_never_met_get_no_verdict(self):
        done = dict(self.done(), missed={"why": "never", "bodies": [["Part"], ["Floor"]]})
        said = STEPS.verdict(done, 2.0, {"Floor": None})
        self.assertTrue(said.startswith("Nothing was hit in this event: Part and Floor"), said)
        self.assertIn("No verdict", said)
        self.assertNotIn("safety factor", said)
        self.assertNotIn("NOTHING TOUCHES", said)  # (said once)


if __name__ == "__main__":
    unittest.main()
