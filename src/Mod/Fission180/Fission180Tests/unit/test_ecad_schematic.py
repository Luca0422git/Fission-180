# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing a schematic (sch_ops), its netlist, the parts' numbers and the step to the board."""

import json

import pytest

from fission180.ecad import annotate, netlist, sync
from fission180.ecad import model as m
from fission180.ecad import sch_ops as ops

G = 1_270_000


def symbol(name, pins, reference="U", units=1, **more):
    """pins: (number, name, kind, x, y in steps of 1.27 mm with y UP, unit)."""
    made = m.Symbol(name=name, library="T", units=units, **more)
    for number, text, kind, x, y, *unit in pins:
        angle = 0 if x < 0 else 180 if x > 0 else 270 if y > 0 else 90
        made.pins.append(m.Pin(number, text, x * G, y * G, angle, 2 * G, kind, unit=unit[0] if unit else 0))
    made.graphics.append(m.Graphic("rect", [(-G, -G), (G, G)]))
    m.set_field(made, "Reference", reference)
    m.set_field(made, "Value", name)
    return made


def footprint(name, pads=("1", "2")):
    made = m.Footprint(name=name, library="T")
    for index, number in enumerate(pads):
        made.pads.append(m.Pad(number, x=index * 2_000_000, width=1_000_000, height=1_200_000, layers=["F.Cu", "F.Mask"]))
    m.set_field(made, "Reference", "REF**", layer="F.SilkS", y=-1_500_000)
    m.set_field(made, "Value", name, layer="F.Fab", y=1_500_000)
    return made


R = symbol("R", [("1", "", "passive", 0, 3), ("2", "", "passive", 0, -3)], "R")
LED = symbol("LED", [("1", "K", "passive", -3, 0), ("2", "A", "passive", 3, 0)], "D")
GATE = symbol(
    "GATE",
    [("1", "A", "input", -3, 0, 1), ("2", "Y", "output", 3, 0, 1), ("3", "A", "input", -3, 0, 2), ("4", "Y", "output", 3, 0, 2)],
    units=2,
)


def library():
    return m.Library(
        name="T",
        symbols=[R.copy(), LED.copy(), GATE.copy()],
        footprints=[footprint("0805"), footprint("LED0805"), footprint("SO4", "1234")],
        parts=[
            m.Part(name="1k", symbol="T:R", footprint="T:0805", value="1k", fields={"MPN": "X1"}),
            m.Part(name="LED red", symbol="T:LED", footprint="T:LED0805", value="red"),
            m.Part(name="Swapped", symbol="T:LED", footprint="T:SO4", pads={"1": ["2"], "2": ["1", "3"]}),
            m.Part(name="Gate", symbol="T:GATE", footprint="T:SO4"),
        ],
    )


def lamp():
    """R1 - D1 in a row, and the wire between them: R1 pin 2 (10, 13) to D1's anode (23, 20)."""
    design, lib = m.new_design("Lamp"), [library()]
    r = ops.place_part(design, "1k", 10 * G, 10 * G, libraries=lib).thing
    d = ops.place_part(design, "LED red", 20 * G, 20 * G, libraries=lib).thing
    ops.connect(design, ("R1", 2), ("D1", "K"))
    return design, r, d


def nets(design):
    return {name: [pin[:2] for pin in pins] for name, pins in netlist.build(design.schematic).nets.items()}


def wires(design):
    return sorted(sorted(w.points) for w in design.schematic.top.wires)


def at(*points):
    return [(x * G, y * G) for x, y in points]


def test_place_and_connect():
    design, r, d = lamp()
    assert m.field_value(r, "Reference") == "R1" and m.field_value(r, "MPN") == "X1"
    assert nets(design)["Net-(D1-K)"] == [("D1", "1"), ("R1", "2")]
    assert [one.name for one in design.library.footprints] == ["0805", "LED0805"]
    assert ops.place_part(design, "1k", 40 * G, 10 * G).thing.instances[ops.paths_of(design)[0]] == ["R2", 1]
    with pytest.raises(ops.NotPossible, match="there already"):
        ops.place_part(design, "1k", 50 * G, 10 * G, reference="r1")
    with pytest.raises(ops.NotPossible, match="no part or symbol"):
        ops.place_part(design, "nothing", 0, 0)


def test_a_part_whose_pads_are_called_otherwise():
    design = m.new_design()
    placed = ops.place_part(design, "Swapped", 0, 0, libraries=[library()]).thing
    ops.label(design, "K", -3 * G, 0)
    ops.label(design, "A", 3 * G, 0)
    assert nets(design) == {"A": [("D1", "1"), ("D1", "3")], "K": [("D1", "2")]}
    assert placed.symbol == "T:LED" and placed.drawn_as != placed.symbol
    assert design.schematic.symbols[placed.drawn_as].pins[1].number == "[1,3]"


def test_wires_split_join_and_get_dots():
    design = m.new_design()
    ops.wire(design, at((0, 0), (20, 0)))
    did = ops.wire(design, at((10, 0), (10, 10)))  # a T
    top = design.schematic.top
    assert [(j.x, j.y) for j in top.junctions] == at((10, 0))
    assert wires(design) == [at((0, 0), (10, 0)), at((10, 0), (10, 10)), at((10, 0), (20, 0))]
    branch = next(w for w in did.added if isinstance(w, m.Wire) and w.points[0][0] == w.points[1][0])
    ops.delete(design, [branch.uid])
    assert wires(design) == [at((0, 0), (20, 0))] and not top.junctions
    ops.wire(design, at((5, -5), (5, 5)))  # only crosses
    assert not top.junctions and len(top.wires) == 2
    ops.junction(design, *at((5, 0))[0])
    assert len(top.junctions) == 1 and len(top.wires) == 4
    ops.wire(design, at((15, 0), (30, 0)))  # over the end of one: one long piece
    assert at((5, 0), (30, 0)) in wires(design)
    ops.wire(design, at((40, 0), (50, 7)))  # a right angle comes by itself
    assert at((40, 0), (50, 0)) in wires(design) and at((50, 0), (50, 7)) in wires(design)
    with pytest.raises(ops.NotPossible):
        ops.wire(design, at((1, 1), (1, 1)))


def test_a_pin_on_the_middle_of_a_wire_is_joined():
    design = m.new_design()
    ops.wire(design, at((0, 0), (20, 0)))
    ops.place_part(design, "1k", 10 * G, 3 * G, libraries=[library()])  # pin 1 at (10, 0)
    ops.label(design, "X", 0, 0)
    assert len(design.schematic.top.junctions) == 1
    assert nets(design)["X"] == [("R1", "1")]


def test_the_wires_follow_a_part():
    design, r, d = lamp()
    before = nets(design)["Net-(D1-K)"]
    for dx, dy in ((0, 5), (5, 0), (-7, -3), (30, 40), (-30, 3)):
        ops.move(design, [r.uid], dx * G, dy * G)
        assert nets(design)["Net-(D1-K)"] == before, (dx, dy)
        assert all(a[0] == b[0] or a[1] == b[1] for a, b in wires(design))
    ops.turn(design, [d.uid])
    ops.mirror(design, [d.uid], "x")
    ops.mirror(design, [r.uid, d.uid])
    assert nets(design)["Net-(D1-K)"] == before
    ops.move(design, [r.uid], 100 * G, 0, drag=False)
    assert "Net-(D1-K)" not in nets(design)


def test_pins_that_touched_get_a_wire_when_one_is_moved():
    design = m.new_design()
    lib = [library()]
    a = ops.place_part(design, "1k", 0, 0, libraries=lib).thing
    ops.place_part(design, "1k", 0, 6 * G, libraries=lib)
    assert nets(design)["Net-(R1-Pad2)"] == [("R1", "2"), ("R2", "1")]
    ops.move(design, [a.uid], 4 * G, -4 * G)
    assert nets(design)["Net-(R1-Pad2)"] == [("R1", "2"), ("R2", "1")]
    assert design.schematic.top.wires


def test_mirror_and_turn_are_what_is_seen():
    """The pins land where turning the picture brings them, in every order."""
    design = m.new_design()
    placed = ops.place_part(design, "Gate", 0, 0, libraries=[library()]).thing
    pins = {pin.number: (x, y) for pin, x, y in ops.pin_places(design, placed)}
    for step in "tmtvmttvvmt":
        if step == "t":
            ops.turn(design, [placed.uid])
            pins = {n: (y, -x) for n, (x, y) in pins.items()}
        else:
            ops.mirror(design, [placed.uid], "y" if step == "m" else "x")
            pins = {n: ((-x, y) if step == "m" else (x, -y)) for n, (x, y) in pins.items()}
        assert {pin.number: (x, y) for pin, x, y in ops.pin_places(design, placed)} == pins, step


def test_copy_and_paste():
    design, r, d = lamp()
    clip = json.loads(json.dumps(ops.copy(design, [one.uid for one in ops.everything(design)])))
    did = ops.paste(design, clip, 50 * G, 0)
    assert {m.field_value(s, "Reference") for s in did.added if isinstance(s, m.SheetSymbol)} == {"R2", "D2"}
    assert nets(design)["Net-(D2-K)"] == [("D2", "1"), ("R2", "2")]
    assert len({one.uid for one in ops.everything(design)}) == len(ops.everything(design))
    other = m.new_design()
    ops.paste(other, clip)
    assert nets(other)["Net-(D1-K)"] == [("D1", "1"), ("R1", "2")]


def test_a_part_pasted_into_another_design_brings_its_drawing_and_package():
    design, r, d = lamp()
    clip = json.loads(json.dumps(ops.copy(design, [r.uid, d.uid])))
    other = m.new_design()
    ops.paste(other, clip)
    assert not sync.board_from_schematic(other).problems  # ("... is in no library here": it never came to the board)
    ops.paste(other, clip, 0, 50 * G)
    assert len(other.library.footprints) == 2 and len(other.schematic.symbols) == 2  # (once)

    # one that is called the same there, and is another one
    third = m.new_design()
    third.schematic.symbols["T:R"] = symbol("R", [("1", "", "passive", 0, 3), ("2", "", "passive", 0, -3), ("3", "", "passive", 3, 0)], "R")
    third.library.footprints.append(footprint("0805", "123"))
    pasted = next(one for one in ops.paste(third, clip).added if isinstance(one, m.SheetSymbol) and one.symbol.startswith("T:R"))
    assert len(netlist.drawing(third.schematic, pasted).pins) == 2
    named = ops.find_footprint([third.library], m.field_value(pasted, "Footprint"))
    assert [pad.number for pad in named.pads] == ["1", "2"]


def test_units_and_their_references():
    design, lib = m.new_design(), [library()]
    a = ops.place_part(design, "Gate", 0, 0, libraries=lib).thing
    b = ops.place_part(design, "Gate", 20 * G, 0, unit=2, reference="U1").thing
    with pytest.raises(ops.NotPossible, match="Unit 2"):
        ops.place_part(design, "Gate", 40 * G, 0, unit=2, reference="U1")
    assert list(netlist.build(design.schematic).parts) == ["U1"]
    ops.set_value(design, a.uid, "74LVC2G04")
    assert m.field_value(b, "Value") == "74LVC2G04"
    ops.swap_unit(design, a.uid, 2)
    assert (a.unit, b.unit) == (2, 1)
    ops.set_reference(design, a.uid, "U7")
    assert list(netlist.build(design.schematic).parts) == ["U7"]


def test_pins_change_places():
    design, lib = m.new_design(), [library()]
    a = ops.place_part(design, "1k", 10 * G, 10 * G, libraries=lib).thing
    b = ops.place_part(design, "1k", 30 * G, 10 * G, libraries=lib).thing
    ops.connect(design, ("R1", "1"), ("R2", "1"))
    same = json.dumps(design.to_dict(), sort_keys=True)
    did = ops.swap_pins(design, a.uid, "1", "2")
    nets = [sorted(pins) for pins in netlist.build(design.schematic).nets.values() if len(pins) > 1]
    assert len(nets) == 1 and "R1" in str(nets) and str(nets).count("'2'") == 1, nets
    assert a.drawn_as and not b.drawn_as and "data sheet" in did.notes[0]
    ops.swap_pins(design, a.uid, "2", "1")
    assert json.dumps(design.to_dict(), sort_keys=True) == same
    gate = ops.place_part(design, "Gate", 60 * G, 10 * G, libraries=lib).thing
    for one, two, why in (("1", "2", "kinds"), ("1", "3", "no pin 3"), ("1", "1", "different")):
        with pytest.raises(ops.NotPossible, match=why):
            ops.swap_pins(design, gate.uid, one, two)


def test_a_wire_is_split():
    design = m.new_design()
    line = ops.wire(design, [(0, 0), (20 * G, 0)]).thing
    ops.label(design, "A", 15 * G, 0)
    ops.wire(design, [(0, 5 * G), (0, 9 * G)])
    here = design.schematic.top
    ops.split(design, line.uid, 10 * G, 4 * G)
    assert sorted(w.points for w in here.wires)[0] == [(0, 0), (10 * G, 0)] and len(here.wires) == 5
    assert (here.labels[0].x, here.labels[0].y) == (15 * G, 4 * G)
    nets = netlist.build(design.schematic)
    assert len([g for g in nets.groups if len(g.wires) == 4 and g.labels]) == 1
    before = design.to_dict()
    first = next(w for w in here.wires if w.points == [(0, 0), (10 * G, 0)])
    with pytest.raises(ops.NotPossible, match="joined to another net"):
        ops.split(design, first.uid, 5 * G, 7 * G, side="a")
    with pytest.raises(ops.NotPossible, match="beside"):
        ops.split(design, first.uid, 5 * G, 0)
    assert design.to_dict() == before
    ops.split(design, first.uid, 5 * G, -2 * G, free=True)
    assert [(0, 0), (5 * G, -2 * G)] in [w.points for w in here.wires]


def test_a_corner_is_cut_off_and_comes_back():
    design = m.new_design()
    ops.wire(design, [(0, 0), (10 * G, 0), (10 * G, 8 * G)])
    here, before = design.schematic.top, design.to_dict()["schematic"]
    did = ops.miter(design, 10 * G, 0, 3 * G)
    assert sorted(did.added[0].points) == [(7 * G, 0), (10 * G, 3 * G)] and len(here.wires) == 3
    ops.sharpen(design, did.added[0].uid)
    assert sorted(sorted(w["points"]) for w in design.to_dict()["schematic"]["sheets"][design.schematic.root]["wires"]) == sorted(
        sorted(w["points"]) for w in before["sheets"][design.schematic.root]["wires"])
    with pytest.raises(ops.NotPossible, match="corner"):
        ops.miter(design, 0, 0)
    ops.miter(design, 10 * G, 0, 100 * G)  # (no longer than the shorter wire)
    assert len(here.wires) == 2
    ops.wire(design, [(30 * G, 0), (40 * G, 0), (40 * G, 8 * G)])
    ops.label(design, "X", 40 * G, 0)
    with pytest.raises(ops.NotPossible, match="joined at this corner"):
        ops.miter(design, 40 * G, 0)


def test_numbering():
    design, lib = m.new_design(), [library()]
    for index, name in enumerate(["R9", "R9", "R3"]):
        one = ops.place_part(design, "1k", (30 - 10 * index) * G, 0, libraries=lib).thing
        annotate.set_reference(design.schematic, one, ops.paths_of(design)[0], name)
    assert [one.new for one in annotate.annotate(design)] == ["R1"]
    changed = annotate.annotate(design, again=True)
    top = sorted(design.schematic.top.symbols, key=lambda s: s.x)
    assert [m.field_value(s, "Reference") for s in top] == ["R1", "R2", "R3"] and changed
    assert annotate.annotate(design, again=True) == []
    assert annotate.split("IC?") == ("IC", None) and annotate.split("U12") == ("U", 12)


def test_sheets():
    """A page used twice: its parts have two names, its nets the sheet's name in front."""
    design, lib = m.new_design("Top"), [library()]
    box = ops.add_sheet(design, "A", 0, 0, pins=[("OUT", "output")]).thing
    ops.place_part(design, "1k", 60 * G, 60 * G, box.file, libraries=lib)
    page = design.schematic.sheets[box.file]
    hook = next(one for one in page.labels if one.kind == "sheet")
    ops.wire(design, [(hook.x, hook.y), (60 * G, 57 * G)], box.file)
    ops.label(design, "IN", 60 * G, 63 * G, box.file, "local")
    again = ops.add_sheet(design, "B", 0, 60 * G, file=box.file).thing
    ops.add_sheet_pin(design, again.uid, "OUT", "output")
    a, b = box.pins[0], again.pins[0]
    ops.wire(design, [(a.x, a.y), (a.x - 10 * G, a.y), (b.x, b.y)])
    found = nets(design)
    assert found["/A/IN"] == [("R1", "2")] and found["/B/IN"] == [("R2", "2")]
    assert found["/A/OUT"] == [("R1", "1"), ("R2", "1")]
    with pytest.raises(ops.NotPossible, match="itself"):
        ops.add_sheet(design, "C", 0, 0, file=design.schematic.root, sheet=box.file)
    ops.delete(design, [box.uid, again.uid])
    assert list(design.schematic.sheets) == [design.schematic.root]


def test_names():
    design, r, d = lamp()
    wire = design.schematic.top.wires[0]
    ops.name_net(design, wire.uid, "GLOW")
    assert nets(design)["GLOW"] == [("D1", "1"), ("R1", "2")]
    ops.name_net(design, wire.uid, "LIT")
    assert "LIT" in nets(design) and "GLOW" not in nets(design)
    ops.power(design, "GND", *ops.pin_place(design, "D1", "A")[1:])
    ops.power(design, "GND", *ops.pin_place(design, "R1", 1)[1:], angle=180)
    assert nets(design)["GND"] == [("D1", "2"), ("R1", "1")]
    assert list(netlist.build(design.schematic).parts) == ["D1", "R1"]


@pytest.mark.parametrize(
    "text, found",
    [
        ("D[0..2]", ["D0", "D1", "D2"]), ("D[2..0]_N", ["D0_N", "D1_N", "D2_N"]), ("USB{DP DM}", ["USB.DP", "USB.DM"]),
        ("{A B[0..1]}", ["A", "B0", "B1"]), ("~{RST}", []), ("PLAIN", []), ("{I2C}", ["SDA", "SCL"]), ("X{I2C}", ["X.SDA", "X.SCL"]),
        ("[1]", []), ("A{slash}B", []),
    ],
)
def test_bus_names(text, found):
    assert netlist.members(text, {"I2C": ["SDA", "SCL"]}) == found


def test_picking_and_boxes():
    design, r, d = lamp()
    assert ops.pick(design, r.x, r.y)[0] is r
    assert ops.pick(design, 14 * G, 13 * G)[0] in design.schematic.top.wires
    assert not ops.pick(design, 90 * G, 90 * G)
    assert ops.in_box(design, 0, 0, 14 * G, 14 * G) == [r.uid]
    assert len(ops.in_box(design, 14 * G, 14 * G, 0, 0)) > 1


# --------------------------------------------------------------------------------------------------- the board
def test_to_the_board_and_again():
    design, r, d = lamp()
    changes = sync.board_from_schematic(design, [])
    assert not design.board.footprints and [c.kind for c in changes.changes] == ["add", "add"]
    changes.apply()
    by = {one.reference: one for one in design.board.footprints}
    assert by["R1"].path == "/" + r.uid and by["R1"].value == "1k" and m.field_value(by["R1"], "MPN") == "X1"
    assert [pad.net for pad in by["R1"].pads] == ["unconnected-(R1-Pad1)", "Net-(D1-K)"]
    assert by["R1"].x < 0 and "Net-(D1-K)" in design.board.nets
    a, b = (sync.box_of(one) for one in design.board.footprints)
    assert a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]
    assert not sync.board_from_schematic(design, [])


def test_the_board_keeps_what_a_person_did():
    design, r, d = lamp()
    sync.update(design, [])
    one = next(one for one in design.board.footprints if one.reference == "R1")
    one.x, one.y, one.angle, one.locked = 5, 6, 90, True
    design.board.tracks.append(m.Track(net="Net-(D1-K)"))
    ops.set_reference(design, r.uid, "R5")
    ops.set_value(design, r.uid, "2k")
    ops.set_reference(design, d.uid, "D9")
    changes = sync.update(design, [])
    assert (one.reference, one.value, one.x, one.angle) == ("R5", "2k", 5, 90)
    assert design.board.tracks[0].net == "Net-(D9-K)" == one.pads[1].net and changes.nets == {"Net-(D1-K)": "Net-(D9-K)"}
    ops.change_footprint(design, r.uid, "T:SO4", [library()])
    sync.update(design, [])
    new = next(one for one in design.board.footprints if one.reference == "R5")
    assert (new.name, new.uid, new.x, new.locked) == ("SO4", one.uid, 5, True)
    assert new.pads[1].net == "Net-(D9-K)"
    assert not sync.board_from_schematic(design, [])


def test_deleting_a_part_takes_its_footprint_and_dead_traces():
    design, r, d = lamp()
    ops.label(design, "END", *ops.pin_place(design, "R1", 1)[1:])
    sync.update(design, [])
    design.board.tracks += [m.Track(net="END"), m.Track(net="Net-(D1-K)")]
    did = ops.delete(design, [r.uid])
    assert [one.reference for one in design.board.footprints] == ["D1"]
    assert did.notes == ["R1 and 1 trace removed from the board."]
    assert len(design.board.tracks) == 1  # (D1's net has another name now: its trace goes along)
    assert design.board.tracks[0].net == design.board.footprints[0].pads[0].net != "Net-(D1-K)"


def test_problems_are_said():
    design = m.new_design()
    ops.place_part(design, R.copy(), 0, 0)
    ops.place_part(design, R.copy(), 20 * G, 0, footprint="X:gone")
    changes = sync.board_from_schematic(design, [])
    assert not changes and len(changes.problems) == 2 and "no footprint" in changes.problems[0]


def test_back_to_the_schematic():
    design, r, d = lamp()
    sync.update(design, [])
    one = next(one for one in design.board.footprints if one.reference == "R1")
    m.set_field(one, "Reference", "R77")
    m.set_field(one, "Value", "47k")
    changes = sync.schematic_from_board(design).apply()
    assert [c.kind for c in changes.changes] == ["reference", "value"]
    assert m.field_value(r, "Value") == "47k" and m.field_value(r, "Reference") == "R77"
    assert not sync.schematic_from_board(design).changes
    sync.update(design, [])  # (the nets that have no name of their own are called after the parts)
    assert not sync.board_from_schematic(design, []).changes
    m.set_field(one, "Reference", "D1")
    assert "taken" in sync.schematic_from_board(design).problems[0]


def test_with_our_own_parts():
    """The thin path's circuit from Fission 180's own library: connector, resistor, LED, ground."""
    design = m.new_design("Thin")
    ops.place_part(design, "Pin header 1x02", 0, 0)
    ops.place_part(design, "Resistor 0805", 20 * G, 0, value="330")
    ops.place_part(design, "LED 0805", 40 * G, 0)
    ops.connect(design, ("J1", 1), ("R1", 1))
    ops.connect(design, ("R1", 2), ("D1", "A"))
    for part, pin in (("J1", 2), ("D1", "K")):
        ops.power(design, "GND", *ops.pin_place(design, part, pin)[1:])
    changes = sync.update(design)
    assert not changes.problems and len(design.board.footprints) == 3
    assert nets(design)["GND"] == [("D1", "1"), ("J1", "2")]
    assert len([n for n in design.board.nets if not n.startswith("unconnected")]) == 3


def test_a_turned_and_mirrored_symbol_stands_as_in_kicad():
    """Read from the pictures of kicad-cli 10 (2026-12-23): a pin at (-5.08, 0) of the library, and a text written to the
    right, for each turn and each way of turning over."""
    from fission180.ecad import model as m
    from fission180.ecad import place

    pins = {
        (0, ""): (-1, 0), (0, "x"): (-1, 0), (0, "y"): (1, 0), (90, ""): (0, 1), (90, "x"): (0, -1), (90, "y"): (0, 1),
        (180, ""): (1, 0), (180, "x"): (1, 0), (180, "y"): (-1, 0), (270, ""): (0, -1), (270, "x"): (0, 1), (270, "y"): (0, -1),
    }
    texts = {
        (0, ""): (0, "left", "bottom"), (0, "x"): (0, "left", "top"), (0, "y"): (0, "right", "bottom"),
        (90, ""): (90, "left", "bottom"), (90, "x"): (90, "right", "bottom"), (90, "y"): (90, "left", "top"),
        (180, ""): (0, "right", "top"), (180, "x"): (0, "right", "bottom"), (180, "y"): (0, "left", "top"),
        (270, ""): (90, "right", "top"), (270, "x"): (90, "left", "top"), (270, "y"): (90, "right", "bottom"),
    }
    for (angle, mirror), (x, y) in pins.items():
        placed = m.SheetSymbol(x=100, y=200, angle=angle, mirror=mirror)
        assert place.apply(place.symbol_matrix(placed), -5_080_000, 0) == (100 + 5_080_000 * x, 200 + 5_080_000 * y), (angle, mirror)
        assert place.symbol_text(placed, 0, "left", "bottom") == texts[angle, mirror], (angle, mirror)
        for want in ((0, "left", ""), (90, "right", "top"), (0, "", "")):
            assert place.symbol_text(placed, *place.symbol_text_for(placed, *want)) == want


# --------------------------------------------------------------------------------------- wires that join only what they should
def _joined(design):
    """The sets of pins that hang together."""
    return {frozenset(pin[:2] for pin in pins) for pins in netlist.build(design.schematic).nets.values()}


def test_connect_joins_only_the_pins_it_is_asked_to():
    import random

    dice, drawn = random.Random(180), 0
    for _turn in range(60):
        design = m.new_design()
        for part, reference in (("Pin header 1x02", "J1"), ("Resistor 0805", "R1"), ("LED 0805", "D1")):
            x, y = (dice.randrange(20, 44) * ops.GRID for _i in "xy")
            ops.place_part(design, part, x, y, angle=dice.choice((0, 90, 180, 270)), reference=reference)
        for one, two in ((("J1", "1"), ("R1", "1")), (("R1", "2"), ("D1", "2")), (("D1", "1"), ("J1", "2"))):
            before = _joined(design)
            if any({one, two} <= many for many in before) or ops.pin_place(design, *one) == ops.pin_place(design, *two):
                continue
            did = ops.connect(design, one, two)
            drawn += bool(did.added) and isinstance(did.thing, m.Wire)
            both = frozenset().union(*(many for many in before if one in many or two in many))
            assert _joined(design) == {many for many in before if not many & both} | {both}, did.notes
    assert drawn > 150  # (nearly always a wire, not a pair of labels)


def test_connect_without_a_way_puts_labels_and_says_so(monkeypatch):
    design = m.new_design()
    ops.place_part(design, "Resistor 0805", 20 * ops.GRID, 20 * ops.GRID, reference="R1")
    ops.place_part(design, "Resistor 0805", 60 * ops.GRID, 20 * ops.GRID, reference="R2")
    monkeypatch.setattr(ops, "way", lambda *_a: None)
    did = ops.connect(design, ("R1", 1), ("R2", 2))
    assert [one.text for one in did.added] == ["R1_1", "R1_1"] and did.notes == [
        "There is no free way for a wire: joined by the net name R1_1."
    ]
    assert frozenset({("R1", "1"), ("R2", "2")}) in _joined(design)


def test_a_wire_says_which_nets_it_joined():
    design = m.new_design()
    for n, x in enumerate((20, 40, 60, 80)):
        ops.place_part(design, "Resistor 0805", x * ops.GRID, 20 * ops.GRID, reference="R%d" % (n + 1))
    first = ops.connect(design, ("R1", 1), ("R2", 1))
    ops.connect(design, ("R3", 1), ("R4", 1))
    assert not first.notes  # (single pins: nothing to say)
    a, b = ops.pin_place(design, "R2", 1)[1:], ops.pin_place(design, "R3", 1)[1:]
    assert ops.wire(design, [a, b]).notes == ["This joined net Net-(R1-Pad1) and net Net-(R3-Pad1)."]
    a, b = ops.pin_place(design, "R1", 2)[1:], ops.pin_place(design, "R3", 2)[1:]
    assert ops.wire(design, [a, b]).notes == ["The wire runs over R2.2 and is joined to it."]
