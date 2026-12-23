# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/sim_setup.py: what a person asks of a simulation, kept in the design."""

import math
import unittest

from fission180.ecad import model as m
from fission180.ecad import sch_ops, sim_setup, spice

G = 2_540_000


def divider(top="+5V"):
    """`top` - R1 1k - OUT - (R2 1k and C1 100n) - GND."""
    design = m.Design(name="Filter")
    design.schematic = m.Schematic(root="s.kicad_sch", sheets={"s.kicad_sch": m.Sheet(uid=m.new_uid())})
    ends = {}
    for name, value, x in (("Resistor 0805", "1k", 10), ("Resistor 0805", "1k", 20), ("Capacitor 0805", "100n", 30)):
        one = sch_ops.place_part(design, name, x * G, 20 * G, value=value).thing
        ends[one.uid] = [(px, py) for _pin, px, py in sch_ops.pin_places(design, one)]
    (r1, r2, c1) = ends.values()
    for spot, net in ((r1[0], top), (r1[1], "OUT"), (r2[0], "OUT"), (r2[1], "GND"), (c1[0], "OUT"), (c1[1], "GND")):
        sch_ops.label(design, net, *spot)
    return design


def run(design, **setup):
    made = sim_setup.of(design)
    for key, value in setup.items():
        made[key] = {**made[key], **value} if isinstance(made[key], dict) and key != "supplies" else value
    ready = sim_setup.prepare(design, made)
    return ready, ready.work_out()


class Asked(unittest.TestCase):
    def test_at_rest(self):
        ready, result = run(divider())
        self.assertAlmostEqual(result["V(OUT)"][0], 2.5, 6)
        self.assertEqual(sim_setup.supplies(divider()), {"+5V": {"kind": "dc", "v": "5"}})
        self.assertIn("V(OUT)", sim_setup.probes(ready.setup, result, ready.deck))
        self.assertNotIn("V(GND)", sim_setup.probes(ready.setup, result, ready.deck))

    def test_over_time_with_a_square(self):
        _ready, result = run(
            divider("VIN"), kind="tran", tran={"stop": "2 ms"}, supplies={"VIN": {"kind": "square", "low": "0", "high": "5", "rate": "500", "share": "50"}}
        )
        self.assertAlmostEqual(result.x[-1], 2e-3)
        self.assertAlmostEqual(result.at("V(OUT)", 0.99e-3), 2.5, 2)  # high: 20 time constants of 50 us
        self.assertAlmostEqual(result.at("V(OUT)", 1.99e-3), 0.0, 2)

    def test_over_frequency(self):
        ready, result = run(divider("VIN"), kind="ac", ac={"net": "VIN", "from": "10", "to": "1MHz"}, supplies={"VIN": {"kind": "dc", "v": "0"}})
        unit, values = sim_setup.curve(result, "V(OUT)")
        self.assertEqual(unit, "dB")
        self.assertAlmostEqual(values[0], 20 * math.log10(0.5), 2)
        unit, turned = sim_setup.curve(result, "P(V(OUT))")
        self.assertEqual(unit, "°")
        self.assertAlmostEqual(turned[-1], -90, 0)

    def test_a_swept_supply(self):
        _ready, result = run(divider(), kind="dc", dc={"net": "+5V", "from": "0", "to": "10", "step": "1"})
        self.assertEqual(len(result.x), 11)
        self.assertAlmostEqual(result["V(OUT)"][-1], 5.0, 6)

    def test_a_supply_taken_away_and_one_whose_net_is_gone(self):
        ready, result = run(divider(), supplies={"+5V": None, "GONE": {"kind": "dc", "v": "1"}})
        self.assertAlmostEqual(result["V(OUT)"][0], 0.0, 6)
        self.assertEqual(ready.lost, ["GONE"])

    def test_words_for_what_is_wrong(self):
        for setup, part in (
            (dict(kind="tran", tran={"stop": "soon"}), "The length is no number"),
            (dict(kind="tran", tran={"stop": "0"}), "above 0"),
            (dict(kind="dc", dc={"net": "GND"}), "0 V"),
            (dict(kind="ac", ac={"net": "NOPE"}), "no net called"),
            (dict(supplies={"+5V": {"kind": "sine", "rate": "0"}}), "above 0"),
        ):
            with self.assertRaises(spice.Problem) as caught:
                run(divider(), **setup)
            self.assertIn(part, str(caught.exception))

    def test_stopped(self):
        ready = sim_setup.prepare(divider(), {**sim_setup.of(divider()), "kind": "dc", "dc": {"net": "+5V", "from": "0", "to": "5", "step": "0.001"}})
        result = ready.work_out(lambda: True)
        self.assertLess(len(result.x), 40)
        self.assertIn("Stopped", " ".join(result.notes))

    def test_numbers_and_words(self):
        for text, value in (("5 ms", 5e-3), ("10u", 1e-5), ("4k7", 4700), ("1 MHz", 1e6), ("50 %", 50), ("3.3V", 3.3), ("100 kHz", 1e5)):
            self.assertAlmostEqual(sim_setup.number(text) / value, 1, 9, text)
        for value, unit, text in ((0.0025, "A", "2.5 mA"), (0, "V", "0 V"), (999.9, "Hz", "1 kHz"), (-0.00047, "A", "-470 µA"), (3.3, "V", "3.3 V")):
            self.assertEqual(sim_setup.words(value, unit), text)

        self.assertEqual(sim_setup.number("1M", rate=True), 1e6)
        self.assertEqual(sim_setup.number("5m", rate=True), 5e-3)
        self.assertEqual(sim_setup.source_text({"kind": "sine", "rate": "1k"}), "sine, 1 kHz")

    def test_it_is_kept_in_the_design(self):
        design = divider()
        design.simulation = {"kind": "tran", "tran": {"stop": "1m"}}
        again = m.Design.from_dict(design.to_dict())
        self.assertEqual(sim_setup.of(again)["tran"], {"stop": "1m", "step": ""})

    def test_a_table(self):
        _ready, result = run(divider(), kind="dc", dc={"net": "+5V", "from": "0", "to": "2", "step": "1"})
        lines = sim_setup.table(result, ["V(OUT)"]).splitlines()
        self.assertEqual(lines[0], "Voltage (V)\tV(OUT) (V)")
        self.assertEqual(len(lines), 4)


if __name__ == "__main__":
    unittest.main()
