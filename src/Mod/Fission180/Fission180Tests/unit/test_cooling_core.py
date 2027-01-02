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


class Doubt(unittest.TestCase):
    """A coarse grid can settle and still be twice too hot: it stands in the way of a green, never of a red."""

    def _said(self, highest, unsure, limit=85.0, room=25.0):
        done = dict(result(highest, limit, unsure=unsure), room=room, steady="settled")
        state = cool.judged(done, done["parts"][0])
        # everywhere the same: the table, the 3D view and the report (headline), the short form
        row = cool.table_rows(done)["parts"][0]
        self.assertEqual(row[0], state)
        colour, first, _more = cool.headline({"cooling": done, "words": cool.sentences(done)})
        short = cool.short_headline({"cooling": done})
        self.assertEqual(short[0], colour)
        if state == "rough":
            self.assertEqual(row[1][4], "Not judged: use a finer grid")
            self.assertEqual((colour, short[1]), ("meets", "Not judged: use a finer grid"))
            self.assertIn("is not judged against its limit", first)
            self.assertNotIn("cool enough", " ".join(cool.sentences(done)))
        if state == "over":
            sure = [" (use a finer grid to be sure)" in text for text in (row[1][4], first, short[1])]
            self.assertEqual(len(set(sure)), 1, (row, first, short))
            self.assertTrue(row[1][4].startswith("Too hot"))
            self.assertEqual(colour, "below")
            return "over, perhaps" if sure[0] else "over"
        return state

    def test_under_or_over_with_little_or_much_doubt(self):
        self.assertEqual(self._said(60.0, 2.0), "ok")
        self.assertEqual(self._said(60.0, 26.0), "rough")
        self.assertEqual(self._said(95.0, 2.0), "over")
        self.assertEqual(self._said(95.0, 11.0), "over, perhaps")

    def test_more_than_a_quarter_of_the_rise(self):
        self.assertEqual(self._said(45.0, 4.9), "ok")
        self.assertEqual(self._said(45.0, 5.1), "rough")
        self.assertEqual(self._said(200.0, 50.0), "over, perhaps")
        self.assertEqual(self._said(200.0, 40.0), "over")

    def test_more_than_the_way_to_the_limit(self):
        self.assertEqual(self._said(80.0, 4.9), "close")
        self.assertEqual(self._said(80.0, 5.1), "rough")
        self.assertEqual(self._said(86.0, 1.5), "over, perhaps")
        self.assertEqual(self._said(86.0, 0.5), "over")

    def test_a_cool_part_is_not_held_up_by_a_degree(self):
        self.assertEqual(self._said(27.0, 1.5), "ok")
        self.assertEqual(self._said(27.0, 2.1), "rough")

    def test_a_doubt_nobody_knows_is_never_green(self):
        self.assertEqual(self._said(40.0, None), "rough")
        self.assertEqual(self._said(40.0, float("nan")), "rough")
        self.assertEqual(self._said(95.0, None), "over, perhaps")

    def test_the_solvers_own_word_is_enough(self):
        done = dict(result(27.0, 85.0, unsure=1.2), room=25.0, steady="settled")
        self.assertEqual(cool.judged(done, done["parts"][0]), "ok")
        done["parts"][0]["vague"] = True
        self.assertEqual(cool.judged(done, done["parts"][0]), "rough")

    def test_a_part_without_a_limit_has_nothing_to_judge(self):
        self.assertEqual(self._said(200.0, 90.0, limit=None), "none")
        done = dict(result(200.0, None, unsure=90.0), room=25.0, steady="settled")
        self.assertIn("Do not rely on the temperature of U1 yet", " ".join(cool.sentences(done)))
        self.assertIn("Do not rely on the temperature of U1 yet", " ".join(cool.sure_words(done)))  # (what the AI tools read)
        done["parts"][0]["unsure"] = 5.0
        self.assertNotIn("Do not rely", " ".join(cool.sentences(done)))

    def _part(self, highest=60.0, **more):
        done = dict(result(60.0 if highest is None else highest, 85.0), room=25.0, steady="settled")
        done["parts"][0].update(more, highest=highest)
        return done, done["parts"][0]

    def test_a_part_that_is_not_on_the_grid_as_drawn(self):
        for why, highest in (("gap", 40.0), ("thin", 40.0), ("wall", 40.0), ("small", None), ("opening", None)):
            done, part = self._part(highest, why=why, state="rough" if highest is None else "ok", unsure=1.0 if highest else None)
            self.assertEqual(cool.judged(done, part), "rough", why)
            self.assertEqual(cool.judged_words(done, part), cool.WHY[why][0])
            self.assertEqual(cool.short_headline({"cooling": done}), ("meets", "U1 is not judged"))
            said = " ".join(cool.sentences(done))
            self.assertIn("U1 is not judged against its limit of 85 °C: it ", said)
            self.assertNotIn("cool enough", said)
            self.assertNotIn("iner grid", said.lower())
            self.assertEqual(cool.table_rows(done)["parts"][0][1][1], "40 °C" if highest else "-")
            cool.sure_words(done), cool.middle_words(done)
        # a lost gap makes it look cooler than it is: a red is sure
        done, part = self._part(95.0, why="gap", state="over")
        self.assertEqual(cool.judged_words(done, part), "Too hot")
        done, part = self._part(95.0, why="thin", state="over")
        self.assertEqual(cool.judged_words(done, part), "Too hot" + cool.TO_BE_SURE)

    def test_under_only_if_the_notes_do_not_count(self):
        done, part = self._part(60.0, warmer=30.0, state=cool.part_state(60.0, 85.0, 32.0))
        self.assertEqual((cool.judged(done, part), cool.judged_words(done, part)), ("close", cool.MAYBE))
        self.assertEqual(cool.short_headline({"cooling": done}), ("meets", "U1 may be over its limit"))
        self.assertEqual(cool.sentences(done)[0],
                         "U1 is under its limit of 85 °C, but not surely: it gets to 60 °C and may really get up to 92 °C.")
        done, part = self._part(80.0, warmer=1.0, state="close")
        self.assertEqual(cool.judged_words(done, part), "Close to its limit")

    def test_no_finer_grid_is_asked_for_on_the_finest(self):
        for highest, unsure in ((60.0, 26.0), (95.0, 11.0), (60.0, None)):
            done, part = self._part(highest, unsure=unsure, state=cool.part_state(highest, 85.0, unsure))
            for grid, asked in (("normal", True), ("fine", False)):
                done["grid"] = grid
                said = " ".join([cool.judged_words(done, part), cool.short_headline({"cooling": done})[1], cool.sentences(done)[0]])
                self.assertEqual("a finer grid" in said.lower(), asked, said)
        for text in (cool.lost_gap_words([("A", "B", 0.08)], False), cool.lost_wall_words(["A"], True, True)):
            self.assertNotIn("hoose a finer Grid", text)

    def test_a_calculation_with_less_heat_than_given(self):
        done, part = self._part(60.0)
        done["balance"]["given"] = 5.0
        self.assertTrue(cool.trusted(done))
        done["balance"]["given"] = 7.0
        self.assertFalse(cool.trusted(done))
        self.assertEqual(cool.judged(done, part), "unknown")
        self.assertIn("are given 7 W of heat, but the calculation had only 5 W", cool.sentences(done)[0])
        self.assertEqual(cool.short_headline({"cooling": done})[0], "below")

    def test_out_of_date_is_said_first_and_never_green(self):
        done, part = self._part(60.0)
        self.assertEqual(cool.state_of(done), "above")
        done["stale"] = True
        self.assertEqual(cool.judged(done, part), "stale")
        self.assertEqual(cool.sentences(done)[0], cool.OUT_OF_DATE)
        self.assertEqual(cool.short_headline({"cooling": done}), ("none", "Out of date: solve again"))
        done["stale"] = False
        said = cool.headline({"cooling": done, "words": cool.sentences(done), "stale": True})
        self.assertEqual(said[:2], ("none", cool.OUT_OF_DATE))

    def test_the_solvers_sentence_about_it_is_said_in_our_words(self):
        said = cool.solver_words("Settled. Finer cells could change it by 9 degrees. That is too much to judge Chip: use a finer grid.")
        self.assertEqual(said, "Settled.")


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


class Window(unittest.TestCase):
    """What the Cooling Results window and the AI tools say."""

    DONE = {
        "converged": True,
        "words": "Settled.",
        "parts": [
            {"label": "Chip", "highest": 90.0, "limit": 85.0, "state": "over", "power": 3.0, "unsure": 2.0},
            {"label": "Lid", "highest": 40.0, "limit": None, "state": "none", "power": 0.0, "unsure": 2.0},
        ],
        "fans": [{"label": "Fan 1", "flow": 5.0 / 3600.0, "pressure": 4.0, "speed": 1.0, "temperature": 31.0}],
        "vents": [
            {"label": "Low", "flow_in": 4.0 / 3600.0, "flow_out": 0.0, "temperature": None, "pressure": 0.1, "heat": 0.0},
            {"label": "Both", "flow_in": 1.0 / 3600.0, "flow_out": 2.0 / 3600.0, "temperature": 35.0, "pressure": 0.1, "heat": 0.0},
        ],
        "balance": {"made": 3.0, "by_air": 2.0, "by_radiation": 1.0, "missing": 0.0},
    }

    def test_the_tables(self):
        rows = cool.table_rows(self.DONE)
        self.assertEqual(rows["parts"][0], ("over", ("Chip", "90 °C", "85 °C", "3 W", "Too hot")))
        self.assertEqual(rows["parts"][1], ("none", ("Lid", "40 °C", "-", "-", "")))
        self.assertEqual(rows["openings"][0], ("Fan 1", "5 m³/h", "4 Pa", "31 °C"))
        self.assertEqual(rows["openings"][1][1:], ("4 m³/h in", "0.1 Pa", "-"))
        self.assertEqual(rows["openings"][2][1], "1 m³/h in + 2 m³/h out")
        self.assertEqual(rows["openings"][2][3], "35 °C")

    def test_nothing_is_said_twice(self):
        said = " ".join(cool.middle_words(self.DONE))
        self.assertNotIn("Fan 1 moves", said)
        self.assertNotIn("too hot", said)
        self.assertIn("moving air takes", said)
        self.assertNotIn("may be off", said)
        sure = cool.sure_words(self.DONE)
        self.assertEqual((sure[0], sure[-1], len(sure)), ("Settled.", cool.LIMITS_SHORT, 3))
        self.assertIn("off by about 2 °C", sure[1])
        self.assertIn("3.6 °F", " ".join(cool.sure_words(self.DONE, {"temperature": "°F"})))

    def test_the_grid_in_words_with_what_to_do(self):
        gaps = "A gap of 8 mm has only %d cells across it (6 are wanted): up to 50 %% too much air can go through it."
        self.assertEqual(cool.grid_words(gaps % 6, "fast"), "")
        self.assertIn("up to 22 % too much air", cool.grid_words(gaps % 3, "fast"))
        self.assertIn("choose Normal or Fine", cool.grid_words(gaps % 1, "fast"))
        self.assertIn("really be warmer than shown", cool.grid_words(gaps % 2, "normal"))
        self.assertIn("the finest grid", cool.grid_words(gaps % 2, "fine"))
        self.assertEqual(cool.grid_words("With about 60000 cells there is room for only 2 across some gaps between parts.", "fast"), "")
        said = cool.grid_words("Fan 1 is only 2 cells wide: the air through it is a rough guess. Use more cells.", "normal")
        self.assertEqual(said, "Fan 1 is small for the grid: the air through it is a rough guess. Airflow Settings: choose Fine "
                               "for a surer result.")
        self.assertEqual(cool.grid_words("Vent 1 is closed off by a body right behind it.", "fast"),
                         "Vent 1 is closed off by a body right behind it.")
        # a body the grid cannot hold is said, not kept quiet, and only once
        thin = "Case is thinner than the cells; it was made one cell thick."
        self.assertIn("Case", cool.grid_words(thin, "fast"))
        self.assertIn("rough guess", cool.grid_words(thin, "fast"))
        lost = [("error", cool.lost_wall_words(["Case"], True))]
        self.assertTrue(cool.said_by_lost(thin, lost))
        self.assertFalse(cool.said_by_lost(thin, []))
        self.assertFalse(cool.said_by_lost("Vent 1 is closed off by a body right behind it.", lost))
        self.assertEqual(cool.grid_words("The walls of Case are lost on this grid: air would pass where the drawing is closed. "
                                         "Use more cells.", "fast"), cool.lost_wall_words(["Case"], True))
        partly = cool.grid_words("Parts of Air Duct are thinner than the cells; there they were made one cell thick.", "fast")
        self.assertIn("walls of Air Duct are calculated in steps", partly)
        self.assertIn("choose Normal or Fine", partly)
        many = "The many small faces need 104490 cells, more than the 60000 asked for."
        self.assertIn("104490 cells", cool.grid_words(many, "fast"))
        self.assertEqual((cool.only_time(many), cool.only_time(thin)), (True, False))
        # (an upright plate 40 mm high, 10 K warmer: Ra 60,000 and Nu 8.72 by the formula, so 2 x 40 / 8.72 mm)
        self.assertAlmostEqual(cool.warm_layer(40.0, 1.56e-5, 2.21e-5, 25.0), 9.17, delta=0.02)
        self.assertLess(cool.warm_layer(40.0, 1.56e-5, 2.21e-5, 25.0), cool.warm_layer(400.0, 1.56e-5, 2.21e-5, 25.0))
        self.assertIn("a slot in Sink", cool.lost_gap_words([("Sink", "Sink", 0.4)]))
        self.assertIn("Lid and Can", cool.lost_gap_words([("Lid", "Can", 0.4)]))

    def test_coarse_gaps_count_as_doubt(self):
        self.assertEqual(cool.grid_doubt(["A gap of 8 mm has only 2 cells across it (6 are wanted): up to 50 % too much."]), 0.5)
        self.assertAlmostEqual(cool.grid_doubt(["Fan 2 is only 3 cells wide: a rough guess.", "Lid is thin."]), 2.0 / 9.0)
        self.assertEqual(cool.grid_doubt(["A gap of 8 mm has only 6 cells across it"]), 0.0)
        rough = "Settled: still. Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down."
        self.assertEqual((cool.turbulent_doubt(rough), cool.turbulent_doubt("Settled: off by about 5 %.")), (0.2, 0.0))
        try:
            from fission180 import air_grid_core as ag
        except ImportError:
            return
        self.assertEqual(ag.SURE_GAP, cool.GAP_ENOUGH)
        for cells in (2, 3, 5):
            self.assertAlmostEqual(ag.gap_error(cells), cool.grid_doubt(["A gap of 8 mm has only %d cells across it" % cells]))
        rough = cool.grid_words("A gap of 8 mm has only 2 cells across it", "fast")
        self.assertIn(rough, cool.sure_words(dict(self.DONE, rough=[rough])))
        self.assertNotIn(rough, cool.middle_words(dict(self.DONE, rough=[rough])))

    def _cool(self, **other):
        parts = [dict(self.DONE["parts"][0], highest=60.0, state="ok"), self.DONE["parts"][1]]
        return dict(self.DONE, parts=parts, **other)

    def test_no_part_is_judged_when_it_did_not_settle(self):
        for parts in (self._cool(), self.DONE):
            done = dict(parts, converged=False, words="Not settled: do not rely on them.")
            self.assertEqual(cool.sentences(done)[0], cool.NOT_SETTLED)
            said = " ".join(cool.sentences(done))
            for never in ("cool enough", "too hot", "Under the limit"):
                self.assertNotIn(never, said)
            self.assertEqual(cool.judged(done, done["parts"][0]), "unknown")
            self.assertEqual(cool.table_rows(done)["parts"][0][0], "unknown")
            self.assertEqual(cool.table_rows(done)["parts"][0][1][-1], cool.STATES["unknown"])
            self.assertEqual(cool.state_of(done), "below")
        self.assertEqual(cool.judged(self._cool(), self._cool()["parts"][0]), "ok")

    def test_a_solver_that_calls_it_settled_is_not_believed_alone(self):
        fine = self._cool(steady="settled", words="Settled: nothing changes.")
        self.assertTrue(cool.trusted(fine))
        heat = dict(fine["balance"])
        for bad in (
            dict(balance=dict(heat, missing=0.61)),
            dict(balance=dict(heat, by_air=0.1)),  # (it says 0 missing; its own numbers do not add up)
            dict(balance=dict(heat, by_air=9.0)),
            dict(balance=dict(heat, by_air=None)),
            dict(balance=dict(heat, missing=float("nan"))),
            dict(words="Not settled: 61 % of the heat is unaccounted for."),
            dict(steady="moving"),
        ):
            done = dict(fine, **bad)
            self.assertFalse(cool.trusted(done), bad)
            self.assertEqual(cool.judged(done, done["parts"][0]), "unknown")
            said = cool.sentences(done)
            self.assertEqual(said[0], cool.NOT_SETTLED)
            if "balance" in bad:
                self.assertEqual(said[1], cool.HEAT_LOST)
                self.assertNotIn(fine["words"], said)

    def test_air_that_swings_much_is_not_settled(self):
        done = self._cool(converged=False, steady="moving", words="Not settled: the air keeps swinging.")
        done["parts"][0]["swing"] = 9.0
        self.assertFalse(cool.swings(done))
        self.assertEqual(cool.sentences(done)[0], cool.ONLY_AVERAGES)
        self.assertEqual((cool.state_of(done), cool.judged(done, done["parts"][0])), ("below", "unknown"))
        self.assertEqual(cool.short_headline({"cooling": done}), ("below", "Did not settle: only averages"))

    def test_a_little_swing_is_judged_on_its_highest_and_said(self):
        done = self._cool(steady="swings", words="Swings a little: the air does not come to rest.")
        done["parts"][0].update(highest=71.7, peak=72.4, swing=1.3)
        said = cool.sentences(done)
        self.assertEqual(said[0], "Every part with a limit stays cool enough: Chip gets to 71.7 °C, up to 72.4 °C as the air swings, "
                                  "and may have 85 °C.")
        self.assertEqual(cool.table_rows(done)["parts"][0][1][1], "71.7 °C, up to 72.4 °C")
        self.assertIn("(the air swings)", cool.short_headline({"cooling": done})[1])
        done["parts"][0].update(highest=84.7, peak=85.6, state=cool.part_state(85.6, 85.0), unsure=0.3)
        self.assertTrue(cool.sentences(done)[0].startswith("Chip is too hot: 84.7 °C, up to 85.6 °C as the air swings, 0.6 °C over"))
        self.assertEqual(cool.state_of(done), "below")
        plain = self._cool(steady="settled")
        plain["parts"][0].update(peak=60.0, swing=0.2)
        self.assertNotIn("up to", " ".join(cool.sentences(plain)[:2]))

    def test_a_grilles_hole_size(self):
        self.assertEqual(cool.KINDS["vent"]["options"]["hole"], 0.0)
        self.assertIn("hole", [row[0] for row in cool.shown_values("vent", {"free": 40.0, "filter": 0.0, "hole": 0.0})])
        self.assertTrue(cool.asks_hole({"free": 40.0, "filter": 0.0, "hole": 0.0}))
        self.assertTrue(cool.asks_hole({"free": 40.0, "filter": 0.0}))  # (a study from before the value)
        self.assertFalse(cool.asks_hole({"free": 40.0, "filter": 0.0, "hole": 2.0}))
        self.assertFalse(cool.asks_hole({"free": 100.0, "filter": 5.0, "hole": 0.0}))
        self.assertIn("less air", cool.hole_words("Vent 1"))
        self.assertTrue(cool.problems("vent", {"free": 40.0, "filter": 0.0, "hole": -1.0}))
        self.assertIn("2 mm holes", cool.describe("vent", {"free": 40.0, "filter": 0.0, "hole": 2.0}))
        self.assertNotIn("holes", cool.describe("vent", {"free": 40.0, "filter": 0.0, "hole": 0.0}))

    def test_holes_nobody_measured_are_a_doubt(self):
        self.assertAlmostEqual(cool.hole_doubt(4.0, 4.0), 0.0)
        self.assertAlmostEqual(cool.hole_doubt(1.0, 1.728), 0.2)
        self.assertEqual(cool.hole_doubt(1.0, 100.0), 1.0)

    def test_an_open_area_as_drawn(self):
        self.assertEqual(cool.problems("vent", {"free": None, "filter": 0.0, "hole": 0.0}), [])
        self.assertTrue(cool.problems("vent", {"free": 0.0, "filter": 0.0, "hole": 0.0}))
        self.assertEqual(cool.describe("vent", {"free": None, "filter": 0.0, "hole": 0.0}), "Vent open as drawn")

    def test_what_is_left_unsaid(self):
        self.assertEqual(cool.filled("fan", {"free_flow": 40, "stall": 30})["given"], "curve")
        self.assertEqual(cool.filled("fan", {"flow": 4})["given"], "flow")
        self.assertEqual(cool.filled("fan", {"stall": 30}, {"given": "curve"})["given"], "curve")
        self.assertIs(cool.filled("part_heat", {"power": 2, "limit": 60})["limited"], True)
        self.assertEqual(cool.filled("vent", {}), {})
        for kind, given in (("fan", {"stall": 30}), ("fan", {"flow": 4, "stall": 30}), ("fan", {"given": "flow", "stall": 30}),
                            ("fan", {"given": "curve", "flow": 3}), ("fan", {"flip": "no"}), ("fan", {"flip": 1}),
                            ("part_heat", {"limited": "no"}), ("part_heat", {"limited": False, "limit": 60})):
            self.assertRaises(ValueError, cool.filled, kind, given)
        self.assertTrue(cool.problems("part_heat", {"power": 2.0, "limited": "no", "limit": 60.0}))

    def test_green_needs_room_for_the_known_error(self):
        self.assertEqual(cool.part_state(70.0, 85.0), "ok")
        self.assertEqual(cool.part_state(70.0, 85.0, 16.0), "close")
        self.assertEqual(cool.part_state(76.0, 85.0, 1.0), "close")

    def test_doubt_is_never_left_out(self):
        unknown = dict(self.DONE, parts=[dict(p, unsure=None) for p in self.DONE["parts"]])
        self.assertIn(cool.NO_DOUBT_KNOWN, cool.sure_words(unknown))
        swinging = dict(self.DONE, parts=[dict(p, swing=1.5) for p in self.DONE["parts"]])
        self.assertIn("move by up to 1.5 °C from lowest to highest", " ".join(cool.sure_words(swinging)))
        self.assertEqual(cool.solver_words("Settled: still. Finer cells could still change it by 2.0 degrees."), "Settled: still.")
        rough = "Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down."
        self.assertEqual(cool.solver_words("Settled: still. Finer cells could still change it by 2.0 degrees. " + rough), "Settled: still. " + cool.FAST_AIR)
        still = cool.solver_words("Settled: the air still moves a little, but the highest temperatures with it by 0.3 degrees at most. " + rough)
        self.assertEqual(still, cool.HARDLY_MOVES + " " + cool.FAST_AIR)
        for start, more in (
            ("Swings a little: the air never comes to rest, but its average does.", " Chip is at 81.7 degrees on average and goes up to 82.4. "),
            ("Not settled: the numbers were still moving when the calculation ended. Do not rely on them.",
             " U 1 went up and down between 80.1 and 95.0 degrees. "),
        ):
            self.assertEqual(cool.solver_words(start + more + rough), start + " " + cool.FAST_AIR)

    def test_every_kind_has_its_words(self):
        for kind in cool.KINDS:
            self.assertIn(("load", kind), cool.ICONS)
            self.assertTrue(cool.NOTES[kind])
            self.assertTrue(set(row[0] for row in cool.VALUES[kind]) <= set(cool.KINDS[kind]["options"]))


class Tools(unittest.TestCase):
    """What an AI is told is what the study takes."""

    def test_the_words_name_every_kind_and_option(self):
        from fission180.ai.catalog import cooling_tools as tools

        for kind, info in cool.KINDS.items():
            self.assertIn(kind, tools._LOAD)
            for option in info["options"]:
                if option != "flip":
                    self.assertIn(option.split("_")[0], tools._LOAD, "%s: %s" % (kind, option))
        self.assertEqual({k: set(v) for k, v in tools.OPTIONS.items()}, {k: set(v["options"]) for k, v in cool.KINDS.items()})
        self.assertEqual(tools.KIND, cool.KIND)
        self.assertEqual(tools.READY, dict((k, ok) for k, _t, ok in core.STUDY_TYPES)[cool.KIND])
        self.assertEqual((tools.GRIDS, tools.STANDS), (tuple(r[0] for r in cool.GRIDS), tuple(r[0] for r in cool.STANDS)))
        self.assertEqual(set(tools.AIRFLOW_KEYS), set(cool.AIR))
        out = []
        tools.problems({"kind": "fan", "magnitude": 3}, out)
        self.assertIn("free_flow", out[0])
        for options, wrong in (({"flow": 3, "flip": True}, 0), ({"flow": "3"}, 1), ({"flip": "no"}, 1), ({"given": "data"}, 1),
                               ({"watts": 3}, 1), ({"flow": True}, 1)):
            out = []
            tools.problems({"kind": "fan", "options": options}, out)
            self.assertEqual(len(out), wrong, (options, out))
        out = []
        tools.problems({"kind": "vent", "options": {"free": None}}, out)
        self.assertEqual(out, [])

    def test_which_notes_are_about_gaps(self):
        self.assertTrue(cool.on_a_gap("A gap of 4 mm has only 2 cells across it (6 are wanted): up to 50 % too much."))
        self.assertFalse(cool.on_a_gap("Vent 1 is only 3 cells wide: the air through it is a rough guess."))
        self.assertEqual(cool.narrow_opening("Vent 1 is only 3 cells wide: the air through it is a rough guess."), "Vent 1")
        self.assertIsNone(cool.narrow_opening("Lid is thin."))
        self.assertIn("about 18 %", cool.split_words(0.182, "normal"))
        self.assertIn("choose Fine", cool.split_words(0.182, "normal"))
        self.assertNotIn("Settings", cool.split_words(0.182, "fine"))

    def test_heat_through_thin_air_and_wider_gaps(self):
        said = cool.across_words([("Chip", "Spreader", 0.15)])
        self.assertIn("between Chip and Spreader (0.15 mm)", said)
        self.assertIn("much warmer", said)
        said = cool.counted_gap_words([("Sink", "Spreader", 0.09)])
        self.assertIn("Sink and Spreader (about 0.09 mm) are drawn with a little air", said)
        self.assertNotIn(cool.LOST_GAPS, said)
        self.assertIn("Pad is thin and slanted or round, between two other parts", cool.thick_sheet_words(["Pad"]))
        self.assertIn("A, B are each thin", cool.thick_sheet_words(["A", "B"]))
        said = cool.wider_words(1.25, 1.6, 2.4, "normal")
        self.assertIn("1.6 mm is 2.4 mm wide", said)
        self.assertIn("125 %", said)
        self.assertIn("choose Fine", said)
        self.assertNotIn("Settings", cool.wider_words(1.25, 1.6, 2.4, "fine"))

    def test_a_layer_the_grid_does_not_have(self):
        one = cool.lost_layer_words(["Sleeve"], False)
        self.assertIn("Sleeve is too thin for a cell of the grid: the heat is held back as drawn, but its own temperature is not known", one)
        self.assertNotIn("finer", one)
        self.assertIn("A, B are too thin", cool.lost_layer_words(["A", "B"]))
        self.assertIn("a finer Grid may", cool.lost_layer_words(["A"]))

    def test_every_reason_has_a_line_and_a_sentence(self):
        for short, long_ in cool.WHY.values():
            self.assertTrue(short.startswith("Not judged: "), short)
            said = long_(part="U1", limit="85 °C", temperature="90 °C")
            self.assertTrue(said.startswith("U1 is not judged against its limit of 85 °C: it "), said)
            self.assertNotIn("{", said)

    def test_a_holes_width_in_the_designs_units(self):
        self.assertEqual(cool.width_words(3.64), "3.6 mm")
        self.assertEqual(cool.width_words(4.0, {"length": "in"}), "0.16 in")


if __name__ == "__main__":
    unittest.main()
