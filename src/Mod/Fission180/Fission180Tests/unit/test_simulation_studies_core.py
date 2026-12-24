# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of the study types besides Static Stress (fission180/simulation_studies_core.py): what
each type takes and refuses, CalculiX's tables, and what the results mean in words. Pure Python."""

import unittest

from fission180 import simulation_core as core
from fission180 import simulation_studies_core as rules

# (CalculiX 2.23's own output, shortened)
MODES_DAT = """
     E I G E N V A L U E   O U T P U T

 MODE NO    EIGENVALUE                       FREQUENCY
                                     REAL PART            IMAGINARY PART
                           (RAD/TIME)      (CYCLES/TIME     (RAD/TIME)

      1  -0.1726116E+07   0.0000000E+00   0.0000000E+00   0.1313817E+04
      2   0.6795265E+07   0.2606773E+04   0.4148808E+03   0.0000000E+00

     P A R T I C I P A T I O N   F A C T O R S

MODE NO.   X-COMPONENT     Y-COMPONENT     Z-COMPONENT     X-ROTATION      Y-ROTATION      Z-ROTATION

      1  -0.2247364E-07  -0.1389888E-01  -0.7635487E-06   0.1389848E+00   0.1036904E-03  -0.2022351E+01

     E F F E C T I V E   M O D A L   M A S S

MODE NO.   X-COMPONENT     Y-COMPONENT     Z-COMPONENT     X-ROTATION      Y-ROTATION      Z-ROTATION

      1   0.5050646E-15   0.1931790E-03   0.5830066E-12   0.1931676E-01   0.1075170E-07   0.4089904E+01
      2   0.1484540E-14   0.2507996E-12   0.1934130E-03   0.4835674E-02   0.4100268E+01   0.8807905E-08
TOTAL     0.2456986E-12   0.2735948E-03   0.2542434E-03   0.4427110E-01   0.4205280E+01   0.4209728E+01

     T O T A L   E F F E C T I V E   M A S S

MODE NO.   X-COMPONENT     Y-COMPONENT     Z-COMPONENT     X-ROTATION      Y-ROTATION      Z-ROTATION

           0.3160000E-03   0.3160000E-03   0.3160000E-03   0.5266667E-01   0.4213333E+01   0.4245000E+01
"""
BUCKLING_DAT = """
                        S T E P       1

     B U C K L I N G   F A C T O R   O U T P U T

 MODE NO       BUCKLING
                FACTOR

      1   0.2168414E+05
      2   0.8600583E+05

                        S T E P       2

     B U C K L I N G   F A C T O R   O U T P U T

 MODE NO       BUCKLING
                FACTOR

      1  -0.5000000E+01
      2   0.1500000E+01
"""
HEAT_DAT = """
 total heat generation for set KEEP1 and time  0.1000000E+01

        4.000000E+03

 total heat generation for set KEEP2 and time  0.1000000E+01

       -4.000000E+03
"""


class Types(unittest.TestCase):
    def test_what_a_type_takes(self):
        # (heat goes with the thermal types, forces with all but Thermal)
        for kind in ("static_stress", "modal", "buckling"):
            self.assertTrue(rules.refused_item(kind, "load", "thermal"), kind)
            self.assertFalse(rules.refused_item(kind, "load", None), kind)
        self.assertFalse(rules.refused_item("thermal", "load", "thermal"))
        self.assertTrue(rules.refused_item("thermal", "load", None))
        self.assertTrue(rules.refused_item("thermal", "constraint", None))
        self.assertFalse(rules.refused_item("thermal_stress", "load", "thermal"))
        self.assertFalse(rules.refused_item("thermal_stress", "load", None))

    def test_the_greyed_commands_say_why(self):
        self.assertEqual(rules.refuses("static_stress", "Fission180_SimLoads"), "")
        self.assertIn("Thermal", rules.refuses("modal", "Fission180_SimThermalLoads"))
        self.assertIn("heat", rules.refuses("thermal", "Fission180_SimGravity"))
        self.assertEqual(rules.refuses("thermal", "Fission180_SimStudyMaterials"), "")

    def test_what_needs_holding(self):
        self.assertFalse(rules.needs_holding("modal", {}))
        self.assertTrue(rules.needs_holding("modal", {"preload": True}))
        self.assertTrue(rules.needs_holding("buckling", {}))
        self.assertFalse(rules.needs_holding("thermal", {}))
        self.assertTrue(rules.needs_holding("thermal_stress", {}))
        self.assertTrue(rules.needs_holding("quasi_static", {}))
        self.assertFalse(rules.needs_holding("event", {}))

    def test_a_material_without_the_value(self):
        metal = {
            "youngs_mpa": 2e5,
            "poisson": 0.3,
            "density": 7900.0,
            "yield_mpa": 200.0,
            "ultimate_mpa": 300.0,
            "conductivity": None,
            "expansion": None,
        }
        self.assertEqual(rules.material_problems("modal", "Steel", metal), [])
        found = rules.material_problems("thermal_stress", "Steel", metal)
        self.assertEqual(len(found), 2)
        self.assertIn("conductivity", found[0])
        self.assertIn("expansion", found[1])
        # (a Thermal study needs nothing else of it)
        only = {"conductivity": 50.0}
        self.assertEqual(rules.material_problems("thermal", "Steel", only), [])
        # (an expansion of 0 is a value: Invar)
        metal.update(conductivity=10.0, expansion=0.0)
        self.assertEqual(rules.material_problems("thermal_stress", "Steel", metal), [])

    def test_results_of_a_type(self):
        self.assertEqual(rules.default_result("modal"), "mode")
        self.assertEqual(rules.default_result("thermal"), "temperature")
        self.assertEqual(rules.default_result("thermal_stress"), "safety")
        self.assertNotIn("von_mises", rules.result_keys("thermal"))
        self.assertIn("von_mises", rules.result_keys("thermal_stress"))
        self.assertIn("temperature", rules.result_keys("thermal_stress"))
        self.assertNotIn("temperature", rules.result_keys("static_stress"))

    def test_what_refinement_watches(self):
        self.assertEqual(rules.adaptive_result("modal", "von_mises"), "frequency")
        self.assertEqual(rules.adaptive_result("thermal", "von_mises"), "temperature")
        self.assertEqual(rules.adaptive_result("thermal", "heat_flux"), "heat_flux")
        self.assertEqual(rules.adaptive_result("thermal_stress", "principal_1"), "principal_1")
        self.assertEqual(rules.adaptive_result(rules.STATIC, "temperature"), "von_mises")
        self.assertTrue(rules.no_adaptive("thermal", True))

    def test_every_available_type_has_its_words(self):
        for kind, title, available in core.STUDY_TYPES:
            if available and kind != rules.STATIC:
                self.assertIn(kind, rules.LIMITS_OF, title)
                once = kind in ("buckling", "nonlinear_static", "quasi_static", "event", "injection_molding")  # (solved on one mesh)
                self.assertEqual(bool(rules.no_adaptive(kind)), once or rules.own_solver(kind), title)
                self.assertTrue(rules.next_step(kind, False, False, False), title)


class Tables(unittest.TestCase):
    def test_frequencies(self):
        rows = rules.frequency_rows(MODES_DAT)
        self.assertEqual([r["mode"] for r in rows], [1, 2])
        self.assertLess(rows[0]["hz"], 0.0)  # (imaginary: it does not swing back)
        self.assertAlmostEqual(rows[0]["hz"], -209.1, 1)
        self.assertAlmostEqual(rows[1]["hz"], 414.8808)
        self.assertEqual(rules.frequency_rows(""), [])

    def test_the_mass_in_each_mode(self):
        masses, total = rules.effective_masses(MODES_DAT)
        self.assertEqual(total, [3.16e-4] * 3)
        share = rules.participation(masses, total, 1)
        self.assertAlmostEqual(share[1], 0.6113, 3)
        self.assertLess(share[0], 1e-6)
        self.assertIsNone(rules.participation(masses, total, 9))

    def test_load_factors(self):
        steps = rules.buckling_rows(BUCKLING_DAT)
        self.assertEqual([len(s) for s in steps], [2, 2])
        self.assertEqual(steps[0][0], {"mode": 1, "factor": 21684.14})
        # the loads 1e-4 of what they are: 2.17 times the real ones
        self.assertAlmostEqual(rules.first_factor(steps[0], 1e-4, 100.0, 2e5), 2.168414)
        # (a negative factor is of the loads turned round)
        self.assertAlmostEqual(rules.first_factor(steps[1], 1.0, 100.0, 2e5), 1.5)
        # (a stress above Young's modulus is no buckling)
        self.assertIsNone(rules.first_factor(steps[0], 1.0, 100.0, 2e5))

    def test_heat_put_in(self):
        self.assertEqual(rules.heat_totals(HEAT_DAT), {"KEEP1": 4000.0, "KEEP2": -4000.0})
        self.assertEqual(rules.heat_totals(""), {})


class Words(unittest.TestCase):
    def test_modes(self):
        rows = [{"number": n, "hz": 0.0, "rigid": True} for n in range(1, 7)]
        rows.append({"number": 7, "hz": 5008.0})
        said = " ".join(rules.modal_sentences(rows))
        self.assertIn("Modes 1 to 6", said)
        self.assertIn("5008 Hz", said)
        self.assertEqual(rules.first_mode(rows), 7)
        self.assertEqual(rules.mode_label("modal", rows[0]), "Mode 1: 0 Hz (moves freely)")
        self.assertEqual(rules.hz_text(12400.0), "12.4 kHz")

    def test_load_factors(self):
        def said(factor, **more):
            return rules.buckling_sentences([{"number": 1, "factor": factor}], **more)

        self.assertIn("BUCKLES", said(0.5)[0])
        self.assertIn("close to buckling", said(1.2)[0])
        self.assertNotIn("close", said(5.0)[0])
        self.assertIn("yield", " ".join(said(5.0, yields=2.0)))
        self.assertEqual(len(said(5.0, yields=9.0)), 1)
        self.assertIn("Turned round", said(5.0, reversed_factor=0.5)[1])
        none = rules.buckling_sentences([], reversed_factor=2.0)[0]
        self.assertIn("does not buckle", none)
        self.assertEqual(rules.headline("buckling", {"modes": [{"factor": 0.5}]})[0], "below")
        self.assertEqual(rules.headline("buckling", {"modes": [{"factor": 2.0}]})[0], "meets")
        self.assertEqual(rules.headline("buckling", {"modes": [{"factor": 9.0}]})[0], "above")

    def test_heat_in_and_out(self):
        def rows(*watts):
            return [{"label": "L%d" % k, "kind": "x", "watts": w} for k, w in enumerate(watts)]

        self.assertTrue(rules.heat_balance(rows(10.0, -6.0, -4.0))["ok"])
        self.assertTrue(rules.heat_balance([])["ok"])
        self.assertFalse(rules.heat_balance(rows(10.0, -5.0))["ok"])
        self.assertFalse(rules.heat_balance(rows(10.0))["ok"])

    def test_temperatures(self):
        done = {
            "stats": {"temperature": {"min": 20.0, "max": 100.0}},
            "heat": rules.heat_balance(
                [
                    {"label": "Hot", "kind": "a", "watts": 12.5},
                    {"label": "Air", "kind": "b", "watts": -12.5},
                ]
            ),
        }
        said = rules.heat_sentences(done)
        self.assertEqual(said[0], "The temperatures go from 20 °C to 100 °C.")
        self.assertEqual(said[1], "12.5 W go in, and leave again through Air.")
        self.assertIn("68 °F to 212 °F", rules.heat_sentences(done, "°F")[0])
        self.assertEqual(rules.degrees(-0.001), "0 °C")
        self.assertFalse(any("solid" in s for s in said))
        done["stats"]["temperature"]["max"] = 1e13  # (watts typed for milliwatts, a forgotten fan)
        self.assertIn("nothing is solid", rules.heat_sentences(done)[1])
        self.assertEqual(rules.watts(0.05), "50 mW")
        self.assertEqual(rules.watts(21000.0), "21 kW")
        self.assertEqual(rules.watts(9.05, "°F"), "30.9 BTU/h")

    def test_more_modes_are_asked_for(self):
        rigid = [{"rigid": True, "hz": 0.0}] * 6
        real = [{"hz": 100.0 * k} for k in range(1, 9)]
        self.assertEqual(rules.more_modes(rigid + real[:2], 8, 8), 14)
        self.assertEqual(rules.more_modes(real, 8, 8), 0)
        # (none above 500 Hz counts, and more would lie higher still)
        self.assertEqual(rules.more_modes(real, 8, 8, 0.0, 500.0), 0)
        self.assertEqual(rules.more_modes(real[:5], 8, 8), 0)  # (the model has no more)


if __name__ == "__main__":
    unittest.main()
