# SPDX-License-Identifier: LGPL-2.1-or-later
"""The steps of the Library editor (ecad/lib_ops.py): parts made, edited, connected, updated where they are placed, taken in from
and given out to KiCad's files."""

import pytest

from fission180.ecad import lib_ops as lib
from fission180.ecad import model as m
from fission180.ecad import netlist, parts, sch_ops, script, script_part, store, sync
from fission180.ecad.kicad import mod, project, sym
from fission180.ecad.sch_ops import NotPossible

MM = 1_000_000
STEP = lib.STEP
REGULATOR = "1\tVIN\tpower_in\tleft\n2\tGND\tpower_in\n3\tVOUT\tpower_out"


@pytest.fixture
def design():
    return m.new_design("t")


def made(design, name="REG1"):
    lib.new_part(design, name, "U", "A regulator")
    lib.set_pins(design, name, lib.read_pins(REGULATOR))
    lib.use_family(design, name, "sot23", {})
    return lib.find(design, name)


def by_number(symbol):
    return {pin.number: pin for pin in symbol.pins}


def drawn(design, reference):
    return sch_ops.symbol_called(design, reference)[0][2]


# ------------------------------------------------------------------------------------------------- the list
def test_list(design):
    all_of_it = lib.entries(design)
    assert len(all_of_it) == len(parts.library().parts) and not any(one.own for one in all_of_it)
    assert "In this design" not in lib.categories(design)
    sch_ops.place_part(design, "LED 0805", 0, 0)  # (a copy of Fission's own is no part of the person's)
    assert "In this design" not in lib.categories(design)
    lib.new_part(design, "MY LED driver", "U", "drives leds")
    assert lib.categories(design)[0] == "In this design"
    first = lib.entries(design, "led")[0]
    assert first.name == "MY LED driver" and first.own and first.gaps and first.gaps[0][0]
    assert all(one.group == "Connectors" for one in lib.entries(design, "", "Connectors"))
    assert [one.name for one in lib.entries(design, "", "In this design")] == ["MY LED driver"]


def test_names(design):
    lib.new_part(design, "A/B:1")
    part = lib.find(design, "a/b:1")
    assert part.symbol == "Design:A_B_1"
    for bad in ("", "  ", "A/B:1", "LED 0805"):
        with pytest.raises(NotPossible):
            lib.new_part(design, bad)
    with pytest.raises(NotPossible):
        lib.new_part(design, "Q", prefix="Q1")


# ------------------------------------------------------------------------------------------------- the symbol
def test_the_box_draws_itself(design):
    part = made(design)
    symbol = lib.symbol_of(design, part)
    pins = by_number(symbol)
    assert [lib.side_of(pins[n]) for n in "123"] == ["left", "bottom", "right"]
    assert lib.draws_itself(symbol)
    before = [(p.number, p.x, p.y, p.angle) for p in symbol.pins]
    lib.redraw_box(design, "REG1")
    symbol = lib.symbol_of(design, part)
    assert [(p.number, p.x, p.y, p.angle) for p in symbol.pins] == before and len(symbol.graphics) == 1
    lib.add_pin(design, "REG1", label="EN", kind="input")
    symbol = lib.symbol_of(design, part)
    assert by_number(symbol)["4"].name == "EN" and lib.side_of(by_number(symbol)["4"]) == "left"
    assert len(symbol.graphics) == 1 and lib.draws_itself(symbol)
    assert all(p.x % (STEP // 2) == 0 and p.y % (STEP // 2) == 0 for p in symbol.pins)


def test_one_box_whatever_is_typed(design):
    """Typed cell by cell, as in the table: the box of before goes each time (a longer name makes it wider)."""
    lib.new_part(design, "REG1", "U")
    for number, name in (("1", "VCC"), ("2", "OUT_WITH_A_LONG_NAME"), ("3", "GND")):
        lib.add_pin(design, "REG1", number=number)
        symbol = lib.symbol_of(design, lib.find(design, "REG1"))
        place = next(n for n, pin in enumerate(symbol.pins) if pin.number == number)
        lib.set_pin(design, "REG1", place, name=name)
        lib.set_pin(design, "REG1", next(n for n, pin in enumerate(symbol.pins) if pin.number == number), length=5_080_000, side="right")
        assert len(symbol.graphics) == 1 and lib.draws_itself(symbol)
    lib.delete(design, "REG1", "symbol", [("pin", 1)])
    assert len(lib.symbol_of(design, lib.find(design, "REG1")).graphics) == 1


def test_drawings_by_hand_stay(design):
    part = made(design)
    lib.add_graphic(design, "REG1", "symbol", m.Graphic("line", [(0, 0), (STEP, 0)], 254_000))
    lib.add_pin(design, "REG1", label="EN", kind="input")
    symbol = lib.symbol_of(design, part)
    assert [g.kind for g in symbol.graphics] == ["rect", "line"]
    # a pin moved by hand: the box is left alone from now on
    lib.move(design, "REG1", "symbol", [("pin", 0)], dx=0, dy=-STEP)
    assert not lib.draws_itself(symbol)
    places = [(p.x, p.y) for p in symbol.pins]
    lib.add_pin(design, "REG1", label="PG", side="left")
    assert [(p.x, p.y) for p in symbol.pins][:-1] == places
    assert lib.side_of(symbol.pins[-1]) == "left"
    lib.redraw_box(design, "REG1")
    assert lib.draws_itself(symbol) and [g.kind for g in symbol.graphics] == ["rect", "line"]


def test_pin_values(design):
    part = made(design)
    symbol = lib.symbol_of(design, part)
    n = [p.number for p in symbol.pins].index("1")
    inner = lib._inner(symbol.pins[n])
    lib.set_pin(design, "REG1", n, length=2 * STEP, name="IN", kind="input")
    pin = by_number(symbol)["1"]
    assert lib._inner(pin) == inner and pin.length == 2 * STEP and pin.name == "IN"
    assert lib.draws_itself(symbol)
    lib.set_pin(design, "REG1", [p.number for p in symbol.pins].index("1"), side="right")
    assert lib.side_of(by_number(symbol)["1"]) == "right"
    n = [p.number for p in symbol.pins].index("1")
    for bad in ({"number": "2"}, {"kind": "loud"}, {"shape": "round"}, {"length": -5}, {"number": "a b"}):
        with pytest.raises(NotPossible):
            lib.set_pin(design, "REG1", n, **bad)


def test_read_pins():
    rows = lib.read_pins("Pin,Name,Type\n1,VCC,power\n2,A0,i/o,left\n\n3 ,GND,pwr")
    assert rows == [{"number": "1", "name": "VCC", "kind": "power_in"}, {"number": "2", "name": "A0", "kind": "bidirectional", "side": "left"},
                    {"number": "3", "name": "GND", "kind": "power_in"}]
    assert lib.read_pins("A1 VDD")[0] == {"number": "A1", "name": "VDD"}
    with pytest.raises(NotPossible, match="Line 2"):
        lib.read_pins("1 A\n2 B sideways")
    with pytest.raises(NotPossible):
        lib.read_pins("  \n")


def test_pins_twice_are_refused(design):
    made(design)
    with pytest.raises(NotPossible, match="twice"):
        lib.set_pins(design, "REG1", [{"number": "1"}, {"number": "1"}])


def test_moving_and_deleting(design):
    part = made(design)
    symbol = lib.symbol_of(design, part)
    pin = symbol.pins[0]
    at, angle = (pin.x, pin.y), pin.angle
    keys = [("pin", 0)]
    for _n in range(4):
        lib.move(design, "REG1", "symbol", keys, turns=1)
    assert (pin.x, pin.y) == at and pin.angle == angle
    lib.move(design, "REG1", "symbol", keys, flip=True)
    assert (pin.x, pin.angle) == (-at[0], (180 - angle) % 360)
    lib.move(design, "REG1", "symbol", keys, flip=True)
    count = len(symbol.pins)
    lib.delete(design, "REG1", "symbol", keys)
    symbol = lib.symbol_of(design, part)
    assert len(symbol.pins) == count - 1 and lib.draws_itself(symbol)
    with pytest.raises(NotPossible):
        lib.delete(design, "REG1", "symbol", [("field", "Reference")])


# ------------------------------------------------------------------------------------------------- the footprint
def test_pads_by_hand(design):
    lib.new_part(design, "HAND")
    lib.pad_row(design, "HAND", 4, 1_270_000, rows=2, row_gap=5_400_000, width=1_500_000, height=600_000)
    part = lib.find(design, "HAND")
    footprint = lib.footprint_of(design, part)
    pads = {p.number: p for p in footprint.pads}
    assert list(pads) == [str(n) for n in range(1, 9)]
    assert (pads["1"].x, pads["1"].y) == (-2_700_000, -1_905_000) and (pads["4"].x, pads["5"].x) == (-2_700_000, 2_700_000)
    assert pads["5"].y == pads["4"].y and pads["8"].y == pads["1"].y and footprint.kind == "smd"
    lib.draw_outline(design, "HAND", 3_900_000, 4_900_000)
    layers = [g.layer for g in footprint.graphics]
    assert layers.count("F.CrtYd") == 1 and "F.SilkS" in layers and "F.Fab" in layers
    lib.draw_outline(design, "HAND", 3_900_000, 4_900_000)
    assert [g.layer for g in footprint.graphics].count("F.CrtYd") == 1
    before = len(footprint.graphics)
    lib.draw_courtyard(design, "HAND", 500_000)
    assert len(footprint.graphics) == before
    yard = next(g for g in footprint.graphics if g.layer == "F.CrtYd")
    assert yard.points[0][0] <= -3_450_000 - 500_000


def test_through_hole_pads(design):
    lib.new_part(design, "HAND")
    lib.pad_row(design, "HAND", 2, 2_540_000, kind="thru", width=1_700_000, drill=1_000_000)
    footprint = lib.footprint_of(design, "HAND")
    assert [p.shape for p in footprint.pads] == ["roundrect", "circle"] and footprint.kind == "through_hole"
    lib.add_pad(design, "HAND", 0, 5 * MM, kind="npth", drill=3_200_000)
    hole = footprint.pads[-1]
    assert (hole.kind, hole.number, hole.width) == ("npth", "", 3_200_000)
    for bad in (dict(kind="thru", width=1 * MM, drill=1 * MM), dict(kind="thru"), dict(kind="npth"), dict(shape="star"), dict(width=0)):
        with pytest.raises(NotPossible):
            lib.add_pad(design, "HAND", 0, 0, **bad)
    lib.set_pad(design, "HAND", 1, width=2 * MM)
    assert footprint.pads[1].height == 2 * MM
    lib.set_pad(design, "HAND", 1, height=3 * MM)
    assert footprint.pads[1].shape == "oval"
    lib.set_pad(design, "HAND", 1, kind="smd")
    assert footprint.pads[1].drill == 0 and "F.Paste" in footprint.pads[1].layers


def test_zigzag(design):
    lib.new_part(design, "H")
    lib.pad_row(design, "H", 2, 2_540_000, rows=2, row_gap=2_540_000, order="zigzag", kind="thru", width=1_700_000, drill=1_000_000)
    pads = {p.number: (p.x, p.y) for p in lib.footprint_of(design, "H").pads}
    assert pads["1"][1] == pads["2"][1] and pads["1"][0] == pads["3"][0] and pads["2"][0] > pads["1"][0]


def test_moving_pads(design):
    lib.new_part(design, "HAND")
    lib.add_pad(design, "HAND", 1 * MM, 2 * MM, 1 * MM, 2 * MM)
    pad = lib.footprint_of(design, "HAND").pads[0]
    lib.move(design, "HAND", "footprint", [("pad", 0)], turns=1)  # counter-clockwise as seen, y down
    assert (pad.x, pad.y, pad.angle) == (2 * MM, -1 * MM, 90)


@pytest.mark.parametrize("family", sorted(__import__("fission180.ecad.parts.packages", fromlist=["x"]).FAMILIES))
def test_every_family(design, family):
    lib.new_part(design, "P")
    lib.use_family(design, "P", family, {})
    part = lib.find(design, "P")
    footprint = lib.footprint_of(design, part)
    assert footprint.library == lib.OWN and footprint.pads and "generator" in footprint.origin["source"]
    assert "license" not in footprint.origin


def test_family_refuses_in_words(design):
    lib.new_part(design, "P")
    with pytest.raises(NotPossible):
        lib.use_family(design, "P", "sot23", {"pitch": -4})
    with pytest.raises(NotPossible):
        lib.use_family(design, "P", "no such")
    assert not lib.find(design, "P").footprint


# ------------------------------------------------------------------------------------------------- pins and pads
def test_gaps(design):
    lib.new_part(design, "G")
    assert lib.gaps(design, "G")[0] == (True, "The symbol has no pins yet.")
    with pytest.raises(NotPossible):
        sch_ops.place_part(design, "G", 0, 0)
    lib.set_pins(design, "G", [{"number": n, "name": label} for n, label in (("1", "A"), ("2", "K"), ("3", "SH"))])
    assert lib.why_not(design, "G") == "" and "no footprint" in lib.gaps(design, "G")[0][1]
    lib.pad_row(design, "G", 2, 2 * MM)
    assert "Pin 3 (SH) has no pad" in lib.why_not(design, "G")
    with pytest.raises(NotPossible, match="Pin 3"):
        sch_ops.place_part(design, "G", 0, 0)
    lib.connect(design, "G", "3", ["2"])
    assert "Pin 2 (K) has no pad" in lib.why_not(design, "G")
    lib.add_pad(design, "G", 0, 4 * MM, number="S1")
    lib.add_pad(design, "G", 0, 6 * MM, number="S2")
    lib.connect(design, "G", "2", "2")
    lib.connect(design, "G", "3", ["S1", "S2"])
    assert lib.gaps(design, "G") == []
    part = lib.find(design, "G")
    assert part.pads == {"3": ["S1", "S2"]}
    placed = sch_ops.place_part(design, "G", 0, 0).thing
    assert {n for p in netlist.drawing(design.schematic, placed).pins for n in netlist.pin_numbers(p.number)} == {"1", "2", "S1", "S2"}
    # another number of a pad: the pin stays connected
    pads = lib.footprint_of(design, part).pads
    lib.set_pad(design, "G", [p.number for p in pads].index("S1"), number="7")
    assert part.pads["3"] == ["7", "S2"] and lib.gaps(design, "G") == []
    lib.connect(design, "G", "3", [])
    assert "no pad" in lib.why_not(design, "G")
    with pytest.raises(NotPossible, match="no pad 99"):
        lib.connect(design, "G", "3", ["99"])


def test_connect_by_name(design):
    lib.new_part(design, "D", "D")
    lib.set_pins(design, "D", [{"number": "1", "name": "A"}, {"number": "2", "name": "K"}])
    lib.add_pad(design, "D", 0, 0, number="K")
    lib.add_pad(design, "D", 3 * MM, 0, number="A")
    assert lib.why_not(design, "D")
    lib.connect_by_name(design, "D")
    assert lib.find(design, "D").pads == {"1": ["A"], "2": ["K"]} and not lib.gaps(design, "D")


def test_a_pin_that_is_not_connected_may_be_without_a_pad(design):
    lib.new_part(design, "N")
    lib.set_pins(design, "N", [{"number": "1", "name": "A"}, {"number": "9", "name": "NC", "kind": "no_connect"}])
    lib.add_pad(design, "N", 0, 0)
    assert lib.why_not(design, "N") == "" and lib.gaps(design, "N")


# ------------------------------------------------------------------------------------------------- data
def test_info_and_spice(design):
    made(design)
    part = lib.find(design, "REG1")
    for key, value in (("Manufacturer", "Example"), ("MPN", "EX-1"), ("license", "CC0"), ("source", "drawn here"), ("facts", "data sheet"), ("prefix", "IC")):
        lib.set_info(design, "REG1", key, value)
    assert part.fields == {"Manufacturer": "Example", "MPN": "EX-1"} and part.origin == {"license": "CC0", "source": "drawn here"}
    assert part.source == "data sheet" and m.field_value(lib.symbol_of(design, part), "Reference") == "IC"
    lib.set_info(design, "REG1", "MPN", "")
    assert "MPN" not in part.fields
    with pytest.raises(NotPossible):
        lib.set_info(design, "REG1", "Reference", "x")
    lib.set_spice(design, "REG1", "X", "1 2 3", "REG", ".subckt REG in gnd out\nR1 in out 1\n.ends")
    assert part.spice["pins"] == ["1", "2", "3"]
    for bad in (("Z", "1"), ("R", "1"), ("X", "1 9", "M"), ("X", "1 2", ""), ("X", "1 2", "M", ".model N D"), ("D", "1 1", "M")):
        with pytest.raises(NotPossible):
            lib.set_spice(design, "REG1", *bad)
    lib.set_spice(design, "REG1", "")
    assert part.spice == {}


def test_nothing_is_said_of_a_license_nobody_gave(design):
    made(design)
    assert lib.origin_of(design, lib.find(design, "REG1")) == ("", "")
    assert lib.origin_of(design, lib.find(design, "LED 0805"))[0] == parts.LICENSE


# ------------------------------------------------------------------------------------------------- copies
def test_fissions_own_stay(design):
    kept = [one.to_dict() for one in parts.library().parts], [one.to_dict() for one in parts.library().footprints], [one.to_dict() for one in parts.library().symbols]
    with pytest.raises(NotPossible, match="copy"):
        lib.set_info(design, "LED 0805", "MPN", "x")
    sch_ops.place_part(design, "LED 0805", 0, 0)
    with pytest.raises(NotPossible, match="copy"):
        lib.set_info(design, "LED 0805", "MPN", "x")
    lib.copy_part(design, "LED 0805", "MY LED")
    part = lib.find(design, "MY LED")
    assert part.symbol == "Design:MY LED" and part.footprint == "Design:MY LED" and part.origin["license"] == parts.LICENSE
    lib.set_pad(design, "MY LED", 0, width=2 * MM)
    lib.set_pin(design, "MY LED", 0, name="CAT")
    assert (kept[0], kept[1], kept[2]) == (
        [one.to_dict() for one in parts.library().parts], [one.to_dict() for one in parts.library().footprints], [one.to_dict() for one in parts.library().symbols])
    # a package of Fission's in a part of one's own: a copy as soon as it is changed
    lib.use_footprint(design, "MY LED", "Fission180:LED_1206")
    assert part.footprint == "Fission180:LED_1206" and all(one.name != "MY LED" for one in design.library.footprints)
    did = lib.set_pad(design, "MY LED", 0, width=3 * MM)
    assert part.footprint == "Design:MY LED" and "of its own" in did.notes[0]


def test_every_fission_part_can_be_copied(design):
    for n, one in enumerate(parts.library().parts):
        lib.copy_part(design, one.name, "copy %d" % n)
        assert lib.why_not(design, "copy %d" % n) == "", one.name


def test_variants_share_the_symbol(design):
    made(design)
    lib.new_variant(design, "REG1", "REG1 big", "Fission180:SOT-223")
    big = lib.find(design, "REG1 big")
    assert big.symbol == lib.find(design, "REG1").symbol and big.footprint != lib.find(design, "REG1").footprint
    lib.delete_part(design, "REG1")
    assert lib.symbol_of(design, big) is not None


def test_rename_and_delete(design):
    made(design)
    placed = sch_ops.place_part(design, "REG1", 0, 0).thing
    lib.rename(design, "REG1", "REG2")
    assert placed.part == "REG2"
    did = lib.delete_part(design, "REG2")
    assert "stays" in did.notes[0] and design.library.footprints  # (the board looks for it)
    assert not any(one.library == lib.OWN for one in design.library.symbols)
    with pytest.raises(NotPossible):
        lib.find(design, "REG2")


# ------------------------------------------------------------------------------------------------- the placed ones
def test_update_placed(design):
    made(design)
    first = sch_ops.place_part(design, "REG1", 0, 0).thing
    sch_ops.place_part(design, "REG1", 50 * MM, 0)
    sch_ops.place_part(design, "LED 0805", 0, 50 * MM)
    sync.update(design)
    fp = next(one for one in design.board.footprints if one.reference == "U1")
    fp.x, fp.y, fp.angle, fp.locked = 7 * MM, 8 * MM, 90, True
    m.set_field(first, "Value", "special")
    assert "None" not in lib.update_placed(design, ["REG1"]).notes[0]
    lib.add_pin(design, "REG1", label="EN", kind="input")
    lib.add_pad(design, "REG1", 0, 4 * MM, number="4")
    lib.set_info(design, "REG1", "MPN", "XYZ")
    # nothing that is placed has changed yet
    assert len(netlist.drawing(design.schematic, first).pins) == 3 and len(fp.pads) == 3
    did = lib.update_placed(design, ["REG1"])
    assert did.notes[0].startswith("2 placed parts brought up to date, 2 packages")
    first = drawn(design, "U1")
    assert len(netlist.drawing(design.schematic, first).pins) == 4 and m.field_value(first, "MPN") == "XYZ" and m.field_value(first, "Value") == "special"
    new = next(one for one in design.board.footprints if one.reference == "U1")
    assert len(new.pads) == 4 and (new.x, new.y, new.angle, new.locked, new.uid, new.path) == (7 * MM, 8 * MM, 90, True, fp.uid, fp.path)
    assert "Design:REG1" in design.schematic.symbols and "Design:REG1_1" not in design.schematic.symbols
    again = store.dump(design)
    lib.update_placed(design, ["REG1"])
    assert store.dump(design) == again  # (nothing to do: nothing is changed)


def test_update_lays_the_texts_that_nobody_moved(design):
    """A symbol whose box grew: the name and the value are not left lying on its new pins."""
    made(design)
    for n, name in enumerate(("U1", "U2")):
        sch_ops.place_part(design, "REG1", n * 60 * MM, 0, reference=name)
    text = lambda name, field: m.find_field(drawn(design, name), field)  # noqa: E731
    text("U2", "Value").x += 7 * MM
    before = [(text("U2", one).x, text("U2", one).y) for one in ("Reference", "Value")]
    lib.set_pins(design, "REG1", lib.read_pins(REGULATOR + "\n4\tEN\tinput\tleft\n5\tFB\tinput\tright\n6\tSS\tinput\ttop"))
    lib.use_family(design, "REG1", "sot23", {"pins": 6}) if lib.why_not(design, "REG1") else None
    lib.update_placed(design, ["REG1"])
    trial = drawn(design, "U1").copy()
    sch_ops.place_fields(design, trial)
    assert [(one.x, one.y) for one in trial.fields] == [(one.x, one.y) for one in drawn(design, "U1").fields]
    assert [(text("U2", one).x, text("U2", one).y) for one in ("Reference", "Value")] == before  # (moved by hand)


def test_update_keeps_what_another_part_shares(design):
    made(design)
    lib.new_variant(design, "REG1", "REG1 big", "Fission180:SOT-223")
    sch_ops.place_part(design, "REG1", 0, 0)
    sch_ops.place_part(design, "REG1 big", 50 * MM, 0)
    lib.set_pin(design, "REG1", 0, name="NEW")
    lib.update_placed(design, ["REG1"])
    names = [{p.name for p in netlist.drawing(design.schematic, drawn(design, r)).pins} for r in ("U1", "U2")]
    assert "NEW" in names[0] and "NEW" not in names[1]


def test_update_says_when_nets_lose_their_pin(design):
    made(design)
    one = sch_ops.place_part(design, "REG1", 0, 0).thing
    _pin, x, y = sch_ops.pin_places(design, one)[0]
    sch_ops.wire(design, [(x, y), (x - 4 * STEP, y)])
    for n in range(2):
        lib.add_pin(design, "REG1", label="IN%d" % n, kind="input", side="left")
    n = [p.number for p in lib.symbol_of(design, "REG1").pins].index("1")
    lib.move(design, "REG1", "symbol", [("pin", n)], dy=-10 * STEP)
    lib.use_footprint(design, "REG1", "")
    assert any("U1 pin 1: at another place" in text for text in lib.update_placed(design, ["REG1"]).notes)


def test_update_all_takes_fissions_own_too(design):
    sch_ops.place_part(design, "LED 0805", 0, 0)
    sync.update(design)
    old = next(one for one in design.library.footprints if one.id == "Fission180:LED_0805")
    old.pads[0].width += 100_000  # (as if from an older version)
    design.board.footprints[0].pads[0].width += 100_000
    did = lib.update_placed(design)
    assert "1 package" in did.notes[0]
    assert design.board.footprints[0].pads[0].width == parts.footprint("LED_0805").pads[0].width


# ------------------------------------------------------------------------------------------------- files
def test_out_and_in_again(design, tmp_path):
    made(design)
    lib.new_part(design, "D", "D")
    lib.set_pins(design, "D", [{"number": "1", "name": "A"}, {"number": "2", "name": "K"}])
    lib.add_pad(design, "D", 0, 0, number="K")
    lib.add_pad(design, "D", 3 * MM, 0, number="A")
    lib.connect_by_name(design, "D")
    lib.set_info(design, "D", "license", "CC0-1.0")
    lib.set_info(design, "D", "source", "drawn by me")
    lib.set_info(design, "D", "MPN", "D-1")
    out = lib.to_write(design, ["REG1", "D"], "mine")
    (tmp_path / "mine.kicad_sym").write_text(sym.write(out))
    folder = tmp_path / "mine.pretty"
    folder.mkdir()
    for one in out.footprints:
        (folder / (one.name + ".kicad_mod")).write_text(mod.write(one))
    library, _report = project.open_library(tmp_path)
    other = m.new_design("other")
    did = lib.take_in(other, library)
    assert did.notes[0] == "Taken in: 2 symbols, 2 footprints." and "license" in did.notes[-1]
    part = lib.find(other, "D")
    assert part.origin == {"license": "CC0-1.0", "source": "drawn by me"} and part.fields == {"MPN": "D-1"}
    assert part.footprint == "mine:D" and lib.gaps(other, "D") == [] and part.pads == {}
    assert lib.origin_of(other, lib.find(other, "REG1")) == ("", "made in this design by Fission 180's package generator") or lib.origin_of(other, lib.find(other, "REG1"))[0] == ""
    sch_ops.place_part(other, "D", 0, 0)
    sch_ops.place_part(other, "REG1", 50 * MM, 0)
    sync.update(other)
    assert len(other.board.footprints) == 2
    # once more: the same; changed: left, unless asked
    assert "just the same" in " ".join(lib.take_in(other, library).notes)
    library.symbols[0].pins[0].name = "OTHER"
    assert "different" in " ".join(lib.take_in(other, library).notes)
    lib.take_in(other, library, replace=True)
    assert any(p.name == "OTHER" for p in lib.symbol_of(other, library.symbols[0].name).pins)


def test_what_the_person_said_is_kept(design):
    library = m.Library(name="x", symbols=[parts.symbol("LED")], footprints=[parts.footprint("LED_0805")])
    for one in library.symbols + library.footprints:
        one.library = "x"
    lib.take_in(design, library, license="MIT", source="a friend")
    assert lib.origin_of(design, design.library.footprints[0]) == ("MIT", "a friend")
    again = store.load(store.dump(design))
    assert lib.origin_of(again, again.library.footprints[0]) == ("MIT", "a friend")
    assert again.to_dict() == design.to_dict()


def test_first_offset(design):
    lib.new_part(design, "M")
    lib.add_pad(design, "M", 1 * MM, 2 * MM)
    assert lib.first_offset((0, 0, -1, 4, 2, 3), lib.footprint_of(design, "M")) == [-1, -3, 1]
    lib.set_model(design, "M", "design:x", offset=[1, 2, 3], rotate=[0, 0, 90])
    assert lib.models_used(design) == {"design:x"}
    lib.remove_model(design, "M")
    with pytest.raises(NotPossible):
        lib.set_model(design, "M", offset=[1, 2, 3])


def test_a_library_with_parts_of_its_own_comes_in_as_it_is(design):
    """EAGLE's devices say which pin goes to which pad and may share a drawing: all of that stays."""
    other = m.Design()
    lib.new_part(other, "AMP", "U")
    lib.set_pins(other, "AMP", [{"number": "1", "name": "IN"}, {"number": "2", "name": "OUT"}])
    lib.use_footprint(other, "AMP", "Fission180:R_0805")
    lib.draw_courtyard(other, "AMP", 300_000)
    lib.connect(other, "AMP", "1", ["2"])
    lib.connect(other, "AMP", "2", ["1"])
    library = other.library
    second = library.parts[0].copy()
    second.name, second.value = "AMP-B", "B"
    library.parts.append(second)
    for one in library.symbols + library.footprints:
        one.library, one.origin = "mine", {}
    for one in library.parts:
        one.symbol, one.footprint = library.symbols[0].id, library.footprints[0].id
        one.origin, one.source = {}, "mine.lbr (EAGLE)"
    library.license, library.source = "License: CC-BY 4.0", "mine.lbr (EAGLE)"
    assert lib.said_origin(library) == ("License: CC-BY 4.0", "mine.lbr (EAGLE)")
    did = lib.take_in(design, library, None, *lib.said_origin(library))
    assert [part.name for part in did.added if isinstance(part, m.Part)] == ["AMP", "AMP-B"]
    part = lib.find(design, "AMP-B")
    assert part.pads == {"1": ["2"], "2": ["1"]} and lib.footprint_of(design, part) is not None and part.source == ""
    assert lib.origin_of(design, part) == ("License: CC-BY 4.0", "mine.lbr (EAGLE)") and not lib.why_not(design, part)
    assert len(lib.take_in(design, library, None, "x", "y", True).added) >= 2 and len(design.library.parts) == 2


def test_what_things_state_themselves_stays(design):
    library = m.Library(name="mixed")
    for name, license in (("A", "MIT"), ("B", "CC0"), ("C", "")):
        one = m.Symbol(library="mixed", name=name)
        if license:
            m.set_field(one, "License", license)
        library.symbols.append(one)
    assert lib.said_origin(library) == ("", "") and lib.says_different(library)
    assert lib.stated(library) == {"": 1, "CC0": 1, "MIT": 1} and lib.stated(m.Library()) == {}
    lib.take_in(design, library, None, "bought", "a friend")
    assert [one.origin["license"] for one in design.library.symbols] == ["MIT", "CC0", "bought"]
    assert {one.origin["source"] for one in design.library.symbols} == {"a friend"}


# ------------------------------------------------------------------------- script_part.py: the operations of the AI's tool
def by_list(design, *ops, models=None):
    return script_part.run(design, list(ops), models).report()


def test_a_part_by_a_list_of_operations():
    design = m.Design()
    said = by_list(
        design, {"do": "copy", "part": "led 0805", "name": "Status"}, {"do": "variant", "part": "Status", "name": "Status big"},
        {"do": "package", "part": "Status big", "footprint": "LED_1206"},
        {"do": "set", "part": "Status big", "license": "mine", "source": "me", "fields": {"MPN": "X"}},
    )
    by = {one["part"]: one for one in said["parts"]}
    assert set(by) == {"Status", "Status big"} and by["Status big"]["can_be_placed"]
    assert (by["Status big"]["license"], by["Status big"]["source"]) == ("mine", "me")
    assert "LGPL" in by["Status"]["license"]


def test_pads_by_hand_and_their_pins_by_a_list():
    design = m.Design()
    lib.new_part(design, "PLUG", "J")
    said = by_list(
        design, {"do": "pins", "part": "PLUG", "pins": [{"number": "1", "name": "A"}, {"number": "2", "name": "B"}]},
        {"do": "pads", "part": "PLUG", "pads": [{"number": "P1", "at": [-2, 1], "size": [1, 2]}, {"number": "P2", "at": [2, 1], "size": [2, 2], "kind": "thru", "drill": 1}]},
        {"do": "outline", "part": "PLUG", "size": [8, 5]}, {"do": "connect", "part": "PLUG", "pads": {"1": "P1", "2": ["P2"]}},
    )
    assert said["parts"][0]["pin_to_pads"] == {"1": ["P1"], "2": ["P2"]} and said["parts"][0]["can_be_placed"]
    footprint = lib.footprint_of(design, lib.find(design, "PLUG"))
    assert [(pad.x, pad.y, pad.drill) for pad in footprint.pads] == [(-2_000_000, -1_000_000, 0), (2_000_000, -1_000_000, 1_000_000)]
    said = by_list(design, {"do": "pins", "part": "PLUG", "keep": True, "pins": [{"number": "3", "name": "C"}]})
    assert said["parts"][0]["pins"] == 3 and not said["parts"][0]["can_be_placed"] and said["parts"][0]["open"]


@pytest.mark.parametrize("op, words", [
    ({"do": "set", "part": "LED 0805", "value": "x"}, "copy"), ({"do": "set", "part": "PLAG", "value": "x"}, "PLUG"),
    ({"do": "package", "part": "PLUG", "footprint": "LED_0806"}, "LED_0805"), ({"do": "package", "part": "PLUG", "package": {"family": "soik"}}, "soi"),
    ({"do": "model", "part": "PLUG", "file": "/x.step"}, "FreeCAD"), ({"do": "pads", "part": "PLUG", "pads": [{"number": "1", "at": [0, 0]}]}, "size"),
])
def test_a_refused_operation_says_where(op, words):
    design = m.Design()
    lib.new_part(design, "PLUG", "J")
    with pytest.raises(script.Refused) as told:
        by_list(design, {"do": "set", "part": "PLUG", "value": "1"}, op)
    assert told.value.at == 1 and words.lower() in str(told.value).lower()


def test_update_rename_and_delete_by_a_list(design):
    by_list(design, {"do": "copy", "part": "Resistor 0805", "name": "RX"})
    sch_ops.place_part(design, "RX", 0, 0)
    assert "placed_changed" in by_list(design, {"do": "set", "part": "RX", "description": "another"}, {"do": "update", "parts": ["RX"]})
    assert by_list(design, {"do": "rename", "part": "RX", "name": "RY"}, {"do": "delete", "part": "RY"})["deleted"] == ["RY"]


def test_packages_whose_names_differ_in_case_only_become_two_files():
    design = m.Design()
    for name, package, library in (("A", "led", "One"), ("B", "LED", "Two")):
        lib.new_part(design, name)
        design.library.footprints.append(m.Footprint(name=package, library=library))
        next(one for one in design.library.parts if one.name == name).footprint = "%s:%s" % (library, package)
    out = lib.to_write(design, ["A", "B"], "mine")
    assert [one.name for one in out.footprints] == ["led", "LED_2"]
    assert [m.field_value(one, "Footprint") for one in out.symbols] == ["mine:led", "mine:LED_2"]


def test_shapes_and_texts_by_a_list_and_a_drawing_nothing_uses():
    design = m.Design()
    lib.new_part(design, "PLUG", "J")
    said = by_list(
        design, {"do": "pins", "part": "PLUG", "pins": [{"number": "1", "name": "A"}]},
        {"do": "pads", "part": "PLUG", "pads": [{"number": "1", "at": [0, 0], "size": [1, 2]}]},
        {"do": "draw_symbol", "part": "PLUG", "shape": "circle", "points": [[0, 0], [2.54, 0]], "replace": True},
        {"do": "draw_footprint", "part": "PLUG", "shape": "line", "points": [[-2, 3], [2, 3], [2, -3]]},
        {"do": "draw_footprint", "part": "PLUG", "text": "USB", "points": [[-1, 4]]},
    )
    part = lib.find(design, "PLUG")
    symbol, footprint = lib.symbol_of(design, part), lib.footprint_of(design, part)
    assert [one.kind for one in symbol.graphics] == ["circle"] and len(symbol.pins) == 1 and said["parts"][0]["can_be_placed"]
    lines, texts = ([one for one in footprint.graphics if one.kind == kind and one.layer == "F.SilkS"] for kind in ("line", "text"))
    assert [tuple(p) for p in lines[0].points] == [(-2_000_000, -3_000_000), (2_000_000, -3_000_000)] and len(lines) == 2
    assert [(one.text, tuple(one.points[0])) for one in texts] == [("USB", (-1_000_000, -4_000_000))]
    with pytest.raises(script.Refused, match="copy"):
        by_list(design, {"do": "draw_symbol", "part": "LED 0805", "shape": "line", "points": [[0, 0], [1, 1]]})
    design.library.footprints.append(m.Footprint(library="Mine", name="LONELY"))
    assert by_list(design, {"do": "delete", "part": "LONELY"})["deleted"] == ["LONELY"]
    assert not any(one.name == "LONELY" for one in design.library.footprints)
