# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/spice_swing.py and what the verdict makes of it: circuits that switch on and off by themselves have no rest that tells
anything; over time the verdict says how often an LED blinks."""

import pathlib
import re
import sys

import pytest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[n]) for n in (2, 0)]
from fission180.ecad import model as m, sch_ops, sim_setup, spice_design, spice_swing, spice_told, spice_verdict  # noqa: E402
from test_ecad_script import BLINK, made, part  # noqa: E402


def r(name, a, b, value):
    return part("Resistor 0805", name, {"1": a, "2": b}, value=value)


def c(name, a, b, value):
    return part("Capacitor 0805", name, {"1": a, "2": b}, value=value)


def led(name, a, k):
    return part("LED 0805", name, {"A": a, "K": k})


def chip(name, nets, unit, supply):
    return [part(name, "U1", nets), {**part(name, "U1", supply), "unit": unit}]


FOURTEEN, EIGHT = {"14": "+5V", "7": "GND"}, {"8": "+5V", "4": "GND"}
SCHMITT = [*chip("74HC14 DIP-14", {"1": "IN", "2": "OUT"}, 7, FOURTEEN), r("R1", "OUT", "IN", "470k"), c("C1", "IN", "GND", "1u"), r("R2", "OUT", "LED", "1k"), led("D1", "LED", "GND")]
PAIR = [
    r("R1", "+5V", "LA", "330"), led("D1", "LA", "CA"), r("R4", "+5V", "LB", "330"), led("D2", "LB", "CB"), r("R2", "+5V", "B2", "47k"), r("R3", "+5V", "B1", "47k"),
    c("C1", "CA", "B2", "10u"), c("C2", "CB", "B1", "10u"), part("2N3904", "Q1", {"C": "CA", "B": "B1", "E": "GND"}), part("2N3904", "Q2", {"C": "CB", "B": "B2", "E": "GND"}),
]  # fmt: skip
HALF = [r("R1", "+5V", "HALF", "100k"), r("R2", "HALF", "GND", "100k"), r("R3", "OUT", "HALF", "100k"), r("R5", "OUT", "RAMP", "47k"), c("C1", "RAMP", "GND", "1u")]
COMPARATOR = [*chip("LM393 DIP-8", {"3": "HALF", "2": "RAMP", "1": "OUT"}, 3, EIGHT), *HALF, r("R4", "+5V", "OUT", "1k")]
AMPLIFIER = [*chip("LM358 DIP-8", {"3": "HALF", "2": "RAMP", "1": "OUT"}, 3, EIGHT), *HALF]
RING = [
    part("74HC00 DIP-14", "U1", {"1": "IN", "2": "IN", "3": "MID"}), {**part("74HC00 DIP-14", "U1", {"4": "MID", "5": "MID", "6": "OUT"}), "unit": 2},
    {**part("74HC00 DIP-14", "U1", FOURTEEN), "unit": 5}, r("R1", "MID", "RC", "100k"), r("R2", "RC", "IN", "1M"), c("C1", "RC", "OUT", "1u"),
]  # fmt: skip
ONE_SHOT = [
    part("NE555 DIP-8", "U1", {"1": "GND", "2": "START", "3": "OUT", "4": "+5V", "6": "TIME", "7": "TIME", "8": "+5V"}),
    r("R1", "+5V", "TIME", "47k"), c("C1", "TIME", "GND", "10u"), r("R2", "+5V", "START", "10k"), r("R3", "OUT", "GND", "1k"),
]  # fmt: skip


def fitting(design):
    seconds = sim_setup.number(sim_setup.of(design)["tran"]["stop"])
    return "tran %g %g" % (seconds / 200, seconds)


def judge(design, analysis):
    deck, result = spice_design.simulate(design, analysis)
    return spice_verdict.verdict(design, deck, result), deck, result


@pytest.mark.parametrize("ops, who, net", [
    (BLINK, ["U1"], "V(OUT)"), (SCHMITT, ["U1"], "V(OUT)"), (PAIR, ["Q1", "Q2"], "V(CA)"), (COMPARATOR, ["U1"], "V(OUT)"), (AMPLIFIER, ["U1"], "V(OUT)"), (RING, ["U1"], "V(OUT)"),
], ids=["555", "schmitt", "transistors", "comparator", "op amp", "gates"])  # fmt: skip
def test_what_swings_is_found_starts_and_shows_two_periods(ops, who, net):
    design = made(ops)
    (one,) = spice_swing.swings(spice_design.deck(design))
    assert one.references == who
    setup = sim_setup.of(design)
    assert setup["kind"] == "tran"
    _said, _deck, result = judge(design, fitting(design))
    turns = spice_told.repeats(result.x, result.values[net])
    assert turns, "it stands still"
    assert one.period == pytest.approx(turns["period"], rel=0.35)
    assert 2.5 < (result.x[-1] - result.x[0]) / turns["period"] < 9


def test_what_does_not_swing_starts_at_rest():
    amplifier = [one for one in AMPLIFIER if one.get("ref") not in ("R3", "C1")]
    for ops in (ONE_SHOT, amplifier, [r("R1", "+5V", "OUT", "1k"), c("C1", "OUT", "GND", "1u")]):
        design = made(ops)
        assert spice_swing.swings(spice_design.deck(design)) == []
        setup = sim_setup.of(design)
        assert (setup["kind"], setup["tran"]["stop"]) == ("op", "5 ms")
    assert sim_setup.of(m.Design())["kind"] == "op"  # (nothing drawn: no 0 V either)


def test_the_length_follows_the_parts_until_somebody_says_one():
    design = made(BLINK)
    assert sim_setup.of(design)["tran"]["stop"] == "3 s"
    setup = sim_setup.of(design)
    setup["switches"]["SW1"] = "closed"  # (something else is set: the rest goes on following)
    design.simulation = sim_setup.kept(design, setup)
    assert design.simulation == {"switches": {"SW1": "closed"}}
    sch_ops.set_value(design, sch_ops.symbol_called(design, "C1")[0][2].uid, "1u")
    assert sim_setup.of(design)["tran"]["stop"] == "300 ms"
    setup = sim_setup.of(design)
    setup["tran"]["stop"] = "2 s"
    design.simulation = sim_setup.kept(design, setup)
    again = m.Design.from_dict(design.to_dict())
    assert sim_setup.of(again)["tran"]["stop"] == "2 s" and sim_setup.of(again)["kind"] == "tran"
    setup["kind"] = "op"  # (the person wants the rest)
    again.simulation = sim_setup.kept(again, setup)
    assert sim_setup.of(again)["kind"] == "op"


def test_a_long_run_is_no_longer_than_it_must_be():
    assert spice_swing.length([spice_swing.Swing(period=1)]) == 4
    assert spice_swing.length([spice_swing.Swing(period=1), spice_swing.Swing(period=0.001)]) == 3


@pytest.mark.parametrize("analysis", ["op", "dc +5V 4 6 1"])
def test_the_rest_says_nothing_of_an_led_that_blinks(analysis):
    design = made(BLINK)
    said, _deck, _result = judge(design, spice_told.named(spice_design.deck(design), analysis))
    (line,) = said.of("look")
    here = "At rest" if analysis == "op" else "A sweep of a supply"
    assert line.text == here + " cannot show whether D1 blinks: U1 switches on and off by itself, about 1.4 times a second. Look at it over time: tran 0.015 3."
    assert line.brief.endswith("Click here to see it over time (3 s).") and line.offer == {"kind": "tran", "stop": "3 s"}
    assert "dark" not in str(said.told())
    assert said.head == "Nothing exceeds a limit that is known. The circuit switches on and off by itself: look at it over time."


def test_over_time_it_says_that_the_led_blinks():
    said, _deck, result = judge(made(BLINK), "tran 0.015 3")
    assert said.head == "Nothing exceeds a limit that is known. D1 blinks."
    (line,) = said.of("seen")
    found = re.fullmatch(r"D1 blinks: 1\.4 times a second, ([\d.]+) mA while it is on\.", line.text)
    assert found and float(found.group(1)) == pytest.approx(1e3 * sorted(result["I(D1)"])[len(result.x) * 3 // 4], rel=0.1)
    assert not said.of("look") and not said.of("over")
    assert said.told()["seen"] == [line.text]


def test_a_run_that_is_too_short_offers_a_longer_one():
    said, _deck, _result = judge(made(BLINK), "tran 1m 0.2")
    (line,) = said.of("look")
    assert line.text.startswith("This run is too short to show whether D1 blinks: U1 switches on and off by itself") and line.offer["stop"] == "3 s"
    assert not said.of("seen")


def test_an_led_that_is_only_lit_and_one_the_wrong_way_round():
    ops = [*BLINK, r("R8", "+5V", "ON", "330"), led("D2", "ON", "GND"), r("R9", "+5V", "OFF", "330"), led("D3", "GND", "OFF")]
    said, _deck, _result = judge(made(ops), "tran 0.015 3")
    assert any(re.match(r"D2 is lit all the time: \d.* mA\.", line.text) for line in said.of("seen"))
    assert any(line.text.startswith("D3 stays dark: 0 mA. It is the wrong way round") for line in said.of("look"))
    assert said.head.endswith("D1 blinks. One thing to look at.")


def test_two_leds_that_take_turns():
    said, _deck, _result = judge(made(PAIR), "tran 0.015 3")
    assert "D1 and D2 blink." in said.head and len(said.of("seen")) == 2


def test_what_is_switched_too_fast_for_the_eye():
    design = made(BLINK)
    sch_ops.set_value(design, sch_ops.symbol_called(design, "C1")[0][2].uid, "10n")
    said, _deck, _result = judge(design, fitting(design))
    assert re.match(r"D1 is switched 1 400 times a second: the eye sees it lit all the time\. [\d.]+ mA while it is on\.", said.of("seen")[0].text)
    assert "blink" not in said.head


def test_without_an_led_the_output_is_told():
    said, _deck, _result = judge(made(COMPARATOR), "tran 0.0015 0.3")
    assert re.fullmatch(r"U1 switches on and off 15 times a second, between 210 mV and 4\.9 V at OUT\.", said.of("seen")[0].text)
    assert said.of("look") == []
    assert judge(made(COMPARATOR), "op")[0].of("look")[0].text.startswith("At rest cannot show what U1 does: it switches on and off by itself, about 1")


def test_how_often_in_words():
    assert [spice_verdict.how_often(one) for one in (0.722, 1.0, 3.21, 120, 0.05, 1 / 1440)] == [
        "1.4 times a second", "once a second", "once every 3.2 s", "once every 120 s", "20 times a second", "1 400 times a second",
    ]  # fmt: skip
