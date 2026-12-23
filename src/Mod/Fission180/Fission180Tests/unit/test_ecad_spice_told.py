# SPDX-License-Identifier: LGPL-2.1-or-later
"""A simulation told in few numbers (ecad/spice_told.py)."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import model as m  # noqa: E402
from fission180.ecad import script_sch, spice, spice_design, spice_told  # noqa: E402


def part(name, ref, nets, value):
    return {"do": "place", "part": name, "ref": ref, "nets": nets, "value": value}


def low_pass():
    design = m.new_design("Filter")
    script_sch.run(design, [part("Resistor 0805", "R1", {"1": "+5V", "2": "OUT"}, "1k"), part("Capacitor 0603", "C1", {"1": "OUT", "2": "GND"}, "100nF")])
    return design


class Told(unittest.TestCase):
    def test_a_corner_frequency(self):
        _deck, result = spice_design.simulate(low_pass(), "ac dec 20 10 1meg", {"+5V": "DC 0 AC 1"})
        told = spice_told.tell(result, ["out"], 10)["curves"]["V(OUT)"]
        self.assertAlmostEqual(told["3_db_below_max_at_hz"][0], 1 / (2 * math.pi * 1e-4), delta=10)
        self.assertLessEqual(len(told["points"]), 10)

    def test_a_supply_is_called_by_its_net(self):
        deck = spice_design.deck(low_pass())
        self.assertEqual(spice_told.named(deck, ".dc +5V 0 5 1"), "dc Vsupply1 0 5 1")
        self.assertEqual(spice_told.supply_of(deck, "vsupply1"), "+5V")
        self.assertEqual(spice_told.named(deck, "tran 1u 1m"), "tran 1u 1m")

    def test_rest_and_a_name_that_is_not_there(self):
        deck, result = spice_design.simulate(low_pass())
        self.assertIn("I(supply +5V)", spice_told.tell(spice_told.with_supplies(deck, result))["rest"])
        self.assertEqual(spice_told.tell(result)["rest"]["V(OUT)"], 5.0)
        with self.assertRaises(spice.Problem) as caught:
            spice_told.tell(result, ["V(IN)"])
        self.assertIn("V(OUT)", str(caught.exception))

    def test_what_repeats(self):
        x = [n * 1e-5 for n in range(5000)]
        result = spice.Result("time", x, {"V(A)": [5.0 if (t * 100) % 1 < 0.25 else 0.0 for t in x], "V(B)": [3.0] * 5000})
        curves = spice_told.tell(result, ["V(A)", "V(B)"], 60)["curves"]
        self.assertAlmostEqual(curves["V(A)"]["period"], 0.01, places=5)
        self.assertAlmostEqual(curves["V(A)"]["high_share"], 0.25, places=2)
        self.assertNotIn("period", curves["V(B)"])
        self.assertEqual(len(curves["V(B)"]["points"]), 2)
        self.assertLessEqual(len(curves["V(A)"]["points"]), 60)

    def test_the_points_show_the_shape(self):
        x = [n / 1000 for n in range(20001)]
        y = [math.exp(-t) + (3.0 if n == 7777 else 0.0) for n, t in enumerate(x)]
        keep = spice_told.thinned(x, y, 30)
        self.assertIn(7777, keep)
        self.assertEqual((keep[0], keep[-1], len(keep)), (0, 20000, 30))
        ys = [y[i] for i in keep]
        worst = max(abs(y[n] - spice_line(x, keep, ys, n)) for n in range(0, 20001, 50) if abs(n - 7777) > 150)
        self.assertLess(worst, 0.05)


def spice_line(x, keep, ys, n):
    for (a, ya), (b, yb) in zip(zip(keep, ys), zip(keep[1:], ys[1:])):
        if a <= n <= b:
            return ya + (yb - ya) * (x[n] - x[a]) / (x[b] - x[a])


if __name__ == "__main__":
    unittest.main()
