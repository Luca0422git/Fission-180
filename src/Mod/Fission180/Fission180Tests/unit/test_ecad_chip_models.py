# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library's own models of regulators, comparators, the 555 and the TL431 (ecad/parts/behaviour.py) do what data sheets print.
Beside ngspice: tools/fission180/ecad/compare_spice.py, the decks chip_*."""

import math
import pathlib
import sys

import pytest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[n]) for n in (2, 0)]
from fission180.ecad import parts, spice, spice_design  # noqa: E402
from fission180.ecad.parts import behaviour  # noqa: E402

LIBRARY = {part.name: part for part in parts.library().parts}


def run(name, ends, deck, analysis="op"):
    """`ends`: the net at each pin of the part {number: net}."""
    say = LIBRARY[name].spice
    text = "X1 %s %s\n%s" % (" ".join(ends[pin] for pin in say["pins"]), say["model"], deck)
    kind, *words = analysis.split()
    return spice.run(spice.parse(text, models=say["card"]), kind, words)


def crossings(result, name, level, up=True):
    curve = list(zip(result.x, result[name]))
    return [a + (b - a) * (level - p) / (q - p) for (a, p), (b, q) in zip(curve, curve[1:]) if (p < level <= q if up else p > level >= q)]


REGULATORS = [
    # (part, volts, least drop at full load, full load, {pin: net}, more parts)
    ("AMS1117-3.3", 3.3, 1.15, 1.0, {"1": "0", "2": "out", "3": "in"}, ""),
    ("AMS1117-5.0", 5.0, 1.15, 1.0, {"1": "0", "2": "out", "3": "in"}, ""),
    ("AMS1117-1.8", 1.8, 1.15, 1.0, {"1": "0", "2": "out", "3": "in"}, ""),
    ("AMS1117-ADJ", 5.0, 1.15, 1.0, {"1": "adj", "2": "out", "3": "in"}, "\nRa out adj 240\nRb adj 0 720"),
    ("LM7805", 5.0, 2.0, 1.0, {"1": "in", "2": "0", "3": "out"}, ""),
    ("LM7809", 9.0, 2.0, 1.0, {"1": "in", "2": "0", "3": "out"}, ""),
    ("LM7812", 12.0, 2.0, 1.0, {"1": "in", "2": "0", "3": "out"}, ""),
    ("LM7905", -5.0, 1.1, 1.0, {"1": "0", "2": "in", "3": "out"}, ""),
    ("LM7912", -12.0, 1.1, 1.0, {"1": "0", "2": "in", "3": "out"}, ""),
    ("LM317 TO-220", 5.0, 2.0, 1.0, {"1": "adj", "2": "out", "3": "in"}, "\nRa out adj 240\nRb adj 0 720"),
    ("AP2112K-3.3", 3.3, 0.25, 0.6, {"1": "in", "2": "0", "3": "in", "5": "out"}, ""),
]


@pytest.mark.parametrize("name, volts, drop, full, ends, more", REGULATORS, ids=[one[0] for one in REGULATORS])
def test_a_regulator_holds_its_voltage(name, volts, drop, full, ends, more):
    sign = math.copysign(1, volts)

    def out(over, load):
        return run(name, ends, "V1 in 0 %g\nI1 out 0 %g%s" % (volts + sign * over, sign * load, more))["v(out)"][0]

    light, heavy = out(3, full / 100), out(3, full)
    assert light == pytest.approx(volts, rel=0.02) and heavy == pytest.approx(volts, rel=0.02)
    assert abs(heavy) < abs(light)  # (more load, a little less)
    assert abs(out(6, full / 10) - out(3, full / 10)) < 0.005 * abs(volts)
    # with too little at the input it gives the input less its drop
    low = out(drop - 0.5, full)
    assert abs(volts) - abs(low) > 0.3
    assert abs(volts + sign * (drop - 0.5)) - abs(low) == pytest.approx(drop, abs=0.2)


def test_a_regulator_s_limits():
    ends = {"1": "in", "2": "0", "3": "out"}
    short = run("LM7805", ends, "V1 in 0 12\nR1 out 0 10m")
    assert short["v(out)"][0] / 0.01 == pytest.approx(2.2, rel=0.1)  # the current limit
    idle = run("LM7805", ends, "V1 in 0 12\nR1 out 0 1meg")
    assert -idle["i(v1)"][0] == pytest.approx(5e-3, rel=0.2)  # its own current
    enable = run("AP2112K-3.3", {"1": "in", "2": "0", "3": "en", "5": "out"}, "V1 in 0 5\nV2 en 0 0\nR1 out 0 100", "dc V2 0 2 0.5")["v(out)"]
    assert abs(enable[0]) < 0.01 and enable[-1] == pytest.approx(3.3, rel=0.02)


@pytest.mark.parametrize("supply, ra, rb, farads", [(5, 10e3, 47e3, 10e-9), (9, 1e3, 100e3, 1e-6)])
def test_the_555_swings_as_the_formula_says(supply, ra, rb, farads):
    period = math.log(2) * (ra + 2 * rb) * farads
    deck = "V1 v 0 %g\nRa v d %g\nRb d c %g\nC1 c 0 %g\nC2 cv 0 10n\nR1 out 0 1k" % (supply, ra, rb, farads)
    ends = {"1": "0", "2": "c", "3": "out", "4": "v", "5": "cv", "6": "c", "7": "d", "8": "v"}
    result = run("NE555 DIP-8", ends, deck, "tran %g %g" % (period / 50, period * 3.2))
    up, down = crossings(result, "v(out)", supply / 2), crossings(result, "v(out)", supply / 2, up=False)
    assert up[-1] - up[-2] == pytest.approx(period, rel=0.05)
    high = next(t for t in down if t > up[-2]) - up[-2]
    assert high / (up[-1] - up[-2]) == pytest.approx((ra + rb) / (ra + 2 * rb), abs=0.02)
    later = [v for t, v in zip(result.x, result["v(c)"]) if t > up[-2]]
    assert min(later) == pytest.approx(supply / 3, rel=0.05) and max(later) == pytest.approx(2 * supply / 3, rel=0.05)
    assert supply - 1.8 < max(result["v(out)"]) < supply - 1.2 and min(result["v(out)"]) < 0.1  # (its high level stays under the supply)


def test_the_555_as_a_one_shot_and_its_reset():
    ends = {"1": "0", "2": "t", "3": "out", "4": "v", "5": "cv", "6": "c", "7": "c", "8": "v"}
    deck = "V1 v 0 5\nV2 t 0 PULSE(5 0 1m 1u 1u 10u 1)\nR1 v c 9.1k\nC1 c 0 1u\nR2 out 0 1k"
    result = run("NE555 DIP-8", ends, deck, "tran 100u 15m")
    assert crossings(result, "v(out)", 2.5, up=False)[-1] - 1e-3 == pytest.approx(math.log(3) * 9.1e-3, rel=0.05)
    ends = {"1": "0", "2": "0", "3": "out", "4": "r", "5": "cv", "6": "0", "7": "d", "8": "v"}
    out = run("NE555 DIP-8", ends, "V1 v 0 5\nV2 r 0 0\nR1 out 0 10k", "dc V2 0 2 0.1")["v(out)"]
    assert max(out[:5]) < 0.1 and min(out[11:]) > 3  # (it lets go between 0.4 and 1 V)


@pytest.mark.parametrize("name, plus, minus, out, supply, ground", [("LM393 DIP-8", "3", "2", "1", "8", "4"), ("LM339 DIP-14", "11", "10", "13", "3", "12")])
def test_a_comparator_pulls_down_and_lets_go(name, plus, minus, out, supply, ground):
    ends = dict.fromkeys(LIBRARY[name].spice["pins"], "0")
    ends.update({plus: "in", minus: "ref", out: "out", supply: "v", ground: "0"})
    deck = "V1 v 0 5\nV2 in 0 0\nV3 ref 0 2.5\n"
    level = run(name, ends, deck + "R1 v out 4.7k", "dc V2 0 5 0.5")["v(out)"]
    assert level[4] < 0.2 and level[6] == pytest.approx(5, abs=0.01)
    assert run(name, ends, deck, "op")["v(out)"][0] < 1  # (open: nothing pulls it up)
    sinks = run(name, ends, deck + "V4 out 0 1.5")["i(v4)"][0]
    assert 6e-3 < -sinks < 25e-3


def test_the_shunt_reference():
    ends = {"1": "r", "2": "0", "3": "k"}
    held = run("TL431", ends, "V1 v 0 0\nR1 v k 470\nR2 k r 10k\nR3 r 0 10k", "dc V1 0 24 1")["v(k)"]
    assert held[12] == pytest.approx(4.99, rel=0.01) and held[24] == pytest.approx(held[12], rel=0.01) and held[2] < 2.1


def test_what_a_model_leaves_out_is_said():
    for name in ("NE555 DIP-8", "LM7805", "LM393 DIP-8", "TL431", "LM358 DIP-8"):
        assert "Does not show" in spice_design.says(LIBRARY[name].spice["card"]), name
    assert spice_design.says(LIBRARY["2N3904"].spice["card"]) == ""
    assert "maker" not in LIBRARY["NE555 DIP-8"].spice["card"]


def test_a_flip_flop_finds_a_resting_state():
    """Where the trigger, the threshold and the reset stand between their levels too."""
    ends = {"1": "0", "2": "c", "3": "out", "4": "r", "5": "cv", "6": "c", "7": "d", "8": "v"}
    for reset, level in ((0.7, 0), (0.75, 1.5), (0.8, 0), (1, 0), (5, 3)):
        out = run("NE555 DIP-8", ends, "V1 v 0 5\nV2 r 0 %g\nV3 c 0 %g\nR1 out 0 10k" % (reset, level))["v(out)"][0]
        assert -0.01 < out < 4


def test_a_junction_far_from_its_answer_is_not_settled():
    """A steep diode at 5 V: the nodes moved by less than their tolerance while the diode's current was still far too large."""
    deck = "V1 v 0 4.94\nD1 q v S\nD2 0 q S\n.model S D(IS=1e-14 N=0.1)\nG1 q 0 c 0 1m\nG2 0 q v 0 100u\nV2 c 0 0"
    result = spice.sweep(spice.parse(deck), "V2", 0, 2, 1)
    assert result["v(q)"][0] > 4.9 and result["v(q)"][-1] < 0.1


def test_a_falling_sweep_can_be_read_between_its_points():
    result = spice.sweep(spice.parse("V1 a 0 0\nR1 a b 1k\nR2 b 0 1k"), "V1", 0, -10, -1)
    assert [result.at("v(b)", at) for at in (-4.5, -20, 3)] == pytest.approx([-2.25, -5, 0])


def test_a_drawn_blinker_blinks():
    from test_ecad_script import BLINK, made

    ready, result = spice_design.simulate(made(BLINK), "tran 20m 2.4", {"+5V": 5})
    assert [one[0] for one in ready.left_out] == ["J1"]
    assert any("U1" in note and "Does not show" in note for note in result.notes)
    lit = crossings(result, "I(R3)", 1e-3)
    assert lit[-1] - lit[-2] == pytest.approx(math.log(2) * 104e3 * 10e-6, rel=0.05)


TRUTH = {"00": [1, 1, 1, 0], "02": [1, 0, 0, 0], "08": [0, 0, 0, 1], "32": [0, 1, 1, 1], "86": [0, 1, 1, 0], "04": [1, 0], "14": [1, 0]}


def gate(number, deck, analysis="op", only=None):
    """A 74HC chip with its pins at the nets n1, n2, ..., 0 and v."""
    say = behaviour.gates(number, only)
    kind, *words = analysis.split()
    ends = " ".join({"7": "0", "14": "v"}.get(pin, "n" + pin) for pin in say["pins"])
    return spice.run(spice.parse("X1 %s %s\n%s" % (ends, say["model"], deck), models=say["card"]), kind, words)


@pytest.mark.parametrize("number", sorted(TRUTH))
def test_the_gates_do_what_their_name_says(number):
    _kind, units = behaviour.GATES[number]
    for case, wanted in enumerate(TRUTH[number]):
        lines = ["V1 v 0 5"] + ["Vin%d n%d 0 %d" % (pin, pin, 5 * (case >> k & 1)) for *ins, _out in units for k, pin in enumerate(ins)]
        result = gate(number, "\n".join(lines))
        assert [round(result["v(n%d)" % unit[-1]][0], 2) for unit in units] == [5 * wanted] * len(units)


@pytest.mark.parametrize("supply, amps, low, high", [(4.5, 4e-3, 0.17, 4.3), (6, 5.2e-3, 0.15, 5.8)])
def test_the_output_of_a_gate_under_load(supply, amps, low, high):
    """TI's SN74HC00: the typical voltages at the output."""
    pulled = gate("04", "V1 v 0 %g\nVi n1 0 %g\nI1 v n2 %g" % (supply, supply, amps), only=[2])["v(n2)"][0]
    pushed = gate("04", "V1 v 0 %g\nVi n1 0 0\nI1 n2 0 %g" % (supply, amps), only=[2])["v(n2)"][0]
    assert pulled == pytest.approx(low, abs=0.01) and pushed == pytest.approx(high, abs=0.02)


def test_the_schmitt_trigger_has_two_thresholds_and_swings_with_a_resistor_and_a_capacitor():
    trips = []
    for start, end in ((0, 4.5), (4.5, 0)):
        result = gate("14", "V1 v 0 4.5\nVi n1 0 0", "dc Vi %g %g %g" % (start, end, (end - start) / 300), only=[2])
        trips += crossings(result, "v(n2)", 2.25, up=start > end)
    assert trips == [pytest.approx(2.5, abs=0.03), pytest.approx(1.6, abs=0.03)]
    result = gate("14", "V1 v 0 4.5\nR1 n2 n1 10k\nC1 n1 0 100n\n.ic v(n1)=0", "tran 20u 3m", only=[2])
    rises = crossings(result, "v(n2)", 2.25)
    assert rises[-1] - rises[-2] == pytest.approx(1e-3 * math.log(2.5 / 1.6 * (4.5 - 1.6) / (4.5 - 2.5)), rel=0.03)


def test_the_delay_of_a_gate():
    result = gate("00", "V1 v 0 5\nVa n1 0 PULSE(0 5 10n 1n 1n 40n 100n)\nVb n2 0 5\nCl n3 0 15p", "tran 0.2n 100n", only=[3])
    down = crossings(result, "v(n3)", 2.5, up=False)[0] - crossings(result, "v(n1)", 2.5)[0]
    up = crossings(result, "v(n3)", 2.5)[0] - crossings(result, "v(n1)", 2.5, up=False)[0]
    assert 5e-9 < down < 15e-9 and 5e-9 < up < 15e-9


def test_a_drawn_gate_takes_only_what_is_wired():
    from test_ecad_script import made, part

    design = made([part("74HC14 DIP-14", "U1", {"1": "IN", "2": "OUT"}), {**part("74HC14 DIP-14", "U1", {"14": "+5V", "7": "GND"}), "unit": 7}, part("Resistor 0805", "R1", {"1": "OUT", "2": "GND"}, value="1k")])
    deck, result = spice_design.simulate(design, "op", {"IN": 0})
    assert not deck.left_out and deck.models.count("\nM") == 6
    assert 4.5 < result["V(OUT)"][0] < 5  # (5 mA through about 45 ohm)
