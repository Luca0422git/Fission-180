# SPDX-License-Identifier: LGPL-2.1-or-later
"""The circuit simulation (ecad/spice.py, spice_design.py). Beside ngspice: tools/fission180/ecad/compare_spice.py."""

import math
import pathlib
import sys

import pytest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2]), str(pathlib.Path(__file__).resolve().parents[1])]
import ecad_lamp  # noqa: E402
from fission180.ecad import sch_ops, spice, spice_design  # noqa: E402

NPN = ".model N NPN(IS=1e-14 BF=200 VAF=100 RB=10 CJE=10p CJC=5p TF=300p)\n"


@pytest.mark.parametrize(
    "text, value",
    [("4.7k", 4700), ("4k7", 4700), ("100nF", 1e-7), ("1MEG", 1e6), ("1m", 1e-3), ("0R1", 0.1), ("10", 10), ("2.2uF", 2.2e-6), ("-3.3", -3.3), ("x", None)],
)
def test_numbers(text, value):
    assert spice.number(text) == (pytest.approx(value) if value is not None else None)


def test_expressions():
    assert spice.evaluate("{2*rl + 1k}", {"rl": 500.0}) == 2000
    for bad in ("__import__('os')", "rl.real", "[1]", "2**", "9**9**9**9"):
        with pytest.raises(spice.Problem):
            spice.evaluate(bad, {"rl": 1.0})


def test_a_divider_at_rest():
    result = spice.operating_point(spice.parse("V1 in 0 9\nR1 in out 1k\nR2 out 0 2k"))
    assert result["v(out)"][0] == pytest.approx(6)
    assert result["i(v1)"][0] == pytest.approx(-3e-3)


def test_charging_and_ringing_follow_the_formulas():
    result = spice.transient(spice.parse("V1 in 0 PULSE(0 5 0 1n 1n 1 2)\nR1 in out 1k\nC1 out 0 1u"), 5e-3)
    assert max(abs(v - 5 * (1 - math.exp(-t / 1e-3))) for t, v in zip(result.x, result["v(out)"])) < 2e-3
    result = spice.transient(spice.parse("L1 a 0 1m\nC1 a 0 1u IC=1\nR1 a 0 1meg"), 1e-3, 2e-6, from_zero=True)
    rate = 1 / math.sqrt(1e-9)
    assert max(abs(v - math.cos(rate * t)) for t, v in zip(result.x, result["v(a)"])) < 0.05


def test_a_filter_over_the_frequency():
    result = spice.frequency(spice.parse("V1 in 0 AC 1\nR1 in out 1k\nC1 out 0 1u"), 1, 1e4)
    for f, v in zip(result.x, result["v(out)"]):
        assert abs(v - 1 / (1 + 2j * math.pi * f * 1e-3)) < 1e-6


def test_transistors():
    result = spice.operating_point(spice.parse(NPN + "VCC c 0 12\nR1 c b 47k\nR2 b 0 10k\nRC c o 2.2k\nRE e 0 1k\nQ1 o b e N"))
    assert result["v(e)"][0] == pytest.approx(1.39024, abs=1e-3)  # (as ngspice)
    deck = "VDD d 0 5\nVIN g 0 0\nM1 o g 0 0 N\nM2 o g d d P\n.model N NMOS(VTO=1 KP=50u LAMBDA=0.02)\n.model P PMOS(VTO=-1 KP=50u LAMBDA=0.02)"
    result = spice.sweep(spice.parse(deck), "VIN", 0, 5, 0.5)
    curve = result["v(o)"]
    assert curve[0] == pytest.approx(5, abs=1e-3) and curve[-1] == pytest.approx(0, abs=1e-3)
    assert curve[5] == pytest.approx(2.5, abs=0.01) and sorted(curve, reverse=True) == curve


def test_a_zener_holds_its_voltage():
    result = spice.sweep(spice.parse("V1 i 0 0\nR1 i z 470\nD1 0 z Z\n.model Z D(IS=1e-14 BV=5.1 IBV=5m)"), "V1", 0, 15, 1)
    assert result["v(z)"][-1] == pytest.approx(5.1, abs=0.1) and result["v(z)"][3] == pytest.approx(3, abs=0.01)


def test_subcircuits_and_parameters():
    deck = ".param r=1k\n.subckt HALF in out params: k=1\nR1 in out {r*k}\nR2 out 0 {r}\n.ends\nV1 a 0 10\nX1 a b HALF k=4\nX2 a c HALF"
    result = spice.operating_point(spice.parse(deck))
    assert result["v(b)"][0] == pytest.approx(2) and result["v(c)"][0] == pytest.approx(5)


@pytest.mark.parametrize(
    "deck, words",
    [
        ("V1 a 0 5\nZ1 a 0 1", "Line 2"), ("R1 a b 1", "ground"), ("V1 a 0 5\nD1 a 0 NIX", "NIX"), ("V1 a 0 5\nR1 a 0", "R1"),
        ("V1 a 0 5\n.include x.lib", "another file"), ("V1 a 0 5\nV2 a 0 3\nR1 a 0 1", "loop"), ("X1 a 0 S\n.subckt S a b\nX1 a b S\n.ends", "each other"),
    ],
)
def test_what_it_cannot_do_is_said(deck, words):
    with pytest.raises(spice.Problem, match=words):
        spice.operating_point(spice.parse(deck))


def test_a_drawn_circuit():
    design = ecad_lamp.schematic()
    made, result = spice_design.simulate(design, "op", {"Net-(J1-Pin_2)": 5})
    current = result["I(D1)"][0]
    assert 3.2e-4 < current < 3.5e-4  # (10 kOhm at 5 V less the LED's 1.7 V)
    assert [one[0] for one in made.left_out] == ["J1"]
    _made, result = spice_design.simulate(design, "tran 100u 20m", {"Net-(J1-Pin_2)": "SIN(0 5 50)"})
    assert max(result.values["I(R1)"]) == pytest.approx(current, rel=0.01)


def test_names_that_tell_a_voltage():
    assert [spice_design.volts(one) for one in ("+5V", "3V3", "/-12V", "+1V8", "VCC", "V5")] == [5, 3.3, -12, 1.8, None, None]
    design = ecad_lamp.schematic()
    sch_ops.power(design, "+5V", *sch_ops.pin_place(design, "J1", "2")[1:])
    made, result = spice_design.simulate(design)
    assert made.supplies == {"+5V": "DC 5"} and result.values["V(+5V)"] == [5]


def test_the_values_of_a_drawing():
    assert [float(spice_design._amount(one)) for one in ("10k 1%", "4k7", "1M", "2M2", "100nF/50V", "0R")] == [1e4, 4700, 1e6, 2.2e6, 1e-7, 0]


def test_every_model_of_the_library_works():
    from fission180.ecad import parts

    seen = set()
    for part in parts.library().parts:
        say = part.spice
        if not say or not say.get("card") or say["card"] in seen:
            continue
        seen.add(say["card"])
        ends = " ".join("n%d" % index for index in range(len(say["pins"])))
        text = "%sA %s %s\nV1 n0 0 0\nRx n1 0 1k" % (say["device"], ends, say["model"])
        spice.operating_point(spice.parse(text, models=say["card"]))
    assert len(seen) > 40
