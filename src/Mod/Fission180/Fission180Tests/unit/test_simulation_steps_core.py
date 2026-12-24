# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window's rules for the studies solved step by step (fission180/simulation_steps_core.py) without
FreeCAD: typed tables, units, load curves, the behaviour of a material in words, the report's rows,
reaction forces over the steps."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import simulation_core as core  # noqa: E402
from fission180 import simulation_nonlinear_core as nl  # noqa: E402
from fission180 import simulation_results_core as rcore  # noqa: E402
from fission180 import simulation_steps_core as steps  # noqa: E402

KIND = nl.NONLINEAR
PSI = 0.00689475729
STEEL = {"youngs_mpa": 210000.0, "poisson": 0.3, "yield_mpa": 250.0, "ultimate_mpa": 400.0}
RUBBER = {"youngs_mpa": 6.0, "poisson": 0.49}


class Tables(unittest.TestCase):
    def read(self, texts, columns=steps.CURVE_COLUMNS):
        return steps.table_rows(texts, columns)

    def test_numbers_and_empty_rows(self):
        rows, wrong = self.read([["0", "0"], ["", " "], ["0,5", "1/2"], [1.0, 0.1 + 0.2]])
        self.assertEqual((rows, wrong), ([[0, 0], [0.5, 0.5], [1.0, 0.1 + 0.2]], ""))

    def test_a_text_that_is_no_number(self):
        rows, wrong = self.read([["0", "0"], ["half", "1"]])
        self.assertEqual(rows, [[0, 0]])
        self.assertTrue(wrong.startswith("Row 2, Time: "), wrong)
        self.assertTrue(self.read([["0", ""]])[1].startswith("Row 1, Share: "))

    def test_stress_in_the_designs_unit(self):
        columns = steps.stress_columns("psi")
        self.assertEqual(columns[0][0], "True Stress (psi)")
        rows, wrong = self.read([["36000", "0"], ["300 MPa", "0.1"]], columns)
        self.assertEqual(wrong, "")
        self.assertAlmostEqual(rows[0][0], 36000 * PSI)
        self.assertAlmostEqual(rows[1][0], 300.0)
        self.assertEqual(steps.cell_text(36000 * PSI, "pressure", "psi"), "36000")

    def test_add_row(self):
        self.assertEqual(steps.next_row([]), [0.0, 0.0])
        self.assertEqual(steps.next_row([[0.0, 0.0], [0.5, 1.0]]), [1.0, 1.0])
        table = [[250.0, 0.0]]
        for _row in range(3):  # (every added row is one the study takes)
            table.append(steps.next_stress_row(table))
            self.assertEqual(nl.table_problem("Steel", STEEL, table), "")

    def test_the_first_table_is_right(self):
        for props in (STEEL, dict(STEEL, ultimate_strain=0.25)):
            table = steps.starting_table(props)
            self.assertEqual(nl.table_problem("Steel", props, table), "")
        self.assertGreater(table[1][0], 400.0)  # (true stress: on the area as it is then)


class Curves(unittest.TestCase):
    def test_who_has_one(self):
        self.assertTrue(steps.own_curve("load", "force"))
        self.assertTrue(steps.own_curve("load", "remote_moment"))
        self.assertTrue(steps.own_curve("constraint", "displacement"))
        for category, kind in (
            ("load", "linear_global"),
            ("load", "angular_global"),
            ("load", "point_mass"),
            ("load", "heat_source"),
            ("constraint", "fixed"),
            ("mesh", "local"),
        ):
            self.assertFalse(steps.own_curve(category, kind), kind)

    def test_words(self):
        self.assertEqual(steps.curve_words(KIND, {"curve": [[0, 0], [1, 1]]}), ", own load curve")
        self.assertEqual(steps.curve_words(KIND, {}), "")
        self.assertEqual(steps.curve_words("static_stress", {"curve": [[0, 0], [1, 1]]}), "")

    def test_setting_rows(self):
        opts = core.settings({"steps": 4, "load_curve": "table", "load_table": [[0, 0], [0.4, 1], [1, 0.5]]})
        self.assertEqual(
            steps.setting_rows(KIND, opts),
            [("Number of steps", "4"), ("Load curve", "Table: 0 % at 0, 100 % at 0.4, 50 % at 1")],
        )
        self.assertEqual(steps.setting_rows("static_stress", opts), [])


class Behaviour(unittest.TestCase):
    def test_said_in_the_designs_unit(self):
        words, wrong = steps.said("Steel", STEEL, {}, "psi")
        self.assertEqual(wrong, "")
        self.assertIn("yields at 36260 psi", words)
        self.assertNotIn("MPa", words)
        self.assertIn("250 MPa", steps.said("Steel", STEEL, {}, "MPa")[0])
        self.assertIn("springs back", steps.said("Steel", STEEL, {"model": "elastic"}, "MPa")[0])

    def test_what_is_wrong(self):
        words, wrong = steps.said("Steel", STEEL, {"model": "mooney"}, "MPa")
        self.assertEqual(words, "")
        self.assertIn("type C10 and C01", wrong)
        choice = {"model": "plastic", "numbers": {"tangent": 1e9}}
        self.assertIn("psi", steps.said("Steel", STEEL, choice, "psi")[1])

    def test_numbers(self):
        c10, c01, d1 = steps.number_fields("mooney", "psi")
        self.assertEqual([f[0] for f in (c10, c01, d1)], ["c10", "c01", "d1"])
        self.assertAlmostEqual(steps.read_number("100", c10)[0], 100 * PSI)
        self.assertAlmostEqual(steps.read_number("1 MPa", c10)[0], 1.0)
        self.assertAlmostEqual(steps.read_number("0.001", d1)[0], 0.001 / PSI)  # (1/psi to 1/MPa)
        self.assertEqual(steps.number_text(0.001 / PSI, d1), "0.001")
        self.assertEqual(steps.read_number(" ", c10), (None, ""))
        self.assertTrue(steps.read_number("x", c10)[1].startswith("C10: "))

    def test_what_the_material_gives(self):
        self.assertEqual(steps.from_material("plastic", STEEL), {"yield": 250.0, "tangent": 0.0})
        found = steps.from_material("neo_hooke", RUBBER)
        self.assertAlmostEqual(found["c10"], 6.0 / 1.49 / 4)
        self.assertEqual(set(steps.from_material("mooney", RUBBER)), {"d1"})


def _row(number, seconds, share, moved, stress, plastic=0.0, **more):
    row = {
        "number": number, "seconds": seconds, "share": share, "displacement": moved,
        "von_mises": stress, "plastic": plastic, "falling": False, "off": False, "reactions": {},
    }  # fmt: skip
    row.update(more)
    row["label"] = nl.moment_label(KIND, row)
    return row


def _done(**more):
    done = {
        "moments": [
            _row(0, 0.0, 0.0, 0.0, 0.0),
            _row(1, 0.5, 1.0, 25.4, 260.0, 0.01, reactions={"Fixed 1": [3.0, 0.0, 4.0]}),
            _row(2, 1.0, 0.0, 5.0, 40.0, 0.01, falling=True, off=True),
        ],
        "spans": {"displacement": [0.0, 25.4]},
        "reached": 1.0,
        "end": 1.0,
        "can_yield": True,
        "yields_at": 0.5,
    }
    done.update(more)
    return done


class Results(unittest.TestCase):
    def test_verdict(self):
        state, head, more = steps.verdict(KIND, _done(), "in", "psi")
        self.assertEqual((state, head), ("meets", "It moves up to 1 in (100 % of the load)."))
        self.assertIn("1 % of permanent strain", more[0])
        self.assertNotIn(" mm", head + " ".join(more))
        state, head, _more = steps.verdict(KIND, _done(reached=0.5))
        self.assertEqual(state, "below")
        self.assertIn("only up to 50 %", head)

    def test_short_in_inches(self):
        done = _done(can_yield=False, moments=[_row(1, 1.0, 1.0, 25.4, 10.0)])
        self.assertEqual(nl.short(KIND, done, steps.writers("in", "psi")[0]), ("none", "Moves 1 in"))
        self.assertEqual(nl.short(KIND, done), ("none", "Moves 25.4 mm"))

    def test_an_event(self):
        kind = nl.EVENT
        done = {
            "moments": [
                {"seconds": 0.0, "displacement": 0.0, "von_mises": 0.0, "velocity": 3000.0},
                {"seconds": 2e-5, "displacement": 0.1, "von_mises": 9.0, "velocity": 2500.0},
            ],
            "forces": {"Fixed 1": [[1e-5, 0, 0, 3.0], [1.5e-5, 0, 4.0, 3.0], [2e-5, 0, 0, 0]]},
            "peak": {"label": "Fixed 1", "force": 6.0, "seconds": 1.4e-5},
            "energy": {"drift": 0.001, "at": 2e-5, "rows": [
                {"seconds": 1e-5, "start": 10.5, "kinetic": 8.0, "internal": 1.0, "contact": 1.0, "friction": 0.0, "damping": 0.0},
                {"seconds": 2e-5, "kinetic": 5.0, "internal": 3.0, "contact": 0.0, "friction": -2.0, "damping": 0.0},
            ]},
        }  # fmt: skip
        table = steps.moment_table(kind, done)
        self.assertEqual(table[0][-1], "Highest speed (m/s)")
        self.assertEqual(table[1][-1], "2.5")
        self.assertEqual(steps.reaction_names(done), ["Fixed 1"])
        self.assertEqual(steps.reaction_over(done, "Fixed 1")[0], [3.0, 5.0, 0.0])
        self.assertEqual(steps.highest_force(done, "Fixed 1"), (6.0, 1.4e-5))
        done.pop("peak")
        self.assertEqual(steps.highest_force(done, "Fixed 1"), (5.0, 1.5e-5))
        lines = dict(steps.energy_lines(done))
        self.assertEqual(steps.energy_times(done), [0.0, 1e-5, 2e-5])
        self.assertEqual(lines["Kinetic"], [10.5, 8.0, 5.0])
        self.assertEqual(lines["Sum"], [10.5, 10.0, 10.0])
        self.assertEqual(lines["Lost"], [0.0, 0.0, 2.0])
        self.assertIn("within 3 %", steps.energy_said(done))
        self.assertEqual(steps.x_unit(kind, done["moments"])[0], "µs")
        self.assertEqual(steps.x_text(kind, done["moments"])(1.5e-5), "15 µs")
        rows = dict(steps.setting_rows(kind, core.settings({"event_duration": 2e-5})))
        self.assertEqual(rows["Total event duration"], "20 µs")
        self.assertEqual(rows["Damping"], "none")

    def test_units_of_an_event(self):
        self.assertEqual(rcore.result_keys(nl.EVENT)[-2:], ["velocity", "acceleration"])
        self.assertNotIn("velocity", rcore.result_keys(nl.QUASI))
        self.assertEqual(rcore.design_unit("velocity", "mm"), "m/s")
        self.assertEqual(rcore.design_unit("velocity", "in"), "ft/s")
        self.assertAlmostEqual(rcore.convert(9806.65, rcore.design_unit("acceleration", "mm")), 1.0)
        self.assertAlmostEqual(rcore.convert(304.8, "ft/s"), 1.0)

    def test_rounding_left_over_shows_as_nothing(self):
        done = _done()
        most = max(m["displacement"] for m in done["moments"])
        done["moments"][-1]["displacement"] = most * 1e-13
        self.assertEqual(steps.moment_table(KIND, done)[-1][1], "0")
        self.assertEqual(rcore.quiet(1e-6, 1.0), 1e-6)
        self.assertIsNone(rcore.quiet(None, 1.0))
        info = rcore.legend("displacement", {"min": 0.0, "max": 1e-13}, span=(0.0, 2.0))
        self.assertEqual(info["max_text"], "0 mm")

    def test_moment_table(self):
        rows = steps.moment_table(KIND, _done(), "in", "MPa")
        self.assertEqual(
            rows[0],
            ["Moment", "Largest movement (in)", "Highest stress (MPa)", "Permanent strain (%)"],
        )
        self.assertEqual(rows[1], ["100 % of the load", "1", "260", "1"])
        self.assertEqual(rows[2][0], "Load off")
        self.assertEqual(len(steps.moment_table(KIND, _done(can_yield=False))[0]), 3)

    def test_reactions(self):
        self.assertEqual(steps.reaction_names(_done()), ["Fixed 1"])
        total, x, y, z = steps.reaction_over(_done(), "Fixed 1")
        self.assertEqual((total, x, y, z), ([0, 5, 0], [0, 3, 0], [0, 0, 0], [0, 4, 0]))

    def test_axis(self):
        rows = _done()["moments"]
        self.assertEqual(steps.x_unit(KIND, rows), ("% of the way through the study", 0.01))
        even = [_row(k, k / 4, k / 4, 1.0, 1.0) for k in range(5)]
        self.assertEqual(steps.x_unit(KIND, even), ("% of the load", 0.01))
        self.assertEqual(steps.x_text(KIND, rows)(0.45), "100 % of the load")
        self.assertEqual(
            steps.curve_highest("The most", [0.0, 0.5, 1.0], [0.0, 2.0, 1.0], "mm", KIND, rows),
            "The most: 2 mm (100 % of the load).",
        )

    def test_legend(self):
        keys = rcore.result_keys(KIND)
        self.assertIn("plastic_strain", keys)
        self.assertIn("strain", keys)
        for left_out in ("strain_1", "exx", "ezx"):
            self.assertNotIn(left_out, keys)
        self.assertNotIn("plastic_strain", rcore.result_keys("static_stress"))
        self.assertEqual(rcore.group_of("plastic_strain"), "strain")
        info = rcore.legend("plastic_strain", {"min": 0.0, "max": 0.1})
        self.assertEqual((info["group"], info["component"]), ("Strain", "Equivalent Plastic"))
        self.assertEqual(rcore.default_deformation([KIND]), "actual")
        self.assertEqual(rcore.default_deformation(["static_stress"]), "adjusted")

    def test_body_table(self):
        row = {
            "body": "Strip", "material": "Steel", "basis": "yield", "strength": 250.0,
            "von_mises_max": 260.0, "safety_min": 0.96, "displacement_max": 25.4, "plastic_max": 0.01,
        }  # fmt: skip
        head, cells, _safety = rcore.body_table(KIND, [row])
        self.assertEqual((head[-1], cells[0][-1]), ("Permanent strain (%)", "1"))
        self.assertEqual(len(rcore.body_table("static_stress", [row])[0]), len(head) - 1)


if __name__ == "__main__":
    unittest.main()
