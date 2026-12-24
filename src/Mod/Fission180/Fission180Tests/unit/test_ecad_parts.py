# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own electronic parts: lands, silk, courtyards, 3D leads on their pads, symbols on the grid."""

import math
import time

import pytest

from fission180.ecad import model as m
from fission180.ecad import parts
from fission180.ecad.parts import draft, packages, packages3d, symbols

ROWS = ("header", "socket", "jst", "terminal_block")  # the same package 2 to 40 times as long: three lengths will do


def _names():
    lengths = {}
    for name, (family, values) in packages.NAMED.items():
        kind = (family, tuple(sorted((key, value) for key, value in values.items() if key not in ("pins", "columns", "per_row", "count")))) if family in ROWS else name
        lengths.setdefault(kind, []).append(name)
    return [name for names in lengths.values() for name in (names if len(names) < 4 else [names[0], names[1], names[-1]])]


ALL = _names()  # (all of them, through KiCad: tools/fission180/ecad/compare_parts.py opens and board)


def boxes(footprint):
    return [(pad, draft._pad_box(pad)) for pad in footprint.pads]


def test_what_the_first_board_needs():
    resistor, led, plug = (parts.part(n) for n in ("Resistor 0805", "LED 0805", "Pin header 1x02"))
    for one in (resistor, led, plug, parts.part("LED 5 mm")):
        symbol, footprint = parts.symbol(one.symbol), parts.footprint(one.footprint)
        assert {pin.number for pin in symbol.pins} == {pad.number for pad in footprint.pads} == {"1", "2"}
        assert packages3d.solids(footprint.models[0].path)
    assert {pin.number: pin.name for pin in parts.symbol("LED").pins} == {"1": "K", "2": "A"}
    for net in ("GND", "+5V", "+3V3", "VCC"):
        one = parts.symbol(net)
        assert one.power == "global" and m.field_value(one, "Value") == net and one.pins[0].kind == "power_in"


def test_the_land_sums_by_hand():
    # IPC-7351B, a 2.0 +-0.15 x 1.25 +-0.15 chip with terminals 0.45 +-0.2, worked on paper:
    # Z = 1.85 + 0.70 + sqrt(0.3^2 + 0.1^2 + 0.05^2) = 2.8702; S = 0.55..1.65, likely spread sqrt(0.3^2 + 2 x 0.4^2) = 0.6403,
    # S' = 1.65 - (1.1 - 0.6403) / 2 = 1.4202; G = 1.4202 + 0.1 - sqrt(0.6403^2 + 0.0125) = 0.8702; X = 1.1 + 0.3202
    middle, long, wide = draft.land((1.85, 2.15), (0.25, 0.65), (1.1, 1.4), 0.35, -0.05, 0.0)
    assert middle == pytest.approx((2.8702 + 0.8702) / 4, abs=1e-3)
    assert long == pytest.approx((2.8702 - 0.8702) / 2, abs=1e-3)
    assert wide == pytest.approx(1.4202, abs=1e-3)


@pytest.mark.parametrize("name", ALL)
def test_every_package(name):
    one = packages.make(name)
    assert one.name == name and one.description and one.library == "Fission180"
    # pads of different numbers keep a gap; no pad lies in another's hole
    found = boxes(one)
    copper = [(pad, box) for pad, box in found if pad.kind != "npth" and "F.Cu" in pad.layers or "*.Cu" in pad.layers]
    for k, (a, box_a) in enumerate(copper):
        for b, box_b in copper[k + 1:]:
            if a.number != b.number and box_a != box_b:  # (USB-C: two joined contacts have one land)
                gap = max(box_b[0] - box_a[2], box_a[0] - box_b[2], box_b[1] - box_a[3], box_a[1] - box_b[3])
                if a.shape == b.shape == "circle":
                    gap = max(gap, math.hypot(a.x - b.x, a.y - b.y) / 1e6 - (a.width + b.width) / 2e6)
                assert gap > 0.09, (a.number, b.number, gap)
    # one closed courtyard, all pads in it
    yards = [g for g in one.graphics if g.layer == "F.CrtYd"]
    if yards:
        assert len(yards) == 1
        (x1, y1), (x2, y2) = ((x / 1e6, y / 1e6) for x, y in yards[0].points)
        if yards[0].kind == "circle":
            radius = math.hypot(x2 - x1, y2 - y1)
            x1, y1, x2, y2 = x1 - radius, y1 - radius, x1 + radius, y1 + radius
        for _pad, box in found:
            assert x1 < box[0] and y1 < box[1] and x2 > box[2] and y2 > box[3]
    else:
        assert one.allow_missing_courtyard
    # no silk on or beside a pad
    for line in (g for g in one.graphics if g.layer == "F.SilkS"):
        half = line.width / 2e6
        for x, y in _walk(line):
            for pad in one.pads:
                assert not draft.covers(pad, half + 0.19, x, y), (line.kind, x, y, pad.number)
    # the 3D shape stands on its pads
    if one.models:
        shapes = packages3d.solids(one.models[0].path)
        assert not packages3d.loose_feet(one, shapes)
        assert any(s.name == "body" or s.name == "lens" for s in shapes)
        assert packages3d.bounds(shapes)[5] > 0.1


def _walk(line):
    points = [(x / 1e6, y / 1e6) for x, y in line.points]
    if line.kind == "circle":
        radius = math.dist(*points)
        return [(points[0][0] + radius * math.cos(a / 30), points[0][1] + radius * math.sin(a / 30)) for a in range(189)]
    if line.kind == "arc":
        return points
    pairs = zip(points, points[1:] + (points[:1] if line.kind == "poly" else []))
    return [(a[0] + (b[0] - a[0]) * k / 40, a[1] + (b[1] - a[1]) * k / 40) for a, b in pairs for k in range(41)]


@pytest.mark.parametrize("name", list(packages.FAMILIES))
def test_a_family_says_what_is_wrong(name):
    kind = packages.FAMILIES[name]
    assert kind.make().name and kind.source and kind.title
    again, values = packages.read_recipe(kind.recipe())
    assert again is kind and values == kind.values()
    with pytest.raises(ValueError, match="no value called"):
        kind.values({"nonsense": 1})
    for one in kind.fields:
        if one.low is not None and not one.choices:
            with pytest.raises(ValueError, match="not between"):
                kind.values({one.key: one.high * 10 + one.step})


def test_symbols():
    for name in symbols.names():
        one = symbols.make(name)
        assert one.name == name and one.library == "Fission180"
        places = {}
        for pin in one.pins:
            assert pin.kind in m.PIN_KINDS and pin.shape in m.PIN_SHAPES
            assert pin.x % 1_270_000 == 0 and pin.y % 1_270_000 == 0, (name, pin.number)
            assert places.setdefault((pin.unit, pin.x, pin.y), pin.number) == pin.number or pin.hidden, (name, pin.number)
        assert m.field_value(one, "Reference") and m.field_value(one, "Description")


def test_parts_point_at_what_is_there():
    seen = set()
    for one in parts.library().parts:
        assert one.name not in seen
        seen.add(one.name)
        symbol = parts.symbol(one.symbol)
        assert symbol, one.name
        if one.footprint:
            footprint = parts.footprint(one.footprint)
            assert footprint, one.name
            pads = {pad.number for pad in footprint.pads if pad.number}
            for pin in symbol.pins:
                for number in one.pads.get(pin.number, [pin.number]):
                    assert number in pads, (one.name, pin.number)
            # a pad without a pin is only there to hold the part
            assert pads - {pin.number for pin in symbol.pins} <= {"MP"}, one.name
        if one.spice:
            assert one.spice["device"] in "RCLDQMX" and (one.spice.get("value") or one.spice["model"] in one.spice["card"]), one.name
            assert set(one.spice["pins"]) <= {pin.number for pin in symbol.pins}, one.name


# Pins as the makers' data sheets have them, typed in here a second time: a slip in symbols.py does not pass both
PINS = {
    "NE555 DIP-8": "GND TRIG OUT ~{RESET} CONT THRES DISCH VCC",
    "LM358 DIP-8": "~ - + V- + - ~ V+",
    "LM324 SOIC-14": "~ - + V+ + - ~ ~ - + V- + - ~",
    "AMS1117-3.3": "GND OUT IN",
    "LM7805": "IN GND OUT",
    "LM7905": "GND IN OUT",
    "LM317 TO-220": "ADJ OUT IN",
    "2N3904": "E B C",
    "BC547B": "C B E",
    "MMBT3904": "B E C",
    "TIP31C": "B C E",
    "2N7002": "G S D",
    "2N7000": "S G D",
    "BS170": "D G S",
    "IRF540N": "G D S",
    "1N4148": "K A",
    "ATtiny85-20PU": "~{RESET}/PB5 PB3 PB4 GND PB0 PB1 PB2 VCC",
    "74HC595 DIP-16": "QB QC QD QE QF QG QH GND QH' ~{SRCLR} SRCLK RCLK ~{OE} SER QA VCC",
    "MAX232 DIP-16": "C1+ VS+ C1- C2+ C2- VS- T2OUT R2IN R2OUT T2IN T1IN R1OUT R1IN T1OUT GND VCC",
    "MCP73831-2": "STAT VSS VBAT VDD PROG",
    "TP4056": "TEMP PROG GND VCC BAT ~{STDBY} ~{CHRG} CE EP",
    "DS18B20": "GND DQ VDD",
}


@pytest.mark.parametrize("name", PINS)
def test_pins_of_real_parts(name):
    one = parts.part(name)
    names = {pin.number: pin.name for pin in parts.symbol(one.symbol).pins}
    assert [names[str(k + 1)] for k in range(len(names))] == PINS[name].split()


def test_real_parts_say_where_their_pins_are_from():
    real = [one for one in parts.library().parts if one.fields.get("MPN") and not one.fields["MPN"].startswith("B")]
    assert len(real) > 100
    assert all(one.source.startswith("Pins compared with ") and " and with " in one.source for one in real)


def test_units():
    one = parts.symbol("74x00")
    assert one.units == 5
    assert [sorted(int(pin.number) for pin in one.pins if pin.unit == k) for k in range(1, 6)] == [[1, 2, 3], [4, 5, 6], [8, 9, 10], [11, 12, 13], [7, 14]]
    assert parts.symbol("OpAmp_Dual").units == 3 and parts.symbol("NE555").units == 1


def test_find():
    assert parts.find("led 0805")[0].name == "LED 0805"
    assert parts.find("resistor 0805")[0].name == "Resistor 0805"
    assert parts.find("1x02 header")[0].name == "Pin header 1x02"
    assert parts.find("no such thing") == []
    assert {one.category for one in parts.find("", "Connectors")} == {"Connectors"}
    assert parts.symbol("Device:R") is None and parts.footprint("nothing") is None and parts.part("nothing") is None


def test_quick():
    start = time.process_time()
    parts.library.cache_clear()
    library = parts.library()
    assert time.process_time() - start < 1.0  # (0.1 to 0.2 s; a slow machine is allowed more)
    assert library.license.startswith("LGPL-2.1-or-later") and library.source
