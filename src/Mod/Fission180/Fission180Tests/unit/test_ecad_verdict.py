# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/spice_verdict.py: what a simulation says of each part against its limits; the switches; why a part is left out."""

import pathlib
import re
import sys

import pytest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[n]) for n in (2, 0)]
from fission180.ecad import erc, model as m, parts, script_sch, sim_setup, spice, spice_design, spice_verdict  # noqa: E402
from fission180.ecad.parts import limits  # noqa: E402
from test_ecad_script import BLINK, made, part  # noqa: E402


def judge(ops, analysis="op", supplies=None, **more):
    design = made(ops) if isinstance(ops, list) else ops
    deck, result = spice_design.simulate(design, analysis, supplies, **more)
    return spice_verdict.verdict(design, deck, result), deck, result


def lamp(ohms="330", top="+5V", size="0805", led="LED 0805", turned=False):
    a, k = ("K", "A") if turned else ("A", "K")
    return [
        part("Resistor %s" % size, "R1", {"1": top, "2": "LED"}, value=ohms),
        part(led, "D1", {a: "LED", k: "GND"}),
    ]


def texts(said, level):
    return [line.text for line in said.of(level)]


def test_a_lamp_as_it_should_be():
    said, _deck, _result = judge(lamp())
    assert said.head == "Nothing exceeds a limit that is known."
    assert said.lines == []
    assert "works" not in str(said.told())


def test_an_led_with_too_small_a_resistor():
    said, _deck, result = judge(lamp("47"))
    (over,) = [text for text in texts(said, "over") if text.startswith("D1")]
    assert re.match(r"D1: \d\d mA, it is made for 30 mA\. A larger resistor helps: about \d+ ohm in place of 47 \(R1\)\.", over), over
    better = float(re.search(r"about (\d+) ohm", over).group(1))
    again, _deck, result = judge(lamp("%g" % better))
    assert not again.of("over") and 0.01 < result["I(R1)"][0] < 0.021
    assert said.of("over")[0].references == ["D1"]


def test_an_led_without_a_resistor():
    said, _deck, _result = judge([part("LED 0805", "D1", {"A": "+5V", "K": "GND"})])
    assert "It has no resistor of its own: put one in series." in texts(said, "over")[0]


def test_a_resistor_that_gets_hot():
    said, _deck, _result = judge([part("Resistor 0805", "R1", {"1": "+5V", "2": "GND"}, value="62")])
    assert texts(said, "over") == ["R1: 0.4 W, a 0805 takes 0.125 W. A larger one (2010: 0.66 W) or a larger resistance helps."]
    assert said.head == "R1 gets more than it stands."
    design = made([part("Resistor 0805", "R1", {"1": "+5V", "2": "GND"}, value="62")])
    m.set_field(named(design, "R1"), "Power", "1/2 W")  # (its own field goes before the size)
    assert not judge(design)[0].of("over")


def named(design, reference):
    from fission180.ecad import sch_ops

    return sch_ops.symbol_called(design, reference)[0][2]


def test_a_capacitor_with_a_voltage_in_its_value():
    ops = [part("Capacitor 0805", "C1", {"1": "+12V", "2": "GND"}, value="1u/10V"), part("Capacitor 0805", "C2", {"1": "+12V", "2": "GND"}, value="1u 16V")]
    said, _deck, _result = judge([*ops, part("Capacitor 0805", "C3", {"1": "+12V", "2": "GND"}, value="100n")])
    assert texts(said, "over") == ["C1: 12 V on a 10 V capacitor."]
    assert texts(said, "unknown") == ["Not known of C3: what voltage it takes (write it behind the value, such as 10u/16V)."]


def test_an_electrolytic_capacitor_the_wrong_way_round():
    said, _deck, _result = judge([part("Electrolytic capacitor 5 mm", "C1", {"-": "+5V", "+": "GND"}, value="10u/16V")])
    assert "C1: its + side is 5 V below its other side." in texts(said, "over")[0]


def test_kicads_electrolytic_capacitor_the_wrong_way_round():
    """Its pins have no names: 1 is the + side."""
    design = made([part("Electrolytic capacitor 5 mm", "C1", {"-": "+5V", "+": "GND"}, value="10u/16V")])
    one = named(design, "C1")
    symbol = design.schematic.symbols[one.symbol].copy()
    symbol.name, symbol.library = "C_Polarized", "Device"
    for pin in symbol.pins:
        pin.name = "~"
    one.symbol = "Device:C_Polarized"
    design.schematic.symbols[one.symbol] = symbol
    assert "C1: its + side is 5 V below its other side." in texts(judge(design)[0], "over")[0]


def test_an_led_that_stays_dark():
    said, _deck, _result = judge(lamp(turned=True))
    assert "D1 stays dark: 0 mA. It is the wrong way round: its cathode is 5 V above its anode." in texts(said, "look")[0]
    assert said.head == "Nothing exceeds a limit that is known. One thing to look at."
    assert "stays dark" in texts(judge(lamp(top="VIN"), supplies={"VIN": 1.0})[0], "look")[0]


BUTTON = [
    part("Push button 6 x 6 mm", "SW1", {"1": "+5V", "2": "IN"}),
    part("Resistor 0805", "R1", {"1": "IN", "2": "LED"}, value="330"),
    part("LED 0805", "D1", {"A": "LED", "K": "GND"}),
]


def test_a_button_is_pressed_or_not():
    design = made(BUTTON)
    said, deck, result = judge(design)
    assert deck.switches == {"SW1": "open"} and abs(result["I(R1)"][0]) < 1e-6
    assert "SW1 is open in this run." in texts(said, "look")[0]
    assert "SW1 is open." in result.notes or "SW1 is open." in deck.notes
    said, deck, result = judge(design, switched={"sw1": "closed"})
    assert result["I(R1)"][0] == pytest.approx(0.0093, rel=0.1) and not said.lines
    design.simulation = {"switches": {"SW1": "closed"}}
    assert spice_design.switches(design) == {"SW1": ("closed", ["open", "closed"])}
    again = m.Design.from_dict(design.to_dict())
    assert judge(again)[1].switches == {"SW1": "closed"}
    with pytest.raises(spice.Problem, match="can stand: open, closed"):
        judge(design, switched={"SW1": "up"})
    with pytest.raises(spice.Problem, match="no switch"):
        judge(design, switched={"R1": "open"})


def test_a_change_over_switch_joins_its_middle_to_either_side():
    ops = [
        part("Slide switch", "SW1", {"1": "+5V", "2": "OUT", "3": "+3V3"}),
        part("Resistor 0805", "R1", {"1": "OUT", "2": "GND"}, value="1k"),
    ]
    assert judge(ops)[2]["V(OUT)"][0] == pytest.approx(5, rel=1e-3)
    said, deck, result = judge(ops, switched={"SW1": "3"})
    assert result["V(OUT)"][0] == pytest.approx(3.3, rel=1e-3) and "SW1 is at pin 3." in deck.notes


def test_a_contact_that_carries_too_much():
    ops = [part("Push button 6 x 6 mm", "SW1", {"1": "+5V", "2": "OUT"}), part("Resistor 2512", "R1", {"1": "OUT", "2": "GND"}, value="47")]
    assert "SW1: 110 mA through its contact, it is made for 50 mA." in texts(judge(ops, switched={"SW1": "closed"})[0], "over")


def test_a_transistor():
    ops = [
        part("2N3904", "Q1", {"C": "LOAD", "B": "BASE", "E": "GND"}),
        part("Resistor 2512", "R1", {"1": "+12V", "2": "LOAD"}, value="22"),
        part("Resistor 0805", "R2", {"1": "+12V", "2": "BASE"}, value="1k"),
    ]
    over = texts(judge(ops)[0], "over")
    assert any(re.match(r"Q1: \d+ mA, it takes 200 mA\.", text) for text in over), over
    assert any(re.match(r"Q1 turns .* W into heat, it takes 0\.6\d W without a heat sink", text) for text in over), over


def test_a_mosfet_with_too_much_at_its_gate():
    ops = [part("AO3400A", "Q1", {"D": "LOAD", "G": "+24V", "S": "GND"}), part("Resistor 2512", "R1", {"1": "+5V", "2": "LOAD"}, value="100")]
    assert texts(judge(ops)[0], "over") == ["Q1: 24 V at the gate, it stands 12 V."]


REGULATOR = [
    part("LM7805", "U1", {"IN": "+12V", "GND": "GND", "OUT": "OUT"}),
    part("Resistor 2512", "R1", {"1": "OUT", "2": "GND"}, value="100"),
]


def test_a_regulator():
    assert not judge(REGULATOR)[0].lines
    ops = [REGULATOR[0], part("Resistor 2512", "R1", {"1": "OUT", "2": "GND"}, value="10")]
    over = texts(judge(ops)[0], "over")
    assert any(re.match(r"U1 turns 3\.\d W into heat, it takes 1\.5 W without a heat sink\. A heat sink helps\.", text) for text in over), over
    said = judge(REGULATOR, supplies={"+12V": 5})[0]
    assert re.match(r"U1 gives \d\.?\d* V, not 5 V\. Its input has 5 V: it needs more", texts(said, "look")[0]), texts(said, "look")
    said = judge(REGULATOR, supplies={"+12V": 40})[0]
    assert "U1: 40 V at its input, it stands 35 V." in texts(said, "over")


def test_a_chip_s_supply():
    said = judge(BLINK, supplies={"+5V": 18})[0]
    assert "U1 gets 18 V, it stands 16 V." in texts(said, "over")
    said = judge(BLINK, supplies={"+5V": 3.3})[0]
    assert "U1 gets 3.3 V, it needs 4.5 V at least." in texts(said, "look")


def test_a_gate_whose_supply_was_forgotten():
    ops = [part("74HC14 DIP-14", "U1", {"1": "IN", "2": "OUT"}), part("Resistor 0805", "R1", {"1": "OUT", "2": "GND"}, value="1k")]
    assert "U1 has no supply: 0 V between its pins 14 and 7." in texts(judge(ops, supplies={"IN": 0})[0], "look")[0]


def test_a_circuit_without_a_rest_can_still_be_switched_on():
    with pytest.raises(spice.Problem, match="try it over time"):
        judge(BLINK, supplies={"+5V": 3})
    said, _deck, _result = judge(BLINK, "tran 20m 0.5", {"+5V": 3})
    assert "U1 gets 3 V, it needs 4.5 V at least." in texts(said, "look")


def test_over_time_the_mean_counts_and_the_peak_only_where_a_limit_for_it_is_known():
    square = "PULSE(0 5 0 1u 1u 1m 10m)"
    ops = lamp("47", "VIN")
    said, _deck, result = judge(ops, "tran 20u 40m", {"VIN": square})
    assert max(result["I(D1)"]) > 0.05  # one tenth of the time
    assert not [text for text in texts(said, "over") if text.startswith("D1")]
    said = judge(lamp("22", "VIN"), "tran 20u 40m", {"VIN": square})[0]
    assert any(re.match(r"D1: \d+ mA for a moment, it takes 80 mA at most\.", text) for text in texts(said, "over")), said.told()
    said = judge(ops, "tran 20u 40m", {"VIN": "PULSE(0 5 0 1u 1u 9m 10m)"})[0]
    assert any(text.startswith("D1") and "made for 30 mA" in text for text in texts(said, "over")), said.told()


def test_the_blinker_has_nothing_over_its_limits_and_says_what_was_left_out():
    said, _deck, _result = judge(BLINK, "tran 20m 3", {"+5V": 5})
    assert not said.of("over") and not said.of("look")
    assert said.head == "Nothing exceeds a limit that is known. D1 blinks."
    assert [(left.references, left.text) for left in said.of("left")] == [(["J1"], "J1: a connector, nothing to simulate.")]


def test_connectors_and_test_points_share_a_line_unless_the_rule_check_finds_something():
    ops = [
        *lamp(), part("Pin header 1x02", "J1", {"1": "+5V", "2": "GND"}), part("Pin header 1x02", "J2", {"1": "+5V", "2": "GND"}),
        part("Pin header 1x02", "TP1", {"1": "LED", "2": "GND"}), part("ATtiny85-20PU", "U1", {"4": "GND", "8": "+5V"}),
    ]  # fmt: skip
    design = made(ops)
    said, _deck, _result = judge(design)
    left = {line.references[0]: line for line in said.of("left")}
    assert list(left) == ["U1", "J1"]
    assert left["J1"].text == "J1, J2: connectors; TP1: a test point, nothing to simulate." and left["J1"].references == ["J1", "J2", "TP1"] and left["J1"].idle
    assert said.head.endswith(" 1 part was not simulated.")  # (the connectors do not count)
    assert left["J1"].text in said.told()["not_simulated"]
    found = [one for one in erc.check(design)] + [erc.Finding("pin_not_connected", "error", "J2 has a pin nobody connected.", items=[named(design, "J2").uid])]
    deck, result = spice_design.simulate(design, "op")
    again = {line.references[0]: line for line in spice_verdict.verdict(design, deck, result, found).of("left")}
    assert again["J1"].references == ["J1", "TP1"] and again["J2"].text.endswith("J2 has a pin nobody connected.") and not again["J2"].idle


MCU = [
    part("ATtiny85-20PU", "U1", {"4": "GND", "5": "OUT"}),
    part("Resistor 0805", "R1", {"1": "OUT", "2": "GND"}, value="1k"),
]


def test_what_the_rule_check_finds_about_a_part_that_was_left_out():
    design = made(MCU)
    said, _deck, _result = judge(design)
    (left,) = said.of("left")
    assert "U1 was not simulated: its program is not run here" in left.text
    assert re.search(r"Its wiring: \d+ findings?\. ", left.text), left.text
    keys = {one.key() for one in erc.check(design)}
    assert left.findings and all(one.key() in keys for one in left.findings)
    # as the drawing is now: a finding that has gone is no longer told
    before = len(left.findings)
    from fission180.ecad import sch_ops

    ends = {pin.number: (x, y) for pin, x, y in sch_ops.pin_places(design, named(design, "U1"))}
    sch_ops.label(design, "+5V", *ends["8"])
    assert len(judge(design)[0].of("left")[0].findings) < before


def test_a_crystal_a_connector_and_an_unknown_chip_have_their_reasons():
    ops = [
        part("Crystal HC-49/U", "Y1", {"1": "A", "2": "GND"}),
        part("LM35", "U1", {"1": "+5V", "2": "OUT", "3": "GND"}),
        part("Resistor 0805", "R1", {"1": "A", "2": "GND"}, value="1M"),
    ]
    why = dict(judge(ops)[1].left_out)
    assert "square wave" in why["Y1"] and "nothing is known of how" in why["U1"]


def test_over_frequency_the_resting_state_counts():
    said, _deck, _result = judge(lamp("47", "VIN"), "ac dec 5 10 1k", {"VIN": "DC 5 AC 1"})
    assert said.head.startswith("At rest: ") and said.of("over")


def test_words_and_sizes():
    assert spice_verdict.e12(150) == 150 and spice_verdict.e12(151.6) == 180 and spice_verdict.e12(0.9) == pytest.approx(1.0)
    assert limits.resistor_watts("Fission180:R_0805") == 0.125 and limits.resistor_watts("Fission180:R_1812") is None
    assert limits.of("1N4148WS").volts == 75 and limits.of("1N4148").amps == 0.15 and limits.of("LM7805").amps == 1.5
    assert limits.of("NOPE") is None and limits.of("") is None
    # read in the data sheets themselves (makers differ: the lower number counts; without a data sheet at hand these were too high)
    assert limits.of("NE5532").volts == 36 and limits.of("LM7905").volts == 25 and (limits.of("LM7912").volts, limits.of("LM7912").across) == (35, 30)
    assert limits.of("MMBT3904").watts == limits.of("BC847B").watts == 0.225 and limits.of("LM317").heat("Fission180:SOT-223") == 1.5


def test_every_limit_stands_in_the_documentation_with_its_source():
    page = pathlib.Path(__file__).resolve().parents[5] / "docs/fission180/dev/tracks/electronics-parts.md"
    if not page.exists():
        pytest.skip("not in the repository")
    assert limits.table() in page.read_text(encoding="utf-8")
    assert all(one.source for one in limits.NAMED.values())


def test_the_library_s_parts_with_a_model_have_limits_or_say_so():
    without = [one.name for one in parts.library().parts if one.spice.get("card") and limits.of(one.spice.get("model") or "", one.fields.get("MPN") or "", one.name) is None]
    assert without == []
